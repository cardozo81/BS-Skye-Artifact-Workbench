"""Offline distribution only. No runtime or workspace execution."""
import importlib.util
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from test_stage_analysis_candidate import fixture, zip_bytes

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prepare_candidate", ROOT / "scripts/prepare-analysis-candidate.py")
prep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prep)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.raw, self.record, self.files = fixture()
        self.download = self.root / "downloads"
        self.download.mkdir()
        self.parent = self.root / "code"
        self.parent.mkdir()

    def test_selection_uses_pin_not_newest_name_or_contents(self):
        name = self.record["inner_name"]
        wrong = self.download / name
        wrong.write_bytes(b"wrong version")
        good = self.download / (Path(name).stem + " (1).zip")
        good.write_bytes(zip_bytes([(name, self.raw)]))
        (self.download / "unrelated.zip").write_bytes(b"not examined")
        chosen, raw, transport = prep.select_package(self.download, self.record)
        self.assertEqual((chosen, raw, transport), (good, self.raw, "OUTER"))
        good.unlink()
        with self.assertRaisesRegex(prep.release.VerificationError, "DOWNLOAD_NO_PIN_MATCH"):
            prep.select_package(self.download, self.record)

    @unittest.skipUnless(os.name == "nt", "Windows local source policy")
    def test_unc_refused_before_source_access(self):
        path = Path(r"\\server.invalid\share\candidate.zip")
        with patch.object(prep, "safe_stat") as probe:
            with self.assertRaisesRegex(prep.release.VerificationError, "PACKAGE_PATH"):
                prep.source_file(path)
            probe.assert_not_called()

    def test_no_match_and_bounded_count(self):
        with self.assertRaisesRegex(prep.release.VerificationError, "DOWNLOAD_NOT_FOUND"):
            prep.select_package(self.download, self.record)
        for i in range(prep.MAX_CANDIDATES + 1):
            (self.download / (Path(self.record["inner_name"]).stem + f" ({i}).zip")).touch()
        with self.assertRaisesRegex(prep.release.VerificationError, "DOWNLOAD_CANDIDATE_LIMIT"):
            prep.select_package(self.download, self.record)

    def materialize(self):
        target = self.parent / ("BS-Skye-" + self.record["commit"][:12])
        for name, raw in self.files.items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        return target

    def test_reuse_exact_bytes_and_never_stage_again(self):
        target = self.materialize()
        package = self.download / self.record["inner_name"]
        package.write_bytes(self.raw)
        with patch.object(prep.stage, "_parent", return_value=self.parent), patch.object(prep.stage, "stage") as stage:
            result = prep.prepare(self.record, self.parent, package=package)
            stage.assert_not_called()
        self.assertEqual(result["installation"], "EXISTING_VERIFIED")
        self.assertEqual(result["manifest_sha256"], prep.stage.digest(self.files["manifest.json"]))
        self.assertEqual(result["workspace"], "NOT_OPENED")
        self.assertEqual(result["session"], "NOT_STARTED")
        self.assertEqual((target / "manifest.json").read_bytes(), self.files["manifest.json"])

    def test_refuse_changed_missing_extra_and_fake_manifest(self):
        target = self.materialize()
        _, hashes, sizes = prep.expected_inventory(self.raw, self.record)
        victim = target / "README.md"
        original = victim.read_bytes()
        victim.write_bytes(b"x" * len(original))
        with self.assertRaisesRegex(prep.release.VerificationError, "INSTALL_FILE_HASH"):
            prep.verify_installation(target, hashes, sizes)
        victim.unlink()
        with self.assertRaisesRegex(prep.release.VerificationError, "INSTALL_INVENTORY"):
            prep.verify_installation(target, hashes, sizes)
        victim.write_bytes(original)
        extra = target / "unexpected"
        extra.mkdir()
        with self.assertRaisesRegex(prep.release.VerificationError, "INSTALL_INVENTORY"):
            prep.verify_installation(target, hashes, sizes)
        extra.rmdir()
        (target / "manifest.json").write_bytes(b"{}")
        with self.assertRaisesRegex(prep.release.VerificationError, "INSTALL_FILE_SIZE"):
            prep.verify_installation(target, hashes, sizes)

    def test_hardlink_rejected(self):
        target = self.materialize()
        _, hashes, sizes = prep.expected_inventory(self.raw, self.record)
        other = self.root / "other"
        try:
            os.link(target / "README.md", other)
        except OSError:
            self.skipTest("hardlink unavailable")
        with self.assertRaisesRegex(prep.release.VerificationError, "INSTALL_HARDLINK"):
            prep.verify_installation(target, hashes, sizes)

    def test_symlink_rejected_when_available(self):
        target = self.materialize()
        _, hashes, sizes = prep.expected_inventory(self.raw, self.record)
        victim = target / "README.md"
        other = self.root / "other"
        victim.rename(other)
        try:
            victim.symlink_to(other)
        except OSError:
            self.skipTest("symlink unavailable")
        with self.assertRaisesRegex(prep.release.VerificationError, "CODE_REPARSE"):
            prep.verify_installation(target, hashes, sizes)
