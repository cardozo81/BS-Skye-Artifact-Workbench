"""Focused orchestration tests; no application, real workspace or SQL is opened."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("op10_handoff", ROOT / "scripts" / "handoff-op10.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.code = self.root / "code"
        self.data = self.root / "data"
        self.code.mkdir()
        self.data.mkdir()
        self.package = self.root / "artifact.zip"
        self.record = tool.stage.release.parse_json(tool.stage.RECORDS["op10"].read_bytes())
        self.target = self.code / ("BS-Skye-" + self.record["commit"][:12])
        self.receipt = {"status": "PASS", "commit": self.record["commit"],
                        "package_sha256": self.record["package_sha256"],
                        "workspace": "NOT_OPENED", "generation": "BLOCKED",
                        "extraction": "PASS", "no_overwrite": "PASS",
                        "application": str(self.target)}
        for name, obj, kwargs in (
            ("host", tool, {"attribute": "require_host"}),
            ("parent", tool.stage, {"attribute": "_parent", "side_effect": lambda p, _: p}),
            ("staging", tool.stage, {"attribute": "stage", "return_value": self.receipt}),
            ("process", tool.subprocess, {"attribute": "run", "return_value": subprocess.CompletedProcess([], 0)}),
        ):
            attribute = kwargs.pop("attribute")
            mock = patch.object(obj, attribute, **kwargs)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def invoke(self, **kwargs):
        return tool.handoff(self.package, self.code, **kwargs)

    def test_preparation_never_launches_or_creates_workspace(self):
        result = self.invoke()
        self.assertEqual(result["status"], "PREPARED_NOT_ACCEPTED")
        self.assertEqual(result["session"], "NOT_STARTED")
        self.assertEqual(result["analysis_acceptance"], "NOT_RECORDED")
        self.assertEqual(result["generation"], "BLOCKED")
        self.assertEqual(result["integral_homologation"], "BLOCKED")
        self.staging.assert_called_once_with(self.package, self.code, self.record)
        self.process.assert_not_called()
        self.assertEqual(list(self.data.iterdir()), [])

    def test_explicit_new_workspace_and_no_automatic_acceptance(self):
        result = self.invoke(launch=True, workspace_parent=self.data)
        workspace, = self.data.iterdir()
        self.assertTrue(workspace.is_dir())
        self.assertTrue(workspace.name.startswith("BS-Skye-OP10-Homologacao-"))
        self.process.assert_called_once_with(
            [str(self.target / "runtime" / "python.exe"), "-B", "-m",
             "bs_skye_workbench", "workbench-analysis", "--workspace", str(workspace)],
            cwd=self.target, check=False)
        self.assertEqual(result["session"], "CLOSED_NOT_ACCEPTED")
        self.assertEqual(result["analysis_acceptance"], "NOT_RECORDED")
        self.assertEqual(result["E07"], "NOT_PROVEN")
        self.assertEqual(result["E08"], "INDETERMINATE")
        self.assertNotIn(str(workspace), str(result))
        self.assertNotIn(str(self.target), str(result))

    def test_invalid_launch_parameters_and_host_never_stage(self):
        for kwargs in ({"launch": True}, {"workspace_parent": self.data}):
            with self.assertRaisesRegex(tool.stage.release.VerificationError, "EXPLICIT_WORKSPACE_PARENT_REQUIRED"):
                self.invoke(**kwargs)
        self.host.side_effect = tool.stage.release.VerificationError("NON_ELEVATED_REQUIRED")
        with self.assertRaisesRegex(tool.stage.release.VerificationError, "NON_ELEVATED_REQUIRED"):
            self.invoke()
        self.staging.assert_not_called()
        self.process.assert_not_called()

    def test_existing_application_parent_refused_before_staging(self):
        (self.data / "manifest.json").write_bytes(b"preserve")
        with self.assertRaisesRegex(tool.stage.release.VerificationError, "EXISTING_APPLICATION_PARENT"):
            self.invoke(launch=True, workspace_parent=self.data)
        self.staging.assert_not_called()
        self.process.assert_not_called()
        self.assertEqual((self.data / "manifest.json").read_bytes(), b"preserve")

    def test_staging_failure_or_invalid_receipt_never_opens_workspace(self):
        self.staging.side_effect = tool.stage.release.VerificationError("PACKAGE_HASH")
        with self.assertRaisesRegex(tool.stage.release.VerificationError, "PACKAGE_HASH"):
            self.invoke(launch=True, workspace_parent=self.data)
        self.staging.side_effect = None
        self.staging.return_value = {**self.receipt, "application": str(self.data)}
        with self.assertRaisesRegex(tool.stage.release.VerificationError, "STAGING_RECEIPT"):
            self.invoke(launch=True, workspace_parent=self.data)
        self.process.assert_not_called()
        self.assertEqual(list(self.data.iterdir()), [])

    def test_session_failure_preserves_directory_and_does_not_accept(self):
        self.process.return_value = subprocess.CompletedProcess([], 2)
        result = self.invoke(launch=True, workspace_parent=self.data)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["session"], "LAUNCH_OR_SESSION_FAILED")
        self.assertEqual(result["analysis_acceptance"], "NOT_RECORDED")
        self.assertEqual(result["generation"], "BLOCKED")
        self.assertEqual(len(list(self.data.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
