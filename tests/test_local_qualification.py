"""Independent expected inventories built from fixed synthetic source inputs.

No runtime evidence adapter is mocked; no real source or external system.
"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import unittest
from unittest.mock import patch

from test_generation_lab import lab
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import BRICK
from bs_skye_workbench.generation_plan import freeze_plan, digest
from bs_skye_workbench.generation_bundle import controlled_decision_codes
from bs_skye_workbench.local_qualification import EVIDENCE_KIND, LocalEvidenceAuthority, parse_evidence
from bs_skye_workbench.qualified_generation import ReviewIntent, approval_challenge

VERSION = "c"*40
UTC = "2026-12-08T00:00:00Z"


def pair(i):
    return (f"{i:08x}-aaaa-4aaa-8aaa-aaaaaaaaaaaa",f"{i:08x}-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def dossier(data,definitions,scripts,load,case_load):
    # Counts, root/attribute identities and case value come from fixture design,
    # not from the workbench's frozen plan, correlation DB or preview.
    ids = [int(name.split("-")[1].split(".")[0]) for name in definitions]
    mapped = {int(name.split("-")[1].split(".")[0]) for name in scripts if name.startswith("script-")}
    fields = [[*pair(i),"MAPPED" if i in mapped else "OUTSIDE_MIGRATION"] for i in ids]
    inventory = [[digest(data[n]),1,0,"REVIEW"] if n.startswith("script-")
                 else [digest(data[n]),0,int(n=="active.sql"),"PRESERVE_ONLY"] for n in scripts]
    return {"kind":EVIDENCE_KIND,
            "e07":{"reference":"synthetic independently specified case","load":case_load,
                   "definition_sha256":digest(data["definition-01.zip"]),
                   "script_sha256":digest(data["script-01.sql"]),
                   "root":pair(1)[0],"attribute":pair(1)[1],"brick":BRICK,"text_id":"A",
                   "default_sha256":digest(b"  ")},
            "e08":{"reference":"synthetic independently specified migration inventory",
                   "context":["DEV","UAT"],"definitions":[digest(data[n]) for n in definitions],
                   "scripts":inventory,"attributes":fields}}


@contextmanager
def evidence_fixture(*, scenario="mixed"):
    data,definitions,scripts,expected = lab.fixture_inputs()
    other_data,other_defs,other_scripts,other_expected = lab.fixture_inputs("unchanged")
    all_data = {**data,**other_data}
    with patch.object(lab,"fixture_inputs",return_value=(all_data,definitions,scripts,expected)):
        with lab.laboratory() as (svc,case_load,_):
            svc.ops._app_version = VERSION
            load = case_load
            if scenario == "zero":
                definitions,scripts,expected = other_defs,other_scripts,other_expected
            elif scenario == "excluded":
                definitions,scripts = definitions[:2],scripts[:1]
                expected = {n:expected[n] for n in scripts}
            if scenario != "mixed":
                base=Path.cwd().resolve()
                result=svc.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),
                                  [base/n for n in definitions],[base/n for n in scripts])
                if result.failed or result.cancelled:
                    raise AssertionError("Synthetic ingestion")
                load=result.load_id
            _,plan=freeze_plan(svc,load)
            evidence=dossier(all_data,definitions,scripts,load,case_load)
            req=ReviewIntent(load,"d"*32,plan.fingerprint,tuple(range(1,len(scripts)+1)),controlled_decision_codes(plan))
            yield svc,req,evidence,expected


class LocalQualificationTests(unittest.TestCase):
    def challenge(self,svc,req,doc):
        return approval_challenge(svc,req,authority=LocalEvidenceAuthority(svc,doc,UTC))

    def test_mixed_zero_and_explicit_exclusion(self):
        for scenario in ("mixed","zero","excluded"):
            with self.subTest(scenario=scenario), evidence_fixture(scenario=scenario) as (svc,req,doc,_):
                self.assertEqual(len(self.challenge(svc,req,doc)),64)
                _,plan=freeze_plan(svc,req.load)
                self.assertEqual(sum(s["changes"] for s in json.loads(plan.document)["scripts"]),
                                 {"mixed":3,"zero":0,"excluded":1}[scenario])

    def test_incomplete_scope_or_case_refused(self):
        with evidence_fixture() as (svc,req,doc,_):
            changes = (
                ("E08_SCOPE_MISMATCH",lambda d:d["e08"]["definitions"].reverse()),
                ("E08_SCRIPT_INVENTORY_MISMATCH",lambda d:d["e08"]["scripts"].pop()),
                ("E08_SCRIPT_INVENTORY_MISMATCH",lambda d:d["e08"]["scripts"][-1].__setitem__(3,"REVIEW")),
                ("E08_ATTRIBUTE_INVENTORY_MISMATCH",lambda d:d["e08"]["attributes"].pop()),
                ("E08_ATTRIBUTE_INVENTORY_MISMATCH",lambda d:d["e08"]["attributes"][0].__setitem__(2,"OUTSIDE_MIGRATION")),
                ("E08_DUPLICATE_ATTRIBUTE",lambda d:d["e08"]["attributes"].append(d["e08"]["attributes"][0])),
                ("E07_DEFAULT_MISMATCH",lambda d:d["e07"].__setitem__("default_sha256","0"*64)),
                ("E07_DEFINITION_MISMATCH",lambda d:d["e07"].__setitem__("definition_sha256","0"*64)),
                ("E07_CASE_NOT_POSITIVE",lambda d:d["e07"].__setitem__("text_id","wrong")),
            )
            for code,change in changes:
                with self.subTest(code=code):
                    bad=deepcopy(doc)
                    change(bad)
                    with self.assertRaisesRegex(IntegrityError,code):
                        self.challenge(svc,req,bad)

    def test_bounded_strict_evidence(self):
        with self.assertRaisesRegex(IntegrityError,"EVIDENCE_DUPLICATE_KEY"):
            parse_evidence('{"kind":"one","kind":"two"}')
        with self.assertRaisesRegex(IntegrityError,"EVIDENCE_FORMAT"):
            parse_evidence('{"approved":true}')
        with self.assertRaisesRegex(IntegrityError,"EVIDENCE_SIZE"):
            parse_evidence("x"*(512*1024+1))


    def test_local_preflight_is_not_qualification(self):
        from bs_skye_workbench.local_qualification import local_readiness
        with evidence_fixture() as (svc,req,doc,_):
            _,plan=freeze_plan(svc,req.load)
            result=local_readiness(svc,plan)
            self.assertEqual(result["status"],"AWAITING_EVIDENCE")
            self.assertEqual(result["external_evidence"],"REQUIRED")
            self.assertNotIn("plan_sha256",result)
            self.assertEqual(local_readiness(svc,None)["status"],"PLAN_UNAVAILABLE")

    def test_missing_exact_attribute_is_reported_not_approved(self):
        from bs_skye_workbench.local_qualification import local_readiness
        from bs_skye_workbench.reporting import report_rows
        data,definitions,scripts,expected=lab.fixture_inputs()
        data["script-01.sql"]=data["script-01.sql"].replace(pair(1)[1].encode(),pair(99)[1].encode())
        with patch.object(lab,"fixture_inputs",return_value=(data,definitions,scripts,expected)):
            with lab.laboratory() as (svc,load,_):
                _,plan=freeze_plan(svc,load)
                self.assertIsNotNone(plan)
                result=local_readiness(svc,plan)
                self.assertEqual(result["status"],"LOCAL_BLOCKED")
                self.assertEqual(result["code"],"GEN_UNRESOLVED_BLOCK")
                rows=dict(report_rows(svc.summary(load),generation_available=True))
                self.assertEqual(rows["Motivo registrado — Atributo ausente ou ambíguo [ATTRIBUTE_MISSING_OR_AMBIGUOUS]"],1)
                self.assertIn("CONDICIONADA",rows["Geração .sql"])
