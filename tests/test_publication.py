"""Durable state and byte invariants on disposable Windows files; no ACL proof."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.publication import (Publication, _initialize, open_publication,
    digest, FINAL, STAGE, DB)
from bs_skye_workbench.windows import WindowsControlError

ROOT=Path(__file__).resolve().parents[1]
PAYLOAD=b"synthetic publication payload"
PIN=digest(b"synthetic approved plan")


class Interrupted(RuntimeError):
    pass


def stop_at(target):
    def checkpoint(phase):
        if phase==target:
            raise Interrupted(phase)
    return checkpoint


class PublicationScenarios:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/"operation"


    def publish(self, store, checkpoint=None):
        if store.row() is None:
            store.approve(plan_hash=PIN,explicit_hash=PIN,actor="synthetic test")
        return store.publish(PAYLOAD,plan_hash=PIN,approved_hash=PIN,
                             actor="synthetic test",checkpoint=checkpoint)

    def test_committed_reopen_and_no_overwrite(self):
        with self.open() as store:
            self.assertEqual(self.publish(store),PAYLOAD)
            with self.assertRaisesRegex(IntegrityError,"PUB_ALREADY_USED"):
                self.publish(store)
            self.assertEqual(store.read_committed(),PAYLOAD)
            with self.assertRaises(sqlite3.IntegrityError):
                store.db.execute("UPDATE publication SET actor='other'")
        with self.open() as store:
            self.assertEqual(store.row()[4],"COMMITTED")
            self.assertEqual(store.read_committed(),PAYLOAD)
            self.assertEqual(store.db.execute("SELECT code FROM publication_events ORDER BY id").fetchall(),
                             [("APPROVED",),("PREPARED",),("PUBLISHED",)])

    def test_crash_before_stage_aborts(self):
        with self.open() as store:
            with self.assertRaises(Interrupted):
                self.publish(store,stop_at("PREPARED"))
            self.assertEqual(store.row()[4],"PREPARED")
            with self.assertRaisesRegex(IntegrityError,"PUB_NOT_COMMITTED"):
                store.read_committed()
        with self.open() as store:
            self.assertEqual(store.row()[4],"ABORTED")
            self.assertFalse((self.root/FINAL).exists())

    def test_crash_after_stage_aborts_and_cleans(self):
        with self.open() as store:
            with self.assertRaises(Interrupted):
                self.publish(store,stop_at("STAGED"))
            self.assertTrue((self.root/STAGE).exists())
        with self.open() as store:
            self.assertEqual(store.row()[4],"ABORTED")
            self.assertFalse((self.root/STAGE).exists())
            self.assertFalse((self.root/FINAL).exists())

    def test_crash_after_rename_recovers_exact_package(self):
        with self.open() as store:
            with self.assertRaises(Interrupted):
                self.publish(store,stop_at("RENAMED"))
            self.assertTrue((self.root/FINAL).exists())
            with self.assertRaisesRegex(IntegrityError,"PUB_NOT_COMMITTED"):
                store.read_committed()
        with self.open() as store:
            self.assertEqual(store.row()[4],"COMMITTED")
            self.assertEqual(store.read_committed(),PAYLOAD)
            self.assertEqual(store.db.execute("SELECT code FROM publication_events ORDER BY id").fetchall(),
                             [("APPROVED",),("PREPARED",),("RECOVERED_COMMIT",)])

    def test_rename_failure_and_recovery(self):
        with self.open() as store:
            with patch("bs_skye_workbench.publication.os.rename",side_effect=OSError("fixture")):
                with self.assertRaises(OSError):
                    self.publish(store)
            self.assertEqual(store.row()[4],"PREPARED")
        with self.open() as store:
            self.assertEqual(store.row()[4],"ABORTED")
            self.assertFalse((self.root/STAGE).exists())
            self.assertFalse((self.root/FINAL).exists())

    def test_tampered_renamed_package_is_not_recovered(self):
        with self.open() as store:
            with self.assertRaises(Interrupted):
                self.publish(store,stop_at("RENAMED"))
        final=self.root/FINAL
        final.write_bytes(b"x"*len(PAYLOAD))
        with self.assertRaisesRegex(IntegrityError,"PUB_HASH_MISMATCH"):
            with self.open():
                self.fail("unexpected recovery")
        self.assertEqual(final.read_bytes(),b"x"*len(PAYLOAD))

    def test_unknown_file_is_preserved(self):
        with self.open():
            pass
        foreign=self.root/"foreign.txt"
        foreign.write_bytes(b"not ours")
        with self.assertRaisesRegex(IntegrityError,"PUB_UNKNOWN_OBJECT"):
            with self.open():
                self.fail("unexpected adoption")
        self.assertEqual(foreign.read_bytes(),b"not ours")

    def test_approval_mismatch_no_intent(self):
        with self.open() as store:
            with self.assertRaisesRegex(IntegrityError,"PUB_APPROVAL"):
                store.publish(PAYLOAD,plan_hash=PIN,approved_hash="0"*64,actor="synthetic")
            self.assertIsNone(store.row())
            self.assertFalse((self.root/STAGE).exists())

    def test_missing_committed_file_is_not_recreated(self):
        with self.open() as store:
            self.publish(store)
        (self.root/FINAL).unlink()
        with self.assertRaisesRegex(IntegrityError,"PUB_COMMITTED_MISSING_OR_EXTRA"):
            with self.open():
                self.fail("missing package accepted")

    def test_persisted_approval_reopen_stale_and_revoke(self):
        with self.open() as store:
            with self.assertRaisesRegex(IntegrityError,"PUB_ALREADY_USED"):
                store.publish(PAYLOAD,plan_hash=PIN,approved_hash=PIN,actor="synthetic test")
            store.approve(plan_hash=PIN,explicit_hash=PIN,actor="synthetic test")
            self.assertEqual(store.row()[4],"APPROVED")
        with self.open() as store:
            self.assertEqual(store.row()[4],"APPROVED")
            with self.assertRaisesRegex(IntegrityError,"PUB_APPROVAL_STALE"):
                store.publish(PAYLOAD,plan_hash="1"*64,approved_hash="1"*64,actor="synthetic test")
            with self.assertRaisesRegex(IntegrityError,"PUB_APPROVAL_STALE"):
                store.publish(PAYLOAD,plan_hash=PIN,approved_hash=PIN,actor="other")
            store.revoke()
        with self.open() as store:
            self.assertEqual(store.row()[4],"ABORTED")
            with self.assertRaisesRegex(IntegrityError,"PUB_ALREADY_USED"):
                self.publish(store)


@contextmanager
def open_core(directory, *, repository_root=None):
    """Test-only adapter; never used by application or platform gate."""
    root=Path(directory)
    root.mkdir(exist_ok=True)
    db=sqlite3.connect(root/DB,isolation_level=None)
    try:
        _initialize(db)
        def verify(path):
            if not path.is_file() or path.is_symlink() or path.stat().st_nlink!=1:
                raise IntegrityError("TEST_FILE_INVALID")
        store=Publication(root,db,verify)
        store.recover()
        yield store
    finally:
        db.close()


@unittest.skipUnless(os.name=="nt","Windows rename semantics")
class PublicationCoreTests(PublicationScenarios,unittest.TestCase):
    def open(self):
        return open_core(self.root)

    def test_full_synthetic_recovery_protocol(self):
        import importlib.util
        import sys
        spec=importlib.util.spec_from_file_location("op7_gate",ROOT/"scripts"/"gate-op7.py")
        gate=importlib.util.module_from_spec(spec)
        sys.modules[spec.name]=gate
        spec.loader.exec_module(gate)
        result=gate.run_protocol(self.root,open_store=open_core,actor="synthetic test")
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["scripts"],8)
        self.assertEqual(result["changed"],3)
        self.assertEqual(result["unchanged"],5)
        self.assertEqual(result["recovery"],"COMMITTED")
        self.assertEqual(result["generation"],"BLOCKED")
        self.assertNotIn("private_windows_controls",result)

    def test_partial_stage_never_published(self):
        with self.open() as store:
            with self.assertRaises(Interrupted):
                self.publish(store,stop_at("PREPARED"))
        (self.root/STAGE).write_bytes(PAYLOAD[:3])
        with self.open() as store:
            self.assertEqual(store.row()[4],"ABORTED")
            self.assertFalse((self.root/STAGE).exists())
            self.assertFalse((self.root/FINAL).exists())

    def test_actual_process_exit_after_rename(self):
        import subprocess
        import sys
        # Child exits without closing the SQLite connection or context.
        code = """
import os,sys
from pathlib import Path
from test_publication import open_core, PIN, PAYLOAD
with open_core(Path(sys.argv[1])) as store:
    store.approve(plan_hash=PIN,explicit_hash=PIN,actor='synthetic child')
    store.publish(PAYLOAD,plan_hash=PIN,approved_hash=PIN,actor='synthetic child',
                  checkpoint=lambda phase: os._exit(73) if phase=='RENAMED' else None)
"""
        env=os.environ.copy()
        env["PYTHONPATH"]=os.pathsep.join((str(ROOT/"src"),str(ROOT/"tests")))
        result=subprocess.run([sys.executable,"-B","-c",code,str(self.root)],env=env,
                              capture_output=True,timeout=20)
        self.assertEqual(result.returncode,73)
        with self.open() as store:
            self.assertEqual(store.row()[4],"COMMITTED")
            self.assertEqual(store.read_committed(),PAYLOAD)
            self.assertEqual(store.db.execute("SELECT code FROM publication_events ORDER BY id").fetchall(),
                             [("APPROVED",),("PREPARED",),("RECOVERED_COMMIT",)])
