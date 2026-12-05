import io
import sqlite3
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path

from unittest.mock import patch
from bs_skye_workbench.catalog import CatalogService,SnapshotWriter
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

    def test_buffer_boundaries_preserve_structure_and_rollback(self):
        entries="".join(f"<p:Entry n='{i}'> 0 <Child>false</Child> </p:Entry>" for i in range(3000))
        xml=sample(extra="<Extra xmlns:p='urn:synthetic'>"+entries+"</Extra>")
        self.data.update({"a.zip":xml,"b.zip":xml,"bad.zip":xml[:-13]})
        with patch.object(SnapshotWriter,"MAX_ROWS",1):
            first=self.load("a.zip")
        second=self.load("b.zip")
        self.assertEqual((first.succeeded,second.succeeded),(1,1))
        snapshots=[r[0] for r in self.db.execute("SELECT id FROM snapshots ORDER BY id")]
        def projection(snapshot):
            return [
                self.db.execute("""SELECT n.seq,p.seq,n.end_seq,n.namespace,n.name,n.section
                    FROM xml_nodes n LEFT JOIN xml_nodes p ON p.id=n.parent_id
                    WHERE n.snapshot_id=? ORDER BY n.seq""",(snapshot,)).fetchall(),
                self.db.execute("""SELECT n.seq,a.name,a.value FROM xml_attributes a
                    JOIN xml_nodes n ON n.id=a.node_id WHERE n.snapshot_id=? ORDER BY n.seq,a.name""",(snapshot,)).fetchall(),
                self.db.execute("""SELECT n.seq,t.seq,t.value FROM xml_text t JOIN xml_nodes n ON n.id=t.node_id
                    WHERE n.snapshot_id=? ORDER BY n.seq,t.seq""",(snapshot,)).fetchall(),
                self.db.execute("""SELECT seq,prefix,uri FROM xml_namespaces
                    WHERE snapshot_id=? ORDER BY seq""",(snapshot,)).fetchall(),
                self.db.execute("""SELECT n.seq,d.state,v.seq FROM attribute_defaults d
                    JOIN xml_nodes n ON n.id=d.node_id LEFT JOIN xml_nodes v ON v.id=d.value_node_id
                    WHERE n.snapshot_id=? ORDER BY n.seq""",(snapshot,)).fetchall(),
            ]
        self.assertEqual(projection(snapshots[0]),projection(snapshots[1]))
        self.assertGreater(len(projection(snapshots[0])[0]),6000)
        self.assertFalse(self.db.execute("SELECT 1 FROM xml_nodes WHERE end_seq IS NULL").fetchone())
        before=self.db.execute("SELECT count(*) FROM xml_nodes").fetchone()
        self.assertEqual(self.load("bad.zip").failed,1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM xml_nodes").fetchone(),before)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_cancel_between_files_preserves_first_and_reports_metrics(self):
        self.data.update({"a.zip":sample(),"b.zip":sample(),"c.zip":sample()})
        completed=[]
        metrics=[]
        self.catalog.report_metric=metrics.append
        result=self.catalog.ingest(self.ctx,[self.base/n for n in self.data],
            progress=lambda done,total:completed.append(done),
            cancelled=lambda:bool(completed and completed[-1]>=1))
        self.assertEqual((result.succeeded,result.failed,result.cancelled),(1,0,2))
        self.assertEqual([m["state"] for m in metrics],["SUCCEEDED","CANCELLED","CANCELLED"])
        self.assertGreater(metrics[0]["observed_nodes"],0)
        self.assertEqual(metrics[1]["observed_nodes"],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM load_artifacts").fetchone(),(1,))
