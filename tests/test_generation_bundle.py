"""Review and manifest contracts over the fixed synthetic fixture."""
from dataclasses import replace
import json
import unittest

from test_generation_lab import lab
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.generation_bundle import review, required_decisions, build_members, encode_zip, verify_zip
from bs_skye_workbench.generation_plan import canonical, digest


class BundleTests(unittest.TestCase):
    def test_decisions_exact_complete_and_bound_to_plan(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            choices=required_decisions(plan)
            self.assertEqual(len(choices),6)
            self.assertEqual(sum(d[2]=="ACKNOWLEDGE_ALERT_SYNTHETIC" for d in choices),2)
            checked=review(plan,choices)
            self.assertEqual(checked.plan_sha256,plan.fingerprint)
            self.assertEqual(checked.fingerprint,digest(checked.document))
            for invalid in (choices[:-1],tuple(reversed(choices)),choices+(choices[0],),
                            ((*choices[0][:2],"KEEP"),*choices[1:]),
                            ((*choices[0][:2],"ACCEPT_SIMULATION"),*choices[1:])):
                with self.assertRaisesRegex(IntegrityError,"BUNDLE_REVIEW_INCOMPLETE"):
                    review(plan,invalid)

    def test_approval_digest_and_report_lines(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            approval=lab.approve(plan,plan.fingerprint)
            with self.assertRaisesRegex(IntegrityError,"BUNDLE_REVIEW_STALE"):
                lab.verified_members(plan,plan,replace(approval,review_sha256="0"*64),{})
            members=lab.verified_members(plan,plan,approval,{})
            manifest=json.loads(members["manifest.json"])
            report=json.loads(members["report.json"])
            self.assertEqual(manifest["review_sha256"],approval.review_sha256)
            self.assertEqual(manifest["metadata_sha256"]["review.json"],digest(members["review.json"]))
            self.assertEqual(report["summary"]["activated"],3)
            self.assertEqual(report["summary"]["activated_with_alert"],2)
            self.assertEqual(report["summary"]["human_review_completed"],0)
            for script in report["scripts"]:
                for block in script["blocks"]:
                    self.assertEqual(block["original_line"],block["result_line"])
                    self.assertEqual(block["original_value_line"],block["result_value_line"])
            self.assertTrue(verify_zip(encode_zip(members),members,plan))

    def test_manifest_and_plan_patch_binding(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            doc=json.loads(plan.document)
            doc["scripts"][0]["edits"][0]["start"]+=1
            bad=replace(plan,document=canonical(doc))
            approval=lab.approve(bad,bad.fingerprint)
            with self.assertRaisesRegex(IntegrityError,"BUNDLE_EDIT_BINDING"):
                lab.verified_members(bad,bad,approval,{})

    def test_review_metadata_tamper_even_if_expected_members_changed(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            members=lab.verified_members(plan,plan,lab.approve(plan,plan.fingerprint),{})
            doc=json.loads(members["review.json"])
            doc["decisions"][0][2]="KEEP"
            members["review.json"]=canonical(doc)
            with self.assertRaisesRegex(IntegrityError,"BUNDLE_REVIEW_INCOMPLETE"):
                verify_zip(encode_zip(members),members,plan)

    def test_approval_does_not_survive_changed_plan(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            reviewed=review(plan,required_decisions(plan))
            doc=json.loads(plan.document)
            doc["rule"]="different"
            changed=replace(plan,document=canonical(doc))
            with self.assertRaisesRegex(IntegrityError,"BUNDLE_REVIEW_STALE"):
                build_members(changed,changed,reviewed,approved_review_sha256=reviewed.fingerprint,
                              actor="synthetic",approved_utc="2026-12-07T00:00:00Z",audit={})
