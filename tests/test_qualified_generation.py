"""Only fixed synthetic sources and a test-only authority/temporary journal."""
from contextlib import contextmanager
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import io

from test_generation_lab import lab
from test_publication import open_core
from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.generation_plan import freeze_plan, RULE
from bs_skye_workbench.generation_bundle import controlled_decision_codes, QUALIFIED_KIND
from bs_skye_workbench.qualified_generation import (
    VerifiedEvidence, ReviewIntent, approval_challenge, approve, publish,
    revoke, verify_committed)


class SyntheticAuthority:
    """Not an operational verifier; deliberately absent from shipped code."""
    def __init__(self):
        self.available = True
        self.proof = "a"*64

    def verify(self, plan, *, scope_sha256, app_version):
        if not self.available:
            return None
        return VerifiedEvidence(RULE, app_version, plan.fingerprint, scope_sha256,
                                self.proof, "b"*64, "fixture-only", "2026-12-08T00:00:00Z")


@contextmanager
def fixture(zero=False):
    data, definitions, scripts, expected = lab.fixture_inputs()
    indices = [2, 3] if zero else [0, 2, 3]
    definitions = [definitions[i] for i in indices]
    scripts = [scripts[i] for i in indices]
    with patch.object(lab, "fixture_inputs", return_value=(data, definitions, scripts,
                      {name: expected[name] for name in scripts})):
        with lab.laboratory() as (svc, load, expected):
            svc.ops._app_version = "c"*40
            _, plan = freeze_plan(svc, load)
            request = ReviewIntent(load, "d"*32, plan.fingerprint,
                                   tuple(range(1, len(scripts)+1)), controlled_decision_codes(plan))
            yield svc, request, expected


class QualifiedGenerationTests(unittest.TestCase):
    def test_no_authority_no_approval_even_with_complete_preview(self):
        with fixture() as (svc, req, _), tempfile.TemporaryDirectory() as tmp:
            with open_core(Path(tmp)/"op") as store:
                with self.assertRaisesRegex(IntegrityError, "GEN_QUALIFICATION_REQUIRED"):
                    approve(svc, req, explicit_sha256="a"*64, store=store)
                self.assertIsNone(store.row())
                authority = SyntheticAuthority()
                authority.available = False
                with self.assertRaisesRegex(IntegrityError, "GEN_QUALIFICATION_REQUIRED"):
                    approval_challenge(svc, req, authority=authority)
                self.assertIsNone(store.row())

    def test_review_staleness_approval_and_revocation(self):
        with fixture() as (svc, req, _), tempfile.TemporaryDirectory() as tmp:
            authority = SyntheticAuthority()
            path = Path(tmp)/"op"
            pin = approval_challenge(svc, req, authority=authority)
            with self.assertRaisesRegex(IntegrityError, "GEN_REVIEW_INCOMPLETE"):
                approval_challenge(svc, replace(req, block_decisions=""), authority=authority)
            with self.assertRaisesRegex(IntegrityError, "GEN_PLAN_STALE"):
                approval_challenge(svc, replace(req, plan_sha256="0"*64), authority=authority)
            with open_core(path) as store:
                with self.assertRaisesRegex(IntegrityError, "GEN_APPROVAL_MISMATCH"):
                    approve(svc, req, explicit_sha256="0"*64, store=store, authority=authority)
                self.assertIsNone(store.row())
                approve(svc, req, explicit_sha256=pin, store=store, authority=authority)
            with open_core(path) as store:
                authority.proof = "e"*64
                with self.assertRaisesRegex(IntegrityError, "GEN_APPROVAL_STALE"):
                    publish(svc, req, store=store, authority=authority)
                self.assertEqual(store.row()[4], "APPROVED")
                revoke(svc, store=store, explicit_sha256=pin)
                self.assertEqual(store.row()[4], "ABORTED")
                self.assertFalse((path/"package.zip").exists())

    def test_limited_replay_never_qualifies(self):
        with lab.laboratory() as (svc, load, _):
            svc.ops._app_version = "c"*40
            _, plan = freeze_plan(svc, load)
            doc = json.loads(plan.document)
            req = ReviewIntent(load, "d"*32, plan.fingerprint,
                               tuple(range(1, len(doc["scripts"])+1)), controlled_decision_codes(plan))
            with self.assertRaisesRegex(IntegrityError, "GEN_REPLAY_INCOMPLETE"):
                approval_challenge(svc, req, authority=SyntheticAuthority())

    @unittest.skipUnless(os.name == "nt", "Windows no-replace publication")
    def test_mixed_and_zero_complete_bundle_after_explicit_approval(self):
        for zero in (False, True):
            with self.subTest(zero=zero), fixture(zero) as (svc, req, expected), tempfile.TemporaryDirectory() as tmp:
                authority = SyntheticAuthority()
                path = Path(tmp)/"op"
                before = svc.db.execute("SELECT content_sha256,payload FROM retained_sql_sources ORDER BY content_sha256").fetchall()
                with open_core(path) as store:
                    pin = approval_challenge(svc, req, authority=authority)
                    approve(svc, req, explicit_sha256=pin, store=store, authority=authority)
                with open_core(path) as store:
                    result = publish(svc, req, store=store, authority=authority)
                    self.assertEqual(result["changed_scripts"], 0 if zero else 1)
                    with zipfile.ZipFile(io.BytesIO(store.read_committed())) as z:
                        manifest = json.loads(z.read("manifest.json"))
                        self.assertEqual(manifest["kind"], QUALIFIED_KIND)
                        self.assertEqual(manifest["approval"]["intent_sha256"], pin)
                        self.assertEqual([z.read(s["member"]) for s in manifest["scripts"]], list(expected.values()))
                    self.assertEqual(svc.db.execute("SELECT content_sha256,payload FROM retained_sql_sources ORDER BY content_sha256").fetchall(), before)
                with open_core(path) as store:
                    self.assertEqual(verify_committed(svc, req, store=store, authority=authority)["package_sha256"], result["package_sha256"])
                    with self.assertRaisesRegex(IntegrityError, "GEN_APPROVAL_STALE"):
                        publish(svc, req, store=store, authority=authority)
