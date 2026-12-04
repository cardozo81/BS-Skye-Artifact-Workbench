"""DDL interno versionado; nunca recebe SQL importado."""
import sqlite3

APPLICATION_ID = 0x42535742
SCHEMA_VERSION = 2
# Valores históricos de v1: não derivar de enums de domínio mutáveis.
_ENVIRONMENTS = "'DEV', 'UAT', 'SIT', 'HF', 'PRD'"
_CATALOG = "CATALOG"
_CORRELATION = "CORRELATION"

_V1 = (
    f"""CREATE TABLE loads (
        id INTEGER PRIMARY KEY,
        mode TEXT NOT NULL CHECK (mode IN ('{_CATALOG}', '{_CORRELATION}')),
        definition_origin TEXT NOT NULL CHECK (definition_origin IN ({_ENVIRONMENTS})),
        sql_destination TEXT CHECK (sql_destination IN ({_ENVIRONMENTS})),
        created_utc TEXT NOT NULL CHECK (length(created_utc) > 0),
        actor TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        CHECK ((mode = '{_CATALOG}' AND sql_destination IS NULL)
            OR (mode = '{_CORRELATION}' AND sql_destination IS NOT NULL))
    ) STRICT""",
    """CREATE TABLE artifact_contents (
        sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
        size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0)
    ) STRICT""",
    """CREATE TABLE load_artifacts (
        id INTEGER PRIMARY KEY,
        load_id INTEGER NOT NULL REFERENCES loads(id),
        content_sha256 TEXT NOT NULL REFERENCES artifact_contents(sha256),
        ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
        kind TEXT NOT NULL CHECK (kind IN ('DEFINITION_ZIP', 'SQL_SCRIPT')),
        source_kind TEXT NOT NULL CHECK (source_kind IN ('LOCAL_PATH', 'BROWSER_UPLOAD')),
        original_name TEXT NOT NULL CHECK (length(trim(original_name)) > 0),
        original_path TEXT,
        CHECK ((source_kind = 'LOCAL_PATH' AND original_path IS NOT NULL AND length(original_path) > 0)
            OR (source_kind = 'BROWSER_UPLOAD' AND original_path IS NULL)),
        UNIQUE (load_id, ordinal)
    ) STRICT""",
    "CREATE INDEX load_artifacts_content_idx ON load_artifacts(content_sha256)",
    f"""CREATE TRIGGER catalog_no_sql_insert BEFORE INSERT ON load_artifacts
        WHEN NEW.kind = 'SQL_SCRIPT' AND (SELECT mode FROM loads WHERE id = NEW.load_id) = '{_CATALOG}'
        BEGIN SELECT RAISE(ABORT, 'SQL not applicable to catalog'); END""",
    f"""CREATE TRIGGER catalog_no_sql_update BEFORE UPDATE OF kind, load_id ON load_artifacts
        WHEN NEW.kind = 'SQL_SCRIPT' AND (SELECT mode FROM loads WHERE id = NEW.load_id) = '{_CATALOG}'
        BEGIN SELECT RAISE(ABORT, 'SQL not applicable to catalog'); END""",
    f"""CREATE TRIGGER catalog_no_sql_mode BEFORE UPDATE OF mode ON loads
        WHEN NEW.mode = '{_CATALOG}' AND EXISTS (SELECT 1 FROM load_artifacts WHERE load_id = OLD.id AND kind = 'SQL_SCRIPT')
        BEGIN SELECT RAISE(ABORT, 'SQL not applicable to catalog'); END""",
)
_V2 = (
    """CREATE TABLE executions (
        id INTEGER PRIMARY KEY,
        load_id INTEGER NOT NULL REFERENCES loads(id),
        operation TEXT NOT NULL CHECK (length(trim(operation)) > 0),
        actor TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        app_version TEXT NOT NULL CHECK (length(trim(app_version)) > 0),
        started_utc TEXT NOT NULL CHECK (length(started_utc) > 0),
        finished_utc TEXT,
        duration_ms INTEGER CHECK (duration_ms >= 0),
        state TEXT NOT NULL CHECK (state IN ('RUNNING', 'SUCCEEDED', 'FAILED', 'INTERRUPTED')),
        error_code TEXT,
        CHECK ((state = 'RUNNING' AND finished_utc IS NULL AND duration_ms IS NULL AND error_code IS NULL)
            OR (state = 'SUCCEEDED' AND finished_utc IS NOT NULL AND duration_ms IS NOT NULL AND error_code IS NULL)
            OR (state = 'FAILED' AND finished_utc IS NOT NULL AND duration_ms IS NOT NULL AND length(trim(error_code)) > 0 AND error_code IS NOT NULL)
            OR (state = 'INTERRUPTED' AND finished_utc IS NOT NULL AND duration_ms IS NULL AND error_code IS NOT NULL AND length(trim(error_code)) > 0))
    ) STRICT""",
    "CREATE INDEX executions_load_idx ON executions(load_id)",
    """CREATE TABLE audit_events (
        id INTEGER PRIMARY KEY,
        load_id INTEGER NOT NULL REFERENCES loads(id),
        execution_id INTEGER REFERENCES executions(id),
        actor TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        occurred_utc TEXT NOT NULL CHECK (length(occurred_utc) > 0),
        event_code TEXT NOT NULL CHECK (length(trim(event_code)) > 0)
    ) STRICT""",
    "CREATE INDEX audit_events_load_idx ON audit_events(load_id)",
    """CREATE TRIGGER audit_execution_load_insert BEFORE INSERT ON audit_events
        WHEN NEW.execution_id IS NOT NULL AND (SELECT load_id FROM executions WHERE id = NEW.execution_id) != NEW.load_id
        BEGIN SELECT RAISE(ABORT, 'audit execution load mismatch'); END""",
    """CREATE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'audit events are append only'); END""",
    """CREATE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'audit events are append only'); END""",
    """CREATE TRIGGER executions_terminal_only BEFORE UPDATE ON executions
        WHEN OLD.state != 'RUNNING' OR NEW.state = 'RUNNING'
            OR NEW.id != OLD.id OR NEW.load_id != OLD.load_id OR NEW.operation != OLD.operation
            OR NEW.actor != OLD.actor OR NEW.app_version != OLD.app_version OR NEW.started_utc != OLD.started_utc
        BEGIN SELECT RAISE(ABORT, 'invalid execution transition'); END""",
    """CREATE TRIGGER executions_no_delete BEFORE DELETE ON executions
        BEGIN SELECT RAISE(ABORT, 'execution history is retained'); END""",
)
_MIGRATIONS = {1: _V1, 2: _V2}
_REQUIRED_V1 = {
    ("table", "loads"), ("table", "artifact_contents"), ("table", "load_artifacts"),
    ("index", "load_artifacts_content_idx"),
    ("trigger", "catalog_no_sql_insert"), ("trigger", "catalog_no_sql_update"),
    ("trigger", "catalog_no_sql_mode"),
}
_REQUIRED_V2 = _REQUIRED_V1 | {
    ("table", "executions"), ("table", "audit_events"),
    ("index", "executions_load_idx"), ("index", "audit_events_load_idx"),
    ("trigger", "audit_execution_load_insert"), ("trigger", "audit_events_no_update"),
    ("trigger", "audit_events_no_delete"), ("trigger", "executions_terminal_only"),
    ("trigger", "executions_no_delete"),
}
_REQUIRED = {1: _REQUIRED_V1, 2: _REQUIRED_V2}


class SchemaError(RuntimeError):
    """Base incompatível ou conexão inadequada para migração."""


def _check_objects(connection: sqlite3.Connection, version: int) -> None:
    objects = set(connection.execute("SELECT type, name FROM sqlite_schema"))
    if not _REQUIRED[version] <= objects:
        raise SchemaError("Estrutura obrigatória do banco incompleta.")


def migrate(connection: sqlite3.Connection) -> int:
    """Migra uma conexão dedicada já aberta; não resolve caminhos nem importa dados."""
    if sqlite3.sqlite_version_info < (3, 37, 0):
        raise SchemaError("SQLite 3.37 ou superior é obrigatório.")
    if connection.in_transaction:
        raise SchemaError("A migração exige uma conexão sem transação ativa.")
    connection.execute("PRAGMA foreign_keys = ON")
    if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise SchemaError("Não foi possível habilitar chaves estrangeiras.")
    connection.execute("PRAGMA trusted_schema = OFF")
    connection.execute("BEGIN IMMEDIATE")
    try:
        app_id = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version < 0 or version > SCHEMA_VERSION:
            raise SchemaError("Versão de banco incompatível.")
        if version == 0:
            objects = connection.execute(
                "SELECT name FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' LIMIT 1"
            ).fetchone()
            if app_id != 0 or objects is not None:
                raise SchemaError("O banco não é uma base vazia do Workbench.")
            connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        elif app_id != APPLICATION_ID:
            raise SchemaError("Identidade de banco incompatível.")
        else:
            _check_objects(connection, version)
        for target in range(version + 1, SCHEMA_VERSION + 1):
            for statement in _MIGRATIONS[target]:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {target}")
            _check_objects(connection, target)
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    return SCHEMA_VERSION
