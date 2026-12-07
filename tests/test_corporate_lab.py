"""Critical OP16 cases: mixed and zero-change packages, no semantic promotion."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

from bs_skye_workbench.generation_plan import construction_outcome, plan_summary
from bs_skye_workbench.generation_bundle import review, required_decisions, build_members, encode_zip, verify_zip
from bs_skye_workbench.timekeeping import utc_now

spec=importlib.util.spec_from_file_location("corporate_lab_test",Path(__file__).resolve().parents[1]/"scripts"/"corporate-lab.py")
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)


class CorporateLabTests(unittest.TestCase):
    def test_both_synthetic_complete_packages(self):
        for scenario,counts in (("mixed",(8,3,5)),("unchanged",(5,0,5))):
            with self.subTest(scenario=scenario), module.lab.laboratory(scenario=scenario) as (svc,load,expected):
                plan=module.prepare(svc,load,expected,scenario)
                reviewed=review(plan,required_decisions(plan))
                report=module.html_report(plan,reviewed,scenario)
                self.assertIn(reviewed.fingerprint.encode(),report)
                self.assertIn("NÃO EXECUTAR".encode("utf-8"),report)
                fresh=module.prepare(svc,load,expected,scenario)
                members=build_members(plan,fresh,reviewed,approved_review_sha256=reviewed.fingerprint,
                    actor="synthetic-test",approved_utc=utc_now(),audit={"scope":module.lab.KIND})
                manifest=json.loads(members["manifest.json"])
                self.assertEqual((manifest["scripts_count"],manifest["changed_scripts"],manifest["unchanged_scripts"]),counts)
                self.assertEqual([members[row["member"]] for row in manifest["scripts"]],list(expected.values()))
                self.assertTrue(verify_zip(encode_zip(members),members,plan))
                for candidate in plan.candidates:
                    if scenario=="unchanged":
                        self.assertEqual(candidate.original,candidate.revised)
                before=svc.db.total_changes
                summary=plan_summary(svc,load)
                self.assertEqual(summary["construction_outcome"]["changed_scripts"],counts[1])
                self.assertEqual(summary["generation"],"BLOCKED")
                self.assertEqual(summary["coverage"],"INDETERMINATE")
                self.assertEqual(svc.db.total_changes,before)

    def test_incomplete_is_not_zero(self):
        result=construction_outcome(None)
        self.assertEqual(result["status"],"PREVIEW_INCOMPLETE")
        self.assertIsNone(result["changed_scripts"])
        self.assertEqual(result["generation"],"BLOCKED")
