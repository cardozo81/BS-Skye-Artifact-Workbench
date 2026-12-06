"""Serviços de contexto e observabilidade sobre uma conexão dedicada já migrada.

Não abre arquivos, não identifica o operador e não concede acesso operacional.
O adaptador Windows deverá fornecer a identidade efetiva e a conexão autorizada.
"""
from contextlib import contextmanager
from enum import StrEnum
import re
import sqlite3
from time import monotonic_ns

from .domain.contracts import LoadContext
from .persistence.schema import APPLICATION_ID, SCHEMA_VERSION
from .timekeeping import utc_now


class OperationError(RuntimeError):
    """Violação de estado ou integridade operacional."""


class ExecutionState(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    INTERRUPTED = "INTERRUPTED"


def _code(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", value) is None:
        raise ValueError("Código operacional inválido.")
    return value


class OperationalService:
    def __init__(self, db: sqlite3.Connection, *, actor: str, app_version: str):
        if not isinstance(actor, str) or not actor.strip() or not isinstance(app_version, str) or not app_version.strip():
            raise ValueError("Identidade e versão são obrigatórias.")
        if db.in_transaction or db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise OperationError("Conexão dedicada com integridade referencial obrigatória.")
        if (db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
                or db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION):
            raise OperationError("Base não migrada para a versão corrente.")
        self._db = db
        self._actor = actor
        self._app_version = app_version
        self._started: dict[int, int] = {}

    @contextmanager
    def _transaction(self):
        if self._db.in_transaction:
            raise OperationError("A operação exige uma transação dedicada.")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _audit(self, load_id: int, event: str, when: str, execution_id: int | None = None):
        self._db.execute(
            "INSERT INTO audit_events(load_id, execution_id, actor, occurred_utc, event_code) VALUES (?, ?, ?, ?, ?)",
            (load_id, execution_id, self._actor, when, _code(event)),
        )

    def create_load(self, context: LoadContext) -> int:
        if not isinstance(context, LoadContext):
            raise ValueError("Contexto de carga obrigatório.")
        now = utc_now()
        with self._transaction():
            load_id = self._db.execute(
                "INSERT INTO loads(mode, definition_origin, sql_destination, created_utc, actor) VALUES (?, ?, ?, ?, ?)",
                (context.mode.value, context.definition_origin.value,
                 context.sql_destination.value if context.sql_destination else None, now, self._actor),
            ).lastrowid
            self._audit(load_id, "LOAD_CREATED", now)
        return load_id

    def start_execution(self, load_id: int, operation: str) -> int:
        operation = _code(operation)
        now, started = utc_now(), monotonic_ns()
        with self._transaction():
            execution_id = self._db.execute(
                "INSERT INTO executions(load_id, operation, actor, app_version, started_utc, state) VALUES (?, ?, ?, ?, ?, ?)",
                (load_id, operation, self._actor, self._app_version, now, ExecutionState.RUNNING.value),
            ).lastrowid
            self._audit(load_id, "EXECUTION_STARTED", now, execution_id)
        self._started[execution_id] = started
        return execution_id

    def finish_execution(self, execution_id: int, *, state: ExecutionState, error_code: str | None = None,
                         outcome_event: str | None = None) -> None:
        if not isinstance(state, ExecutionState) or state not in (ExecutionState.SUCCEEDED, ExecutionState.FAILED):
            raise ValueError("Informe um estado terminal válido.")
        if state is ExecutionState.FAILED:
            error_code = _code(error_code)
        elif error_code is not None:
            raise ValueError("Sucesso não admite código de falha.")
        if outcome_event is not None:
            if state is not ExecutionState.SUCCEEDED:
                raise ValueError("Evento de resultado exige execução concluída.")
            outcome_event = _code(outcome_event)
        if execution_id not in self._started:
            raise OperationError("Execução não pertence à sessão ativa.")
        duration = (monotonic_ns() - self._started[execution_id]) // 1_000_000
        now = utc_now()
        with self._transaction():
            row = self._db.execute("SELECT load_id, state FROM executions WHERE id = ?", (execution_id,)).fetchone()
            if row is None or row[1] != ExecutionState.RUNNING.value:
                raise OperationError("Execução não está em andamento.")
            self._db.execute(
                "UPDATE executions SET state = ?, finished_utc = ?, duration_ms = ?, error_code = ? WHERE id = ?",
                (state.value, now, duration, error_code, execution_id),
            )
            self._audit(row[0], "EXECUTION_" + state.value, now, execution_id)
            if outcome_event is not None:
                self._audit(row[0], outcome_event, now, execution_id)
        del self._started[execution_id]

    def _recover_abandoned(self) -> int:
        """Somente o adaptador que detém exclusividade pode chamar no início da sessão."""
        if self._started:
            raise OperationError("Recuperação exige uma nova sessão exclusiva.")
        now = utc_now()
        with self._transaction():
            rows = self._db.execute("SELECT id, load_id FROM executions WHERE state = 'RUNNING'").fetchall()
            for execution_id, load_id in rows:
                self._db.execute(
                    "UPDATE executions SET state = 'INTERRUPTED', finished_utc = ?, error_code = 'SESSION_INTERRUPTED' WHERE id = ?",
                    (now, execution_id),
                )
                self._audit(load_id, "EXECUTION_INTERRUPTED", now, execution_id)
                if SCHEMA_VERSION >= 3:
                    self._db.execute("UPDATE catalog_items SET state='FAILED',error_code='SESSION_INTERRUPTED' WHERE execution_id=? AND state='PENDING'",(execution_id,))
                if SCHEMA_VERSION >= 4:
                    self._db.execute("UPDATE sql_items SET state='FAILED',code='SESSION_INTERRUPTED' WHERE execution_id=? AND state='PENDING'",(execution_id,))
        return len(rows)
