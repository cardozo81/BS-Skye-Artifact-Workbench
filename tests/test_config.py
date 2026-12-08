import tempfile
import unittest
from pathlib import Path

from bs_skye_workbench.config import Settings, IngestLimits


class ConfigTests(unittest.TestCase):
    def test_external_path_no_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            repo = base / "repo"
            repo.mkdir()
            target = base / "data"
            self.assertEqual(Settings.from_path(target, repository_root=repo).data_dir, target)
            self.assertFalse(target.exists())

    def test_invalid_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            repo = base / "repo"
            repo.mkdir()
            file = base / "file"
            file.write_text("synthetic", encoding="utf-8")
            for target in [Path("relative"), repo, repo / "data", base, file, file / "child", base / "repo" / ".." / "repo"]:
                with self.subTest(target=target), self.assertRaises(ValueError):
                    Settings.from_path(target, repository_root=repo)


    def test_historical_budget_bounded_and_current_unchanged(self):
        self.assertEqual(IngestLimits().max_history_token_bytes,4*1024**2)
        self.assertEqual(IngestLimits().max_token_bytes,1024**2)
        with self.assertRaises(ValueError):
            IngestLimits(max_history_token_bytes=4*1024**2+1)
