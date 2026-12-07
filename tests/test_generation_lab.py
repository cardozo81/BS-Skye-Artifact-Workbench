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

    def test_operational_readiness_is_sanitized_and_never_qualifies(self):
        with lab.laboratory() as (svc,load,expected):
            before = svc.db.total_changes
            data = query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            r = data["operational_readiness"]
            self.assertEqual(r["scope"],"LOCAL_STATIC_OBSERVATIONS_ONLY")
            self.assertEqual(r["generation"],"BLOCKED")
            self.assertEqual(r["flow"]["plan"],"FROZEN_CANDIDATE_ONLY")
            self.assertEqual(r["flow"]["verification"],"STATIC_BYTES_PASS")
            self.assertEqual(r["flow"]["approval"],"NOT_AVAILABLE")
            self.assertEqual(r["flow"]["publication"],"BLOCKED")
            self.assertEqual(r["evidence"]["E07"]["simulated_changes_complete_plan"],3)
            self.assertEqual(r["evidence"]["E07"]["confirmed_candidates"],0)
            self.assertTrue(all(x=="NOT_PROVEN" for x in r["evidence"]["E07"]["required"].values()))
            self.assertEqual(r["evidence"]["E08"]["status"],"INDETERMINATE")
            self.assertEqual(r["evidence"]["E08"]["scripts_recorded"],8)
            self.assertTrue(r["evidence"]["E08"]["complete_static_plan"])
            self.assertGreater(r["history_counts"]["executions"],0)
            self.assertGreater(r["history_counts"]["audit_events"],0)
            serialized=json.dumps(r)
            self.assertNotIn(data["plan_sha256"],serialized)
            for row in data["scripts"]:
                self.assertNotIn(row["name"],serialized)
            self.assertEqual(svc.db.total_changes,before)
            self.assertFalse(svc.db.in_transaction)

    def test_operational_readiness_unavailable_plan_has_no_false_pass(self):
        from bs_skye_workbench.sql_static import SqlUnsupported
        with lab.laboratory() as (svc,load,expected):
            before=svc.db.total_changes
            with patch.object(svc,"_retained_bytes",side_effect=SqlUnsupported("SQL_RETAINED_INTEGRITY")):
                data=query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            r=data["operational_readiness"]
            self.assertEqual(r["flow"]["plan"],"NOT_AVAILABLE")
            self.assertEqual(r["flow"]["verification"],"NOT_PROVEN")
            self.assertIsNone(r["evidence"]["E07"]["simulated_changes_complete_plan"])
            self.assertFalse(r["evidence"]["E08"]["complete_static_plan"])
            self.assertEqual(r["generation"],"BLOCKED")
            self.assertEqual(r["evidence"]["E08"]["status"],"INDETERMINATE")
            self.assertEqual(svc.db.total_changes,before)
            with patch("bs_skye_workbench.generation_plan.review_scope",return_value={"inventory":"INVALID"}):
                invalid=query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            self.assertEqual(invalid["operational_readiness"]["flow"]["plan"],"NOT_AVAILABLE")
            self.assertNotIn("plan_sha256",invalid)
            self.assertFalse(svc.db.in_transaction)

    def test_operational_readiness_integrity_failure_remains_readable(self):
        with lab.laboratory() as (svc,load,expected):
            before=svc.db.total_changes
            with patch("bs_skye_workbench.generation_plan.verify_complete_batch",
                       side_effect=IntegrityError("private diagnostic payload")):
                data=query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            self.assertEqual(data["status"],"PLAN_INTEGRITY_FAILED")
            self.assertEqual(data["generation"],"BLOCKED")
            self.assertEqual(data["operational_readiness"]["flow"]["verification"],"NOT_PROVEN")
            self.assertNotIn("private diagnostic payload",json.dumps(data))
            self.assertNotIn("plan_sha256",data)
            self.assertEqual(svc.db.total_changes,before)
            self.assertFalse(svc.db.in_transaction)

    def test_operational_projection_does_not_copy_unknown_review_labels(self):
        from bs_skye_workbench.generation_plan import operational_readiness
        observed={"definitions":{"SUCCEEDED":1},"sql":{"UNSUPPORTED":1},"blocks":2,
                  "observed_pairs":0,"observed_shape_reviews":{"private-unexpected-label":2}}
        data=operational_readiness(observed,None,(0,0))
        self.assertNotIn("private-unexpected-label",json.dumps(data))
        self.assertEqual(data["evidence"]["E07"]["recorded_review_counts"]["OTHER_RECORDED_STATES"],2)
        self.assertEqual(data["flow"]["history"],"NO_RECORDS")
        self.assertEqual(data["flow"]["verification"],"NOT_PROVEN")

    def test_review_queue_is_bound_to_complete_plan_and_read_only(self):
        with lab.laboratory() as (svc,load,expected):
            before=svc.db.total_changes
            data=query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            queue=data["review_queue"]
            self.assertEqual(queue["plan_sha256"],data["plan_sha256"])
            self.assertEqual(queue["status"],"NOT_APPROVED")
            self.assertEqual(len(queue["rows"]),6)
            self.assertEqual(sum(r["review_action"]=="REVIEW_ALERT" for r in queue["rows"]),2)
            self.assertEqual(sum(r["review_action"]=="REVIEW_SIMULATION" for r in queue["rows"]),1)
            self.assertEqual(sum(r["review_action"]=="REVIEW_KEEP" for r in queue["rows"]),3)
            for row in queue["rows"]:
                view=query(svc.ops,svc.catalog,svc,{"view":"construction_preview","mode":"CORRELATION",
                           "id":load,"script":row["item"],"line":row["value_line"] or row["line"]})
                block=next(x for x in view["blocks"] if x["ordinal"]==row["ordinal"])
                self.assertEqual(block["reason"],row["reason"])
                self.assertEqual(view["generation"],"BLOCKED")
            self.assertEqual(svc.db.total_changes,before)
            with patch("bs_skye_workbench.generation_plan.review_scope",return_value={"inventory":"INVALID"}):
                invalid=query(svc.ops,svc.catalog,svc,{"view":"construction_plan","mode":"CORRELATION","id":load})
            self.assertNotIn("review_queue",invalid)

    def test_qualification_observations_uses_existing_queries_without_source_reads(self):
        with lab.laboratory() as (svc,load,expected):
            before=svc.db.total_changes
            with patch.object(svc,"_retained_bytes",side_effect=AssertionError("must not read")):
                data=query(svc.ops,svc.catalog,svc,{"view":"qualification_observations","mode":"CORRELATION","id":load})
            self.assertEqual(data["generation"],"BLOCKED")
            self.assertEqual(data["E07"]["status"],"NOT_PROVEN")
            self.assertEqual(data["E07"]["confirmed_candidates"],0)
            e=data["E08"]
            self.assertEqual(e["status"],"INDETERMINATE")
            self.assertEqual(e["retained_bytes_verified"],"NOT_CHECKED")
            self.assertEqual(e["retained_metadata_available"],8)
            self.assertEqual(e["definition_attempts"],6)
            for key in ("sql_to_definition","definition_to_sql"):
                direction=e[key]
                self.assertEqual(direction["status"],"QUERY_EXHAUSTED")
                self.assertEqual(direction["observed"],direction["recorded"])
                self.assertEqual(direction["observed"],sum(direction["counts"].values()))
            self.assertEqual(e["sql_to_definition"]["observed"],svc.summary(load)["blocks"])
            self.assertEqual(e["definition_to_sql"]["observed"],6)
            self.assertEqual(svc.db.total_changes,before)
            self.assertFalse(svc.db.in_transaction)
            serialized=json.dumps(data)
            for name in expected:
                self.assertNotIn(name,serialized)
            with self.assertRaises(ValueError):
                query(svc.ops,svc.catalog,svc,{"view":"qualification_observations","mode":"CATALOG","id":load})

    def test_qualification_census_limit_and_inconsistent_rows(self):
        from bs_skye_workbench.qualification_observations import bounded_census
        def fetch(**kw):
            rows=[(i,"private name",None,None,"PAIR") for i in range(1,5)]
            return [r for r in rows if r[0]>kw["after"]][:kw["limit"]]
        for cap,status,observed in ((2,"LIMIT_REACHED",2),(4,"QUERY_EXHAUSTED",4),(5,"QUERY_EXHAUSTED",4)):
            result=bounded_census(fetch,("PAIR",),4,cap=cap)
            self.assertEqual(result["status"],status)
            self.assertEqual(result["observed"],observed)
            self.assertEqual(result["counts"]["PAIR"],observed)
            self.assertNotIn("private name",json.dumps(result))
        self.assertEqual(bounded_census(fetch,("PAIR",),5,cap=5)["status"],"ROW_COUNT_MISMATCH")
        bad=bounded_census(lambda **kw:[(1,None,None,None,"unknown"),(1,None,None,None,"unknown")],("PAIR",),2)
        self.assertEqual(bad["status"],"QUERY_INCONSISTENT")
        self.assertIsNone(bad["counts"])
        unknown=bounded_census(lambda **kw:[(1,None,None,None,"private label")],("PAIR",),1)
        self.assertEqual(unknown["counts"]["OTHER_OBSERVED_STATE"],1)
        self.assertNotIn("private label",json.dumps(unknown))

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
