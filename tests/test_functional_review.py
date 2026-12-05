import io
import re
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.functional_review import expression_prefix, source_lines, classify_literal, classify_default, default_expression
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE, PRODUCT
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence import schema
from bs_skye_workbench.sql_static import analyze_sql
from test_recovered_shape import package


class FunctionalReviewTests(unittest.TestCase):
    def test_prefixes_no_normalization(self):
        for value,prefix in (("%{{a","%{{"),("%{a","%{"),("%(a","%("),("(a","("),(" %{a",None),("0",None),("",None)):
            self.assertEqual(expression_prefix(value),prefix)

    def test_line_offsets_with_bom_and_newlines(self):
        for encoding,bom in (("ascii",b""),("utf-8",b"\xef\xbb\xbf"),("utf-16-le",b"\xff\xfe"),("utf-16-be",b"\xfe\xff")):
            for newline in ("\r\n","\n","\r"):
                text="-- synthetic"+newline+newline+observed_statement(ROOT,ATTRIBUTE).replace("\r\n","\n").replace("\n",newline)
                raw=bom+text.encode(encoding)
                analysis=analyze_sql(io.BytesIO(raw))
                self.assertEqual(len(analysis.blocks),1)
                block=analysis.blocks[0]
                lines=source_lines(raw,encoding,analysis.blocks)
                self.assertEqual(lines[block.marker.start],3)
                for offset,line in lines.items():
                    self.assertEqual(line,1+len(re.findall(r"\r\n|\r|\n",raw[:offset].decode(encoding))))

    def test_absent_empty_and_expression_report(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        schema.migrate(db)
        data={}
        @contextmanager
        def opener(path):
            with io.BytesIO(data[path.name]) as stream:
                yield stream
        svc=CorrelationService(OperationalService(db,actor="synthetic",app_version="test"),opener=opener)
        ctx=LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT)
        def ingest(product,value="''"):
            data["input.zip"]=package(product)
            data["input.sql"]=observed_statement(ROOT,ATTRIBUTE,value).encode()
            return svc.ingest(ctx,[Path.cwd()/"input.zip"],[Path.cwd()/"input.sql"]).load_id
        absent=re.sub(br"<DefinitionValueRelation>.*?</DefinitionValueRelation>",b"",PRODUCT)
        empty=re.sub(br"<Value>.*?</Value>",b"<Value></Value>",PRODUCT)
        expression=re.sub(br"<Value>.*?</Value>",b"<Value>%{{test}}</Value>",PRODUCT)
        for product,state in ((absent,"DEFAULT_ABSENT_IGNORED"),(empty,"DEFAULT_EMPTY_IGNORED")):
            load=ingest(product)
            self.assertEqual(svc.summary(load)["observed_shape_reviews"],{state:1})
            self.assertEqual(svc.expression_alerts(load),[])
        load=ingest(expression,"'%(test)'")
        row=svc.expression_alerts(load)[0]
        self.assertEqual(row[7:11],("%(","%{{","PRESENT","HUMAN_REVIEW"))
        self.assertEqual(svc.summary(load)["expression_alert_blocks"],1)
        self.assertEqual(svc.summary(load)["generation"],"BLOCKED")
        self.assertEqual(svc.expression_alerts(load,after=row[0]),[])
        self.assertEqual(db.execute("SELECT count(*) FROM retained_sql_sources").fetchone()[0],2)

    def test_default_type_lexical_inference_and_spaces(self):
        cases=[
            ("0","NUMERIC",None,False,False),
            ("-12.50","NUMERIC",None,False,False),
            ("+3,25","NUMERIC","+3.25",True,False),
            ("  12,50\t ","NUMERIC","12.50",True,True),
            (" 42 ","NUMERIC",None,True,True),
            ("00123","STRING",None,True,False),
            ("1,234","NUMERIC","1.234",True,False),
            ("1.234,56","INDETERMINATE",None,True,False),
            ("1e3","INDETERMINATE",None,True,False),
            ("false","STRING",None,False,False),
            ("ABC 123","STRING",None,False,False),
            ("texto %{x}","STRING",None,False,False),
            (" %{{x}} ","FUNCTION",None,True,True),
            ("\t%{x}\n","FUNCTION",None,True,True),
            ("%(x)","FUNCTION",None,True,False),
            (" (x) ","FUNCTION",None,True,True),
            ("   ","STRING",None,True,True),
            ("","NOT_APPLICABLE",None,False,False),
        ]
        for value,kind,suggestion,review,outer in cases:
            with self.subTest(value=value):
                result=classify_literal(value)
                self.assertEqual((result["kind"],result["suggestion"],result["review"],
                                  result["outer_whitespace"]),(kind,suggestion,review,outer))
        self.assertEqual(classify_literal(" %{a")["prefix"],"%{")
        self.assertEqual(classify_literal(" %{{a")["prefix"],"%{{")
        self.assertEqual(classify_literal("1"*4096,complete=False)["kind"],"INDETERMINATE")

    def test_default_type_from_fragments_never_truncated_numeric(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE xml_text(node_id INTEGER,seq INTEGER,value TEXT)")
        def assign(parts):
            db.execute("DELETE FROM xml_text")
            db.executemany("INSERT INTO xml_text VALUES (1,?,?)",enumerate(parts))
        assign(["  ","%","{","{x}}"," "])
        result=classify_default(db,"PRESENT",1)
        self.assertEqual((result["kind"],result["prefix"],result["outer_whitespace"]),("FUNCTION","%{{",True))
        self.assertEqual(default_expression(db,1),"%{{")
        assign([" 1",",","25 "])
        self.assertEqual(classify_default(db,"PRESENT",1)["suggestion"],"1.25")
        self.assertEqual("".join(r[0] for r in db.execute("SELECT value FROM xml_text ORDER BY seq"))," 1,25 ")
        assign(["9"*4096,"x"])
        self.assertEqual(classify_default(db,"PRESENT",1)["kind"],"INDETERMINATE")
        assign([" %{x}","x"*5000])
        self.assertEqual(classify_default(db,"PRESENT",1)["kind"],"FUNCTION")
        self.assertIsNone(classify_default(db,"PRESENT",1)["outer_whitespace"])
        for state in ("ABSENT","EMPTY"):
            self.assertEqual(classify_default(db,state,None)["kind"],"NOT_APPLICABLE")
        self.assertEqual(classify_default(db,"UNRESOLVED",None)["kind"],"INDETERMINATE")
        assign([])
        self.assertEqual(classify_default(db,"PRESENT",1)["kind"],"INDETERMINATE")
