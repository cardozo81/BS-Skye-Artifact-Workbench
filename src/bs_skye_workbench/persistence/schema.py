"""DDL interno versionado; nunca recebe SQL importado."""
import sqlite3

APPLICATION_ID = 0x42535742
SCHEMA_VERSION = 7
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
_V6 = (
    """CREATE TABLE saved_catalog_filters (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 120),
 criteria TEXT NOT NULL CHECK(length(criteria)<=4096), actor TEXT NOT NULL, created_utc TEXT NOT NULL
) STRICT""",
    """CREATE TABLE definition_lots (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 120),
 description TEXT NOT NULL CHECK(length(description)<=1000), origin TEXT NOT NULL CHECK(origin IN ('DEV','UAT','SIT','HF','PRD')),
 actor TEXT NOT NULL, created_utc TEXT NOT NULL
) STRICT""",
    """CREATE TABLE definition_lot_revisions (
 id INTEGER PRIMARY KEY, lot_id INTEGER NOT NULL REFERENCES definition_lots(id),
 revision INTEGER NOT NULL CHECK(revision>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','CONFIRMED')),
 actor TEXT NOT NULL, created_utc TEXT NOT NULL, confirmed_utc TEXT, confirmed_actor TEXT,
 UNIQUE(lot_id,revision),
 CHECK((state='DRAFT' AND confirmed_utc IS NULL AND confirmed_actor IS NULL) OR
       (state='CONFIRMED' AND confirmed_utc IS NOT NULL AND confirmed_actor IS NOT NULL))
) STRICT""",
    """CREATE UNIQUE INDEX lot_single_draft_idx ON definition_lot_revisions(lot_id) WHERE state='DRAFT'""",
    """CREATE TABLE definition_lot_members (
 revision_id INTEGER NOT NULL REFERENCES definition_lot_revisions(id),
 artifact_id INTEGER NOT NULL REFERENCES load_artifacts(id),
 snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
 root_uuid TEXT NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 32),
 PRIMARY KEY(revision_id,artifact_id), UNIQUE(revision_id,root_uuid), UNIQUE(revision_id,ordinal)
) STRICT""",
    """CREATE TABLE sql_review_lots (
 load_id INTEGER PRIMARY KEY REFERENCES loads(id),
 revision_id INTEGER NOT NULL REFERENCES definition_lot_revisions(id)
) STRICT""",
    """CREATE TABLE workspace_events (
 id INTEGER PRIMARY KEY, event_code TEXT NOT NULL CHECK(event_code IN ('FILTER_SAVED','LOT_CREATED','LOT_DRAFT_SAVED','LOT_REVISED','LOT_CONFIRMED')),
 filter_id INTEGER REFERENCES saved_catalog_filters(id), revision_id INTEGER REFERENCES definition_lot_revisions(id),
 actor TEXT NOT NULL, occurred_utc TEXT NOT NULL, app_version TEXT NOT NULL,
 CHECK((event_code='FILTER_SAVED' AND filter_id IS NOT NULL AND revision_id IS NULL) OR
 (event_code!='FILTER_SAVED' AND filter_id IS NULL AND revision_id IS NOT NULL))
) STRICT""",
    """CREATE TRIGGER lot_revision_insert_guard BEFORE INSERT ON definition_lot_revisions
 WHEN NEW.state!='DRAFT' OR NEW.revision!=coalesce((SELECT max(revision)+1 FROM definition_lot_revisions WHERE lot_id=NEW.lot_id),1)
 BEGIN SELECT RAISE(ABORT,'invalid lot revision'); END""",
    """CREATE TRIGGER lot_revision_confirm_guard BEFORE UPDATE ON definition_lot_revisions
 WHEN OLD.state!='DRAFT' OR NEW.state!='CONFIRMED' OR NEW.id!=OLD.id OR NEW.lot_id!=OLD.lot_id
 OR NEW.revision!=OLD.revision OR NEW.actor!=OLD.actor OR NEW.created_utc!=OLD.created_utc
 OR NOT EXISTS(SELECT 1 FROM definition_lot_members WHERE revision_id=OLD.id)
 BEGIN SELECT RAISE(ABORT,'invalid lot confirmation'); END""",
    """CREATE TRIGGER lot_member_insert_guard BEFORE INSERT ON definition_lot_members
 WHEN NOT EXISTS(SELECT 1 FROM definition_lot_revisions r JOIN definition_lots l ON l.id=r.lot_id
 JOIN load_artifacts a ON a.id=NEW.artifact_id JOIN loads o ON o.id=a.load_id
 JOIN catalog_items c ON c.artifact_id=a.id AND c.state='SUCCEEDED' AND c.load_id=a.load_id
 JOIN snapshots s ON s.item_id=c.id AND s.id=NEW.snapshot_id
 WHERE r.id=NEW.revision_id AND r.state='DRAFT' AND a.kind='DEFINITION_ZIP'
 AND o.definition_origin=l.origin AND s.identity_state='PRESENT' AND s.root_uuid=NEW.root_uuid
 AND (SELECT count(*) FROM snapshots x WHERE x.item_id=c.id AND x.identity_state='PRESENT')=1
 AND (SELECT count(*) FROM definition_uuid_occurrences u WHERE u.snapshot_id=s.id AND u.uuid=s.root_uuid)<=1)
 BEGIN SELECT RAISE(ABORT,'invalid definition member'); END""",
    """CREATE TRIGGER lot_member_delete_guard BEFORE DELETE ON definition_lot_members
 WHEN (SELECT state FROM definition_lot_revisions WHERE id=OLD.revision_id)!='DRAFT'
 BEGIN SELECT RAISE(ABORT,'confirmed lot is immutable'); END""",
    """CREATE TRIGGER review_lot_insert_guard BEFORE INSERT ON sql_review_lots
 WHEN NOT EXISTS(SELECT 1 FROM loads x JOIN definition_lot_revisions r ON r.id=NEW.revision_id
 JOIN definition_lots l ON l.id=r.lot_id WHERE x.id=NEW.load_id AND x.mode='CORRELATION'
 AND r.state='CONFIRMED' AND x.definition_origin=l.origin)
 OR EXISTS(SELECT 1 FROM catalog_items WHERE load_id=NEW.load_id)
 OR EXISTS(SELECT 1 FROM sql_items WHERE load_id=NEW.load_id)
 BEGIN SELECT RAISE(ABORT,'invalid SQL review context'); END""",
    """CREATE TRIGGER reused_load_no_catalog BEFORE INSERT ON catalog_items
 WHEN EXISTS(SELECT 1 FROM sql_review_lots WHERE load_id=NEW.load_id)
 BEGIN SELECT RAISE(ABORT,'review reuses existing definitions'); END""",
    """CREATE VIEW effective_catalog_items AS
 SELECT c.id,c.load_id,c.execution_id,c.ordinal,c.original_name,c.original_path,c.state,c.artifact_id,c.error_code
 FROM catalog_items c WHERE NOT EXISTS(SELECT 1 FROM sql_review_lots x WHERE x.load_id=c.load_id)
 UNION ALL
 SELECT c.id,x.load_id,c.execution_id,m.ordinal,c.original_name,c.original_path,c.state,c.artifact_id,c.error_code
 FROM sql_review_lots x JOIN definition_lot_members m ON m.revision_id=x.revision_id
 JOIN catalog_items c ON c.artifact_id=m.artifact_id AND c.state='SUCCEEDED'""",
    "CREATE INDEX catalog_items_artifact_idx ON catalog_items(artifact_id)",
    "CREATE INDEX load_artifacts_series_idx ON load_artifacts(kind,original_name,id)",
    "CREATE INDEX lot_members_artifact_idx ON definition_lot_members(artifact_id)",
    "CREATE INDEX lot_members_snapshot_idx ON definition_lot_members(snapshot_id)",
    "CREATE INDEX sql_review_lots_revision_idx ON sql_review_lots(revision_id)",
    """CREATE TABLE retained_sql_sources (
 content_sha256 TEXT PRIMARY KEY REFERENCES artifact_contents(sha256),
 payload BLOB NOT NULL CHECK(length(payload) BETWEEN 1 AND 8388608)
) STRICT""",
    """CREATE TRIGGER retained_sql_size_guard BEFORE INSERT ON retained_sql_sources
 WHEN length(NEW.payload)!=(SELECT size_bytes FROM artifact_contents WHERE sha256=NEW.content_sha256)
 BEGIN SELECT RAISE(ABORT,'retained SQL size mismatch'); END""",
    """CREATE TRIGGER retained_sql_no_update BEFORE UPDATE ON retained_sql_sources
 BEGIN SELECT RAISE(ABORT,'retained source is immutable'); END""",
    """CREATE TRIGGER retained_sql_no_delete BEFORE DELETE ON retained_sql_sources
 BEGIN SELECT RAISE(ABORT,'retained source is immutable'); END""",
    """CREATE TABLE sql_review_block_links (
 block_id INTEGER PRIMARY KEY REFERENCES sql_blocks(id),
 revision_id INTEGER NOT NULL REFERENCES definition_lot_revisions(id),
 artifact_id INTEGER,
 state TEXT NOT NULL CHECK(state IN ('ROOT_OBSERVED_UNCONFIRMED','ROOT_NOT_IN_LOT','INDETERMINATE')),
 FOREIGN KEY(revision_id,artifact_id) REFERENCES definition_lot_members(revision_id,artifact_id),
 CHECK((state='ROOT_OBSERVED_UNCONFIRMED' AND artifact_id IS NOT NULL) OR
 (state!='ROOT_OBSERVED_UNCONFIRMED' AND artifact_id IS NULL))
) STRICT""",
    """CREATE TRIGGER block_link_guard BEFORE INSERT ON sql_review_block_links
 WHEN NOT EXISTS(SELECT 1 FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id JOIN sql_review_lots x ON x.load_id=i.load_id
 WHERE b.id=NEW.block_id AND x.revision_id=NEW.revision_id)
 OR (NEW.artifact_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM definition_lot_members m JOIN sql_blocks b ON b.id=NEW.block_id
 WHERE m.revision_id=NEW.revision_id AND m.artifact_id=NEW.artifact_id AND m.root_uuid=b.root_observed))
 BEGIN SELECT RAISE(ABORT,'invalid block link'); END""",
    """CREATE TRIGGER block_link_no_update BEFORE UPDATE ON sql_review_block_links
 BEGIN SELECT RAISE(ABORT,'block link is immutable'); END""",
    """CREATE TRIGGER block_link_no_delete BEFORE DELETE ON sql_review_block_links
 BEGIN SELECT RAISE(ABORT,'block link is immutable'); END""",
    """CREATE TRIGGER filter_no_update BEFORE UPDATE ON saved_catalog_filters BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER filter_no_delete BEFORE DELETE ON saved_catalog_filters BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER lot_no_update BEFORE UPDATE ON definition_lots BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER lot_no_delete BEFORE DELETE ON definition_lots BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER review_lot_no_update BEFORE UPDATE ON sql_review_lots BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER review_lot_no_delete BEFORE DELETE ON sql_review_lots BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER workspace_event_no_update BEFORE UPDATE ON workspace_events BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER workspace_event_no_delete BEFORE DELETE ON workspace_events BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER lot_revision_no_delete BEFORE DELETE ON definition_lot_revisions BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER lot_member_no_update BEFORE UPDATE ON definition_lot_members BEGIN SELECT RAISE(ABORT,'replace draft members instead'); END""",
    """CREATE TRIGGER lot_artifact_guard BEFORE UPDATE ON load_artifacts
 WHEN EXISTS(SELECT 1 FROM definition_lot_members WHERE artifact_id=OLD.id)
 BEGIN SELECT RAISE(ABORT,'referenced occurrence is immutable'); END""",
    """CREATE TRIGGER lot_snapshot_guard BEFORE UPDATE ON snapshots
 WHEN EXISTS(SELECT 1 FROM definition_lot_members WHERE snapshot_id=OLD.id)
 BEGIN SELECT RAISE(ABORT,'referenced snapshot is immutable'); END""",
    """CREATE TRIGGER lot_item_guard BEFORE UPDATE ON catalog_items
 WHEN EXISTS(SELECT 1 FROM definition_lot_members WHERE artifact_id=OLD.artifact_id)
 BEGIN SELECT RAISE(ABORT,'referenced item is immutable'); END""",
)
_V7 = (
    """CREATE TABLE sql_functional_review (
        block_id INTEGER PRIMARY KEY REFERENCES sql_blocks(id),
        start_line INTEGER NOT NULL CHECK(start_line>=1),
        end_line INTEGER NOT NULL CHECK(end_line>=start_line),
        value_line INTEGER CHECK(value_line BETWEEN start_line AND end_line),
        default_state TEXT NOT NULL CHECK(default_state IN ('PRESENT','ABSENT','EMPTY','AMBIGUOUS','UNRESOLVED','INDETERMINATE')),
        default_prefix TEXT CHECK(default_prefix IN ('%{{','%{','%(','(')),
        sql_prefix TEXT CHECK(sql_prefix IN ('%{{','%{','%(','(')),
        CHECK(default_prefix IS NULL OR default_state='PRESENT')
    ) STRICT""",
    """CREATE TRIGGER functional_review_no_update BEFORE UPDATE ON sql_functional_review
        BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
    """CREATE TRIGGER functional_review_no_delete BEFORE DELETE ON sql_functional_review
        BEGIN SELECT RAISE(ABORT,'history is immutable'); END""",
)
_MIGRATIONS = {1: _V1, 2: _V2, 3: _V3, 4: _V4, 5: _V5, 6: _V6, 7: _V7}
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
_REQUIRED_V6 = _REQUIRED_V5 | {
    ("table","saved_catalog_filters"),
    ("table","definition_lots"),
    ("table","definition_lot_revisions"),
    ("index","lot_single_draft_idx"),
    ("table","definition_lot_members"),
    ("table","sql_review_lots"),
    ("table","workspace_events"),
    ("trigger","lot_revision_insert_guard"),
    ("trigger","lot_revision_confirm_guard"),
    ("trigger","lot_member_insert_guard"),
    ("trigger","lot_member_delete_guard"),
    ("trigger","review_lot_insert_guard"),
    ("trigger","reused_load_no_catalog"),
    ("view","effective_catalog_items"),
    ("trigger","filter_no_update"),
    ("trigger","filter_no_delete"),
    ("trigger","lot_no_update"),
    ("trigger","lot_no_delete"),
    ("trigger","review_lot_no_update"),
    ("trigger","review_lot_no_delete"),
    ("trigger","workspace_event_no_update"),
    ("trigger","workspace_event_no_delete"),
    ("trigger","lot_revision_no_delete"),
    ("trigger","lot_member_no_update"),
    ("index","catalog_items_artifact_idx"), ("index","load_artifacts_series_idx"),
    ("index","lot_members_artifact_idx"), ("index","lot_members_snapshot_idx"), ("index","sql_review_lots_revision_idx"),
    ("table","retained_sql_sources"), ("trigger","retained_sql_size_guard"),
    ("trigger","retained_sql_no_update"), ("trigger","retained_sql_no_delete"),
    ("table","sql_review_block_links"), ("trigger","block_link_guard"),
    ("trigger","block_link_no_update"), ("trigger","block_link_no_delete"),
    ("trigger","lot_artifact_guard"), ("trigger","lot_snapshot_guard"), ("trigger","lot_item_guard")
}
_REQUIRED_V7 = _REQUIRED_V6 | {
    ("table","sql_functional_review"), ("trigger","functional_review_no_update"), ("trigger","functional_review_no_delete")
}
_REQUIRED = {1: _REQUIRED_V1, 2: _REQUIRED_V2, 3: _REQUIRED_V3, 4: _REQUIRED_V4, 5: _REQUIRED_V5, 6: _REQUIRED_V6, 7: _REQUIRED_V7}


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
