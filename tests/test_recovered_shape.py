import io
import sqlite3
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment,LoadContext,LoadMode
from bs_skye_workbench.gate_o1 import ROOT,ATTRIBUTE,BRICK,PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence import schema
from bs_skye_workbench.sql_static import analyze_sql


def analyze(text,encoding="ascii",bom=b""):
    return analyze_sql(io.BytesIO(bom+text.encode(encoding)))


def package(product=PRODUCT,duplicate_history=False):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,"w") as z:
        z.writestr("arbitrary.xml",product)
        z.writestr("Editor/History.log","<History><Entry Op='synthetic'/></History>")
        z.writestr("Editor/Comments.xml","<Comments><Comment Uuid='synthetic'><Content>test</Content></Comment></Comments>")
        if duplicate_history:
            z.writestr("another.log","<History/>")
    return raw.getvalue()


class RecoveredShapeTests(unittest.TestCase):
    def test_comment_envelope_roles_and_byte_offsets(self):
        base=observed_statement(ROOT,ATTRIBUTE)
        for encoding,bom in (("ascii",b""),("utf-8",b"\xef\xbb\xbf"),("utf-16-le",b"\xff\xfe"),("utf-16-be",b"\xfe\xff")):
            with self.subTest(encoding=encoding):
                raw=bom+base.encode(encoding)
                result=analyze_sql(io.BytesIO(raw))
                self.assertEqual(result.state,"INDETERMINATE")
                b=result.blocks[0]
                self.assertEqual((b.root_observed,b.attribute_observed,b.observed.brick_uuid),(ROOT,ATTRIBUTE,BRICK))
                self.assertEqual(raw[b.value_field.start:b.value_field.end].decode(encoding),"''")
                self.assertEqual(raw[b.observed.generator.start:b.observed.generator.end].decode(encoding),"uuid_to_bin(uuid())")
                self.assertTrue(raw[b.observed.comment.start:b.observed.comment.end].decode(encoding).endswith("*/"))
                self.assertTrue(raw[b.guard.start:b.guard.end].decode(encoding).startswith("NOT EXISTS"))

    def test_reordered_columns_and_values(self):
        base=observed_statement(ROOT,ATTRIBUTE).replace("uuid,text_id,parent_uuid,definition_uuid,root_uuid,value_field,flag","value_field,uuid,text_id,parent_uuid,definition_uuid,root_uuid,flag").replace("SELECT uuid_to_bin(uuid()),","SELECT '', uuid_to_bin(uuid()),").replace("r.uuid, '', 0","r.uuid, 0")
        b=analyze(base).blocks[0]
        self.assertEqual(b.columns[0],"value_field")
        self.assertEqual(b.value_field,b.projections[0])

    def test_guard_and_marker_rejections(self):
        base=observed_statement(ROOT,ATTRIBUTE)
        for bad in (base.replace("INNER JOIN","LEFT JOIN"),base.replace("AND NOT EXISTS","OR NOT EXISTS"),
                    base.replace("x.text_id='A'","x.text_id='B'"),base.replace("/* -- Add","/*  -- Add"),
                    base.replace(";\r\n*/","; SELECT 1;\r\n*/"),base.replace("uuid_to_bin(uuid())","uuid_to_bin(uuid(),1)")):
            with self.subTest(bad=bad[:50]):
                self.assertEqual(analyze(bad).state,"UNSUPPORTED")
        self.assertEqual(analyze("SELECT '/* -- Add attribute fake */';").blocks,())

    def test_distinguish_null_empty_filled(self):
        for value,state in (("NULL","NULL"),("''","EMPTY_LITERAL"),("' '","NONEMPTY_LITERAL"),("'0'","NONEMPTY_LITERAL")):
            self.assertEqual(analyze(observed_statement(ROOT,ATTRIBUTE,value)).blocks[0].observed.value_form,state)


class RecoveredIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        schema.migrate(self.db)
        self.data={"product.zip":package(),"query.sql":observed_statement(ROOT,ATTRIBUTE).encode()}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.svc=CorrelationService(OperationalService(self.db,actor="synthetic",app_version="test"),opener=opener)
        self.context=LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT)

    def run_case(self,sql=None,product=None,extra=()):
        if sql is not None:
            self.data["query.sql"]=sql.encode()
        if product is not None:
            self.data["product.zip"]=product
        result=self.svc.ingest(self.context,[Path.cwd()/"product.zip"],[Path.cwd()/n for n in ("query.sql",*extra)])
        return result,self.svc.summary(result.load_id)

    def test_separate_editor_members_and_provisional_candidate(self):
        result,summary=self.run_case()
        self.assertEqual(summary["observed_shape_reviews"],{"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":1})
        self.assertEqual(summary["confirmed_candidates"],0)
        self.assertEqual(summary["generation"],"BLOCKED")
        self.assertEqual(summary["coverage"],"INDETERMINATE")
        item=self.svc.catalog.items(result.load_id)[0][0]
        self.assertEqual({row[4] for row in self.svc.catalog.snapshots(item)},{"Product","History","Comments"})
        self.assertEqual(len(self.svc.root_coverage(result.load_id)),1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM xml_nodes WHERE section='HISTORY' AND name='Entry'").fetchone(),(1,))

    def test_complementary_checks_and_no_name_fallback(self):
        for sql,state in (
            (observed_statement(ROOT,ATTRIBUTE,header_brick="other"),"BRICK_CONTEXT_MISMATCH"),
            (observed_statement(ROOT,ATTRIBUTE,header_text="other"),"TEXT_ID_MISMATCH"),
            (observed_statement(ROOT,ATTRIBUTE,"NULL"),"SQL_VALUE_NOT_EMPTY_LITERAL"),
            (observed_statement(ROOT,ATTRIBUTE).replace("uuid_to_bin(uuid())","uuid_to_bin(other())"),"GENERATOR_UNCONFIRMED"),
            (observed_statement(ROOT,"44444444-4444-4444-4444-444444444444"),"ATTRIBUTE_MISSING_OR_AMBIGUOUS")):
            self.assertEqual(self.run_case(sql=sql)[1]["observed_shape_reviews"],{state:1})

    def test_cross_kind_uuid_collision_and_duplicate_sql(self):
        product=PRODUCT.replace(b"</Product>",f"<Unknown><UUID>{ATTRIBUTE}</UUID></Unknown></Product>".encode())
        self.assertEqual(self.run_case(product=package(product))[1]["observed_shape_reviews"],{"ATTRIBUTE_MISSING_OR_AMBIGUOUS":1})
        self.data["second.sql"]=self.data["query.sql"]
        self.assertEqual(self.run_case(product=package(),extra=("second.sql",))[1]["observed_shape_reviews"],{"AMBIGUOUS_SQL_PAIR_OBSERVED":2})

    def test_duplicate_editor_members_fail_closed(self):
        result,summary=self.run_case(product=package(duplicate_history=True))
        self.assertEqual(summary["definitions"],{"FAILED":1})
        self.assertEqual(summary["generation"],"BLOCKED")

    def test_v4_migration_preserves_old_objects(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch.object(schema,"SCHEMA_VERSION",4):
            schema.migrate(db)
        before=set(db.execute("SELECT type,name,sql FROM sqlite_schema"))
        schema.migrate(db)
        self.assertTrue(before<=set(db.execute("SELECT type,name,sql FROM sqlite_schema")))
        self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(schema.SCHEMA_VERSION,))
