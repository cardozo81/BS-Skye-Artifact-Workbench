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
from bs_skye_workbench.generation_bundle import KIND, review, required_decisions, build_members, encode_zip, verify_zip
from bs_skye_workbench.literal_codec import represent
from bs_skye_workbench.operational import OperationalService, ExecutionState
from bs_skye_workbench.persistence.schema import migrate
from bs_skye_workbench.timekeeping import utc_now, format_utc

ACTOR = "synthetic-ci"
FILENAME = "OP6-SYNTHETIC-GENERATION.zip"


def require(condition, code):
    if not condition:
        raise IntegrityError(code)


def fixture_zip(xml):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(zipfile.ZipInfo("Product.xml"), xml)
    return stream.getvalue()


def fixture_inputs(scenario="mixed"):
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
    if scenario == "unchanged":
        # Fixed synthetic case: empty default, existing value and absent default.
        definitions = [definitions[2], definitions[3]]
        scripts = [scripts[2], scripts[3], "active.sql", "markerless.sql"]
        root = "00000007-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        attr = "00000007-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
        from bs_skye_workbench.gate_o1 import VALUE
        xml = PRODUCT.replace(ROOT.encode(), root.encode()).replace(ATTRIBUTE.encode(), attr.encode())
        relation = f"<DefinitionValueRelation><DefinitionValueUUID>{VALUE}</DefinitionValueUUID></DefinitionValueRelation>".encode("ascii")
        require(xml.count(relation) == 1, "LAB_FIXTURE_RELATION")
        xml = xml.replace(relation, b"", 1)
        definitions.append("definition-07-absent.zip")
        data[definitions[-1]] = fixture_zip(xml)
        scripts.append("script-07-absent.sql")
        data[scripts[-1]] = expected[scripts[-1]] = observed_statement(root, attr).encode("ascii")
        data = {n: data[n] for n in definitions + scripts}
        expected = {n: expected[n] for n in scripts}
    elif scenario != "mixed":
        raise ValueError("LAB_SCENARIO")
    return data, definitions, scripts, expected


@contextmanager
def laboratory(*, database=None, scenario="mixed"):
    data, definitions, scripts, expected = fixture_inputs(scenario)
    # Internal test hook only. The CLI never accepts a database or source path.
    if database is not None:
        with Path(database).open("xb"):
            pass
    db = sqlite3.connect(":memory:" if database is None else database)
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
    reviewed: object
    review_sha256: str
    scope: str = KIND


def approve(plan, explicit_digest):
    """Test fixture decisions only; no human review is claimed."""
    require(explicit_digest == plan.fingerprint,"LAB_APPROVAL_DIGEST")
    reviewed=review(plan,required_decisions(plan))
    return LabApproval(explicit_digest,ACTOR,utc_now(),reviewed,reviewed.fingerprint)


def verified_members(frozen, fresh, approval, audit):
    require(type(approval) is LabApproval and approval.actor==ACTOR and approval.scope==KIND
            and approval.plan_sha256==frozen.fingerprint,"LAB_APPROVAL_REQUIRED")
    return build_members(frozen,fresh,approval.reviewed,
        approved_review_sha256=approval.review_sha256,actor=approval.actor,
        approved_utc=approval.approved_utc,audit=audit)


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
