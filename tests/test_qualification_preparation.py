"""OP19 critical replay and handoff invariants, artificial sources only."""
import json
import unittest
from unittest.mock import patch
from test_generation_lab import lab
from bs_skye_workbench.construction_preview import DIVERGENCE
from bs_skye_workbench.generation_plan import freeze_plan, plan_summary
from bs_skye_workbench.sql_static import SqlUnsupported


class QualificationPreparationTests(unittest.TestCase):
    def test_first_case_is_current_and_support_summary_has_no_private_fields(self):
        with lab.laboratory() as (svc, load, expected):
            before = svc.db.total_changes
            data = plan_summary(svc, load)
            prep = data["qualification_case_preparation"]
            self.assertEqual(prep["sanitized"]["status"], "CASE_AVAILABLE_FOR_INSPECTION")
            self.assertEqual(prep["sanitized"]["static_case_candidates"], 3)
            self.assertEqual(prep["local_case"]["script_order"], 1)
            self.assertEqual(prep["sanitized"]["E07"], "NOT_PROVEN")
            self.assertEqual(prep["sanitized"]["E08"], "INDETERMINATE")
            self.assertEqual(prep["sanitized"]["generation"], "BLOCKED")
            self.assertEqual(set(prep["sanitized"]), {"scope","E07","E08","generation","status","static_case_candidates"})
            self.assertEqual(svc.db.total_changes, before)
            self.assertGreater(data["construction_outcome"]["limited_replay_scripts"], 0)
            self.assertEqual(data["construction_outcome"]["review_record_divergences"], 0)
            self.assertNotIn(data["plan_sha256"], json.dumps(prep["sanitized"]))

    def test_stale_absence_is_not_promoted(self):
        with lab.laboratory() as (svc, load, expected):
            _, old = freeze_plan(svc, load)
            block = json.loads(old.document)["scripts"][0]["blocks"][0]["block"]
            svc.db.execute("UPDATE sql_observed_evidence SET review_state=? WHERE block_id=?",
                           ("DEFAULT_ABSENT_IGNORED", block))
            svc.db.commit()
            before = svc.db.total_changes
            data = plan_summary(svc, load)
            _, fresh = freeze_plan(svc, load)
            report = json.loads(fresh.document)["scripts"][0]
            self.assertEqual(report["blocks"][0]["reason"], DIVERGENCE)
            self.assertEqual(report["changes"], 0)
            self.assertEqual(fresh.candidates[0].original, fresh.candidates[0].revised)
            self.assertNotEqual(old.fingerprint, fresh.fingerprint)
            self.assertEqual(data["construction_outcome"]["review_record_divergences"], 1)
            self.assertEqual(data["construction_outcome"]["legitimate_no_default_blocks"], 1)
            self.assertEqual(data["qualification_case_preparation"]["sanitized"]["static_case_candidates"], 2)
            self.assertEqual(data["qualification_case_preparation"]["local_case"]["script_order"], 2)
            self.assertEqual(svc.db.total_changes, before)

    def test_fresh_failure_of_historical_candidate_preserves_bytes(self):
        with lab.laboratory() as (svc, load, expected):
            with patch("bs_skye_workbench.construction_preview._review_observed",
                       return_value="ATTRIBUTE_MISSING_OR_AMBIGUOUS"):
                data = plan_summary(svc, load)
                _, plan = freeze_plan(svc, load)
            self.assertTrue(all(c.original == c.revised for c in plan.candidates))
            self.assertEqual(data["construction_outcome"]["status"], "ZERO_WITH_PENDING_REVIEW")
            self.assertGreater(data["construction_outcome"]["review_record_divergences"], 0)
            self.assertEqual(data["qualification_case_preparation"]["sanitized"]["status"], "NO_STATIC_CASE_IN_PLAN")

    def test_zero_and_unavailable_are_distinct(self):
        with lab.laboratory(scenario="unchanged") as (svc, load, expected):
            zero = plan_summary(svc, load)
            self.assertEqual(zero["construction_outcome"]["status"], "ZERO_WITH_PENDING_REVIEW")
            self.assertEqual(zero["construction_outcome"]["changed_scripts"], 0)
            self.assertEqual(zero["construction_outcome"]["preserved_scripts"], 5)
            self.assertEqual(zero["qualification_case_preparation"]["sanitized"]["static_case_candidates"], 0)
            self.assertIsNone(zero["qualification_case_preparation"]["local_case"])
            with patch.object(svc, "_retained_bytes", side_effect=SqlUnsupported("private")):
                unavailable = plan_summary(svc, load)
            self.assertEqual(unavailable["qualification_case_preparation"]["sanitized"]["status"], "PLAN_UNAVAILABLE")
            self.assertIsNone(unavailable["qualification_case_preparation"]["sanitized"]["static_case_candidates"])
            self.assertIsNone(unavailable["construction_outcome"]["limited_replay_scripts"])
