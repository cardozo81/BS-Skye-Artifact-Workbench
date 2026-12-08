"""Package identity is local metadata, not an authorization or signature."""
import json
from pathlib import Path
import tempfile
import unittest

from bs_skye_workbench.analysis_entry import application_version


class ApplicationVersionTests(unittest.TestCase):
    def test_manifest_identity_and_source_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(application_version(root), "UNPACKAGED_SOURCE")
            path = root / "manifest.json"
            good = {"kind": "BS_SKYE_OP1_LOCAL_ANALYSIS", "commit": "a"*40}
            path.write_text(json.dumps(good), encoding="utf-8")
            self.assertEqual(application_version(root), "a"*40)
            for bad in ({"kind": "OTHER", "commit": "a"*40}, {**good, "commit": "x"*40}, [], {}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    application_version(root)
