import hashlib
import io
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from bs_skye_workbench.catalog import CatalogService
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import ROOT, ATTRIBUTE
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.upload_stage import StageStore, StageError
from test_recovered_shape import package


class StageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage=StageStore(Path(temp.name),free=lambda _:10*1024**3)
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.ops=OperationalService(self.db,actor="synthetic",app_version="test")

    def stage_file(self,name,raw):
        with self.stage.writer(name,len(raw),hashlib.sha256(raw).hexdigest()) as stream:
            stream.write(raw)
        return self.stage.entries[name]

    def test_received_bytes_provenance_and_retention(self):
        z=self.stage_file("original.zip",package())
        raw=observed_statement(ROOT,ATTRIBUTE).encode()
        s=self.stage_file("original.sql",raw)
        @contextmanager
        def opener(path):
            with path.open("rb") as stream:
                yield stream
        svc=CorrelationService(self.ops,opener=opener)
        result=svc.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),[z],[s])
        self.assertEqual(result.succeeded,2)
        self.assertEqual(self.db.execute("SELECT original_name,source_kind,original_path FROM load_artifacts ORDER BY id").fetchall(),
                         [("original.zip","BROWSER_UPLOAD",None),("original.sql","BROWSER_UPLOAD",None)])
        self.assertEqual(self.db.execute("SELECT payload FROM retained_sql_sources").fetchone(),(raw,))
        sources=self.stage.select(["original.zip","original.sql"])
        self.stage.detach()
        self.stage.release(sources)
        self.assertEqual(list(self.stage.root.iterdir()),[])
        self.assertEqual(self.db.execute("SELECT payload FROM retained_sql_sources").fetchone(),(raw,))

    def test_reset_interruption_and_budget(self):
        item=self.stage_file("original.zip",b"first")
        with self.assertRaises(OSError):
            with self.stage.writer("original.zip",5,"a"*64) as stream:
                stream.write(b"x")
                raise OSError("synthetic interruption")
        self.assertFalse(item.path.exists())
        self.assertEqual(self.stage.entries,{})
        self.assertEqual(list(self.stage.root.iterdir()),[])
        self.stage.free=lambda _:0
        with self.assertRaises(StageError):
            self.stage_file("original.sql",b"synthetic")

    def test_changed_source_rejected_without_occurrence(self):
        z=self.stage_file("original.zip",package())
        z.path.write_bytes(package().replace(b"History",b"UNKNOWN"))
        @contextmanager
        def opener(path):
            with path.open("rb") as stream:
                yield stream
        result=CatalogService(self.ops,opener=opener).ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),[z])
        self.assertEqual(result.failed,1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM load_artifacts").fetchone(),(0,))
        self.stage.reset()
