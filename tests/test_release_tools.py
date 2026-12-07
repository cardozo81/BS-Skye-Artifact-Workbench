"""Synthetic only: no application runtime, workspace or private input."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_tools", ROOT / "scripts/release-tools.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "package.zip"
        self.record = json.loads(release.RECORD.read_bytes())
        self.files = {name: name.encode() for name in release.REQUIRED}

    def package(self, *, mutate=None, extras=(), manifest_raw=None, compressed=False):
        manifest = {key: self.record[key] for key in ("kind", "commit", "runtime")}
        manifest["files"] = {name: hashlib.sha256(raw).hexdigest() for name, raw in self.files.items()}
        if mutate:
            mutate(manifest)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "w", compression=zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED) as archive:
                for name, raw in list(self.files.items()) + list(extras):
                    archive.writestr(name, raw)
                archive.writestr("manifest.json", manifest_raw or json.dumps(manifest))
        self.record["package_sha256"] = hashlib.sha256(self.path.read_bytes()).hexdigest()

    def reject(self, code):
        with self.assertRaisesRegex(release.VerificationError, "^" + code + "$"):
            release.verify_package(self.path, self.record)

    def test_valid_and_unchanged(self):
        self.package()
        original = self.path.read_bytes()
        result = release.verify_package(self.path, self.record)
        self.assertEqual((result["status"], result["files"], result["generation"]), ("PASS", len(self.files), "BLOCKED"))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_outer_hash_precedes_parse(self):
        self.path.write_bytes(b"not a ZIP")
        self.reject("PACKAGE_HASH")

    def test_wrong_commit(self):
        self.package(mutate=lambda m: m.update(commit="0" * 40))
        self.reject("MANIFEST_IDENTITY")

    def test_unlisted_and_missing_member(self):
        self.package(extras=[("extra.txt", b"x")])
        self.reject("MANIFEST_INVENTORY")
        self.package(mutate=lambda m: m["files"].update({"extra.txt": "0" * 64}))
        self.reject("MANIFEST_INVENTORY")

    def test_member_hash(self):
        self.package(mutate=lambda m: m["files"].update({"README.md": "0" * 64}))
        self.reject("MEMBER_HASH")

    def test_duplicate_paths(self):
        for name in ("README.md", "readme.MD"):
            with self.subTest(name=name):
                self.package(extras=[(name, b"x")])
                self.reject("MEMBER_DUPLICATE")

    def test_unsafe_paths(self):
        for name in ("../x", "a/../x", "/x", "C:x", "a\\x", "a/CON.txt", "a./x"):
            with self.subTest(name=name):
                if name == "a\\x":
                    # Windows ZipInfo normalizes backslashes when writing.
                    # Inject the literal unsafe name in both ZIP headers,
                    # preserving length and recomputing the external pin.
                    self.package(extras=[("a/x", b"x")])
                    raw=self.path.read_bytes()
                    self.assertEqual(raw.count(b"a/x"),2)
                    raw=raw.replace(b"a/x",b"a\\x")
                    self.path.write_bytes(raw)
                    self.record["package_sha256"]=hashlib.sha256(raw).hexdigest()
                else:
                    self.package(extras=[(name, b"x")])
                self.reject("MEMBER_NAME")

    def test_duplicate_json_keys(self):
        self.package(manifest_raw='{"kind": 1, "kind": 2}')
        self.reject("DUPLICATE_JSON_KEY")

    def test_wrong_layout_and_compression(self):
        self.package(compressed=True)
        self.reject("MEMBER_FORMAT")
        del self.files["INICIAR.cmd"]
        self.package()
        self.reject("ANALYSIS_LAYOUT")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "synthetic@example.invalid")
        self.git("config", "user.name", "Synthetic")
        self.git("config", "core.autocrlf", "false")
        (self.repo / "scripts").mkdir()
        self.relative = "scripts/procedure.ps1"
        self.data = b"# synthetic\nWrite-Output 'not executed'\n"
        (self.repo / self.relative).write_bytes(self.data)
        self.git("add", "--", self.relative)
        self.git("commit", "-qm", "synthetic")
        self.commit = self.git("rev-parse", "HEAD").strip().decode()
        self.blob = self.git("rev-parse", "HEAD:" + self.relative).strip().decode()
        self.output = self.base / "recovered.ps1"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], stderr=subprocess.DEVNULL)

    def recover(self, **changes):
        params = dict(repo=self.repo, commit=self.commit, blob=self.blob, relative=self.relative, output=self.output)
        return release.recover_procedure(**(params | changes))

    def test_exact_bytes_and_no_overwrite(self):
        (self.repo / self.relative).write_bytes(b"different working tree\r\n")
        self.assertFalse(self.recover()["executed"])
        self.assertEqual(self.output.read_bytes(), self.data)
        with self.assertRaises(FileExistsError):
            self.recover()
        self.assertEqual(self.output.read_bytes(), self.data)

    def test_wrong_blob_and_path(self):
        with self.assertRaisesRegex(release.VerificationError, "TREE_BLOB"):
            self.recover(blob="0" * 40)
        with self.assertRaisesRegex(release.VerificationError, "PROCEDURE_PATH"):
            self.recover(relative="scripts/../file.ps1")
        self.assertFalse(self.output.exists())

    def test_output_in_repository(self):
        with self.assertRaisesRegex(release.VerificationError, "OUTPUT_LOCATION"):
            self.recover(output=self.repo / "output.ps1")
        self.assertFalse((self.repo / "output.ps1").exists())


    def test_replacement_commit_cannot_change_tree_binding(self):
        (self.repo / self.relative).write_bytes(b"replacement content\n")
        self.git("add", "--", self.relative)
        self.git("commit", "-qm", "replacement")
        replacement = self.git("rev-parse", "HEAD").strip().decode()
        other_blob = self.git("rev-parse", "HEAD:" + self.relative).strip().decode()
        self.git("replace", self.commit, replacement)
        with self.assertRaisesRegex(release.VerificationError, "TREE_BLOB"):
            self.recover(blob=other_blob)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.recover()["executed"])
        self.assertEqual(self.output.read_bytes(), self.data)

    def test_subdirectory_is_not_repository_root(self):
        output = self.repo / "output.ps1"
        with self.assertRaisesRegex(release.VerificationError, "REPO_ROOT"):
            self.recover(repo=self.repo / "scripts", output=output)
        self.assertFalse(output.exists())

    def test_dangling_output_link_is_not_followed(self):
        target = self.base / "target.ps1"
        try:
            self.output.symlink_to(target)
        except OSError:
            self.skipTest("symlink creation unavailable on this host")
        with self.assertRaises(FileExistsError):
            self.recover()
        self.assertTrue(self.output.is_symlink())
        self.assertFalse(target.exists())

    def test_reserved_output_name(self):
        with self.assertRaisesRegex(release.VerificationError, "OUTPUT_LOCATION"):
            self.recover(output=self.base / "CON.ps1")


if __name__ == "__main__":
    unittest.main()
