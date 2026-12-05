"""DDL interno versionado; nunca recebe SQL importado."""
import sqlite3

APPLICATION_ID = 0x42535742
SCHEMA_VERSION = 5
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
_V3 = (
    """CREATE TABLE catalog_items (
        id INTEGER PRIMARY KEY,
        load_id INTEGER NOT NULL REFERENCES loads(id),
        execution_id INTEGER NOT NULL REFERENCES executions(id),
        ordinal INTEGER NOT NULL CHECK(ordinal > 0),
        original_name TEXT NOT NULL,
        original_path TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('PENDING','SUCCEEDED','FAILED','CANCELLED')),
        artifact_id INTEGER REFERENCES load_artifacts(id),
        error_code TEXT,
        UNIQUE(load_id, ordinal),
        CHECK((state='PENDING' AND artifact_id IS NULL AND error_code IS NULL)
           OR (state='SUCCEEDED' AND artifact_id IS NOT NULL AND error_code IS NULL)
           OR (state IN ('FAILED','CANCELLED') AND artifact_id IS NULL AND error_code IS NOT NULL))
    ) STRICT""",
    """CREATE TABLE snapshots (
        id INTEGER PRIMARY KEY,
        item_id INTEGER NOT NULL REFERENCES catalog_items(id),
        member_name TEXT NOT NULL,
        root_uuid TEXT,
        identity_state TEXT NOT NULL DEFAULT 'INDETERMINATE'
            CHECK(identity_state IN ('PRESENT','ABSENT','EMPTY','AMBIGUOUS','INDETERMINATE')),
        UNIQUE(item_id, member_name)
    ) STRICT""",
    """CREATE TABLE xml_nodes (
        id INTEGER PRIMARY KEY,
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        parent_id INTEGER REFERENCES xml_nodes(id),
        seq INTEGER NOT NULL,
        end_seq INTEGER,
        namespace TEXT NOT NULL,
        name TEXT NOT NULL,
        section TEXT NOT NULL CHECK(section IN ('CURRENT','HISTORY','COMMENTS')),
        UNIQUE(snapshot_id,seq)
    ) STRICT""",
    "CREATE INDEX xml_nodes_parent_name_idx ON xml_nodes(parent_id,namespace,name)",
    "CREATE INDEX xml_nodes_snapshot_name_idx ON xml_nodes(snapshot_id,section,namespace,name,id)",
    """CREATE TABLE xml_attributes (
        node_id INTEGER NOT NULL REFERENCES xml_nodes(id),
        name TEXT NOT NULL,
        value TEXT NOT NULL,
        PRIMARY KEY(node_id,name)
    ) STRICT""",
    """CREATE TABLE xml_text (
        node_id INTEGER NOT NULL REFERENCES xml_nodes(id),
        seq INTEGER NOT NULL,
        value TEXT NOT NULL,
        PRIMARY KEY(node_id,seq)
    ) STRICT""",
    """CREATE TABLE xml_namespaces (
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        seq INTEGER NOT NULL,
        prefix TEXT NOT NULL,
        uri TEXT NOT NULL,
        PRIMARY KEY(snapshot_id,seq)
    ) STRICT""",
    """CREATE TABLE definition_entities (
        node_id INTEGER PRIMARY KEY REFERENCES xml_nodes(id),
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        kind TEXT NOT NULL,
        uuid TEXT,
        identity_state TEXT NOT NULL
            CHECK(identity_state IN ('PRESENT','ABSENT','EMPTY','AMBIGUOUS','INDETERMINATE'))
    ) STRICT""",
    "CREATE INDEX definition_entities_lookup_idx ON definition_entities(snapshot_id,kind,uuid)",
    """CREATE TABLE definition_relations (
        id INTEGER PRIMARY KEY,
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        source_node_id INTEGER NOT NULL REFERENCES xml_nodes(id),
        relation_node_id INTEGER NOT NULL REFERENCES xml_nodes(id),
        kind TEXT NOT NULL,
        reference_uuid TEXT,
        target_node_id INTEGER REFERENCES definition_entities(node_id),
        state TEXT NOT NULL CHECK(state IN ('PRESENT','ABSENT','EMPTY','AMBIGUOUS','UNRESOLVED','INDETERMINATE')),
        UNIQUE(relation_node_id)
    ) STRICT""",
    "CREATE INDEX definition_relations_source_idx ON definition_relations(source_node_id,kind)",
    """CREATE TABLE attribute_defaults (
        node_id INTEGER PRIMARY KEY REFERENCES definition_entities(node_id),
        state TEXT NOT NULL CHECK(state IN ('PRESENT','ABSENT','EMPTY','AMBIGUOUS','UNRESOLVED','INDETERMINATE')),
        value_node_id INTEGER REFERENCES xml_nodes(id)
    ) STRICT""",
)
_V4 = (
    """CREATE TABLE sql_items (
        id INTEGER PRIMARY KEY,
        load_id INTEGER NOT NULL REFERENCES loads(id),
        execution_id INTEGER NOT NULL REFERENCES executions(id),
        ordinal INTEGER NOT NULL CHECK(ordinal > 0),
        original_name TEXT NOT NULL,
        original_path TEXT NOT NULL,
        artifact_id INTEGER REFERENCES load_artifacts(id),
        encoding TEXT,
        state TEXT NOT NULL CHECK(state IN ('PENDING','INDETERMINATE','UNSUPPORTED','FAILED','CANCELLED')),
        code TEXT,
        UNIQUE(load_id,ordinal),
        CHECK((state='PENDING' AND code IS NULL AND artifact_id IS NULL)
           OR (state IN ('INDETERMINATE','UNSUPPORTED') AND code IS NOT NULL AND artifact_id IS NOT NULL)
           OR (state IN ('FAILED','CANCELLED') AND code IS NOT NULL AND artifact_id IS NULL))
    ) STRICT""",
    """CREATE TABLE sql_blocks (
        id INTEGER PRIMARY KEY,
        item_id INTEGER NOT NULL REFERENCES sql_items(id),
        ordinal INTEGER NOT NULL CHECK(ordinal > 0),
        marker_start INTEGER NOT NULL,
        marker_end INTEGER NOT NULL,
        statement_start INTEGER NOT NULL,
        statement_end INTEGER NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('INDETERMINATE','UNSUPPORTED')),
        code TEXT NOT NULL,
        root_observed TEXT,
        attribute_observed TEXT,
        value_state TEXT NOT NULL CHECK(value_state IN ('EMPTY_LITERAL','NONEMPTY_LITERAL','EXPRESSION','UNKNOWN')),
        value_start INTEGER,
        value_end INTEGER,
        guard_start INTEGER,
        guard_end INTEGER,
        UNIQUE(item_id,ordinal),
        CHECK(marker_start>=0 AND marker_start<marker_end AND marker_end<=statement_start AND statement_start<statement_end),
        CHECK((value_start IS NULL AND value_end IS NULL) OR (value_start>=statement_start AND value_start<value_end AND value_end<=statement_end)),
        CHECK((guard_start IS NULL AND guard_end IS NULL) OR (guard_start>=statement_start AND guard_start<guard_end AND guard_end<=statement_end))
    ) STRICT""",
    """CREATE TABLE sql_projections (
        block_id INTEGER NOT NULL REFERENCES sql_blocks(id),
        ordinal INTEGER NOT NULL,
        column_name TEXT NOT NULL,
        start_byte INTEGER NOT NULL,
        end_byte INTEGER NOT NULL,
        PRIMARY KEY(block_id,ordinal),
        CHECK(start_byte>=0 AND end_byte>start_byte)
    ) STRICT""",
    "CREATE INDEX sql_blocks_root_idx ON sql_blocks(root_observed,attribute_observed)",
    """CREATE TRIGGER sql_items_correlation_only BEFORE INSERT ON sql_items
        WHEN (SELECT mode FROM loads WHERE id=NEW.load_id)!='CORRELATION'
        OR NOT EXISTS (SELECT 1 FROM executions WHERE id=NEW.execution_id AND load_id=NEW.load_id)
        BEGIN SELECT RAISE(ABORT,'invalid SQL load context'); END""",
)
_V5 = (
    """CREATE TABLE definition_uuid_occurrences (
        node_id INTEGER PRIMARY KEY REFERENCES xml_nodes(id),
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        uuid TEXT NOT NULL
    ) STRICT""",
    "CREATE INDEX definition_uuid_occurrence_idx ON definition_uuid_occurrences(snapshot_id,uuid)",
    """CREATE TABLE sql_observed_evidence (
        block_id INTEGER PRIMARY KEY REFERENCES sql_blocks(id),
        brick_uuid TEXT NOT NULL,
        header_text_id TEXT NOT NULL,
        header_brick TEXT NOT NULL,
        sql_text_id TEXT NOT NULL,
        generator_is_uuid INTEGER NOT NULL CHECK(generator_is_uuid IN (0,1)),
        generator_start INTEGER NOT NULL,
        generator_end INTEGER NOT NULL,
        comment_start INTEGER NOT NULL,
        comment_end INTEGER NOT NULL,
        value_form TEXT NOT NULL CHECK(value_form IN ('NULL','EMPTY_LITERAL','NONEMPTY_LITERAL')),
        review_state TEXT NOT NULL,
        CHECK(comment_start>=0 AND comment_start<generator_start AND generator_start<generator_end AND generator_end<comment_end)
    ) STRICT""",
)
_MIGRATIONS = {1: _V1, 2: _V2, 3: _V3, 4: _V4, 5: _V5}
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
_REQUIRED_V3 = _REQUIRED_V2 | {
    ("table", name) for name in ("catalog_items","snapshots","xml_nodes","xml_attributes","xml_text",
                                "xml_namespaces","definition_entities","definition_relations","attribute_defaults")
} | {
    ("index", name) for name in ("xml_nodes_parent_name_idx","xml_nodes_snapshot_name_idx",
                                 "definition_entities_lookup_idx","definition_relations_source_idx")
}
_REQUIRED_V4 = _REQUIRED_V3 | {
    ("table","sql_items"), ("table","sql_blocks"), ("table","sql_projections"),
    ("index","sql_blocks_root_idx"), ("trigger","sql_items_correlation_only")
}
_REQUIRED_V5 = _REQUIRED_V4 | {
    ("table","definition_uuid_occurrences"), ("index","definition_uuid_occurrence_idx"), ("table","sql_observed_evidence")
}
_REQUIRED = {1: _REQUIRED_V1, 2: _REQUIRED_V2, 3: _REQUIRED_V3, 4: _REQUIRED_V4, 5: _REQUIRED_V5}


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
