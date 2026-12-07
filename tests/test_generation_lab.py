"""Synthetic-only integrated plan/approval/publication tests."""
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from bs_skye_workbench.byte_verification import CandidateBytes, IntegrityError
from bs_skye_workbench.generation_plan import freeze_plan
from bs_skye_workbench.web_local import query

spec = importlib.util.spec_from_file_location("op6_lab",Path(__file__).resolve().parents[1]/"scripts"/"gate-op6.py")
lab = importlib.util.module_from_spec(spec)
sys.modules[spec.name]=lab
spec.loader.exec_module(lab)


class GenerationLabTests(unittest.TestCase):
    def test_complete_plan_and_http_query_are_read_only(self):
        with lab.laboratory() as (svc,load,expected):
            before = svc.db.total_changes
            frozen = lab.prepare(svc,load,expected)
            fresh = lab.prepare(svc,load,expected)
            self.assertEqual(frozen,fresh)
            self.assertEqual(svc.db.total_changes,before)
            data = query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            self.assertEqual(data["plan_sha256"],frozen.fingerprint)
            self.assertEqual(data["plan_status"],"FROZEN_CANDIDATE_ONLY")
            self.assertEqual(len(data["scripts"]),8)
            self.assertEqual(data["generation"],"BLOCKED")
            self.assertEqual(data["coverage"],"INDETERMINATE")
            self.assertEqual(svc.db.total_changes,before)
            self.assertNotIn("candidates",data)
            self.assertNotIn("expected",data)
            self.assertEqual(data["readiness"]["byte_inventory"],"PASS")
            self.assertEqual(data["readiness"]["confirmed_candidates"],0)
            self.assertEqual(data["readiness"]["legitimate_ignored"],1)
            self.assertEqual(data["readiness"]["existing_value_protected"],1)
            self.assertEqual(data["readiness"]["expression_review"],1)
            self.assertEqual(data["readiness"]["approval"],"NOT_AVAILABLE")
            self.assertEqual(data["readiness"]["publication"],"BLOCKED")
            self.assertEqual(data["review_requirements"],{"simulated_without_alert":1,
                "simulated_with_alert":2,"maintained_observed":3,"human_review_completed":0,"approval":"NOT_AVAILABLE"})

    def test_plan_invalid_if_scope_or_source_changes(self):
        from bs_skye_workbench.sql_static import SqlUnsupported
        with lab.laboratory() as (svc,load,expected):
            with patch.object(svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
                summary, plan = freeze_plan(svc,load)
            self.assertIsNone(plan)
            self.assertFalse(summary["all_sources_previewed"])
            self.assertEqual(summary["generation"],"BLOCKED")
            with patch("bs_skye_workbench.generation_plan.review_scope",return_value={"inventory":"INVALID"}):
                self.assertIsNone(freeze_plan(svc,load)[1])

    def test_explicit_approval_stale_and_tampered_bytes(self):
        with lab.laboratory() as (svc,load,expected):
            frozen=lab.prepare(svc,load,expected)
            with self.assertRaisesRegex(IntegrityError,"LAB_APPROVAL_DIGEST"):
                lab.approve(frozen,"0"*64)
            approval=lab.approve(frozen,frozen.fingerprint)
            with self.assertRaisesRegex(IntegrityError,"LAB_APPROVAL_REQUIRED"):
                lab.verified_members(frozen,frozen,None,{})
            with self.assertRaisesRegex(IntegrityError,"LAB_APPROVAL_STALE"):
                lab.verified_members(frozen,replace(frozen,document=b"changed"),approval,{})
            first=frozen.candidates[0]
            altered=CandidateBytes(first.occurrence,first.original,first.revised+b"x")
            with self.assertRaises(IntegrityError):
                lab.verified_members(frozen,replace(frozen,candidates=(altered,*frozen.candidates[1:])),approval,{})
            with self.assertRaisesRegex(IntegrityError,"BATCH_COUNT_MISMATCH"):
                lab.verified_members(frozen,replace(frozen,candidates=frozen.candidates[:-1]),approval,{})
            with self.assertRaisesRegex(IntegrityError,"BATCH_OCCURRENCE_MISMATCH"):
                lab.verified_members(frozen,replace(frozen,candidates=tuple(reversed(frozen.candidates))),approval,{})

    def test_synthetic_archive_complete_and_verified(self):
        with lab.laboratory() as (svc,load,expected):
            frozen=lab.prepare(svc,load,expected)
            members=lab.verified_members(frozen,frozen,lab.approve(frozen,frozen.fingerprint),{})
            manifest=json.loads(members["manifest.json"])
            self.assertEqual(manifest["scripts_count"],8)
            self.assertEqual(manifest["changed_scripts"],3)
            self.assertEqual(manifest["unchanged_scripts"],5)
            self.assertEqual([members[x["member"]] for x in manifest["scripts"]],list(expected.values()))
            self.assertTrue(lab.verify_zip(lab.encode_zip(members),members,frozen))
            tampered=dict(members)
            tampered[manifest["scripts"][0]["member"]]+=b"x"
            with self.assertRaisesRegex(IntegrityError,"LAB_ZIP_BYTES"):
                lab.verify_zip(lab.encode_zip(tampered),members,frozen)
            del tampered[manifest["scripts"][1]["member"]]
            with self.assertRaisesRegex(IntegrityError,"LAB_ZIP_INVENTORY"):
                lab.verify_zip(lab.encode_zip(tampered),members,frozen)

    @unittest.skipUnless(sys.platform=="win32","Windows publication only")
    def test_atomic_publication_no_overwrite_and_rollback(self):
        with lab.laboratory() as (svc,load,expected), tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            frozen=lab.prepare(svc,load,expected)
            members=lab.verified_members(frozen,frozen,lab.approve(frozen,frozen.fingerprint),{})
            with patch.object(lab.os,"rename",side_effect=OSError("synthetic failure")):
                with self.assertRaises(OSError):
                    lab.publish_synthetic(directory,members,frozen)
            self.assertEqual(list(directory.iterdir()),[])
            target=lab.publish_synthetic(directory,members,frozen)
            original=target.read_bytes()
            self.assertTrue(lab.verify_zip(original,members,frozen))
            with self.assertRaisesRegex(IntegrityError,"LAB_OUTPUT_EXISTS"):
                lab.publish_synthetic(directory,members,frozen)
            self.assertEqual(target.read_bytes(),original)
            self.assertEqual(list(directory.iterdir()),[target])

    @unittest.skipUnless(sys.platform=="win32","Windows publication only")
    def test_integrated_lab(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=lab.run(Path(tmp))
            self.assertEqual(result["status"],"PASS")
            self.assertEqual(result["scripts"],8)
            self.assertEqual(result["changed"],3)
            self.assertEqual(result["unchanged"],5)
            self.assertEqual(result["generation"],"BLOCKED")
            self.assertEqual(result["originals"],"PASS")
