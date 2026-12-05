import io
import re
import sqlite3
import unittest
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.functional_review import expression_prefix, source_lines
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
