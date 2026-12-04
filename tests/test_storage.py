import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bs_skye_workbench.config import Settings
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.operational import ExecutionState
from bs_skye_workbench.persistence.schema import SchemaError, migrate
from bs_skye_workbench.persistence.storage import _check_database_header, _open_candidate
from bs_skye_workbench.windows import WindowsApi, WindowsControlError, local_path


class StorageContractTests(unittest.TestCase):
    def test_lexical_rejections(self):
        for path in (r"relative", r"C:relative", "C:\\", r"\folder", r"\\server\share\data",
                     r"\\?\C:\data", r"\\.\C:\data", r"C:\data\..\target", r"C:\data:stream",
                     r"C:\data\CON.txt", r"C:\data.", r"C:\data "):
            with self.subTest(path=path), self.assertRaises(WindowsControlError):
                local_path(path)
        self.assertEqual(str(local_path(r"C:\data\workbench")), r"C:\data\workbench")

    def test_header_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.sqlite3"
            _check_database_header(path, journal_present=False)
            with self.assertRaises(SchemaError):
                _check_database_header(path, journal_present=True)
            path.touch()
            _check_database_header(path, journal_present=False)
            with self.assertRaises(SchemaError):
                _check_database_header(path, journal_present=True)
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE foreign_data(x)")
            db.close()
            before = path.read_bytes()
            with self.assertRaises(SchemaError):
                _check_database_header(path, journal_present=False)
            self.assertEqual(path.read_bytes(), before)
            path.unlink()
            with sqlite3.connect(path) as db:
                migrate(db)
            db.close()
            _check_database_header(path, journal_present=False)


@unittest.skipUnless(os.name == "nt", "Gate específico Windows, não homologado neste host")
class WindowsGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bs-skye-gate-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.data = self.base / "data"
        self.context = LoadContext(LoadMode.CATALOG, Environment.DEV)

    def open(self, path=None):
        return _open_candidate(self.data if path is None else path, repository_root=self.repo, app_version="synthetic-gate")

    def test_actor_not_environment(self):
        api = WindowsApi()
        actual = api.actor()
        with patch.dict(os.environ, {"USERNAME": "synthetic-spoof", "USERDOMAIN": "synthetic-spoof"}):
            spoofed = api.actor()
        self.assertTrue(actual == spoofed, "Identidade mudou com variáveis de ambiente.")
        self.assertTrue(actual.sid.startswith("S-1-") and bool(actual.name), "Token sem identidade válida.")

    def test_private_storage_lock_and_recovery(self):
        with self.open() as service:
            load = service.create_load(self.context)
            completed = service.start_execution(load, "TEST")
            service.finish_execution(completed, state=ExecutionState.SUCCEEDED)
            abandoned = service.start_execution(load, "TEST")
            with self.assertRaises(WindowsControlError):
                with self.open():
                    self.fail("Segunda sessão recebeu acesso.")
        with self.open() as service:
            db = service._db
            self.assertEqual(db.execute("SELECT state, duration_ms, error_code FROM executions WHERE id=?", (abandoned,)).fetchone(), ("INTERRUPTED", None, "SESSION_INTERRUPTED"))
            self.assertEqual(db.execute("SELECT state FROM executions WHERE id=?", (completed,)).fetchone(), ("SUCCEEDED",))
            self.assertEqual(db.execute("SELECT count(*) FROM audit_events WHERE event_code='EXECUTION_INTERRUPTED'").fetchone(), (1,))
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
        events = [json.loads(line)["event"] for line in (self.data / Settings.LOG_NAME).read_text(encoding="utf-8").splitlines()]
        self.assertIn("RECOVERY_COMPLETED", events)
        self.assertIn("SESSION_CLOSED", events)

    def test_repository_and_unc_rejected_before_write(self):
        with self.assertRaises(ValueError):
            with self.open(self.repo / "inside"):
                self.fail("Diretório do repositório foi aceito.")
        self.assertFalse((self.repo / "inside").exists())
        with self.assertRaises(WindowsControlError):
            with self.open(Path(r"\\invalid\share\data")):
                self.fail("UNC aceito.")

    def test_junction_ancestor_rejected(self):
        target = self.base / "target"
        target.mkdir()
        link = self.base / "junction"
        exe = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        env = dict(os.environ, SKYE_GATE_LINK=str(link), SKYE_GATE_TARGET=str(target))
        result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command",
                                 "New-Item -ItemType Junction -Path $env:SKYE_GATE_LINK -Target $env:SKYE_GATE_TARGET -ErrorAction Stop | Out-Null"],
                                env=env, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, "Não foi possível criar junction sintética.")
        self.assertTrue(link.is_junction(), "Junction de teste não confirmada.")
        with self.assertRaises(WindowsControlError):
            with self.open(link / "escaped"):
                self.fail("Ancestral junction foi aceito.")
        self.assertFalse((target / "escaped").exists())
        with self.assertRaises(WindowsControlError):
            with self.open(link):
                self.fail("Diretório junction foi aceito.")

    def test_broad_acl_rejected(self):
        self.data.mkdir(mode=0o700)
        exe = Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe"
        result = subprocess.run([str(exe), str(self.data), "/grant", "*S-1-1-0:(OI)(CI)RX"],
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, "Não foi possível criar ACL sintética ampla.")
        with self.assertRaises(WindowsControlError):
            with self.open():
                self.fail("DACL ampla aceita.")
        self.assertFalse((self.data / Settings.DATABASE_NAME).exists())

    def test_foreign_db_and_hard_link_rejected(self):
        self.data.mkdir(mode=0o700)
        path = self.data / Settings.DATABASE_NAME
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE foreign_data(x)")
        db.close()
        before = hashlib.sha256(path.read_bytes()).digest()
        with self.assertRaises(SchemaError):
            with self.open():
                self.fail("Base estranha aceita.")
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)
        path.unlink()
        with self.open():
            pass
        other = self.base / "hard-link.sqlite3"
        os.link(path, other)
        with self.assertRaises(WindowsControlError):
            with self.open():
                self.fail("Hard link de banco aceito.")
