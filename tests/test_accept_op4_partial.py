"""Synthetic end-to-end proof of the focused acceptance orchestration."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("accept_op4", ROOT / "scripts/accept-op4-partial.py")
acceptance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acceptance)
spec = importlib.util.spec_from_file_location("release_tools", ROOT / "scripts/release-tools.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class FocusedAcceptanceTests(unittest.TestCase):
    def test_full_synthetic_flow_and_tampered_package(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *map(str, args)],
                                               stderr=subprocess.DEVNULL).strip().decode("ascii")

            git("init", "-q")
            git("config", "user.email", "synthetic@example.invalid")
            git("config", "user.name", "Synthetic")
            git("config", "core.autocrlf", "false")
            (repo / "scripts").mkdir()
            procedure = repo / acceptance.OP3_PATH
            procedure.write_bytes(b"# synthetic procedure, never run\r\n")
            git("add", "--", acceptance.OP3_PATH)
            git("commit", "-qm", "synthetic")
            commit = git("rev-parse", "HEAD")
            blob = git("rev-parse", "HEAD:" + acceptance.OP3_PATH)
            tool_blob = git("hash-object", "-w", ROOT / "scripts/release-tools.py")
            record = json.loads(release.RECORD.read_bytes())
            record["commit"] = commit
            files = {name: name.encode() for name in release.REQUIRED}
            manifest = {key: record[key] for key in ("kind", "commit", "runtime")}
            manifest["files"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
            package = root / "package.zip"
            with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_STORED) as archive:
                for name, data in files.items():
                    archive.writestr(name, data)
                archive.writestr("manifest.json", json.dumps(manifest))
            original = package.read_bytes()
            record["package_sha256"] = hashlib.sha256(original).hexdigest()
            record_path = root / "record.json"
            record_path.write_text(json.dumps(record), encoding="utf-8")
            record_blob = git("hash-object", "-w", record_path)
            with patch.multiple(acceptance, TOOL_BLOB=tool_blob, RECORD_BLOB=record_blob,
                                OP3_COMMIT=commit, OP3_BLOB=blob):
                result = acceptance.accept(repo, package)
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["no_overwrite"], "PASS")
                self.assertFalse(result["recovered_procedure_executed"])
                self.assertEqual(result["generation"], "BLOCKED")
                self.assertEqual(package.read_bytes(), original)
                self.assertEqual(git("rev-parse", "HEAD"), commit)
                package.write_bytes(original + b"tampered")
                with self.assertRaisesRegex(ValueError, "PACKAGE_VERIFICATION"):
                    acceptance.accept(repo, package)


if __name__ == "__main__":
    unittest.main()
