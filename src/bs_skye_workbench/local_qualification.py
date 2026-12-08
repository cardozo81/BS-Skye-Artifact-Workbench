"""Offline qualification against an independently authorized, operator-custodied dossier.

No external system is contacted. Custody and authenticity of the independent
source are the authorized operator's responsibility; this module proves exact
agreement with the locally retained inputs and the restricted static model.
Never create an evidence document from the preview and call it independent.
"""
import json
from uuid import UUID

from .construction_preview import read_direct_default
from .byte_verification import IntegrityError
from .generation_plan import canonical, digest, freeze_plan, RULE
from .generation_bundle import require
from .qualified_generation import VerifiedEvidence, require_local_preflight, scope_digest
from .publication import hash_ok
from .timekeeping import format_utc

EVIDENCE_KIND = "BS_SKYE_AUTHORIZED_EVIDENCE_V1"
MAX_EVIDENCE = 512 * 1024
MAX_ATTRIBUTES = 2000


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "EVIDENCE_DUPLICATE_KEY")
        result[key] = value
    return result


def parse_evidence(text):
    require(type(text) is str and 0 < len(text) <= MAX_EVIDENCE, "EVIDENCE_SIZE")
    try:
        require(len(text.encode("utf-8")) <= MAX_EVIDENCE, "EVIDENCE_SIZE")
        doc = json.loads(text, object_pairs_hook=_unique_object)
        require(len(canonical(doc)) <= MAX_EVIDENCE, "EVIDENCE_SIZE")
    except IntegrityError:
        raise
    except (TypeError, ValueError, UnicodeError, RecursionError):
        require(False, "EVIDENCE_FORMAT")
    require(type(doc) is dict and set(doc) == {"kind", "e07", "e08"}
            and doc["kind"] == EVIDENCE_KIND, "EVIDENCE_FORMAT")
    a, b = doc["e07"], doc["e08"]
    require(type(a) is dict and set(a) == {"reference", "load", "definition_sha256",
            "script_sha256", "root", "attribute", "brick", "text_id", "default_sha256"}
            and type(b) is dict and set(b) == {"reference", "context", "definitions",
            "scripts", "attributes"}, "EVIDENCE_FORMAT")
    for reference in (a["reference"], b["reference"]):
        require(type(reference) is str and 0 < len(reference.strip()) <= 1024
                and len(reference) <= 1024 and all(c.isprintable() for c in reference), "EVIDENCE_REFERENCE")
    require(type(a["load"]) is int and 0 < a["load"] < 2**63
            and all(hash_ok(a[k]) for k in ("definition_sha256","script_sha256","default_sha256"))
            and all(_uuid(a[k]) for k in ("root","attribute","brick"))
            and type(a["text_id"]) is str and 0 < len(a["text_id"]) <= 4096, "E07_FORMAT")
    require(type(b["context"]) is list and len(b["context"]) == 2
            and all(type(x) is str and x in ("DEV","UAT","SIT","HF","PRD") for x in b["context"])
            and type(b["definitions"]) is list and 1 <= len(b["definitions"]) <= 64
            and all(hash_ok(x) for x in b["definitions"])
            and type(b["scripts"]) is list and 1 <= len(b["scripts"]) <= 64
            and type(b["attributes"]) is list and len(b["attributes"]) <= MAX_ATTRIBUTES, "E08_FORMAT")
    for row in b["scripts"]:
        require(type(row) is list and len(row) == 4 and hash_ok(row[0])
                and all(type(x) is int and 0 <= x < 2**31 for x in row[1:3])
                and row[3] in ("REVIEW","PRESERVE_ONLY"), "E08_SCRIPT_FORMAT")
    for row in b["attributes"]:
        require(type(row) is list and len(row) == 3 and _uuid(row[0]) and _uuid(row[1])
                and row[2] in ("MAPPED","OUTSIDE_MIGRATION"), "E08_ATTRIBUTE_FORMAT")
    require(len({tuple(x[:2]) for x in b["attributes"]}) == len(b["attributes"]), "E08_DUPLICATE_ATTRIBUTE")
    return doc


def _uuid(value):
    try:
        return type(value) is str and str(UUID(value)) == value
    except ValueError:
        return False


def _product_roots(db, doc):
    """Exact current Product root per Definition; separate History/Comments."""
    roots = {}
    for d in doc["definitions"]:
        matches = []
        for sid, uid, state in d["snapshots"]:
            row = db.execute("SELECT id,name,namespace,section FROM xml_nodes WHERE snapshot_id=? AND parent_id IS NULL",
                             (sid,)).fetchall()
            require(len(row) == 1, "E08_ROOT_INVALID")
            node, name, namespace, section = row[0]
            if name in ("History", "Comments"):
                continue
            require(name == "Product" and namespace == "" and section == "CURRENT"
                    and state == "PRESENT" and _uuid(uid), "E08_ROOT_INVALID")
            unique = db.execute("SELECT node_id FROM definition_uuid_occurrences WHERE snapshot_id=? AND uuid=? LIMIT 2",
                                (sid, uid)).fetchall()
            require(unique == [(node,)], "E08_ROOT_INVALID")
            matches.append((uid, sid, d["sha256"]))
        require(len(matches) == 1, "E08_ROOT_INVALID")
        uid, sid, sha = matches[0]
        require(uid not in roots, "E08_DUPLICATE_ROOT")
        roots[uid] = (sid, sha)
    return roots


def _scope_inventory(service, plan, evidence=None):
    """Observed inventory only; optionally compare independent evidence exactly."""
    doc = json.loads(plan.document)
    roots = _product_roots(service.db, doc)
    if evidence is not None:
        require(evidence["context"] == doc["context"]
                and evidence["definitions"] == [d["sha256"] for d in doc["definitions"]], "E08_SCOPE_MISMATCH")
    scripts, preserve, pairs = [], [], set()
    for script in doc["scripts"]:
        counts = script["original_counts"]
        require(counts is not None and counts["unknown"] == 0, "E08_SCRIPT_UNKNOWN")
        mode = "REVIEW"
        if script["source_replay"] == "REPLAY_MATCH_LIMITED":
            require(not script["blocks"] and counts["commented"] == 0 and not script["edits"]
                    and script["original_sha256"] == script["result_sha256"], "E08_SCRIPT_UNKNOWN")
            mode = "PRESERVE_ONLY"
            preserve.append(script["order"])
        scripts.append([script["original_sha256"], counts["commented"], counts["active"], mode])
        for block in script["blocks"]:
            row = service.db.execute("SELECT root_observed,attribute_observed FROM sql_blocks WHERE id=? AND item_id=?",
                                     (block["block"],script["item"])).fetchone()
            require(row is not None and all(_uuid(x) for x in row) and row not in pairs, "E08_SQL_PAIR_INVALID")
            pairs.add(row)
    if evidence is not None:
        require(scripts == evidence["scripts"], "E08_SCRIPT_INVENTORY_MISMATCH")
    require_local_preflight(plan, preserve_only=tuple(preserve))
    all_fields = {}
    for root, (sid, _) in roots.items():
        rows = service.db.execute("""SELECT e.uuid,e.node_id,e.identity_state,
              (SELECT count(*) FROM definition_uuid_occurrences u WHERE u.snapshot_id=e.snapshot_id AND u.uuid=e.uuid)
              FROM definition_entities e WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute'
              ORDER BY e.node_id LIMIT ?""", (sid, MAX_ATTRIBUTES + 1)).fetchall()
        require(len(all_fields) + len(rows) <= MAX_ATTRIBUTES, "E08_ATTRIBUTE_LIMIT")
        for uid, node, state, occurrences in rows:
            key = (root,uid)
            require(_uuid(uid) and state == "PRESENT" and occurrences == 1 and key not in all_fields,
                    "E08_ATTRIBUTE_IDENTITY")
            all_fields[key] = "MAPPED" if key in pairs else "OUTSIDE_MIGRATION"
    require(pairs <= all_fields.keys(), "E08_SQL_NOT_IN_DEFINITION")
    if evidence is not None:
        require(all_fields == {tuple(row[:2]):row[2] for row in evidence["attributes"]}, "E08_ATTRIBUTE_INVENTORY_MISMATCH")
    return tuple(preserve), len(all_fields), len(pairs)


def _check_scope(service, plan, evidence):
    return _scope_inventory(service, plan, evidence)[0]


def local_readiness(service, plan):
    """Non-authorizing local preflight; no UUIDs, hashes, values or paths returned."""
    result = {"status":"PLAN_UNAVAILABLE","code":"PLAN_UNAVAILABLE",
              "owner_approval":"APPROVED_BY_OWNER","external_evidence":"REQUIRED",
              "local_attributes":None,"mapped_pairs":None,"preserve_only_scripts":None}
    if plan is None:
        return result
    try:
        preserve, attributes, mapped = _scope_inventory(service,plan)
    except IntegrityError as exc:
        result.update(status="LOCAL_BLOCKED",code=str(exc))
    else:
        result.update(status="AWAITING_EVIDENCE",code="LOCAL_PREFLIGHT_PASS",
                      local_attributes=attributes,mapped_pairs=mapped,preserve_only_scripts=len(preserve))
    return result


def _check_case(service, plan, evidence):
    """One real positive case, same origin/destination; may precede a zero-change lot."""
    target = json.loads(plan.document)
    if evidence["load"] == target["load"]:
        case = plan
    else:
        _, case = freeze_plan(service, evidence["load"])
    require(case is not None, "E07_CASE_UNAVAILABLE")
    doc = json.loads(case.document)
    require(doc["rule"] == RULE and doc["context"] == target["context"], "E07_CASE_CONTEXT")
    roots = _product_roots(service.db, doc)
    selected = roots.get(evidence["root"])
    require(selected is not None and selected[1] == evidence["definition_sha256"], "E07_DEFINITION_MISMATCH")
    scripts = [s for s in doc["scripts"] if s["original_sha256"] == evidence["script_sha256"]]
    require(len(scripts) == 1 and scripts[0]["source_replay"] == "REPLAY_MATCH_OBSERVED", "E07_SCRIPT_MISMATCH")
    matches = []
    for b in scripts[0]["blocks"]:
        row = service.db.execute("""SELECT b.root_observed,b.attribute_observed,e.brick_uuid,
            e.header_text_id,e.sql_text_id,e.value_form,e.review_state
            FROM sql_blocks b JOIN sql_observed_evidence e ON e.block_id=b.id
            WHERE b.id=? AND b.item_id=?""", (b["block"],scripts[0]["item"])).fetchone()
        if row is not None and row[:2] == (evidence["root"],evidence["attribute"]):
            matches.append((b,row))
    require(len(matches) == 1, "E07_PAIR_MISMATCH")
    block, row = matches[0]
    require(block["state"] == "SIMULATED" and block["reason"] == "STRUCTURAL_ONLY"
            and row[2:] == (evidence["brick"],evidence["text_id"],evidence["text_id"],
                           "EMPTY_LITERAL","STRUCTURAL_CANDIDATE_REVIEW_REQUIRED"), "E07_CASE_NOT_POSITIVE")
    default = service.db.execute("""SELECT d.value_node_id FROM definition_entities e
        JOIN attribute_defaults d ON d.node_id=e.node_id WHERE e.snapshot_id=? AND
        e.kind='ProductPolicyAttribute' AND e.uuid=? AND e.identity_state='PRESENT' AND d.state='PRESENT'
        LIMIT 2""", (selected[0],evidence["attribute"])).fetchall()
    require(len(default) == 1, "E07_DEFAULT_MISMATCH")
    require(digest(read_direct_default(service.db,default[0][0]).encode("utf-8")) ==
            evidence["default_sha256"], "E07_DEFAULT_MISMATCH")


class LocalEvidenceAuthority:
    """Only composed by the local service, from a validated independent dossier."""
    def __init__(self, service, document, verified_utc):
        self.service = service
        self.document = parse_evidence(canonical(document).decode("ascii"))
        format_utc(verified_utc)
        self.verified_utc = verified_utc

    def verify(self, plan, *, scope_sha256, app_version):
        require(scope_sha256 == scope_digest(plan), "E08_SCOPE_MISMATCH")
        preserve = _check_scope(self.service,plan,self.document["e08"])
        _check_case(self.service,plan,self.document["e07"])
        return VerifiedEvidence(RULE,app_version,plan.fingerprint,scope_sha256,
                                digest(canonical(self.document["e07"])),
                                digest(canonical(self.document["e08"])),
                                "LOCAL_AUTHORIZED_DOSSIER_V1",self.verified_utc,preserve)
