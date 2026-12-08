"""Internal conditional generation orchestration; no HTTP/CLI entry point.

Trust boundary: a server-composed authority must independently verify authorized
E07 and E08 evidence. The released workflow composes the local dossier verifier.
A record or digest alone is not evidence. Never adapt browser flags or the
synthetic lab into this authority. Same-SID arbitrary code is outside the threat
model. The caller must hold the exclusive workspace and private publication
journal handles throughout each action.
"""
from dataclasses import dataclass
import json
import re
from typing import Protocol

from .generation_plan import FrozenPlan, RULE, canonical, digest, freeze_plan
from .generation_bundle import (QUALIFIED_KIND, _required_decisions, _review,
    _build_members, _verify_zip, encode_zip, controlled_decision_codes, require)
from .publication import Publication, hash_ok
from .timekeeping import format_utc

KEEP_REASONS = frozenset(("DEFAULT_ABSENT_IGNORED", "DEFAULT_EMPTY_IGNORED",
                         "SQL_VALUE_NOT_EMPTY_LITERAL", "POSSIBLE_SKYE_EXPRESSION"))


@dataclass(frozen=True, slots=True)
class VerifiedEvidence:
    """Result of an independent trusted verifier, not a self-attestation."""
    rule: str
    app_version: str
    plan_sha256: str
    scope_sha256: str
    e07_sha256: str
    e08_sha256: str
    verifier: str
    verified_utc: str
    preserve_only: tuple[int, ...] = ()


class QualificationAuthority(Protocol):
    def verify(self, plan: FrozenPlan, *, scope_sha256: str,
               app_version: str) -> VerifiedEvidence | None:
        """Verify actual authorized E07 case and E08 complete approved scope.

        Return None if unavailable, stale, revoked, ambiguous or not proven.
        Return stable evidence identity and timestamp on revalidation. The
        approved scope must be independently evidenced, not merely calculated
        from this plan. E07 must be valid for the rule and version.
        """


def scope_digest(plan):
    doc = json.loads(plan.document)
    scripts = [{key: row[key] for key in
                ("order", "occurrence", "original_sha256", "original_size")}
               for row in doc["scripts"]]
    return digest(canonical({"context": doc["context"], "lot": doc["lot"],
                             "definitions": doc["definitions"], "scripts": scripts}))


def require_local_preflight(plan, *, preserve_only=()):
    """Necessary conditions, never sufficient for E07 or E08."""
    doc = json.loads(plan.document)
    require(doc["rule"] == RULE and doc["generation"] == "BLOCKED"
            and doc["coverage"] == "INDETERMINATE", "GEN_PLAN_SCOPE")
    require(bool(doc["definitions"]) and bool(doc["scripts"]), "GEN_SCOPE_EMPTY")
    require(doc["readiness"]["recorded_blocks"] ==
            sum(len(s["blocks"]) for s in doc["scripts"]), "GEN_BLOCK_INVENTORY")
    require(type(preserve_only) is tuple and all(type(x) is int for x in preserve_only)
            and tuple(sorted(set(preserve_only))) == preserve_only, "GEN_PRESERVE_SCOPE")
    limited = []
    for script in doc["scripts"]:
        counts = script["original_counts"]
        if script["source_replay"] == "REPLAY_MATCH_LIMITED" and script["order"] in preserve_only:
            require(counts is not None and counts["unknown"] == counts["commented"] == 0
                    and not script["blocks"] and not script["edits"] and script["changes"] == 0
                    and script["original_sha256"] == script["result_sha256"]
                    and script["original_size"] == script["result_size"], "GEN_REPLAY_INCOMPLETE")
            limited.append(script["order"])
            continue
        require(script["source_replay"] == "REPLAY_MATCH_OBSERVED"
                and counts is not None and counts["unknown"] == 0
                and counts["commented"] == len(script["blocks"]), "GEN_REPLAY_INCOMPLETE")
        for block in script["blocks"]:
            require((block["state"] == "SIMULATED" and block["reason"] == "STRUCTURAL_ONLY")
                    or (block["state"] == "UNCHANGED" and block["reason"] in KEEP_REASONS),
                    "GEN_UNRESOLVED_BLOCK")
    require(tuple(limited) == preserve_only, "GEN_PRESERVE_SCOPE")


@dataclass(frozen=True, slots=True)
class ReviewIntent:
    load: int
    operation_id: str
    plan_sha256: str
    script_orders: tuple[int, ...]
    block_decisions: str


@dataclass(frozen=True, slots=True)
class _Prepared:
    plan: FrozenPlan
    reviewed: object
    intent: bytes

    @property
    def fingerprint(self):
        return digest(self.intent)


def _prepare(service, request, authority):
    require(authority is not None, "GEN_QUALIFICATION_REQUIRED")
    require(type(request) is ReviewIntent and type(request.load) is int
            and 0 < request.load < 2**63 and type(request.operation_id) is str
            and re.fullmatch(r"[0-9a-f]{32}", request.operation_id) is not None
            and hash_ok(request.plan_sha256), "GEN_REQUEST")
    ops = service.ops
    require(type(ops._app_version) is str and re.fullmatch(r"[0-9a-f]{40}", ops._app_version)
            is not None, "GEN_VERSION_UNPINNED")
    require(service.db.execute("SELECT mode FROM loads WHERE id=?",
                              (request.load,)).fetchone() == ("CORRELATION",), "GEN_LOAD")
    _, plan = freeze_plan(service, request.load)
    require(plan is not None and plan.fingerprint == request.plan_sha256, "GEN_PLAN_STALE")
    doc = json.loads(plan.document)
    require(type(request.script_orders) is tuple
            and all(type(i) is int for i in request.script_orders)
            and request.script_orders == tuple(range(1, len(doc["scripts"])+1))
            and type(request.block_decisions) is str
            and request.block_decisions == controlled_decision_codes(plan), "GEN_REVIEW_INCOMPLETE")
    scope = scope_digest(plan)
    evidence = authority.verify(plan, scope_sha256=scope, app_version=ops._app_version)
    require(type(evidence) is VerifiedEvidence and evidence.rule == RULE
            and evidence.app_version == ops._app_version
            and evidence.plan_sha256 == plan.fingerprint and evidence.scope_sha256 == scope
            and hash_ok(evidence.e07_sha256) and hash_ok(evidence.e08_sha256)
            and type(evidence.verifier) is str and 0 < len(evidence.verifier) <= 1024
            and bool(evidence.verifier.strip()), "GEN_QUALIFICATION_REQUIRED")
    require_local_preflight(plan, preserve_only=evidence.preserve_only)
    try:
        format_utc(evidence.verified_utc)
    except (ValueError, TypeError, OverflowError):
        require(False, "GEN_QUALIFICATION_REQUIRED")
    reviewed = _review(plan, _required_decisions(plan, QUALIFIED_KIND), QUALIFIED_KIND)
    intent = canonical({"kind": QUALIFIED_KIND, "load": request.load,
                        "operation_id": request.operation_id, "plan_sha256": plan.fingerprint,
                        "review_sha256": reviewed.fingerprint, "actor": ops._actor,
                        "app_version": ops._app_version, "scope_sha256": scope,
                        "evidence": {"rule": evidence.rule, "verifier": evidence.verifier,
                                     "verified_utc": evidence.verified_utc,
                                     "e07_sha256": evidence.e07_sha256, "e08_sha256": evidence.e08_sha256,
                                     "preserve_only": evidence.preserve_only}})
    return _Prepared(plan, reviewed, intent)


def approval_challenge(service, request, *, authority=None):
    """No write. The operator must explicitly approve this exact intent."""
    return _prepare(service, request, authority).fingerprint


def approve(service, request, *, explicit_sha256, store, authority=None):
    prepared = _prepare(service, request, authority)
    require(type(store) is Publication and explicit_sha256 == prepared.fingerprint,
            "GEN_APPROVAL_MISMATCH")
    store.approve(plan_hash=prepared.fingerprint, explicit_hash=explicit_sha256,
                  actor=service.ops._actor)
    return {"status": "APPROVED", "intent_sha256": prepared.fingerprint}


def _check_journal(store, prepared, actor, state):
    require(type(store) is Publication, "GEN_JOURNAL")
    row = store.row()
    require(row is not None and row[0] == prepared.fingerprint
            and row[3] == actor and row[4] == state, "GEN_APPROVAL_STALE")
    times = store.db.execute("SELECT utc FROM publication_events WHERE code='APPROVED'").fetchall()
    require(len(times) == 1, "GEN_JOURNAL_APPROVAL")
    return times[0][0]


def _package(prepared, actor, approved_utc):
    qualification = json.loads(prepared.intent)
    audit = {"kind": QUALIFIED_KIND, "intent_sha256": prepared.fingerprint,
             "operation_id": qualification["operation_id"], "load": qualification["load"],
             "actor": actor, "approved_utc": approved_utc, "stage": "PRE_PUBLICATION"}
    members = _build_members(prepared.plan, prepared.plan, prepared.reviewed,
                             kind=QUALIFIED_KIND, review_sha256=prepared.reviewed.fingerprint,
                             actor=actor, checked_utc=approved_utc, audit=audit,
                             qualification=qualification)
    raw = encode_zip(members)
    _verify_zip(raw, members, prepared.plan, QUALIFIED_KIND,
                context=(actor, approved_utc, canonical(audit)), qualification=qualification)
    return raw, members


def publish(service, request, *, store, authority=None):
    """Revalidate authority, plan and approval before any publication intent."""
    prepared = _prepare(service, request, authority)
    actor = service.ops._actor
    approved_utc = _check_journal(store, prepared, actor, "APPROVED")
    raw, members = _package(prepared, actor, approved_utc)
    committed = store.publish(raw, plan_hash=prepared.fingerprint,
                              approved_hash=prepared.fingerprint, actor=actor)
    require(committed == raw, "GEN_COMMITTED_BYTES")
    manifest = json.loads(members["manifest.json"])
    return {"status": "COMMITTED", "intent_sha256": prepared.fingerprint,
            "package_sha256": digest(committed), "scripts": manifest["scripts_count"],
            "changed_scripts": manifest["changed_scripts"],
            "preserved_scripts": manifest["unchanged_scripts"]}


def revoke(service, *, store, explicit_sha256):
    """Revoke the selected journal's exact approval even if evidence is stale.

    The trusted caller must resolve the journal from the selected operation,
    never an arbitrary user-supplied path. No regeneration or deletion.
    """
    require(type(store) is Publication and hash_ok(explicit_sha256), "GEN_JOURNAL")
    row = store.row()
    require(row is not None and row[0] == explicit_sha256
            and row[3] == service.ops._actor and row[4] == "APPROVED", "GEN_APPROVAL_STALE")
    store.revoke()
    return {"status": "ABORTED"}


def verify_committed(service, request, *, store, authority=None):
    """Verify recovered committed bytes against the independent reconstructed intent.

    Does not grant new approval, republish, or change the analysis history.
    A now-stale authority/plan cannot be presented as currently verified.
    """
    prepared = _prepare(service, request, authority)
    actor = service.ops._actor
    approved_utc = _check_journal(store, prepared, actor, "COMMITTED")
    raw, _ = _package(prepared, actor, approved_utc)
    require(store.read_committed() == raw, "GEN_COMMITTED_BYTES")
    return {"status": "COMMITTED_VERIFIED", "package_sha256": digest(raw)}
