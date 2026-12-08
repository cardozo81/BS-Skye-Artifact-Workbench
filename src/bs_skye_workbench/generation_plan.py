"""Immutable candidate construction plan; never qualifies or exports real SQL."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json

from .byte_verification import CandidateBytes, ExpectedSource, IntegrityError, verify_complete_batch
from .construction_preview import preview_batch, DIVERGENCE
from .correlation import retained_inventory
from .review_plan import review_scope
from .sql_static import _decode, SqlUnsupported
from .sql_viewer import _scan

RULE = "OP19_STATIC_V3"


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
                      "changes":changes,"original_counts":counts,"source_replay":report["source_replay"],
                      "commented_maintained": None if counts is None else counts["commented"]-changes,
                      "review_alert_changes":sum(b["state"]=="SIMULATED" and bool(b.get("lexical_review") or b["alerts"]) for b in report["blocks"]),
                      "blocks":report["blocks"],
                      "edits":[{"start":e.start,"end":e.end,"before_sha256":digest(e.before),"after_sha256":digest(e.after),
                                "after_size":len(e.after)} for e in source.edits]}
            scripts.append(script)
        reasons = Counter(b["reason"] for s in scripts for b in s["blocks"])
        observed = service.summary(load)
        readiness = {"byte_inventory":"PASS","semantic_identity":"UNCONFIRMED",
                     "coverage":"INDETERMINATE","approval":"NOT_AVAILABLE",
                     "publication":"BLOCKED","confirmed_candidates":observed["confirmed_candidates"],
                     "recorded_blocks":observed["blocks"],"simulated":sum(s["changes"] for s in scripts),
                     "legitimate_ignored":reasons["DEFAULT_ABSENT_IGNORED"]+reasons["DEFAULT_EMPTY_IGNORED"],
                     "existing_value_protected":reasons["SQL_VALUE_NOT_EMPTY_LITERAL"],
                     "expression_review":reasons["POSSIBLE_SKYE_EXPRESSION"],
                     "unresolved_or_other":sum(n for k,n in reasons.items() if k not in
                         ("STRUCTURAL_ONLY","DEFAULT_ABSENT_IGNORED","DEFAULT_EMPTY_IGNORED",
                          "SQL_VALUE_NOT_EMPTY_LITERAL","POSSIBLE_SKYE_EXPRESSION")),
                     "reason_counts":dict(reasons)}
        document = canonical({"rule":RULE,"readiness":readiness,"generation":"BLOCKED","coverage":"INDETERMINATE",
                              "load":load,"context":context,"lot":scope["lot"],"definitions":definitions,"scripts":scripts})
        plan = FrozenPlan(document,tuple(expected),tuple(candidates))
        batch.update(plan_status="FROZEN_CANDIDATE_ONLY",plan_sha256=plan.fingerprint,
                     plan_rule=RULE,qualification="E07_E08_REQUIRED",readiness=readiness,
                     review_requirements={"simulated_without_alert":sum(s["changes"]-s["review_alert_changes"] for s in scripts),
                         "simulated_with_alert":sum(s["review_alert_changes"] for s in scripts),
                         "maintained_observed":sum(b["state"]=="UNCHANGED" for s in scripts for b in s["blocks"]),
                         "human_review_completed":0,"approval":"NOT_AVAILABLE"},
                     construction_counts=[{"order":s["order"],"original":s["original_counts"],
                         "simulated":s["changes"],"commented_maintained":s["commented_maintained"],
                         "with_review_alert":s["review_alert_changes"]} for s in scripts])
        return batch, plan
    finally:
        if owns:
            db.rollback()


def operational_readiness(observed, frozen, history):
    """Sanitized, non-authorizing projection of observations in one snapshot.

    Never accept qualification or approval from callers, infer coverage
    from successful replay, or expose raw source fields in this projection.
    """
    reviews = observed["observed_shape_reviews"]
    reasons = ("DEFINITION_NOT_OBSERVED", "DEFINITION_AMBIGUOUS",
               "DEFINITION_IDENTITY_UNCONFIRMED", "ATTRIBUTE_MISSING_OR_AMBIGUOUS",
               "BRICK_MISSING_OR_AMBIGUOUS", "BRICK_CONTEXT_MISMATCH",
               "TEXT_ID_MISMATCH", "DEFAULT_NOT_RESOLVED_NONEMPTY",
               "DEFAULT_ABSENT_IGNORED", "DEFAULT_EMPTY_IGNORED",
               "SQL_VALUE_NOT_EMPTY_LITERAL", "GENERATOR_UNCONFIRMED",
               "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED")
    counted = {code: reviews.get(code, 0) for code in reasons}
    counted["OTHER_RECORDED_STATES"] = sum(n for code, n in reviews.items()
                                          if code not in reasons)
    definitions = sum(observed["definitions"].values())
    scripts = sum(observed["sql"].values())
    complete = frozen is not None
    # Only the server-generated frozen plan is used for the static count.
    # No partial preview is presented as a completed plan.
    simulated = sum(s["changes"] for s in json.loads(frozen.document)["scripts"]) if complete else None
    return {
        "scope": "LOCAL_STATIC_OBSERVATIONS_ONLY",
        "generation": "BLOCKED",
        "flow": {
            "load": "RECORDED" if definitions and scripts else "INCOMPLETE",
            "correlation": "INDETERMINATE",
            "review": "OBSERVATIONS_ONLY",
            "plan": "FROZEN_CANDIDATE_ONLY" if complete else "NOT_AVAILABLE",
            "qualification": "E07_E08_REQUIRED",
            "approval": "NOT_AVAILABLE",
            "construction": "SIMULATION_ONLY" if complete else "NOT_COMPLETE",
            "verification": "STATIC_BYTES_PASS" if complete else "NOT_PROVEN",
            "publication": "BLOCKED",
            "history": "AVAILABLE" if history[0] or history[1] else "NO_RECORDS",
        },
        "evidence": {
            "E07": {
                "status": "NOT_PROVEN",
                "required": {key: "NOT_PROVEN" for key in (
                    "authorized_real_case", "exact_unique_root",
                    "exact_unique_attribute", "brick_context", "text_id",
                    "revision_provenance", "direct_nonempty_default",
                    "original_sql_eligible")},
                "recorded_blocks": observed["blocks"],
                "observed_pairs": observed["observed_pairs"],
                "recorded_structural_candidates": counted["STRUCTURAL_CANDIDATE_REVIEW_REQUIRED"],
                "simulated_changes_complete_plan": simulated,
                "confirmed_candidates": 0,
                "recorded_review_counts": counted,
            },
            "E08": {
                "status": "INDETERMINATE",
                "definitions_recorded": definitions,
                "definitions_succeeded": observed["definitions"].get("SUCCEEDED", 0),
                "scripts_recorded": scripts,
                "scripts_with_limited_or_unsupported_analysis": sum(
                    observed["sql"].get(state, 0) for state in ("INDETERMINATE", "UNSUPPORTED")),
                "complete_static_plan": complete,
                "bidirectional_coverage": "NOT_PROVEN",
                "approved_scope": "NOT_PROVEN",
            },
        },
        "history_counts": {"executions": history[0], "audit_events": history[1]},
    }


def review_queue(frozen):
    """Local navigation matrix from the exact frozen candidate, not decisions."""
    rows = []
    for script in json.loads(frozen.document)["scripts"]:
        for block in script["blocks"]:
            simulated = block["state"] == "SIMULATED"
            action = ("REVIEW_ALERT" if block["alerts"] or block.get("lexical_review")
                      else "REVIEW_SIMULATION") if simulated else "REVIEW_KEEP"
            rows.append({"script_order": script["order"], "item": script["item"],
                         "script_name": script["name"], "ordinal": block["ordinal"],
                         "line": block["line"], "value_line": block["value_line"],
                         "state": block["state"], "reason": block["reason"],
                         "alerts": block["alerts"], "review_action": action})
    # Local import avoids a cycle: the bundle kernel depends on FrozenPlan.
    from .generation_bundle import controlled_decision_codes
    codes = controlled_decision_codes(frozen)
    for row, code in zip(rows, codes, strict=True):
        row["decision_code"] = code
    return {"scope": "CANDIDATE_NAVIGATION_ONLY", "status": "NOT_APPROVED",
            "plan_sha256": frozen.fingerprint, "rows": rows}


def construction_outcome(frozen):
    """Observation only: zero changes is not proof of semantic coverage."""
    if frozen is None:
        return {"status": "PREVIEW_INCOMPLETE", "scripts": None,
                "changed_scripts": None, "preserved_scripts": None,
                "legitimate_no_default_blocks": None, "protected_value_blocks": None,
                "expression_review_blocks": None, "unresolved_blocks": None,
                "unknown_marker_scripts": None, "limited_replay_scripts": None,
                "review_record_divergences": None, "generation": "BLOCKED"}
    doc = json.loads(frozen.document)
    scripts = doc["scripts"]
    r = doc["readiness"]
    changed = sum(s["changes"] > 0 for s in scripts)
    unknown = sum(s["original_counts"] is None or s["original_counts"]["unknown"] > 0
                  for s in scripts)
    unresolved = r["unresolved_or_other"]
    expression = r["expression_review"]
    limited = sum(s["source_replay"] != "REPLAY_MATCH_OBSERVED" for s in scripts)
    divergent = r["reason_counts"].get(DIVERGENCE, 0)
    pending = unresolved or unknown or limited or expression or any(s["review_alert_changes"] for s in scripts)
    status = ("CHANGES_WITH_PENDING_REVIEW" if changed else "ZERO_WITH_PENDING_REVIEW"
              ) if pending else ("CHANGES_OBSERVED" if changed else "ZERO_CHANGES_OBSERVED")
    return {"status": status, "scripts": len(scripts), "changed_scripts": changed,
            "preserved_scripts": len(scripts)-changed,
            "legitimate_no_default_blocks": r["legitimate_ignored"],
            "protected_value_blocks": r["existing_value_protected"],
            "expression_review_blocks": expression, "unresolved_blocks": unresolved,
            "unknown_marker_scripts": unknown, "limited_replay_scripts": limited,
            "review_record_divergences": divergent, "generation": "BLOCKED"}


def qualification_case_preparation(frozen):
    """One local navigation target from the fresh plan; no new source reads.
    
    The sanitized summary is separate from private navigation and cannot
    authorize generation or qualify an external case.
    """
    summary = {"scope": "LOCAL_CASE_PREPARATION_ONLY",
               "E07": "NOT_PROVEN", "E08": "INDETERMINATE", "generation": "BLOCKED",
               "status": "PLAN_UNAVAILABLE", "static_case_candidates": None}
    target = None
    if frozen is not None:
        count = 0
        for script in json.loads(frozen.document)["scripts"]:
            for block in script["blocks"]:
                if block["state"] != "SIMULATED" or block["reason"] != "STRUCTURAL_ONLY":
                    continue
                count += 1
                if target is None:
                    target = {"script_order": script["order"], "item": script["item"],
                              "ordinal": block["ordinal"], "block": block["block"],
                              "line": block["value_line"] or block["line"]}
        summary.update(status="CASE_AVAILABLE_FOR_INSPECTION" if count else "NO_STATIC_CASE_IN_PLAN",
                       static_case_candidates=count)
    return {"sanitized": summary, "local_case": target}


def plan_summary(service, load):
    # Keep evidence, plan and history consistent, including an unavailable
    # plan. This is a query, not a new execution or an approval record.
    db = service.db
    owns = not db.in_transaction
    if owns:
        db.execute("BEGIN")
    try:
        try:
            summary, frozen = freeze_plan(service, load)
        except (IntegrityError, SqlUnsupported):
            # Keep the diagnostic accessible without exposing error payloads,
            # inventing a complete plan or treating a failed check as PASS.
            summary = {"status": "PLAN_INTEGRITY_FAILED", "plan_status": "PLAN_UNAVAILABLE",
                       "generation": "BLOCKED", "coverage": "INDETERMINATE"}
            frozen = None
        observed = service.summary(load)
        history = db.execute("""SELECT
            (SELECT count(*) FROM executions WHERE load_id=?),
            (SELECT count(*) FROM audit_events WHERE load_id=?)""", (load, load)).fetchone()
        summary["operational_readiness"] = operational_readiness(observed, frozen, history)
        summary["construction_outcome"] = construction_outcome(frozen)
        summary["qualification_case_preparation"] = qualification_case_preparation(frozen)
        from .local_qualification import local_readiness
        summary["local_generation_readiness"] = local_readiness(service,frozen)
        from .controlled_memory import check_history
        summary["controlled_check_history"] = check_history(db, load)
        if frozen is not None:
            summary["review_queue"] = review_queue(frozen)
        return summary
    finally:
        if owns:
            db.rollback()
