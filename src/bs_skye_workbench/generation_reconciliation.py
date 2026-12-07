"""Link an isolated synthetic generation to v7 audit history.

No runtime route calls this module. It must not be used to qualify a real
operation. The dedicated journal is authoritative for committed package bytes;
the analysis database retains its historical execution outcome.
"""
from .generation_bundle import KIND, build_members, verify_zip, review, required_decisions, require, encode_zip
from .generation_plan import freeze_plan, digest
from .timekeeping import utc_now, format_utc

ACTOR="synthetic-ci"
OPERATION="LAB_REVIEWED_GENERATION"
APPROVAL="LAB_REVIEW_ACKNOWLEDGED"
VERIFIED="LAB_BYTES_VERIFIED"
RECONCILED="LAB_PUBLICATION_RECONCILED"


def audit_snapshot(ops, load, execution):
    db=ops._db
    row=db.execute("SELECT load_id,operation,actor,state FROM executions WHERE id=?",(execution,)).fetchone()
    require(row is not None and row[:3]==(load,OPERATION,ACTOR)
            and row[3] in ("RUNNING","INTERRUPTED","SUCCEEDED"),"RECONCILE_EXECUTION")
    events=db.execute("""SELECT event_code,actor,occurred_utc FROM audit_events
                      WHERE load_id=? AND execution_id=? ORDER BY id""",(load,execution)).fetchall()
    prefix=events[:3]
    require([r[0] for r in prefix]==["EXECUTION_STARTED",APPROVAL,VERIFIED]
            and all(r[1]==ACTOR for r in prefix),"RECONCILE_AUDIT")
    return prefix[1][2],{"scope":KIND,"stage":"PRE_PUBLICATION","load":load,"execution":execution,
        "events":[{"code":code,"actor":actor,"utc":when,"sao_paulo":format_utc(when)}
                  for code,actor,when in prefix]}


def reconcile_committed(service, load, execution, store):
    """Idempotent append-only receipt; do not rewrite interrupted history.

    Require replay of the entire frozen plan, exact synthetic decisions,
    persisted approval digest and actor, committed journal and independently
    reconstructed complete package incl. pre-publication audit.
    """
    ops=service.ops
    require(ops._actor==ACTOR,"RECONCILE_SCOPE")
    with ops._transaction():
        state=service.db.execute("SELECT state FROM executions WHERE id=? AND load_id=?",(execution,load)).fetchone()
        require(state is not None and state[0] in ("INTERRUPTED","SUCCEEDED"),"RECONCILE_NOT_TERMINAL")
        approved_utc,audit=audit_snapshot(ops,load,execution)
        _,plan=freeze_plan(service,load)
        require(plan is not None,"RECONCILE_PLAN")
        reviewed=review(plan,required_decisions(plan))
        row=store.row()
        require(row is not None and row[4]=="COMMITTED" and row[0]==reviewed.fingerprint
                and row[3]==ACTOR,"RECONCILE_JOURNAL")
        members=build_members(plan,plan,reviewed,approved_review_sha256=row[0],actor=ACTOR,
                              approved_utc=approved_utc,audit=audit)
        raw=store.read_committed()
        require(digest(raw)==row[1] and raw==encode_zip(members),"RECONCILE_PACKAGE")
        verify_zip(raw,members,plan)
        count=service.db.execute("SELECT count(*) FROM audit_events WHERE execution_id=? AND event_code=?",
                                 (execution,RECONCILED)).fetchone()[0]
        require(count in (0,1),"RECONCILE_DUPLICATE")
        if count==0:
            ops._audit(load,RECONCILED,utc_now(),execution)
        return {"scope":KIND,"status":"PASS","execution_state":state[0],"publication_state":"COMMITTED",
                "review_sha256":reviewed.fingerprint,"package_sha256":row[1],
                "history":"APPENDED" if count==0 else "ALREADY_RECONCILED","generation":"BLOCKED"}
