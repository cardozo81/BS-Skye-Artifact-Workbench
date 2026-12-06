import io
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.lots import LotService, SelectionError
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.sql_viewer import source_view, PAGE_CHARS
from bs_skye_workbench.sql_static import SqlUnsupported
from bs_skye_workbench.web_local import query
from test_recovered_shape import package


def active(value="''",**kwargs):
    # Synthetic fixture only: represent an original active marked statement.
    return observed_statement(ROOT,ATTRIBUTE,value,**kwargs).removeprefix("/* ").replace("\r\n*/\r\n","\r\n")


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")
        self.data={"a.zip":package(PRODUCT)}
        @contextmanager
        def opener(path):
            with io.BytesIO(self.data[path.name]) as stream:
                yield stream
        self.svc=CorrelationService(self.ops,opener=opener)
        self.base=Path.cwd()
        catalog_load=self.svc.catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),[self.base/"a.zip"]).load_id
        aid=self.db.execute("SELECT id FROM load_artifacts WHERE load_id=?",(catalog_load,)).fetchone()[0]
        lots=LotService(self.ops)
        self.rev=lots.create("synthetic","",Environment.DEV,[aid])
        lots.confirm(self.rev)

    def load(self,raw,*,names=("a.sql",),destination=Environment.UAT):
        for name in names:
            self.data[name]=raw
        load=self.svc.ingest_lot(self.rev,destination,[self.base/n for n in names]).load_id
        item=self.db.execute("SELECT id FROM sql_items WHERE load_id=? ORDER BY ordinal",(load,)).fetchone()[0]
        return load,item

    def view(self,load,item,**kw):
        return query(self.ops,self.svc.catalog,self.svc,{"view":"sql_source","mode":"CORRELATION","id":load,"script":item,**kw})

    def test_mixed_sections_counts_review_and_exact_display(self):
        text=observed_statement(ROOT,ATTRIBUTE)+active("'%{{synthetic'")+active("'filled'")+active("NULL")
        load,item=self.load(text.encode())
        before=self.db.total_changes
        with patch.object(self.svc,"opener",side_effect=AssertionError("original path opened")):
            result=self.view(load,item)
        self.assertEqual(result["totals"],{"commented":1,"active":3,"active_review":2,"unknown":0})
        self.assertEqual(result["generation"],"BLOCKED")
        self.assertEqual([b["kind"] for b in result["blocks"]],["COMMENTED","ACTIVE","ACTIVE","ACTIVE"])
        self.assertEqual(result["blocks"][1]["reasons"],["POSSIBLE_SKYE_EXPRESSION"])
        self.assertEqual(result["blocks"][1]["value_line"],result["blocks"][1]["start_line"]+2)
        self.assertEqual(result["blocks"][3]["reasons"],["VALUE_NULL_OR_EMPTY"])
        self.assertEqual(result["alerts"][str(result["blocks"][1]["value_line"])],[2])
        self.assertNotIn(str(result["blocks"][2]["start_line"]),result["alerts"])
        rendered=["".join(p[1] for p in row[1]) for row in result["lines"]]
        self.assertEqual("\r\n".join(rendered),text)
        tones={p[0] for row in result["lines"] for p in row[1]}
        self.assertTrue({"comment","keyword","string","function","number"}<=tones)
        filtered=self.view(load,item,review_only=True)
        self.assertEqual([b["ordinal"] for b in filtered["blocks"]],[2,4])
        self.assertEqual(self.db.total_changes,before)

    def test_markers_in_literals_and_ordinary_comments_are_not_counted(self):
        text="SELECT '-- Add attribute ''x'' on brick ''y''';\r\n/* ordinary comment */\r\nSELECT 1;\r\n"
        load,item=self.load(text.encode())
        data=self.view(load,item)
        self.assertEqual(data["totals"],{"commented":0,"active":0,"active_review":0,"unknown":0})

    def test_unresolved_active_marker_and_unsupported_active_shape(self):
        text="-- Add attribute 'A' on brick 'B'\nUPDATE t SET value_field='x';\n-- Add attribute 'A' on brick 'B'\nINSERT INTO t SELECT 1;\n"
        load,item=self.load(text.encode())
        data=self.view(load,item)
        self.assertEqual(data["totals"],{"commented":0,"active":1,"active_review":1,"unknown":1})
        self.assertEqual(data["blocks"][1]["reasons"],["ACTIVE_SHAPE_UNCONFIRMED"])

    def test_unsupported_lexical_mode_displays_plain_text_without_false_counts(self):
        text=active("'a\\\\b'")
        load,item=self.load(text.encode())
        data=self.view(load,item)
        self.assertEqual(data["source"],"VERIFIED")
        self.assertIsNone(data["totals"])
        self.assertEqual(data["lexical"],"SQL_ESCAPE_MODE_UNCONFIRMED")
        self.assertEqual({p[0] for row in data["lines"] for p in row[1]},{"plain"})

    def test_utf16_bom_line_jump_and_crlf(self):
        text=active("'filled'")+"SELECT 1;\r\n"*130
        load,item=self.load(b"\xff\xfe"+text.encode("utf-16-le"))
        data=self.view(load,item)
        self.assertEqual((data["encoding"],data["bom"],data["totals"]["active"]),("utf-16-le",True,1))
        second=self.view(load,item,line=120)
        self.assertEqual(second["page"],1)
        self.assertEqual(second["target_line"],120)
        self.assertTrue(any(r[0]==120 for r in second["lines"]))
        self.assertEqual(second["line_count"],text.count("\r\n")+1)
        self.assertFalse(data["continues"])

    def test_long_line_is_paged_without_truncating_text(self):
        text="/* "+("x"*(PAGE_CHARS+30))+" */\nSELECT 1;\n"
        load,item=self.load(text.encode())
        first=self.view(load,item)
        second=self.view(load,item,page=1)
        self.assertTrue(first["continues"])
        self.assertTrue(second["continued"])
        self.assertEqual(first["lines"][0][0],second["lines"][0][0])
        self.assertEqual("".join(p[1] for p in first["lines"][0][1]+second["lines"][0][1]),text.split("\n")[0])

    def test_unsupported_encoding_and_integrity_and_scope_refusal(self):
        bad,item=self.load("SELECT 'é';".encode("utf-8"))
        self.assertEqual(self.view(bad,item)["source"],"ENCODING_UNCONFIRMED")
        load,item=self.load(active().encode())
        foreign,other=self.load(active().encode(),destination=Environment.PRD)
        for args in ((load,other),(foreign,item)):
            with self.assertRaises(SelectionError):
                self.view(*args)
        with patch.object(self.svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
            self.assertEqual(self.view(load,item)["source"],"INTEGRITY_FAILED")
        for kwargs in ({"page":True},{"line":0},{"review_only":"yes"},{"block_page":-1}):
            with self.assertRaises(SelectionError):
                self.view(load,item,**kwargs)

    def test_duplicate_names_stay_distinct_and_failed_source_has_no_text(self):
        load,item=self.load(active().encode(),names=("a.sql","a.sql"))
        result=self.view(load,item)
        self.assertEqual(len(result["siblings"]),2)
        self.assertNotEqual(result["siblings"][0][0],result["siblings"][1][0])
        self.assertEqual(result["siblings"][0][1],result["siblings"][1][1])
        missing,failed=self.load(b"")
        data=self.view(missing,failed)
        self.assertEqual(data["source"],"UNAVAILABLE")
        self.assertNotIn("lines",data)

    def test_block_pagination_and_no_implicit_approval(self):
        load,item=self.load((active("'%{synthetic'")*41).encode())
        data=self.view(load,item,review_only=True)
        self.assertEqual(data["block_count"],41)
        self.assertEqual(len(data["blocks"]),40)
        tail=self.view(load,item,review_only=True,block_page=1)
        self.assertEqual(tail["blocks"][0]["ordinal"],41)
        self.assertEqual(self.svc.summary(load)["confirmed_candidates"],0)
