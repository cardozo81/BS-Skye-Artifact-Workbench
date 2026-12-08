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


    def test_canonical_report_manifest_and_notice_cannot_be_rehashed_into_validity(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            approval=lab.approve(plan,plan.fingerprint)
            original=lab.verified_members(plan,plan,approval,{})
            for field in ("changed_scripts","original_name","report_count","report_line","notice","extra_member","renamed_member"):
                with self.subTest(field=field):
                    members=dict(original)
                    manifest=json.loads(members["manifest.json"])
                    report=json.loads(members["report.json"])
                    if field=="changed_scripts":
                        manifest["changed_scripts"]=0
                    elif field=="original_name":
                        manifest["scripts"][0]["original_name"]="fake.sql"
                    elif field=="report_count":
                        report["summary"]["activated"]=0
                    elif field=="report_line":
                        report["scripts"][0]["blocks"][0]["result_line"]+=1
                    elif field=="notice":
                        members["LEIA-ME.txt"]=b"fake notice"
                    elif field=="extra_member":
                        members["extra.txt"]=b"fake"
                    else:
                        old=manifest["scripts"][0]["member"]
                        members["sql/fake.sql"]=members.pop(old)
                        manifest["scripts"][0]["member"]="sql/fake.sql"
                    members["report.json"]=canonical(report)
                    for key in manifest["metadata_sha256"]:
                        manifest["metadata_sha256"][key]=digest(members[key])
                    members["manifest.json"]=canonical(manifest)
                    with self.assertRaisesRegex(IntegrityError,"BUNDLE_CANONICAL_MISMATCH"):
                        verify_zip(encode_zip(members),members,plan)

    def test_independent_context_rejects_audit_and_actor_substitution(self):
        from bs_skye_workbench import generation_bundle as b
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            approval=lab.approve(plan,plan.fingerprint)
            audit={"scope":"synthetic","execution":1}
            original=lab.verified_members(plan,plan,approval,audit)
            context=(approval.actor,approval.approved_utc,canonical(audit))
            self.assertTrue(verify_zip(encode_zip(original),original,plan,context=context))
            for field in ("actor","audit"):
                members=dict(original)
                manifest=json.loads(members["manifest.json"])
                if field=="actor":
                    manifest["approval"]["actor"]="other"
                else:
                    members["audit.json"]=canonical({"scope":"synthetic","execution":2})
                    manifest["metadata_sha256"]["audit.json"]=digest(members["audit.json"])
                members["manifest.json"]=canonical(manifest)
                with self.assertRaisesRegex(IntegrityError,"BUNDLE_CANONICAL_MISMATCH|BUNDLE_AUDIT_BINDING"):
                    verify_zip(encode_zip(members),members,plan,context=context)
            checked=b._review(plan,b._required_decisions(plan,b.CONTROLLED_KIND),b.CONTROLLED_KIND)
            controlled=b._build_members(plan,plan,checked,kind=b.CONTROLLED_KIND,
                review_sha256=checked.fingerprint,actor=approval.actor,
                checked_utc=approval.approved_utc,audit=audit)
            with self.assertRaisesRegex(IntegrityError,"BUNDLE_CONTEXT_REQUIRED"):
                b._verify_zip(encode_zip(controlled),controlled,plan,b.CONTROLLED_KIND)
            self.assertTrue(b._verify_zip(encode_zip(controlled),controlled,plan,b.CONTROLLED_KIND,context=context))

    def test_malformed_metadata_is_refused_with_fixed_code(self):
        with lab.laboratory() as (svc,load,expected):
            plan=lab.prepare(svc,load,expected)
            members=lab.verified_members(plan,plan,lab.approve(plan,plan.fingerprint),{})
            members["manifest.json"]=b'{"private": "untrusted"}'
            with self.assertRaisesRegex(IntegrityError,"^BUNDLE_METADATA_FORMAT$"):
                verify_zip(encode_zip(members),members,plan)
