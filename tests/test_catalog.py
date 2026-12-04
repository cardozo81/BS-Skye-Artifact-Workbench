import io
import sqlite3
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.catalog import CatalogService
from bs_skye_workbench.domain.contracts import Environment,LoadContext,LoadMode
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate

ROOT="11111111-1111-1111-1111-111111111111"
ATTRIBUTE="22222222-2222-2222-2222-222222222222"
VALUE="33333333-3333-3333-3333-333333333333"

def sample(value=" 0 false &amp; ' ",extra="",ref=VALUE):
    return f"<Definition><UUID>{ROOT}</UUID><ProductPolicyAttribute><UUID>{ATTRIBUTE}</UUID><DefinitionValueRelation><DefinitionValueUUID>{ref}</DefinitionValueUUID></DefinitionValueRelation><Unknown>literal</Unknown></ProductPolicyAttribute><ProductValue><UUID>{VALUE}</UUID><Value>{value}</Value></ProductValue>{extra}<History><Entry><ProductValue><UUID>{VALUE}</UUID></ProductValue></Entry></History><Comments><Comment Uuid='synthetic'><Content>comment</Content></Comment></Comments></Definition>"

def packed(xml):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w") as archive:
        archive.writestr("sample.xml",xml)
    return stream

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.data={}
        @contextmanager
        def opener(path):
            with packed(self.data[path.name]) as stream:
                yield stream
        self.catalog=CatalogService(OperationalService(self.db,actor="synthetic",app_version="test"),opener=opener)
        self.ctx=LoadContext(LoadMode.CATALOG,Environment.DEV)
        self.base=Path.cwd()

    def load(self,*names):
        return self.catalog.ingest(self.ctx,[self.base/n for n in names])

    def test_literal_and_history(self):
        self.data["a.zip"]=sample()
        result=self.load("a.zip")
        self.assertEqual(result.succeeded,1)
        self.assertEqual(self.db.execute("SELECT root_uuid FROM snapshots").fetchone(),(ROOT,))
        state,node=self.db.execute("SELECT state,value_node_id FROM attribute_defaults").fetchone()
        self.assertEqual(state,"PRESENT")
        self.assertEqual("".join(value for _,value in self.catalog.text_fragments(node))," 0 false & ' ")
        self.assertEqual(self.db.execute("SELECT count(*) FROM definition_entities WHERE kind='ProductValue'").fetchone(),(1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM xml_nodes WHERE name='Unknown'").fetchone(),(1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM xml_nodes WHERE section='COMMENTS' AND name='Comment'").fetchone(),(1,))

    def test_empty_unresolved_ambiguous(self):
        cases=[("a.zip",sample(""),"EMPTY"),("b.zip",sample(ref=ROOT),"UNRESOLVED"),
               ("c.zip",sample(extra=f"<ProductValue><UUID>{VALUE}</UUID><Value>dup</Value></ProductValue>"),"AMBIGUOUS")]
        for name,xml,expected in cases:
            self.data[name]=xml
            self.assertEqual(self.load(name).succeeded,1)
            self.assertEqual(self.db.execute("SELECT state FROM attribute_defaults ORDER BY node_id DESC LIMIT 1").fetchone(),(expected,))

    def test_failure_isolation_and_dedup(self):
        self.data.update({"a.zip":sample(),"b.zip":"<bad>","c.zip":sample()})
        result=self.load("a.zip","b.zip","c.zip")
        self.assertEqual((result.succeeded,result.failed),(2,1))
        self.assertEqual(self.db.execute("SELECT count(*) FROM artifact_contents").fetchone(),(1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM snapshots").fetchone(),(2,))
        self.assertEqual(self.db.execute("SELECT state FROM executions").fetchone(),("FAILED",))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(),[])
