"""Cross-database history proof with disposable synthetic v7 and publication DBs."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from test_generation_lab import lab
from test_publication import open_core, stop_at, Interrupted
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.generation_bundle import build_members, encode_zip, verify_zip
from bs_skye_workbench.generation_reconciliation import (
    ACTOR, OPERATION, APPROVAL, VERIFIED, RECONCILED, audit_snapshot, reconcile_committed)
from bs_skye_workbench.generation_plan import digest
from bs_skye_workbench.operational import OperationalService
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.timekeeping import utc_now


@contextmanager
def reopen(database):
    db=sqlite3.connect(database.as_uri()+"?mode=rw",uri=True)
    try:
        migrate(db)
        ops=OperationalService(db,actor=ACTOR,app_version="OP8-SYNTHETIC")
        ops._recover_abandoned()
        yield CorrelationService(ops)
    finally:
        db.close()


def create_interrupted(root, *, phase="RENAMED", mismatch=False):
    """Never opens sources outside generated fixtures."""
    database=root/"workspace.sqlite3"
    with lab.laboratory(database=database) as (service,load,expected):
        original_hashes=service.db.execute("SELECT content_sha256 FROM retained_sql_sources ORDER BY content_sha256").fetchall()
        plan=lab.prepare(service,load,expected)
        approval=lab.approve(plan,plan.fingerprint)
        execution=service.ops.start_execution(load,OPERATION)
        with service.ops._transaction():
            service.ops._audit(load,APPROVAL,approval.approved_utc,execution)
            service.ops._audit(load,VERIFIED,utc_now(),execution)
        approved_utc,audit=audit_snapshot(service.ops,load,execution)
        fresh=lab.prepare(service,load,expected)
        if mismatch:
            audit={**audit,"execution":execution+1}
        members=build_members(plan,fresh,approval.reviewed,approved_review_sha256=approval.review_sha256,
                              actor=ACTOR,approved_utc=approved_utc,audit=audit)
        raw=encode_zip(members)
        verify_zip(raw,members,plan)
        operation=root/f"operation-{execution}"
        with open_core(operation) as store:
            store.approve(plan_hash=approval.review_sha256,explicit_hash=approval.review_sha256,actor=ACTOR)
        with open_core(operation) as store:
            try:
                store.publish(raw,plan_hash=approval.review_sha256,approved_hash=approval.review_sha256,
                              actor=ACTOR,checkpoint=stop_at(phase))
            except Interrupted:
                pass
            else:
                raise AssertionError("Interruption missing")
        # No final execution event: closing simulates lost analysis session.
        return database,operation,load,execution,original_hashes


@unittest.skipUnless(os.name=="nt","Windows rename semantics")
class ReconciliationTests(unittest.TestCase):
    def test_reopen_both_databases_append_receipt_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            database,operation,load,execution,hashes=create_interrupted(Path(tmp))
            with reopen(database) as service, open_core(operation) as store:
                first=reconcile_committed(service,load,execution,store)
                self.assertEqual(first["execution_state"],"INTERRUPTED")
                self.assertEqual(first["publication_state"],"COMMITTED")
                self.assertEqual(first["history"],"APPENDED")
                self.assertEqual(first["generation"],"BLOCKED")
                self.assertEqual(service.db.execute("SELECT content_sha256 FROM retained_sql_sources ORDER BY content_sha256").fetchall(),hashes)
            with reopen(database) as service, open_core(operation) as store:
                again=reconcile_committed(service,load,execution,store)
                self.assertEqual(again["history"],"ALREADY_RECONCILED")
                self.assertEqual(again["package_sha256"],first["package_sha256"])
                self.assertEqual(service.db.execute("SELECT state FROM executions WHERE id=?",(execution,)).fetchone(),("INTERRUPTED",))
                self.assertEqual(service.db.execute("SELECT count(*) FROM audit_events WHERE execution_id=? AND event_code=?",
                                                     (execution,RECONCILED)).fetchone(),(1,))
                self.assertEqual(service.db.execute("PRAGMA user_version").fetchone(),(7,))
                self.assertEqual(service.db.execute("PRAGMA integrity_check").fetchall(),[("ok",)])

    def test_aborted_stage_not_reconciled(self):
        with tempfile.TemporaryDirectory() as tmp:
            database,operation,load,execution,_=create_interrupted(Path(tmp),phase="STAGED")
            with reopen(database) as service, open_core(operation) as store:
                self.assertEqual(store.row()[4],"ABORTED")
                with self.assertRaisesRegex(IntegrityError,"RECONCILE_JOURNAL"):
                    reconcile_committed(service,load,execution,store)
                self.assertEqual(service.db.execute("SELECT count(*) FROM audit_events WHERE event_code=?",
                                                     (RECONCILED,)).fetchone(),(0,))

    def test_valid_package_for_other_execution_not_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            database,operation,load,execution,_=create_interrupted(Path(tmp),mismatch=True)
            with reopen(database) as service, open_core(operation) as store:
                self.assertEqual(store.row()[4],"COMMITTED")
                with self.assertRaisesRegex(IntegrityError,"RECONCILE_PACKAGE"):
                    reconcile_committed(service,load,execution,store)
                self.assertEqual(service.db.execute("SELECT count(*) FROM audit_events WHERE event_code=?",
                                                     (RECONCILED,)).fetchone(),(0,))
                with self.assertRaisesRegex(IntegrityError,"RECONCILE_NOT_TERMINAL"):
                    reconcile_committed(service,load,execution+100,store)
