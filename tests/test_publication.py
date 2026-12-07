"""Windows publication protocol, with no operational sources."""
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


@unittest.skipUnless(os.name=="nt","Windows publication protocol")
class PrivatePublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/"operation"

    def open(self):
        return open_publication(self.root,repository_root=ROOT)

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

    def test_lock_excludes_second_session(self):
        with self.open():
            with self.assertRaises(WindowsControlError):
                with self.open():
                    self.fail("second session acquired lock")

    def test_hardlink_refused(self):
        with self.open() as store:
            self.publish(store)
        alias=self.root.parent/"alias.zip"
        os.link(self.root/FINAL,alias)
        try:
            with self.assertRaises(WindowsControlError):
                with self.open():
                    self.fail("hardlink accepted")
        finally:
            alias.unlink()

    def test_missing_committed_file_is_not_recreated(self):
        with self.open() as store:
            self.publish(store)
        (self.root/FINAL).unlink()
        with self.assertRaisesRegex(IntegrityError,"PUB_COMMITTED_MISSING_OR_EXTRA"):
            with self.open():
                self.fail("missing package accepted")

    def test_dacl_protection_and_foreign_directory(self):
        # An ordinary unmarked directory containing an unknown file must not
        # be adopted regardless of inherited ACL.
        self.root.mkdir(mode=0o700)
        foreign=self.root/"foreign.txt"
        foreign.write_bytes(b"x")
        with self.assertRaises((IntegrityError,WindowsControlError)):
            with self.open():
                self.fail("foreign directory adopted")
        self.assertEqual(foreign.read_bytes(),b"x")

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
