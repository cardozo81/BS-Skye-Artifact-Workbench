import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from bs_skye_workbench.persistence import schema


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def add_load(self, mode="CATALOG", destination=None):
        return self.db.execute(
            "INSERT INTO loads(mode, definition_origin, sql_destination, created_utc, actor) VALUES (?, ?, ?, ?, ?)",
            (mode, "DEV", destination, "2026-01-01T00:00:00Z", "synthetic"),
        ).lastrowid

    def add_artifact(self, load_id, ordinal, kind="DEFINITION_ZIP", source="BROWSER_UPLOAD", path=None):
        return self.db.execute(
            "INSERT INTO load_artifacts(load_id, content_sha256, ordinal, kind, source_kind, original_name, original_path) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (load_id, "a" * 64, ordinal, kind, source, "sample.zip", path),
        ).lastrowid

    def test_disk_reopen_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.sqlite"
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(schema.migrate(db), schema.SCHEMA_VERSION)
                db.execute("INSERT INTO artifact_contents VALUES (?, ?)", ("a" * 64, 1))
                db.commit()
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(schema.migrate(db), schema.SCHEMA_VERSION)
                self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], schema.APPLICATION_ID)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], schema.SCHEMA_VERSION)
                self.assertEqual(db.execute("SELECT count(*) FROM artifact_contents").fetchone()[0], 1)
                self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_reject_foreign_database(self):
        self.db.execute("CREATE TABLE unrelated (x)")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)
        self.assertEqual(self.db.execute("PRAGMA application_id").fetchone()[0], 0)
        self.assertIsNotNone(self.db.execute("SELECT name FROM sqlite_schema WHERE name = 'unrelated'").fetchone())

    def test_reject_version_and_identity(self):
        self.db.execute("PRAGMA user_version = 999")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)
        self.db.execute("PRAGMA user_version = 1")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)

    def test_reject_incomplete_schema(self):
        self.db.execute(f"PRAGMA application_id = {schema.APPLICATION_ID}")
        self.db.execute("PRAGMA user_version = 1")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)

    def test_reject_non_reserved_sqlite_prefix(self):
        self.db.execute("CREATE TABLE sqliteX (x)")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)

    def test_reject_active_transaction(self):
        self.db.execute("BEGIN")
        with self.assertRaises(schema.SchemaError):
            schema.migrate(self.db)
        self.assertTrue(self.db.in_transaction)

    def test_migration_rollback(self):
        with patch.dict(schema._MIGRATIONS, {1: (schema._V1[0], "INVALID DDL")}):
            with self.assertRaises(sqlite3.Error):
                schema.migrate(self.db)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 0)
        self.assertEqual(self.db.execute("PRAGMA application_id").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0], 0)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(schema.migrate(self.db), schema.SCHEMA_VERSION)

    def test_content_dedup_preserves_occurrences(self):
        schema.migrate(self.db)
        self.db.execute("INSERT INTO artifact_contents VALUES (?, ?)", ("a" * 64, 1))
        first, second = self.add_load(), self.add_load()
        self.add_artifact(first, 1)
        self.add_artifact(first, 2)
        self.add_artifact(second, 1, source="LOCAL_PATH", path="synthetic/sample.zip")
        self.assertEqual(self.db.execute("SELECT count(*) FROM artifact_contents").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM load_artifacts").fetchone()[0], 3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(first, 1)

    def test_constraints_and_foreign_keys(self):
        schema.migrate(self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_load("CORRELATION")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_load("CATALOG", "PRD")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_load("CORRELATION", "UNKNOWN")
        for digest, size in [("z" * 64, 1), ("a" * 64, -1), ("a", 1)]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("INSERT INTO artifact_contents VALUES (?, ?)", (digest, size))
        load = self.add_load()
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(load, 1)
        self.db.execute("INSERT INTO artifact_contents VALUES (?, ?)", ("a" * 64, 1))
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(999, 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(load, 1, path="invented")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(load, 1, source="LOCAL_PATH")

    def test_catalog_sql_rejected(self):
        schema.migrate(self.db)
        self.db.execute("INSERT INTO artifact_contents VALUES (?, ?)", ("a" * 64, 1))
        catalog = self.add_load()
        correlation = self.add_load("CORRELATION", "PRD")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_artifact(catalog, 1, kind="SQL_SCRIPT")
        artifact = self.add_artifact(correlation, 1, kind="SQL_SCRIPT")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE load_artifacts SET load_id = ? WHERE id = ?", (catalog, artifact))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE loads SET mode = 'CATALOG', sql_destination = NULL WHERE id = ?", (correlation,))
