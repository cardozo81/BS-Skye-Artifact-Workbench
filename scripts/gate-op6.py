"""Synthetic-only Generation Engine acceptance. No operational input, DB or SQL execution."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile

from bs_skye_workbench.byte_verification import CandidateBytes, IntegrityError, verify_complete_batch
from bs_skye_workbench.correlation import CorrelationService
from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode
from bs_skye_workbench.gate_o1 import PRODUCT, ROOT, ATTRIBUTE
from bs_skye_workbench.gate_o2 import observed_statement
from bs_skye_workbench.generation_plan import canonical, digest, freeze_plan
from bs_skye_workbench.literal_codec import represent
from bs_skye_workbench.operational import OperationalService, ExecutionState
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.timekeeping import utc_now, format_utc

ACTOR = "synthetic-ci"
KIND = "BS_SKYE_OP6_SYNTHETIC_ONLY"
FILENAME = "OP6-SYNTHETIC-GENERATION.zip"


def require(condition, code):
    if not condition:
        raise IntegrityError(code)


def fixture_zip(xml):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(zipfile.ZipInfo("Product.xml"), xml)
    return stream.getvalue()


def fixture_inputs():
    """Source of truth is fixed artificial input; no user path or bytes."""
    data, expected, definitions, scripts = {}, {}, [], []
    cases = (
        ("  ", "''", True),
        (" O'Brien \\ café 😀 ", "''", True),
        ("", "''", False),
        ("do not overwrite", "' '", False),
        (" %{synthetic} ", "''", False),
        ("0", "''", True),
    )
    for i, (value, sql_value, change) in enumerate(cases, 1):
        from xml.sax.saxutils import escape
        root = f"{i:08x}-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        attr = f"{i:08x}-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
        xml = (PRODUCT.replace(ROOT.encode(),root.encode()).replace(ATTRIBUTE.encode(),attr.encode())
               .replace(b" 0 false &amp; ' ",escape(value).encode("utf-8")))
        definition, script = f"definition-{i:02}.zip", f"script-{i:02}.sql"
        definitions.append(definition)
        scripts.append(script)
        data[definition] = fixture_zip(xml)
        original = observed_statement(root,attr,sql_value)
        result = original
        if change:
            result = (original.replace("/* -- Add attribute"," -- Add attribute",1)
                      .replace("r.uuid, '', 0","r.uuid, "+represent(value).sql+", 0",1)
                      .replace("\r\n*/\r\n","\r\n\r\n",1))
        encoding,bom = ("utf-16-le",b"\xff\xfe") if i == 2 else ("ascii",b"")
        data[script] = bom+original.encode(encoding)
        expected[script] = bom+result.encode(encoding)
    # Preserve a recognized active original and an unrelated markerless script.
    active = observed_statement(ROOT,ATTRIBUTE,"'active'").replace("/* -- Add attribute"," -- Add attribute",1).replace("\r\n*/\r\n","\r\n\r\n",1)
    for name, text in (("active.sql",active),("markerless.sql","-- synthetic\r\nSELECT 1;\r\n")):
        scripts.append(name)
        data[name] = expected[name] = text.encode("ascii")
    return data, definitions, scripts, expected


@contextmanager
def laboratory():
    data, definitions, scripts, expected = fixture_inputs()
    db = sqlite3.connect(":memory:")
    try:
        migrate(db)
        ops = OperationalService(db,actor=ACTOR,app_version="OP6-GENERATION-LAB")
        @contextmanager
        def opener(path):
            with io.BytesIO(data[path.name]) as source:
                yield source
        svc = CorrelationService(ops,opener=opener)
        base = Path.cwd().resolve()
        result = svc.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),
                            [base/n for n in definitions],[base/n for n in scripts])
        require(result.failed == 0 and result.cancelled == 0,"LAB_INGEST")
        yield svc,result.load_id,expected
    finally:
        db.close()


def prepare(svc, load, expected):
    summary, plan = freeze_plan(svc,load)
    require(plan is not None and summary["plan_status"]=="FROZEN_CANDIDATE_ONLY","LAB_PLAN")
    doc = json.loads(plan.document)
    require(doc["coverage"]=="INDETERMINATE" and doc["generation"]=="BLOCKED","LAB_GATE")
    require([s["name"] for s in doc["scripts"]]==list(expected),"LAB_ORDER")
    require([c.revised for c in plan.candidates]==list(expected.values()),"LAB_EXPECTED_BYTES")
    require(sum(s["changes"] for s in doc["scripts"])==3,"LAB_CHANGES")
    require(sum(s["original_counts"]["active"] for s in doc["scripts"])==1,"LAB_ACTIVE")
    require([s["blocks"][0]["reason"] for s in doc["scripts"][2:5]]==
            ["DEFAULT_EMPTY_IGNORED","SQL_VALUE_NOT_EMPTY_LITERAL","POSSIBLE_SKYE_EXPRESSION"],"LAB_DECISIONS")
    require(svc.summary(load)["generation"]=="BLOCKED","LAB_OPERATIONAL_GATE")
    return plan


@dataclass(frozen=True, slots=True)
class LabApproval:
    plan_sha256: str
    actor: str
    approved_utc: str
    scope: str = KIND


def approve(plan, explicit_digest):
    """An explicit test decision for one synthetic plan; never an operational approval."""
    require(explicit_digest == plan.fingerprint,"LAB_APPROVAL_DIGEST")
    return LabApproval(explicit_digest,ACTOR,utc_now())


def verified_members(frozen, fresh, approval, audit):
    """Pure construction, using independently replayed plan and complete byte receipts."""
    require(type(approval) is LabApproval and approval.actor==ACTOR and approval.scope==KIND
            and approval.plan_sha256==frozen.fingerprint,"LAB_APPROVAL_REQUIRED")
    require(fresh.document==frozen.document and fresh.expected==frozen.expected,"LAB_APPROVAL_STALE")
    receipts = verify_complete_batch(frozen.expected,fresh.candidates)
    doc = json.loads(frozen.document)
    require(len(doc["scripts"])==len(receipts),"LAB_MANIFEST_COUNT")
    manifest = {"kind":KIND,"operational_generation":"BLOCKED","coverage":"INDETERMINATE",
                "plan_sha256":frozen.fingerprint,"approval":{"actor":approval.actor,"scope":approval.scope,
                "approved_utc":approval.approved_utc,"approved_sao_paulo":format_utc(approval.approved_utc)},
                "scripts":[]}
    members = {}
    for (occ,receipt),candidate,script in zip(receipts,fresh.candidates,doc["scripts"],strict=True):
        require(occ==script["occurrence"] and receipt.revised_sha256==script["result_sha256"]
                and receipt.original_sha256==script["original_sha256"],"LAB_MANIFEST_RECEIPT")
        name = f"sql/{script['order']:04d}-occurrence-{occ}.sql"
        require(name not in members,"LAB_DUPLICATE_MEMBER")
        members[name] = candidate.revised
        manifest["scripts"].append({"order":script["order"],"occurrence":occ,"original_name":script["name"],
            "member":name,"original_sha256":receipt.original_sha256,"result_sha256":receipt.revised_sha256,
            "original_size":receipt.original_size,"result_size":receipt.revised_size,
            "changes":script["changes"],"byte_edits":receipt.edit_count})
    manifest["scripts_count"]=len(receipts)
    manifest["changed_scripts"]=sum(s["changes"]>0 for s in manifest["scripts"])
    manifest["unchanged_scripts"]=len(receipts)-manifest["changed_scripts"]
    members["plan.json"]=frozen.document
    members["report.json"]=canonical({"kind":KIND,"scripts":doc["scripts"],"summary":{
        "original_commented":sum(s["original_counts"]["commented"] for s in doc["scripts"]),
        "original_active":sum(s["original_counts"]["active"] for s in doc["scripts"]),
        "activated":sum(s["changes"] for s in doc["scripts"]),
        "commented_maintained":sum(s["commented_maintained"] for s in doc["scripts"]),
        "activated_with_alert":sum(s["review_alert_changes"] for s in doc["scripts"])}})
    members["audit.json"]=canonical(audit)
    manifest["metadata_sha256"]={n:digest(members[n]) for n in ("plan.json","report.json","audit.json")}
    members["manifest.json"]=canonical(manifest)
    members["LEIA-ME.txt"]=("AMOSTRA EXCLUSIVAMENTE SINTETICA. NAO EXECUTAR SQL.\n"
                          "Geracao operacional BLOCKED; E07/E08 pendentes.\n").encode("ascii")
    return members


def encode_zip(members):
    output = io.BytesIO()
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_STORED) as z:
        for name,raw in members.items():
            z.writestr(zipfile.ZipInfo(name),raw)
    return output.getvalue()


def verify_zip(raw, members, frozen):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==list(members),"LAB_ZIP_INVENTORY")
        require(all(z.read(n)==payload for n,payload in members.items()),"LAB_ZIP_BYTES")
        manifest = json.loads(z.read("manifest.json"))
        require(manifest["plan_sha256"]==frozen.fingerprint,"LAB_ZIP_PLAN")
        require(all(digest(z.read(n))==h for n,h in manifest["metadata_sha256"].items()),"LAB_ZIP_METADATA")
        pairs = tuple(CandidateBytes(row["occurrence"],candidate.original,z.read(row["member"]))
                      for row,candidate in zip(manifest["scripts"],frozen.candidates,strict=True))
        verify_complete_batch(frozen.expected,pairs)
    return True


def publish_synthetic(directory, members, frozen):
    """Only the CI lab invokes this. Windows same-volume rename does not replace."""
    require(os.name=="nt","LAB_WINDOWS_ONLY")
    target = directory/FILENAME
    require(not target.exists(),"LAB_OUTPUT_EXISTS")
    raw = encode_zip(members)
    verify_zip(raw,members,frozen)
    stage = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory,prefix=".op6-",suffix=".tmp",delete=False) as stream:
            stage = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        verify_zip(stage.read_bytes(),members,frozen)
        os.rename(stage,target)
        stage = None
        return target
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


def run(directory):
    with laboratory() as (svc,load,expected):
        before = {r[0]:digest(r[1]) for r in svc.db.execute("SELECT content_sha256,payload FROM retained_sql_sources")}
        frozen = prepare(svc,load,expected)
        # This explicit approval is generated by the automated synthetic test,
        # not an approval of real SQL or a claim of human validation.
        approval = approve(frozen,frozen.fingerprint)
        execution = svc.ops.start_execution(load,"LAB_GENERATION")
        try:
            with svc.ops._transaction():
                svc.ops._audit(load,"LAB_SYNTHETIC_APPROVAL",approval.approved_utc,execution)
            fresh = prepare(svc,load,expected)
            verify_complete_batch(frozen.expected,fresh.candidates)
            require(before=={r[0]:digest(r[1]) for r in svc.db.execute("SELECT content_sha256,payload FROM retained_sql_sources")},"LAB_ORIGINALS")
            with svc.ops._transaction():
                svc.ops._audit(load,"LAB_BYTES_VERIFIED",utc_now(),execution)
            events = svc.db.execute("SELECT event_code,actor,occurred_utc FROM audit_events WHERE execution_id=? ORDER BY id",(execution,)).fetchall()
            audit = {"scope":KIND,"stage":"PRE_PUBLICATION","execution":execution,
                     "events":[{"code":code,"actor":actor,"utc":when,"sao_paulo":format_utc(when)} for code,actor,when in events]}
            members = verified_members(frozen,fresh,approval,audit)
            target = publish_synthetic(directory,members,frozen)
            svc.ops.finish_execution(execution,state=ExecutionState.SUCCEEDED,outcome_event="LAB_PACKAGE_PUBLISHED")
        except BaseException:
            if execution in svc.ops._started:
                svc.ops.finish_execution(execution,state=ExecutionState.FAILED,error_code="LAB_GENERATION_FAILED")
            raise
        manifest = json.loads(members["manifest.json"])
        report = json.loads(members["report.json"])
        return {"status":"PASS","scope":KIND,"generation":"BLOCKED","coverage":"INDETERMINATE",
                "scripts":manifest["scripts_count"],"changed":manifest["changed_scripts"],
                "unchanged":manifest["unchanged_scripts"],"counts":report["summary"],
                "plan_sha256":frozen.fingerprint,"package_sha256":digest(target.read_bytes()),
                "publication":"SYNTHETIC_WINDOWS_RENAME","originals":"PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",required=True,type=Path,help="New disposable synthetic artifact directory")
    args = parser.parse_args()
    # No source, database, real approval, or arbitrary output filename option.
    args.output_dir.mkdir(exist_ok=False)
    print(json.dumps(run(args.output_dir),sort_keys=True))


if __name__=="__main__":
    main()
