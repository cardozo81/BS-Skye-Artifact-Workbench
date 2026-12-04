import sqlite3
import unittest
from unittest.mock import patch

from bs_skye_workbench.persistence import schema


class SchemaV2Tests(unittest.TestCase):
    def setUp(self):
        version = patch.object(schema, "SCHEMA_VERSION", 2)
        version.start()
        self.addCleanup(version.stop)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def create_v1(self):
        with patch.object(schema, "SCHEMA_VERSION", 1):
            schema.migrate(self.db)
        self.db.execute("INSERT INTO loads VALUES (1, 'CATALOG', 'DEV', NULL, '2026-01-01T00:00:00Z', 'synthetic')")
        self.db.execute("INSERT INTO artifact_contents VALUES (?, 10)", ("a" * 64,))
        self.db.execute("INSERT INTO load_artifacts VALUES (1, 1, ?, 1, 'DEFINITION_ZIP', 'BROWSER_UPLOAD', 'sample.zip', NULL)", ("a" * 64,))
        self.db.commit()

    def test_upgrade_preserves_v1(self):
        self.create_v1()
        before = self.db.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchall()
        self.assertEqual(schema.migrate(self.db), 2)
        after = self.db.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchall()
        self.assertTrue(set(before) <= set(after))
        self.assertEqual(self.db.execute("SELECT count(*) FROM load_artifacts").fetchone(), (1,))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(schema.migrate(self.db), 2)

    def test_v2_rollback(self):
        self.create_v1()
        with patch.dict(schema._MIGRATIONS, {2: (schema._V2[0], "INVALID DDL")}):
            with self.assertRaises(sqlite3.Error):
                schema.migrate(self.db)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (1,))
        self.assertIsNone(self.db.execute("SELECT name FROM sqlite_schema WHERE name='executions'").fetchone())
        self.assertEqual(schema.migrate(self.db), 2)

    def test_missing_v1_object_rejected_before_upgrade(self):
        self.create_v1()
        self.db.execute("DROP TRIGGER catalog_no_sql_insert")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (1,))

    def test_execution_and_audit_constraints(self):
        self.create_v1()
        schema.migrate(self.db)
        self.db.execute("INSERT INTO loads SELECT 2, mode, definition_origin, sql_destination, created_utc, actor FROM loads WHERE id=1")
        self.db.execute("INSERT INTO executions(id, load_id, operation, actor, app_version, started_utc, state) VALUES (1, 1, 'TEST', 'synthetic', 'test', '2026-01-01T00:00:00Z', 'RUNNING')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE executions SET state='FAILED', finished_utc='2026-01-01T00:00:01Z', duration_ms=1000 WHERE id=1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO audit_events VALUES (1, 2, 1, 'synthetic', '2026-01-01T00:00:00Z', 'START')")
        self.db.execute("INSERT INTO audit_events VALUES (1, 1, 1, 'synthetic', '2026-01-01T00:00:00Z', 'START')")
        self.db.execute("UPDATE executions SET state='SUCCEEDED', finished_utc='2026-01-01T00:00:01Z', duration_ms=1000 WHERE id=1")
        for sql in ("UPDATE executions SET state='RUNNING' WHERE id=1", "DELETE FROM executions", "UPDATE audit_events SET event_code='OTHER'", "DELETE FROM audit_events"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)

    def test_missing_v2_object_rejected(self):
        schema.migrate(self.db)
        self.db.execute("DROP TRIGGER audit_events_no_delete")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)
