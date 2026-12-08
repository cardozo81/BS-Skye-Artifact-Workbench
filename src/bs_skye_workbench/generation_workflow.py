"""Local UI orchestration, durable approval, private ZIP and append-only audit.

The workspace worker serializes all calls. No browser path, authority object,
qualification flag or SQL execution is accepted. Pending challenge is RAM-only.
"""
from dataclasses import asdict
import json
from uuid import uuid4

from .byte_verification import IntegrityError
from .generation_bundle import require
from .generation_plan import canonical
from .generation_storage import (open_operation, write_record, read_record, valid_operation,
    JOURNAL)
from .publication import open_publication, hash_ok
from .local_qualification import LocalEvidenceAuthority, parse_evidence, MAX_EVIDENCE
from .qualified_generation import (ReviewIntent, approval_challenge, approve, publish,
                                   revoke, verify_committed)
from .operational import ExecutionState
from .timekeeping import utc_now, format_utc
from .analysis_capacity import require_space

PREPARE = "generation_prepare"
APPROVE = "generation_approve"
PUBLISH = "generation_publish"
REVOKE = "generation_revoke"
VERIFY = "generation_verify"
DISCARD = "generation_discard"
OPERATIONS = (PREPARE,APPROVE,PUBLISH,REVOKE,VERIFY,DISCARD)
APPROVAL_OP = "GENERATION_APPROVAL"
PUBLISH_OP = "GENERATION_PUBLISH"
REVOKE_OP = "GENERATION_REVOKE"
COMMITTED_EVENT = "GENERATION_PACKAGE_COMMITTED"
RECONCILED_EVENT = "GENERATION_PACKAGE_RECONCILED"


def validate_request(req):
    if type(req) is not dict or req.get("op") not in OPERATIONS:
        raise ValueError("Solicitação de geração inválida.")
    op = req["op"]
    if op == PREPARE:
        ok = (set(req) == {"op","id","plan_sha256","script_orders","block_decisions","confirmed","evidence"}
              and type(req["id"]) is int and 0 < req["id"] < 2**63 and hash_ok(req["plan_sha256"])
              and type(req["script_orders"]) is list and 1 <= len(req["script_orders"]) <= 64
              and all(type(x) is int and x == i for i,x in enumerate(req["script_orders"],1))
              and type(req["block_decisions"]) is str and len(req["block_decisions"]) <= 1024
              and all(x in "KSA" for x in req["block_decisions"])
              and req["confirmed"] is True and type(req["evidence"]) is str
              and 0 < len(req["evidence"]) <= MAX_EVIDENCE)
    elif op == APPROVE:
        ok = (set(req) == {"op","operation","intent_sha256","confirmed"}
              and valid_operation(req["operation"]) and hash_ok(req["intent_sha256"])
              and req["confirmed"] is True)
    elif op == DISCARD:
        ok = set(req) == {"op"}
    else:
        ok = (set(req) == {"op","id","operation","confirmed"}
              and type(req["id"]) is int and 0 < req["id"] < 2**63
              and valid_operation(req["operation"]) and req["confirmed"] is True)
    if not ok:
        raise ValueError("Solicitação de geração inválida.")


def _event(operation):
    require(valid_operation(operation), "GEN_OPERATION_ID")
    return "GEN_OP_" + operation.upper()


def _intent(record):
    p = record["request"]
    return ReviewIntent(p["load"],p["operation_id"],p["plan_sha256"],
                        tuple(p["script_orders"]),p["block_decisions"])


def _authority(service, record):
    return LocalEvidenceAuthority(service,record["evidence"],record["verified_utc"])


def history(service, load):
    """Execution history only. Do not claim journal state without verifying it."""
    rows = service.db.execute("""SELECT e.id,e.actor,e.app_version,e.started_utc,e.state,a.event_code
        FROM executions e JOIN audit_events a ON a.execution_id=e.id AND a.load_id=e.load_id
        WHERE e.load_id=? AND e.operation=? AND a.event_code GLOB 'GEN_OP_*'
        ORDER BY e.id DESC LIMIT 11""",(load,APPROVAL_OP)).fetchall()
    result = []
    for eid,actor,version,when,state,code in rows[:10]:
        operation = code[7:].lower()
        if not valid_operation(operation):
            continue
        latest = service.db.execute("""SELECT e.operation,e.state,e.finished_utc,
            (SELECT count(*) FROM audit_events r WHERE r.execution_id=e.id AND r.event_code IN (?,?))
            FROM executions e JOIN audit_events a ON a.execution_id=e.id
            WHERE e.load_id=? AND a.event_code=? ORDER BY e.id DESC LIMIT 1""",
            (COMMITTED_EVENT,RECONCILED_EVENT,load,code)).fetchone()
        result.append({"operation":operation,"actor":actor,"version":version,
                       "created":format_utc(when),"approval_execution":state,
                       "last_action":latest[0],"last_execution":latest[1],
                       "recorded_commit":latest[3] > 0,
                       "finished":format_utc(latest[2]) if latest[2] else None})
    return {"kind":"GENERATION_HISTORY_EXECUTIONS_ONLY","rows":result,"more":len(rows)>10}


class GenerationWorkflow:
    def __init__(self,service,workspace,repository_root,*,open_record=open_operation,open_store=open_publication):
        self.service,self.workspace,self.repository_root = service,workspace,repository_root
        self.open_record,self.open_store = open_record,open_store
        self.pending = None

    def _begin(self,load,kind,operation):
        ops = self.service.ops
        execution = ops.start_execution(load,kind)
        with ops._transaction():
            ops._audit(load,_event(operation),utc_now(),execution)
        return execution

    def _registered(self,load,operation):
        rows = self.service.db.execute("""SELECT e.id,e.actor,e.app_version FROM executions e
            JOIN audit_events a ON a.execution_id=e.id AND a.load_id=e.load_id
            WHERE e.load_id=? AND e.operation=? AND a.event_code=? LIMIT 2""",
            (load,APPROVAL_OP,_event(operation))).fetchall()
        require(len(rows) == 1 and rows[0][1] == self.service.ops._actor,"GEN_OPERATION_NOT_REGISTERED")
        return rows[0]

    def _record(self,directory,api,actor,load,operation,version):
        raw = read_record(directory,api,actor)
        record = json.loads(raw)
        require(canonical(record) == raw and set(record) == {"request","evidence","verified_utc","intent_sha256","version"}
                and record["version"] == version and hash_ok(record["intent_sha256"]), "GEN_RECORD_INVALID")
        intent = _intent(record)
        require(intent.load == load and intent.operation_id == operation,"GEN_RECORD_INVALID")
        return record,intent

    def run(self,req):
        validate_request(req)
        op = req["op"]
        if op == DISCARD:
            self.pending = None
            return {"status":"DISCARDED"}
        if op == PREPARE:
            self.pending = None
            intent = ReviewIntent(req["id"],uuid4().hex,req["plan_sha256"],
                                  tuple(req["script_orders"]),req["block_decisions"])
            record = {"request":asdict(intent),"evidence":parse_evidence(req["evidence"]),
                      "verified_utc":utc_now(),"version":self.service.ops._app_version}
            pin = approval_challenge(self.service,intent,authority=_authority(self.service,record))
            record["intent_sha256"] = pin
            self.pending = record
            return {"status":"EVIDENCE_MATCHED_APPROVAL_REQUIRED","operation":intent.operation_id,
                    "intent_sha256":pin,"scripts":len(intent.script_orders),
                    "blocks":len(intent.block_decisions),"changed_blocks":sum(x != "K" for x in intent.block_decisions)}
        if op == APPROVE:
            record,self.pending = self.pending,None
            require(record is not None and record["intent_sha256"] == req["intent_sha256"]
                    and record["request"]["operation_id"] == req["operation"],"GEN_CHALLENGE_STALE")
            intent = _intent(record)
            auth = _authority(self.service,record)
            require(approval_challenge(self.service,intent,authority=auth) == record["intent_sha256"],"GEN_CHALLENGE_STALE")
            require_space(self.workspace)
            execution = self._begin(intent.load,APPROVAL_OP,intent.operation_id)
            try:
                with self.open_record(self.workspace,self.repository_root,intent.operation_id,create=True) as (directory,api,actor):
                    write_record(directory,api,actor,record)
                    with self.open_store(directory/JOURNAL,repository_root=self.repository_root) as store:
                        result = approve(self.service,intent,explicit_sha256=record["intent_sha256"],store=store,authority=auth)
            except BaseException:
                self.service.ops.finish_execution(execution,state=ExecutionState.FAILED,error_code="GEN_APPROVAL_FAILED")
                raise
            self.service.ops.finish_execution(execution,state=ExecutionState.SUCCEEDED,outcome_event="GENERATION_APPROVAL_RECORDED")
            return {**result,"operation":intent.operation_id}
        self.pending = None
        load, operation = req["id"],req["operation"]
        _,_,version = self._registered(load,operation)
        with self.open_record(self.workspace,self.repository_root,operation) as (directory,api,actor):
            record,intent = self._record(directory,api,actor,load,operation,version)
            with self.open_store(directory/JOURNAL,repository_root=self.repository_root) as store:
                row = store.row()
                require(row is not None and row[0] == record["intent_sha256"]
                        and row[3] == self.service.ops._actor,"GEN_JOURNAL_BINDING")
                if op == VERIFY:
                    if row[4] == "APPROVED":
                        try:
                            require(approval_challenge(self.service,intent,authority=_authority(self.service,record)) == row[0], "GEN_APPROVAL_STALE")
                        except (IntegrityError, ValueError):
                            return {"status":"APPROVAL_STALE","operation":operation,"can_revoke":True}
                        return {"status":"APPROVED","operation":operation,"can_publish":True,"can_revoke":True}
                    if row[4] != "COMMITTED":
                        return {"status":row[4],"operation":operation}
                    require(version == self.service.ops._app_version,"GEN_VERSION_MISMATCH")
                    result = verify_committed(self.service,intent,store=store,authority=_authority(self.service,record))
                    self._reconcile(load,operation,version)
                    return {**result,"operation":operation,"package_path":str(directory/JOURNAL/"package.zip")}
                require(row[4] == "APPROVED","GEN_APPROVAL_STALE")
                if op == PUBLISH:
                    require(version == self.service.ops._app_version,"GEN_VERSION_MISMATCH")
                    require_space(self.workspace)
                execution = self._begin(load,PUBLISH_OP if op == PUBLISH else REVOKE_OP,operation)
                try:
                    if op == PUBLISH:
                        result = publish(self.service,intent,store=store,authority=_authority(self.service,record))
                    else:
                        result = revoke(self.service,store=store,explicit_sha256=record["intent_sha256"])
                except BaseException:
                    self.service.ops.finish_execution(execution,state=ExecutionState.FAILED,error_code="GEN_ACTION_FAILED")
                    raise
                self.service.ops.finish_execution(execution,state=ExecutionState.SUCCEEDED,
                    outcome_event=COMMITTED_EVENT if op == PUBLISH else "GENERATION_APPROVAL_REVOKED")
                if op == PUBLISH:
                    result["package_path"] = str(directory/JOURNAL/"package.zip")
                return {**result,"operation":operation}

    def _reconcile(self,load,operation,version):
        ops = self.service.ops
        with ops._transaction():
            rows = self.service.db.execute("""SELECT e.id,e.state,e.actor,e.app_version
                FROM executions e JOIN audit_events a ON a.execution_id=e.id AND a.load_id=e.load_id
                WHERE e.load_id=? AND e.operation=? AND a.event_code=? ORDER BY e.id DESC LIMIT 1""",
                (load,PUBLISH_OP,_event(operation))).fetchall()
            require(len(rows) == 1 and rows[0][1] in ("SUCCEEDED","FAILED","INTERRUPTED")
                    and rows[0][2:] == (ops._actor,version),"GEN_RECOVERY_AUDIT")
            execution = rows[0][0]
            count = self.service.db.execute("SELECT count(*) FROM audit_events WHERE execution_id=? AND event_code IN (?,?)",
                (execution,COMMITTED_EVENT,RECONCILED_EVENT)).fetchone()[0]
            require(count in (0,1),"GEN_RECOVERY_AUDIT")
            if count == 0:
                ops._audit(load,RECONCILED_EVENT,utc_now(),execution)
