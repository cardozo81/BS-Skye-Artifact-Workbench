"""DDL interno versionado; nunca recebe SQL importado."""
import sqlite3

from ..domain.contracts import Environment, LoadMode

APPLICATION_ID = 0x42535742
SCHEMA_VERSION = 1
_ENVIRONMENTS = ", ".join(f"'{item.value}'" for item in Environment)
_CATALOG = LoadMode.CATALOG.value
_CORRELATION = LoadMode.CORRELATION.value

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
_MIGRATIONS = {1: _V1}
_REQUIRED_V1 = {
    ("table", "loads"), ("table", "artifact_contents"), ("table", "load_artifacts"),
    ("index", "load_artifacts_content_idx"),
    ("trigger", "catalog_no_sql_insert"), ("trigger", "catalog_no_sql_update"),
    ("trigger", "catalog_no_sql_mode"),
}


class SchemaError(RuntimeError):
    """Base incompatível ou conexão inadequada para migração."""


def migrate(connection: sqlite3.Connection) -> int:
    """Migra uma conexão dedicada já aberta; não resolve caminhos nem importa dados."""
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
        for target in range(version + 1, SCHEMA_VERSION + 1):
            for statement in _MIGRATIONS[target]:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {target}")
        objects = set(connection.execute("SELECT type, name FROM sqlite_schema"))
        if not _REQUIRED_V1 <= objects:
            raise SchemaError("Estrutura obrigatória do banco incompleta.")
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    return SCHEMA_VERSION
