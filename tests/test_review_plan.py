import io
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.lots import LotService
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.web_local import query
from test_recovered_shape import package


class ReviewPlanTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")
        self.data={}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.svc=CorrelationService(self.ops,opener=opener)
        self.catalog=self.svc.catalog
        self.lots=LotService(self.ops)
        self.base=Path.cwd()

    def version(self,name,product=PRODUCT,origin=Environment.DEV):
        self.data[name]=package(product)
        load=self.catalog.ingest(LoadContext(LoadMode.CATALOG,origin),[self.base/name]).load_id
        return self.db.execute("SELECT id FROM load_artifacts WHERE load_id=?",(load,)).fetchone()[0]

    def review(self,ids,sql,name="MigrationScript_product_2026-01-01.sql"):
        self.data[name]=sql.encode()
        revision=self.lots.create("synthetic","",Environment.DEV,ids)
        self.lots.confirm(revision)
        return self.svc.ingest_lot(revision,Environment.UAT,[self.base/name]).load_id

    def q(self,load,view,**kwargs):
        return query(self.ops,self.catalog,self.svc,{"view":view,"mode":"CORRELATION","id":load,**kwargs})

    def test_candidate_and_read_only_diagnostics(self):
        product=PRODUCT.replace(b" 0 false &amp; ' ",b" 12,50 ")
        aid=self.version("product.zip",product)
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE))
        before=self.db.total_changes
        reasons=self.q(load,"review_reasons")
        self.assertEqual([(r[0],r[2]) for r in reasons],[("STRUCTURAL_CANDIDATE_REVIEW_REQUIRED",1)])
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(set(detail["checks"].values()),{"MATCH"})
        self.assertEqual(detail["scope_definition"][0],aid)
        self.assertEqual(detail["field"][3],"PRESENT")
        self.assertIn("12.50",detail["default_type"])
        self.assertIn("Revisão humana",detail["action"])
        self.assertEqual(detail["generation"],"BLOCKED")
        self.assertEqual(self.svc.summary(load)["confirmed_candidates"],0)
        self.assertEqual(self.db.total_changes,before)

    def test_catalog_suggestions_never_expand_frozen_scope(self):
        missing="44444444-4444-4444-4444-444444444444"
        selected=self.version("product.zip",PRODUCT.replace(ATTRIBUTE.encode(),missing.encode()))
        better=self.version("product.zip")
        other=self.version("product.zip",origin=Environment.PRD)
        load=self.review([selected],observed_statement(ROOT,ATTRIBUTE))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"ATTRIBUTE_MISSING_OR_AMBIGUOUS")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["checks"]["root"],"MATCH")
        self.assertEqual(detail["checks"]["attribute"],"NOT_OBSERVED")
        self.assertIsNone(detail["field"])
        candidates={r[0]:r for r in detail["root_suggestions"]}
        self.assertEqual(set(candidates),{selected,better})
        self.assertNotIn(other,candidates)
        self.assertEqual(candidates[selected][4:],(1,1,0))
        self.assertEqual(candidates[better][4:],(0,1,1))
        self.assertEqual({r[0] for r in detail["name_suggestions"]},{selected,better})
        self.assertEqual(self.svc.summary(load)["confirmed_candidates"],0)

    def test_different_root_and_filters(self):
        other_root="55555555-5555-5555-5555-555555555555"
        selected=self.version("product.zip",PRODUCT.replace(ROOT.encode(),other_root.encode()))
        outside=self.version("other.zip")
        load=self.review([selected],observed_statement(ROOT,ATTRIBUTE))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"DEFINITION_NOT_OBSERVED")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["scope_roots"],0)
        self.assertIsNone(detail["field"])
        self.assertEqual([r[0] for r in detail["root_suggestions"]],[outside])
        self.assertEqual([r[0] for r in detail["name_suggestions"]],[selected])
        self.assertEqual(detail["name_suggestions"][0][5],0)
        script=self.q(load,"review_scripts")[0]
        self.assertEqual(script[3:],(1,0,0,1))
        self.assertEqual(self.q(load,"review_blocks",script=script[0],review_state=row[6]),[row])
        self.assertEqual(self.q(load,"review_blocks",after=row[0]),[])
        self.assertEqual(self.q(load,"review_blocks",review_state="DEFAULT_EMPTY_IGNORED"),[])
        with self.assertRaises(ValueError):
            self.q(load,"review_blocks",script=999999)
        with self.assertRaises(ValueError):
            self.q(load,"review_block_detail",block=999999)

    def test_context_mismatch_is_not_a_default_proposal(self):
        aid=self.version("product.zip")
        load=self.review([aid],observed_statement(ROOT,ATTRIBUTE,header_text="other"))
        row=self.q(load,"review_blocks")[0]
        self.assertEqual(row[6],"TEXT_ID_MISMATCH")
        detail=self.q(load,"review_block_detail",block=row[0])
        self.assertEqual(detail["checks"]["text_id"],"MISMATCH")
        self.assertEqual(detail["field"][3],"PRESENT")
        self.assertNotIn("preenchimento",detail["action"])
        self.assertEqual(detail["generation"],"BLOCKED")
