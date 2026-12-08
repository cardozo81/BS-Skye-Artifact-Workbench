"""Critical OP17 checks using the existing fixed fixtures, not a new lab."""
import io
import json
import unittest
import zipfile
from unittest.mock import patch

from test_generation_lab import lab
from bs_skye_workbench import generation_bundle as bundle
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.controlled_memory import run_controlled_check, validate_request, OPERATION, OUTCOME, CheckRefused, check_history
from bs_skye_workbench.generation_plan import freeze_plan
from bs_skye_workbench.lots import SelectionError


def request(plan, load):
    scripts = json.loads(plan.document)["scripts"]
    return {"op": "controlled_memory_check", "id": load, "plan_sha256": plan.fingerprint,
            "script_orders": list(range(1, len(scripts)+1)),
            "block_orders": list(range(1, 1+sum(len(s["blocks"]) for s in scripts))),
            "block_decisions": bundle.controlled_decision_codes(plan), "confirmed": True}


class ControlledMemoryTests(unittest.TestCase):
    def test_complete_mixed_and_unchanged_private_memory_checks(self):
        for scenario, expected_counts in (("mixed", (8, 3, 5)), ("unchanged", (5, 0, 5))):
            with self.subTest(scenario=scenario), lab.laboratory(scenario=scenario) as (svc, load, expected):
                _, plan = freeze_plan(svc, load)
                self.assertIsNotNone(plan)
                with patch.object(bundle, "_verify_zip", wraps=bundle._verify_zip) as verify:
                    result = run_controlled_check(svc, request(plan, load))
                    verify.assert_called_once()
                    raw, members, checked, kind = verify.call_args.args
                    self.assertEqual(kind, bundle.CONTROLLED_KIND)
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        manifest = json.loads(z.read("manifest.json"))
                        self.assertNotIn("approval", manifest)
                        self.assertEqual(manifest["review_acknowledgement"]["scope"], kind)
                        self.assertEqual([z.read(row["member"]) for row in manifest["scripts"]], list(expected.values()))
                    with self.assertRaisesRegex(IntegrityError, "BUNDLE_SCOPE"):
                        bundle.verify_zip(raw, members, checked)
                self.assertEqual((result["scripts"], result["changed_scripts"], result["preserved_scripts"]), expected_counts)
                self.assertEqual(result["generation"], "BLOCKED")
                self.assertEqual(result["publication"], "NOT_ATTEMPTED")
                self.assertEqual(result["approval"], "NOT_AVAILABLE")
                self.assertEqual(result["status"], "BYTES_VERIFIED_NOT_QUALIFIED")
                self.assertEqual(result["E07"], "NOT_PROVEN")
                self.assertEqual(result["E08"], "INDETERMINATE")
                self.assertEqual(set(result), {"scope","status","scripts","changed_scripts","preserved_scripts",
                    "reviewed_blocks_declared","byte_verification","E07","E08","approval","publication","generation"})
                self.assertEqual(svc.db.execute("SELECT state FROM executions WHERE operation=?", (OPERATION,)).fetchall(), [("SUCCEEDED",)])
                self.assertEqual(svc.db.execute("SELECT count(*) FROM audit_events WHERE event_code=?", (OUTCOME,)).fetchone()[0], 1)
                history = check_history(svc.db, load)
                self.assertEqual(history["rows"][0]["verification"], "RECORDED")
                self.assertEqual(history["generation"], "BLOCKED")
                self.assertNotIn("plan_sha256", history["rows"][0])
                _, fresh = freeze_plan(svc, load)
                self.assertEqual(fresh, plan)

    def test_incomplete_stale_and_integrity_failure_never_complete(self):
        with lab.laboratory() as (svc, load, expected):
            _, plan = freeze_plan(svc, load)
            req = request(plan, load)
            for bad in ({**req, "confirmed": False}, {**req, "script_orders": [True]},
                        {**req, "block_orders": [2]}, {**req, "scope": "OPERATIONAL"}):
                with self.assertRaises(ValueError):
                    validate_request(bad)
            with patch("bs_skye_workbench.controlled_memory.verify_controlled_bundle") as forbidden:
                for bad, code in (({**req, "plan_sha256": "0"*64}, "CONTROLLED_PLAN_STALE"),
                                  ({**req, "block_orders": req["block_orders"][:-1]}, "CONTROLLED_REVIEW_INCOMPLETE"),
                                  ({**req, "script_orders": req["script_orders"][:-1]}, "CONTROLLED_REVIEW_INCOMPLETE"),
                                  ({**req, "block_decisions": ""}, "CONTROLLED_DECISION_MISMATCH")):
                    with self.assertRaises(CheckRefused) as caught:
                        run_controlled_check(svc, bad)
                    self.assertEqual(caught.exception.code, code)
                forbidden.assert_not_called()
            with patch.object(bundle, "_verify_zip", side_effect=IntegrityError("BUNDLE_SCOPE")):
                with self.assertRaises(SelectionError):
                    run_controlled_check(svc, req)
            self.assertEqual(svc.db.execute("SELECT state FROM executions WHERE operation=?", (OPERATION,)).fetchall(), [("FAILED",)]*5)
            self.assertEqual(svc.db.execute("SELECT count(*) FROM audit_events WHERE event_code=?", (OUTCOME,)).fetchone()[0], 0)
