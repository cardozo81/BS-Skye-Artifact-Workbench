import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.operational import ExecutionState, OperationError, OperationalService
from bs_skye_workbench.persistence.schema import migrate


class OperationalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.service = OperationalService(self.db, actor="synthetic", app_version="test")
        self.context = LoadContext(LoadMode.CATALOG, Environment.DEV)

    def test_load_and_audit(self):
        load = self.service.create_load(self.context)
        row = self.db.execute("SELECT mode, definition_origin, sql_destination, actor, created_utc FROM loads WHERE id=?", (load,)).fetchone()
        self.assertEqual(row[:4], ("CATALOG", "DEV", None, "synthetic"))
        self.assertEqual(datetime.fromisoformat(row[4]).utcoffset(), timedelta(0))
        self.assertTrue(row[4].endswith("Z"))
        self.assertEqual(self.db.execute("SELECT event_code FROM audit_events").fetchall(), [("LOAD_CREATED",)])

    def test_execution_lifecycle(self):
        load = self.service.create_load(self.context)
        with patch("bs_skye_workbench.operational.monotonic_ns", side_effect=[100, 123000100]):
            run = self.service.start_execution(load, "TEST")
            self.service.finish_execution(run, state=ExecutionState.SUCCEEDED)
        self.assertEqual(self.db.execute("SELECT state, duration_ms, error_code FROM executions").fetchone(), ("SUCCEEDED", 123, None))
        with self.assertRaises(OperationError):
            self.service.finish_execution(run, state=ExecutionState.SUCCEEDED)
        self.assertEqual(self.db.execute("SELECT event_code FROM audit_events ORDER BY id").fetchall(), [("LOAD_CREATED",), ("EXECUTION_STARTED",), ("EXECUTION_SUCCEEDED",)])

    def test_failure_requires_code(self):
        load = self.service.create_load(self.context)
        run = self.service.start_execution(load, "TEST")
        for state, code in ((ExecutionState.FAILED, None), (ExecutionState.SUCCEEDED, "BAD"), (ExecutionState.INTERRUPTED, None), (ExecutionState.FAILED, "raw message")):
            with self.subTest(state=state, code=code), self.assertRaises(ValueError):
                self.service.finish_execution(run, state=state, error_code=code)
        self.service.finish_execution(run, state=ExecutionState.FAILED, error_code="IO_ERROR")
        self.assertEqual(self.db.execute("SELECT state, error_code FROM executions").fetchone(), ("FAILED", "IO_ERROR"))

    def test_audit_failure_rolls_back_load(self):
        with patch.object(self.service, "_audit", side_effect=sqlite3.OperationalError("synthetic")):
            with self.assertRaises(sqlite3.OperationalError):
                self.service.create_load(self.context)
        self.assertEqual(self.db.execute("SELECT count(*) FROM loads").fetchone(), (0,))
        self.assertFalse(self.db.in_transaction)

    def test_finish_rollback_preserves_active_run(self):
        run = self.service.start_execution(self.service.create_load(self.context), "TEST")
        with patch.object(self.service, "_audit", side_effect=sqlite3.OperationalError("synthetic")):
            with self.assertRaises(sqlite3.OperationalError):
                self.service.finish_execution(run, state=ExecutionState.SUCCEEDED)
        self.assertEqual(self.db.execute("SELECT state FROM executions").fetchone(), ("RUNNING",))
        self.service.finish_execution(run, state=ExecutionState.SUCCEEDED)

    def test_foreign_session_and_transaction_rejected(self):
        load = self.service.create_load(self.context)
        run = self.service.start_execution(load, "TEST")
        other = OperationalService(self.db, actor="other", app_version="test")
        with self.assertRaises(OperationError):
            other.finish_execution(run, state=ExecutionState.SUCCEEDED)
        self.db.execute("BEGIN")
        with self.assertRaises(OperationError):
            self.service.create_load(self.context)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            self.service.start_execution(999, "TEST")
        self.assertFalse(self.db.in_transaction)

    def test_recovery_does_not_invent_duration_and_is_atomic(self):
        run = self.service.start_execution(self.service.create_load(self.context), "TEST")
        with self.assertRaises(OperationError):
            self.service._recover_abandoned()
        new_session = OperationalService(self.db, actor="recovery", app_version="test")
        with patch.object(new_session, "_audit", side_effect=sqlite3.OperationalError("synthetic")):
            with self.assertRaises(sqlite3.OperationalError):
                new_session._recover_abandoned()
        self.assertEqual(self.db.execute("SELECT state FROM executions").fetchone(), ("RUNNING",))
        self.assertEqual(new_session._recover_abandoned(), 1)
        self.assertEqual(new_session._recover_abandoned(), 0)
        self.assertEqual(self.db.execute("SELECT id, state, duration_ms, error_code, actor FROM executions").fetchone(),
                         (run, "INTERRUPTED", None, "SESSION_INTERRUPTED", "synthetic"))
        self.assertEqual(self.db.execute("SELECT actor FROM audit_events WHERE event_code='EXECUTION_INTERRUPTED'").fetchone(), ("recovery",))


    def test_success_outcome_is_atomic_with_terminal_execution(self):
        run=self.service.start_execution(self.service.create_load(self.context),"TEST")
        original=self.service._audit
        def fail_outcome(load,event,when,execution_id=None):
            if event=="TEST_OUTCOME":
                raise sqlite3.OperationalError("synthetic")
            return original(load,event,when,execution_id)
        with patch.object(self.service,"_audit",side_effect=fail_outcome):
            with self.assertRaises(sqlite3.OperationalError):
                self.service.finish_execution(run,state=ExecutionState.SUCCEEDED,outcome_event="TEST_OUTCOME")
        self.assertEqual(self.db.execute("SELECT state FROM executions WHERE id=?",(run,)).fetchone(),("RUNNING",))
        self.assertEqual(self.db.execute("SELECT event_code FROM audit_events WHERE execution_id=?",(run,)).fetchall(),[("EXECUTION_STARTED",)])
        with self.assertRaises(ValueError):
            self.service.finish_execution(run,state=ExecutionState.FAILED,error_code="TEST_ERROR",outcome_event="TEST_OUTCOME")
        self.service.finish_execution(run,state=ExecutionState.SUCCEEDED,outcome_event="TEST_OUTCOME")
        self.assertEqual(self.db.execute("SELECT event_code FROM audit_events WHERE execution_id=? ORDER BY id",(run,)).fetchall(),
                         [("EXECUTION_STARTED",),("EXECUTION_SUCCEEDED",),("TEST_OUTCOME",)])
