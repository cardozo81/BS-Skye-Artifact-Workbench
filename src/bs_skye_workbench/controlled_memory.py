"""OP17: audited, non-authorizing review and complete archive check in RAM."""
import json
import re

from .byte_verification import IntegrityError
from .config import IngestLimits
from .construction_preview import MAX_BATCH_BLOCKS
from .generation_bundle import CONTROLLED_KIND, controlled_decision_codes, verify_controlled_bundle
from .generation_plan import freeze_plan
from .lots import SelectionError
from .operational import ExecutionState
from .timekeeping import utc_now, format_utc

OPERATION = "CONTROLLED_MEMORY_CHECK"
OUTCOME = "CONTROLLED_BYTES_VERIFIED_NOT_QUALIFIED"


class CheckRefused(SelectionError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _ordered(values, limit, *, nonempty=False):
    return (type(values) is list and (1 if nonempty else 0) <= len(values) <= limit
            and all(type(value) is int and value == i for i, value in enumerate(values, 1)))


def validate_request(request):
    """Exact request, bounded order indices; no qualification/approval input."""
    if (type(request) is not dict
            or set(request) != {"op", "id", "plan_sha256", "script_orders", "block_orders", "block_decisions", "confirmed"}
            or request["op"] != "controlled_memory_check"
            or type(request["id"]) is not int or not 0 < request["id"] < 2**63
            or type(request["plan_sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", request["plan_sha256"]) is None
            or request["confirmed"] is not True
            or not _ordered(request["script_orders"], IngestLimits().max_files, nonempty=True)
            or not _ordered(request["block_orders"], MAX_BATCH_BLOCKS)
            or type(request["block_decisions"]) is not str
            or len(request["block_decisions"]) > MAX_BATCH_BLOCKS
            or re.fullmatch(r"[KSA]*", request["block_decisions"]) is None):
        raise ValueError("Conferência inválida ou incompleta.")


def run_controlled_check(service, request):
    """Review attestation is not approval; audit records the check outcome only."""
    validate_request(request)
    load = request["id"]
    if service.db.execute("SELECT mode FROM loads WHERE id=?", (load,)).fetchone() != ("CORRELATION",):
        raise SelectionError("Revisão SQL inexistente.")
    ops = service.ops
    execution = ops.start_execution(load, OPERATION)
    try:
        _, plan = freeze_plan(service, load)
        if plan is None or plan.fingerprint != request["plan_sha256"]:
            raise CheckRefused("CONTROLLED_PLAN_STALE", "Plano indisponível ou alterado. Reabra a revisão e confira novamente.")
        scripts = json.loads(plan.document)["scripts"]
        if (len(scripts) != len(request["script_orders"])
                or sum(len(s["blocks"]) for s in scripts) != len(request["block_orders"])):
            raise CheckRefused("CONTROLLED_REVIEW_INCOMPLETE", "Confira todos os scripts e blocos do plano.")
        if request["block_decisions"] != controlled_decision_codes(plan):
            raise CheckRefused("CONTROLLED_DECISION_MISMATCH", "Decisões divergentes do plano. Revise novamente.")
        result = verify_controlled_bundle(plan, actor=ops._actor, checked_utc=utc_now(),
                                          audit={"scope": CONTROLLED_KIND, "operation": OPERATION,
                                                 "execution": execution, "stage": "MEMORY_ONLY"})
    except CheckRefused as exc:
        ops.finish_execution(execution, state=ExecutionState.FAILED, error_code=exc.code)
        raise
    except IntegrityError:
        ops.finish_execution(execution, state=ExecutionState.FAILED, error_code="CONTROLLED_BYTES_FAILED")
        raise SelectionError("Conferência de integridade recusada; nenhum pacote publicado.") from None
    except BaseException:
        ops.finish_execution(execution, state=ExecutionState.FAILED, error_code="CONTROLLED_CHECK_FAILED")
        raise
    ops.finish_execution(execution, state=ExecutionState.SUCCEEDED, outcome_event=OUTCOME)
    return result


def check_history(db, load):
    """Bounded historical execution records; never an approval or current plan proof."""
    rows = db.execute("""SELECT e.id,e.actor,e.app_version,e.started_utc,e.finished_utc,
        e.state,e.error_code,e.duration_ms,
        (SELECT count(*) FROM audit_events a
         WHERE a.execution_id=e.id AND a.load_id=e.load_id AND a.event_code=?)
        FROM executions e WHERE e.load_id=? AND e.operation=?
        ORDER BY e.id DESC LIMIT 11""", (OUTCOME, load, OPERATION)).fetchall()
    return {"scope": "HISTORICAL_MEMORY_CHECK_ONLY", "more": len(rows) > 10,
            "generation": "BLOCKED",
            "rows": [{"execution": i, "actor": actor, "version": version,
                      "started": format_utc(start), "finished": format_utc(end) if end else None,
                      "state": state, "error": error, "duration_ms": duration,
                      "verification": ("RECORDED" if state == "SUCCEEDED" and events == 1 else
                                       "INCONSISTENT" if state == "SUCCEEDED" or events else "NOT_COMPLETED")}
                     for i, actor, version, start, end, state, error, duration, events in rows[:10]]}
