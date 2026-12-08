"""Pure reviewed-bundle kernel. Internal qualified generation requires an independently verified intent.
The controlled protocol verifies a transient archive and returns counts only.

No authorization endpoint, filesystem operation, SQL execution or claim of
semantic coverage. The qualification gate is deliberately outside this kernel.
"""
from dataclasses import dataclass
from datetime import datetime
import io
import json
import zipfile

from .byte_verification import CandidateBytes, IntegrityError, verify_complete_batch
from .generation_plan import canonical, digest, FrozenPlan
from .timekeeping import format_utc

KIND = "BS_SKYE_OP6_SYNTHETIC_ONLY"
CONTROLLED_KIND = "BS_SKYE_CONTROLLED_MEMORY_CHECK_ONLY"
QUALIFIED_KIND = "BS_SKYE_QUALIFIED_STATIC_GENERATION_V1"
MAX_ARCHIVE_BYTES = 128 * 1024**2


def require(ok, code):
    if not ok:
        raise IntegrityError(code)


@dataclass(frozen=True, slots=True)
class ReviewedPlan:
    plan_sha256: str
    decisions: tuple[tuple[int, int, str], ...]
    document: bytes

    @property
    def fingerprint(self):
        return digest(self.document)


def _required_decisions(plan, kind):
    """All recorded blocks, in script/block order; no implicit accept or exclusion."""
    require(kind in (KIND, CONTROLLED_KIND, QUALIFIED_KIND), "BUNDLE_SCOPE")
    alert = "ACKNOWLEDGE_ALERT_SYNTHETIC" if kind == KIND else "ACKNOWLEDGE_ALERT_PREVIEW_ONLY"
    change = "ACCEPT_SIMULATION" if kind == KIND else "REVIEW_SIMULATION_ONLY"
    if kind == QUALIFIED_KIND:
        alert, change = "APPROVE_CHANGE_WITH_ALERT", "APPROVE_CHANGE"
    require(type(plan) is FrozenPlan,"BUNDLE_PLAN_TYPE")
    doc=json.loads(plan.document)
    require(doc["generation"]=="BLOCKED" and doc["coverage"]=="INDETERMINATE","BUNDLE_SCOPE")
    rows=[]
    seen=set()
    for script in doc["scripts"]:
        for block in script["blocks"]:
            key=(script["occurrence"],block["block"])
            require(key not in seen,"BUNDLE_DUPLICATE_BLOCK")
            seen.add(key)
            state=block["state"]
            require(state in ("SIMULATED","UNCHANGED"),"BUNDLE_BLOCK_STATE")
            decision=(alert if block["alerts"] or block.get("lexical_review")
                      else change) if state=="SIMULATED" else "KEEP"
            rows.append((*key,decision))
    return tuple(rows)


def required_decisions(plan):
    return _required_decisions(plan, KIND)


def controlled_decision_codes(plan):
    """Compact wire representation of the kernel's exact ordered review decisions."""
    codes = {"KEEP": "K", "REVIEW_SIMULATION_ONLY": "S",
             "ACKNOWLEDGE_ALERT_PREVIEW_ONLY": "A"}
    return "".join(codes[row[2]] for row in _required_decisions(plan, CONTROLLED_KIND))


def _review(plan, decisions, kind):
    """Exact decision set; rejection/missing acknowledgement invalidates the whole plan.

    These decisions describe a bounded check, never operational authorization.
    A changed choice requires recomputing a plan, not editing its patch list.
    """
    require(type(decisions) is tuple and decisions==_required_decisions(plan,kind),"BUNDLE_REVIEW_INCOMPLETE")
    body=canonical({"kind":kind,"plan_sha256":plan.fingerprint,"decisions":decisions})
    return ReviewedPlan(plan.fingerprint,decisions,body)


def review(plan, decisions):
    return _review(plan, decisions, KIND)


def build_members(frozen, fresh, reviewed, *, approved_review_sha256, actor, approved_utc, audit):
    """Build complete candidate output only for the isolated synthetic protocol."""
    return _build_members(frozen, fresh, reviewed, kind=KIND,
                          review_sha256=approved_review_sha256, actor=actor,
                          checked_utc=approved_utc, audit=audit)


def _build_members(frozen, fresh, reviewed, *, kind, review_sha256, actor, checked_utc, audit, qualification=None):
    require(type(reviewed) is ReviewedPlan and reviewed==_review(frozen,reviewed.decisions,kind)
            and review_sha256==reviewed.fingerprint,"BUNDLE_REVIEW_STALE")
    require(type(actor) is str and 0<len(actor)<=1024 and actor.strip(),"BUNDLE_ACTOR")
    # format_utc independently checks UTC and formats São Paulo.
    checked_local=format_utc(checked_utc)
    synthetic = kind == KIND
    qualified = kind == QUALIFIED_KIND
    require((qualification is not None) == qualified, "BUNDLE_QUALIFICATION_REQUIRED")
    if qualified:
        require(type(qualification) is dict and qualification.get("kind") == QUALIFIED_KIND
                and qualification.get("plan_sha256") == frozen.fingerprint
                and qualification.get("review_sha256") == reviewed.fingerprint
                and qualification.get("actor") == actor, "BUNDLE_QUALIFICATION_BINDING")
    acknowledgement = "approval" if synthetic or qualified else "review_acknowledgement"
    time_key = "approved" if synthetic or qualified else "acknowledged"
    alert_code = "ACKNOWLEDGE_ALERT_SYNTHETIC" if synthetic else "ACKNOWLEDGE_ALERT_PREVIEW_ONLY"
    if qualified:
        alert_code = "APPROVE_CHANGE_WITH_ALERT"
    require(fresh.document==frozen.document and fresh.expected==frozen.expected,"LAB_APPROVAL_STALE")
    receipts=verify_complete_batch(frozen.expected,fresh.candidates)
    doc=json.loads(frozen.document)
    require(len(doc["scripts"])==len(receipts),"LAB_MANIFEST_COUNT")
    decisions={(o,b):d for o,b,d in reviewed.decisions}
    manifest={"kind":kind,"operational_generation":"BLOCKED","coverage":"INDETERMINATE",
              "plan_sha256":frozen.fingerprint,"review_sha256":reviewed.fingerprint,
              acknowledgement:{"actor":actor,"scope":kind,time_key+"_utc":checked_utc,
                          time_key+"_sao_paulo":checked_local,"review_sha256":reviewed.fingerprint},
              "scripts":[]}
    if qualified:
        manifest.update(operational_generation="AUTHORIZED_STATIC_ONLY", coverage="COMPLETE_AUTHORIZED_SCOPE")
        manifest["approval"]["intent_sha256"] = digest(canonical(qualification))
    members={}
    reports=[]
    for order,((occ,receipt),source,candidate,script) in enumerate(
            zip(receipts,frozen.expected,fresh.candidates,doc["scripts"],strict=True),1):
        require(order==script["order"] and occ==script["occurrence"]
                and receipt.revised_sha256==script["result_sha256"]
                and receipt.original_sha256==script["original_sha256"]
                and receipt.original_size==script["original_size"]
                and receipt.revised_size==script["result_size"],"LAB_MANIFEST_RECEIPT")
        edits=[{"start":e.start,"end":e.end,"before_sha256":digest(e.before),
                "after_sha256":digest(e.after),"after_size":len(e.after)} for e in source.edits]
        require(edits==script["edits"],"BUNDLE_EDIT_BINDING")
        blocks=[]
        changes=alerts=0
        for block in script["blocks"]:
            decision=decisions[(occ,block["block"])]
            activated=decision!="KEEP"
            changes+=activated
            alerts+=activated and decision==alert_code
            result = ("ACTIVATED_QUALIFIED_STATIC" if qualified else
                      "ACTIVATED_SYNTHETIC" if synthetic else "SIMULATED_NOT_AUTHORIZED") if activated else "UNCHANGED"
            blocks.append({**block,"decision":decision,"result":result,
                           "original_line":block["line"],"result_line":block["line"],
                           "original_value_line":block["value_line"],"result_value_line":block["value_line"]})
        counts=script["original_counts"]
        require(counts is not None and changes==script["changes"] and changes*3==receipt.edit_count
                and alerts==script["review_alert_changes"]
                and counts["commented"]-changes==script["commented_maintained"]>=0,"BUNDLE_REPORT_COUNTS")
        name=f"sql/{order:04d}-occurrence-{occ}.sql"
        require(name not in members,"LAB_DUPLICATE_MEMBER")
        members[name]=candidate.revised
        manifest["scripts"].append({"order":order,"occurrence":occ,"original_name":script["name"],
            "member":name,"original_sha256":receipt.original_sha256,"result_sha256":receipt.revised_sha256,
            "original_size":receipt.original_size,"result_size":receipt.revised_size,
            "changes":changes,"byte_edits":receipt.edit_count})
        reports.append({**script,"blocks":blocks,"review_alert_changes":alerts})
    manifest["scripts_count"]=len(receipts)
    manifest["changed_scripts"]=sum(s["changes"]>0 for s in manifest["scripts"])
    manifest["unchanged_scripts"]=len(receipts)-manifest["changed_scripts"]
    members["plan.json"]=frozen.document
    members["review.json"]=reviewed.document
    members["report.json"]=canonical({"kind":kind,"scripts":reports,"summary":{
        "original_commented":sum(s["original_counts"]["commented"] for s in reports),
        "original_active":sum(s["original_counts"]["active"] for s in reports),
        "activated":sum(s["changes"] for s in reports),
        "commented_maintained":sum(s["commented_maintained"] for s in reports),
        "activated_with_alert":sum(s["review_alert_changes"] for s in reports),
        "human_review_completed":0}})
    members["audit.json"]=canonical(audit)
    members["LEIA-ME.txt"]=(("AMOSTRA EXCLUSIVAMENTE SINTETICA. NAO EXECUTAR SQL.\n" if synthetic else
                           "CONFERENCIA EM MEMORIA. NAO EXPORTAR NEM EXECUTAR SQL.\n")+
                          "Geracao operacional BLOCKED; E07/E08 pendentes.\n").encode("ascii")
    metadata = ["plan.json","review.json","report.json","audit.json","LEIA-ME.txt"]
    if qualified:
        members["qualification.json"] = canonical(qualification)
        metadata.append("qualification.json")
        members["LEIA-ME.txt"] = (b"CONSTRUCAO ESTATICA NO ESCOPO QUALIFICADO.\n"
                                 b"Nao certifica execucao, armazenamento ou compatibilidade do terceiro.\n"
                                 b"Nao executar SQL pelo Workbench. Preserve os originais.\n")
        report = json.loads(members["report.json"])
        report["summary"]["human_review_declared"] = len(reviewed.decisions)
        members["report.json"] = canonical(report)
    manifest["metadata_sha256"]={n:digest(members[n]) for n in metadata}
    members["manifest.json"]=canonical(manifest)
    return members


def encode_zip(members):
    output=io.BytesIO()
    require(sum(len(raw) for raw in members.values())<=MAX_ARCHIVE_BYTES,"BUNDLE_SIZE")
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_STORED) as z:
        for name,raw in members.items():
            z.writestr(zipfile.ZipInfo(name),raw)
    raw=output.getvalue()
    require(len(raw)<=MAX_ARCHIVE_BYTES,"BUNDLE_SIZE")
    return raw


def verify_zip(raw, members, frozen, *, context=None):
    """Synthetic verification; optional independent (actor, UTC, audit bytes).
    
    Without context, the synthetic envelope is self-consistency only, not
    evidence of who approved it. No real authorization is accepted here.
    """
    return _verify_zip(raw, members, frozen, KIND, context=context)


def _verify_zip(raw, members, frozen, kind, *, context=None, qualification=None):
    try:
        return _verify_archive(raw, members, frozen, kind, context=context, qualification=qualification)
    except IntegrityError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, IndexError,
            RuntimeError, OverflowError, zipfile.BadZipFile, NotImplementedError):
        raise IntegrityError("BUNDLE_METADATA_FORMAT") from None


def _verify_archive(raw, members, frozen, kind, *, context, qualification):
    require(kind in (KIND, CONTROLLED_KIND, QUALIFIED_KIND), "BUNDLE_SCOPE")
    qualified = kind == QUALIFIED_KIND
    require((qualification is not None) == qualified, "BUNDLE_QUALIFICATION_REQUIRED")
    acknowledgement = "approval" if kind == KIND or qualified else "review_acknowledgement"
    require(type(raw) is bytes and len(raw)<=MAX_ARCHIVE_BYTES,"BUNDLE_SIZE")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==list(members),"LAB_ZIP_INVENTORY")
        require(all(info.file_size==len(members[info.filename]) and info.compress_type==zipfile.ZIP_STORED
                    for info in z.infolist()),"LAB_ZIP_BYTES")
        require(all(z.read(n)==payload for n,payload in members.items()),"LAB_ZIP_BYTES")
        manifest=json.loads(z.read("manifest.json"))
        require(manifest["plan_sha256"]==frozen.fingerprint
                and z.read("plan.json")==frozen.document,"LAB_ZIP_PLAN")
        require(manifest["kind"]==kind
                and manifest["operational_generation"]==("AUTHORIZED_STATIC_ONLY" if qualified else "BLOCKED")
                and manifest["coverage"]==("COMPLETE_AUTHORIZED_SCOPE" if qualified else "INDETERMINATE"),"BUNDLE_SCOPE")
        review_doc=json.loads(z.read("review.json"))
        checked=_review(frozen,tuple(tuple(row) for row in review_doc["decisions"]),kind)
        require(checked.document==z.read("review.json")
                and checked.fingerprint==manifest["review_sha256"]==manifest[acknowledgement]["review_sha256"]
                and manifest[acknowledgement]["scope"]==kind,
                "BUNDLE_REVIEW_STALE")
        metadata = {"plan.json","review.json","report.json","audit.json","LEIA-ME.txt"}
        if qualified:
            metadata.add("qualification.json")
            require(z.read("qualification.json") == canonical(qualification), "BUNDLE_QUALIFICATION_BINDING")
        require(set(manifest["metadata_sha256"])==metadata
                and all(digest(z.read(n))==h for n,h in manifest["metadata_sha256"].items()),"LAB_ZIP_METADATA")
        pairs=tuple(CandidateBytes(row["occurrence"],candidate.original,z.read(row["member"]))
                    for row,candidate in zip(manifest["scripts"],frozen.candidates,strict=True))
        receipts=verify_complete_batch(frozen.expected,pairs)
        require(all(occ==row["occurrence"] and receipt.original_sha256==row["original_sha256"]
                    and receipt.revised_sha256==row["result_sha256"]
                    and receipt.original_size==row["original_size"] and receipt.revised_size==row["result_size"]
                    and receipt.edit_count==row["byte_edits"]
                    for (occ,receipt),row in zip(receipts,manifest["scripts"],strict=True)),"LAB_MANIFEST_RECEIPT")
        # Do not rely on the hashes of caller-supplied metadata. Recompose
        # the entire canonical inventory from the already verified plan and
        # exact review, and compare names, order, report, manifest and notice.
        # Controlled checks MUST bind their independent server-side context.
        require(context is not None or kind == KIND, "BUNDLE_CONTEXT_REQUIRED")
        time_key = "approved_utc" if kind == KIND or qualified else "acknowledged_utc"
        if context is None:
            actor = manifest[acknowledgement]["actor"]
            checked_utc = manifest[acknowledgement][time_key]
            audit_bytes = z.read("audit.json")
        else:
            actor, checked_utc, audit_bytes = context
            require(type(audit_bytes) is bytes
                    and z.read("audit.json") == audit_bytes, "BUNDLE_AUDIT_BINDING")
        audit = json.loads(audit_bytes)
        require(canonical(audit) == audit_bytes, "BUNDLE_AUDIT_BINDING")
        expected = _build_members(frozen, frozen, checked, kind=kind,
                                  review_sha256=checked.fingerprint, actor=actor,
                                  checked_utc=checked_utc, audit=audit, qualification=qualification)
        require(list(expected) == z.namelist()
                and all(expected[name] == members[name] for name in expected),
                "BUNDLE_CANONICAL_MISMATCH")
    return True


def verify_controlled_bundle(plan, *, actor, checked_utc, audit):
    """Internal memory check. Never return archive bytes, paths or authorization.

    The calling service must validate explicit review and the fresh plan digest.
    No publication primitive or filesystem is used; this is not a qualification.
    """
    reviewed = _review(plan, _required_decisions(plan, CONTROLLED_KIND), CONTROLLED_KIND)
    audit_bytes = canonical(audit)
    members = _build_members(plan, plan, reviewed, kind=CONTROLLED_KIND,
                             review_sha256=reviewed.fingerprint, actor=actor,
                             checked_utc=checked_utc, audit=json.loads(audit_bytes))
    raw = encode_zip(members)
    _verify_zip(raw, members, plan, CONTROLLED_KIND,
                context=(actor, checked_utc, audit_bytes))
    manifest = json.loads(members["manifest.json"])
    return {"scope": CONTROLLED_KIND, "status": "BYTES_VERIFIED_NOT_QUALIFIED",
            "scripts": manifest["scripts_count"], "changed_scripts": manifest["changed_scripts"],
            "preserved_scripts": manifest["unchanged_scripts"], "reviewed_blocks_declared": len(reviewed.decisions),
            "byte_verification": "PASS", "E07": "NOT_PROVEN", "E08": "INDETERMINATE",
            "approval": "NOT_AVAILABLE", "publication": "NOT_ATTEMPTED", "generation": "BLOCKED"}
