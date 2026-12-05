import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "bs_skye_workbench", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")

    def test_help(self):
        self.assertEqual(self.run_cli("--help").returncode, 0)

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp).resolve() / "data"
            self.assertEqual(self.run_cli("check", "--data-dir", str(target)).returncode, 0)
            self.assertFalse(target.exists())

    def test_invalid(self):
        self.assertEqual(self.run_cli("check", "--data-dir", "relative").returncode, 2)
        self.assertEqual(self.run_cli("check").returncode, 2)

    def test_probe_refuses_user_paths(self):
        self.assertEqual(self.run_cli("probe-windows", "--data-dir", "synthetic").returncode, 2)

    def test_probe_platform(self):
        result = self.run_cli("probe-windows")
        self.assertEqual(result.returncode, 0 if os.name == "nt" else 2)

    def test_analysis_refuses_relative_workspace(self):
        self.assertEqual(self.run_cli("workbench-analysis","--workspace","relative","--verify-only").returncode,2)
