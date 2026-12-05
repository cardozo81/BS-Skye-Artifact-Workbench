import hashlib
import tempfile
import unittest
from pathlib import Path
from bs_skye_workbench.config import IngestLimits
from bs_skye_workbench.upload_contract import UploadReservations, file_name
from bs_skye_workbench.upload_stage import StageStore


class OperationalUploadTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage=StageStore(Path(tmp.name),free=lambda _:10*1024**3)
        self.res=UploadReservations(self.stage)

    def test_unicode_and_repeated_name_separate_occurrences(self):
        name="definição.zip"
        ids=[self.res.reserve(name,3),self.res.reserve(name,3)]
        self.assertNotEqual(*ids)
        for key,raw in zip(ids,(b"abc",b"xyz")):
            self.assertEqual(self.res.consume(key,3),name)
            with self.stage.writer(name,3,None,key=key) as stream:
                stream.write(raw)
            self.assertEqual(self.stage.entries[key].expected_sha256,hashlib.sha256(raw).hexdigest())
            self.assertEqual(self.stage.entries[key].name,name)
            with self.assertRaises(ValueError):
                self.res.consume(key,3)
        self.assertEqual(len(self.stage.select(ids)),2)
        self.assertNotEqual(*(self.stage.entries[k].path for k in ids))
        self.stage.reset()

    def test_reservations_bounded_and_consumed_on_wrong_size(self):
        for bad in ("../a.zip","a\\b.sql","CON.zip","x.sql:stream","a\n.sql","a.exe"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                file_name(bad)
        for size in (0,True,8*1024**2+1):
            with self.assertRaises(ValueError):
                self.res.reserve("test.sql",size)
        key=self.res.reserve("test.sql",4)
        with self.assertRaises(ValueError):
            self.res.consume(key,5)
        with self.assertRaises(ValueError):
            self.res.consume(key,4)
        limit=IngestLimits().max_files
        self.assertEqual(limit,64)  # OP1-PERF operational import contract
        ids=[self.res.reserve("test.sql",4) for _ in range(limit)]
        self.assertEqual(len(set(ids)),limit)
        self.assertEqual(len(self.res.pending),limit)
        with self.assertRaises(ValueError):
            self.res.reserve("test.sql",4)
        self.assertEqual(len(self.res.pending),limit)
        self.res.reset()
        self.assertEqual(self.res.pending,{})
        with self.assertRaises(ValueError):
            self.res.consume(ids[0],4)
