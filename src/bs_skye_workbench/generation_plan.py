"""Immutable candidate construction plan; never qualifies or exports real SQL."""
from dataclasses import dataclass
from hashlib import sha256
import json

from .byte_verification import CandidateBytes, ExpectedSource, IntegrityError, verify_complete_batch
from .construction_preview import preview_batch
from .correlation import retained_inventory
from .review_plan import review_scope
from .sql_static import _decode, SqlUnsupported
from .sql_viewer import _scan

RULE = "OP6_STATIC_V1"


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(raw):
    return sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class FrozenPlan:
    document: bytes
    expected: tuple[ExpectedSource, ...]
    candidates: tuple[CandidateBytes, ...]

    @property
    def fingerprint(self):
        return digest(self.document)


def _original_counts(raw):
    text, encoding, bom = _decode(raw)
    try:
        _, blocks = _scan(text, encoding, bom, raw)
    except SqlUnsupported:
        return None
    return {key: sum(b["kind"] == kind for b in blocks)
            for key, kind in (("commented", "COMMENTED"), ("active", "ACTIVE"), ("unknown", "UNKNOWN"))}


def freeze_plan(service, load):
    """Snapshot candidate bytes and decisions in one read transaction.

    A complete byte inventory is not semantic coverage. No external proof
    or approval is accepted here. The UI gets only a summary and fingerprint.
    """
    db = service.db
    owns = not db.in_transaction
    if owns:
        db.execute("BEGIN")
    try:
        scope = review_scope(db, load)
        context, inventory = retained_inventory(db, load)
        if scope["inventory"] != "OBSERVED":
            return {"status": "PLAN_SCOPE_INVALID", "generation": "BLOCKED", "coverage": "INDETERMINATE"}, None
        expected = []
        candidates = []
        reports = []
        def capture(occurrence, original, revised, edits, report):
            expected.append(ExpectedSource(occurrence, digest(original), len(original), edits))
            candidates.append(CandidateBytes(occurrence, original, revised))
            reports.append(report)
        batch = preview_batch(service, load, capture=capture)
        batch["plan_status"] = "PLAN_UNAVAILABLE"
        if not batch.get("all_sources_previewed"):
            return batch, None
        # Match the independent ordered inventory, not the callback's ordering.
        if [(x.occurrence,x.sha256,x.size) for x in expected] != [(r[3],r[4],r[5]) for r in inventory]:
            return batch, None
        receipts = verify_complete_batch(tuple(expected), candidates)
        definitions = []
        for row in scope["definitions"]:
            order, occurrence, name, state = row[:4]
            if state != "SUCCEEDED":
                return batch, None
            found = db.execute("SELECT content_sha256 FROM load_artifacts WHERE id=? AND kind='DEFINITION_ZIP'", (occurrence,)).fetchone()
            snapshots = db.execute("""SELECT s.id,s.root_uuid,s.identity_state FROM snapshots s
                JOIN catalog_items c ON c.id=s.item_id WHERE c.artifact_id=? ORDER BY s.id""", (occurrence,)).fetchall()
            if found is None or not snapshots:
                return batch, None
            definitions.append({"order":order,"occurrence":occurrence,"sha256":found[0],"snapshots":snapshots})
        scripts = []
        for order,(row, source, candidate, (_, receipt), report) in enumerate(zip(inventory,expected,candidates,receipts,reports,strict=True),1):
            counts = _original_counts(candidate.original)
            changes = report["totals"]["simulated"]
            if len(source.edits) != changes*3:
                raise IntegrityError("PLAN_EDIT_COUNT")
            if counts is not None and counts["commented"] < changes:
                raise IntegrityError("PLAN_COUNT_MISMATCH")
            script = {"order":order,"item":row[0],"occurrence":source.occurrence,"name":row[1],
                      "original_sha256":receipt.original_sha256,"result_sha256":receipt.revised_sha256,
                      "original_size":receipt.original_size,"result_size":receipt.revised_size,
                      "changes":changes,"original_counts":counts,
                      "commented_maintained": None if counts is None else counts["commented"]-changes,
                      "review_alert_changes":sum(b["state"]=="SIMULATED" and bool(b.get("lexical_review") or b["alerts"]) for b in report["blocks"]),
                      "blocks":report["blocks"],
                      "edits":[{"start":e.start,"end":e.end,"before_sha256":digest(e.before),"after_sha256":digest(e.after),
                                "after_size":len(e.after)} for e in source.edits]}
            scripts.append(script)
        document = canonical({"rule":RULE,"generation":"BLOCKED","coverage":"INDETERMINATE",
                              "load":load,"context":context,"lot":scope["lot"],"definitions":definitions,"scripts":scripts})
        plan = FrozenPlan(document,tuple(expected),tuple(candidates))
        batch.update(plan_status="FROZEN_CANDIDATE_ONLY",plan_sha256=plan.fingerprint,
                     plan_rule=RULE,qualification="E07_E08_REQUIRED",
                     construction_counts=[{"order":s["order"],"original":s["original_counts"],
                         "simulated":s["changes"],"commented_maintained":s["commented_maintained"],
                         "with_review_alert":s["review_alert_changes"]} for s in scripts])
        return batch, plan
    finally:
        if owns:
            db.rollback()


def plan_summary(service, load):
    summary, _ = freeze_plan(service, load)
    return summary
