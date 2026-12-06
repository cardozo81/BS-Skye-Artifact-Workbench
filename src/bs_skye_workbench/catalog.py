"""Catálogo local: persistência incremental e resolução semântica por snapshot."""
from dataclasses import dataclass
import re
from itertools import batched, chain
from time import perf_counter

from .config import IngestLimits
from .domain.contracts import LoadContext, LoadMode
from .ingestion import BatchBudget, IngestError, stream_archive
from .operational import ExecutionState, OperationalService
from .timekeeping import utc_now
from .transport import open_local_source
from .sources import normalize_source
from .windows import WindowsControlError

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
# Only evidenced element names. Other nodes remain available in the structural catalog.
ENTITY_KINDS = ("ProductPolicyAttribute", "ProductBrick", "ProductValue", "ProductText", "ProductValueRange",
                "DefinitionResource", "DefinitionBusinessObjectContext", "ProductBackendInfo",
                "DefinitionDependencyDefaultValue", "DefinitionDependencyToDependency", "DefinitionDependencyVisibility")
RELATION_TYPES = {
    "DefinitionValueRelation": ("DefinitionValueUUID", "ProductValue"),
    "ProductTextRelation": ("ProductTextUUID", "ProductText"),
    "ProductValueRangeRelation": ("ProductValueRangeUUID", "ProductValueRange"),
    "DefinitionResourceRelation": ("DefinitionResourceUUID", "DefinitionResource"),
    "DefinitionBusinessObjectContextRelation": ("ContextUUID", "DefinitionBusinessObjectContext"),
}


class Cancelled(IngestError):
    pass


def _qualified(name):
    namespace, sep, local = name.rpartition("}")
    return (namespace, local) if sep else ("", name)


class SnapshotWriter:
    """Bounded event batches in the existing per-archive transaction.

    IDs are allocated in encounter order by the single SQLite writer.
    Parents are inserted before children; closed nodes in the current batch
    are inserted with end_seq already populated.
    """
    MAX_ROWS = 2048
    MAX_CHARS = 2 * 1024**2

    def __init__(self, db, item_id, check, report):
        self.check, self.report = check, report
        self.next_report = 0
        self.db, self.item_id = db, item_id
        self.snapshot = None
        self.stack = []
        self.seq = 0
        self.next_id = db.execute("SELECT coalesce(max(id),0)+1 FROM xml_nodes").fetchone()[0]
        self.nodes = []
        self.rows = 0
        self.attributes = []
        self.text = []
        self.namespaces = []
        self.ends = []
        self.chars = 0
        self.flush_seconds = 0.0
        self.resolution_seconds = 0.0
        self.node_count = 0

    def flush(self):
        self.check()
        started = perf_counter()
        if started >= self.next_report:
            self.report("xml", self.node_count)
            self.next_report = started + 0.25
        for statement, rows, width in (
            ("INSERT INTO xml_nodes(id,snapshot_id,parent_id,seq,end_seq,namespace,name,section) VALUES ", self.nodes, 8),
            ("INSERT INTO xml_attributes VALUES ", self.attributes, 3),
            ("INSERT INTO xml_text VALUES ", self.text, 3),
            ("INSERT INTO xml_namespaces VALUES ", self.namespaces, 4),
        ):
            if not rows:
                continue
            one = "(" + ",".join("?" * width) + ")"
            # Reuse just two statement shapes per table, at most 512 parameters.
            full = len(rows) // 64 * 64
            if full:
                self.db.executemany(statement + ",".join([one] * 64),
                    (tuple(chain.from_iterable(rows[i:i+64])) for i in range(0, full, 64)))
            if full < len(rows):
                self.db.executemany(statement + one, rows[full:])
        if self.ends:
            self.db.executemany("UPDATE xml_nodes SET end_seq=? WHERE id=?", self.ends)
        self.nodes.clear()
        self.rows = 0
        self.attributes.clear()
        self.text.clear()
        self.namespaces.clear()
        self.ends.clear()
        self.chars = 0
        self.flush_seconds += perf_counter() - started

    def emit(self, member, kind, name="", attrs=None, text="", size=0):
        if self.snapshot is None:
            self.snapshot = self.db.execute("INSERT INTO snapshots(item_id,member_name) VALUES (?,?)",
                                            (self.item_id,member)).lastrowid
            self.seq = 0
        self.seq += 1
        if kind == "namespace":
            self.namespaces.append((self.snapshot,self.seq,name,text))
            self.chars += len(name) + len(text)
        elif kind == "start":
            ns, name = _qualified(name) if "}" in name else ("", name)
            parent = self.stack[-1] if self.stack else None
            section = parent[1] if parent else "CURRENT"
            if section == "CURRENT" and name in ("History","Comments"):
                section = "HISTORY" if name == "History" else "COMMENTS"
            node = self.next_id
            self.next_id += 1
            self.node_count += 1
            row = [node,self.snapshot,parent[0] if parent else None,self.seq,None,ns,name,section]
            self.nodes.append(row)
            if attrs:
                for key, value in attrs.items():
                    self.attributes.append((node, key, value))
                self.rows += len(attrs)
            self.chars += size - bool(ns)
            self.stack.append((node,section))
        elif kind == "text":
            if self.stack:
                self.text.append((self.stack[-1][0],self.seq,text))
                self.chars += len(text)
        elif kind == "end":
            node,_ = self.stack.pop()
            # Current batch is a contiguous suffix of allocated node IDs.
            offset = node - self.next_id
            if -offset <= len(self.nodes):
                self.nodes[offset][4] = self.seq
                return
            self.ends.append((self.seq,node))
        elif kind == "document_end":
            if self.stack:
                raise IngestError("XML_INCOMPLETE")
            self.flush()
            self.report('resolution', self.node_count)
            started = perf_counter()
            try:
                resolve_snapshot(self.db, self.snapshot, self.check)
            finally:
                self.resolution_seconds += perf_counter() - started
            self.snapshot = None
            self.next_report = 0
            return
        self.rows += 1
        if self.rows >= self.MAX_ROWS or self.chars >= self.MAX_CHARS:
            self.flush()


# Numeric sentinels cannot collide with TEXT in the STRICT xml_text table.
# Only a single direct child is eligible. The parent/name index supplies
# cardinality without sorting siblings or multiplying rows by text fragments.
_UUID_FIELDS = """
    CASE WHEN c.id IS NULL THEN 0
         WHEN EXISTS (SELECT 1 FROM xml_nodes WHERE parent_id=p.id AND namespace=''
                      AND name=c.name LIMIT 1 OFFSET 1) THEN 1
         WHEN EXISTS (SELECT 1 FROM xml_nodes WHERE parent_id=c.id) THEN 2
         WHEN EXISTS (SELECT 1 FROM xml_text WHERE node_id=c.id LIMIT 1 OFFSET 1) THEN 3
         ELSE (SELECT substr(value,1,37) FROM xml_text WHERE node_id=c.id LIMIT 1)
    END"""


def _identity(db, child, value):
    if value == 0:
        return "ABSENT", None
    if value == 1:
        return "AMBIGUOUS", None
    if value == 2:
        return "INDETERMINATE", None
    if value == 3:
        value = ""
        for part, in db.execute("SELECT substr(value,1,37) FROM xml_text WHERE node_id=? ORDER BY seq", (child,)):
            value += part
            if len(value) > 36:
                return "INDETERMINATE", None
    if not value:
        return "EMPTY", None
    # The strict ASCII shape already fixes all hyphens and hex digits.
    return ("PRESENT", value.lower()) if _UUID.fullmatch(value) else ("INDETERMINATE", None)


def _index_identities(db, snapshot, root, check):
    state, uid = "ABSENT", None
    kinds = ",".join("?" for _ in ENTITY_KINDS)
    rows = db.execute(f"""SELECT p.id,CASE WHEN p.name IN ({kinds}) THEN p.name END,c.id,{_UUID_FIELDS}
        FROM xml_nodes c CROSS JOIN xml_nodes p ON p.id=c.parent_id
        WHERE c.snapshot_id=? AND c.section='CURRENT' AND c.namespace='' AND c.name='UUID'
          AND p.section='CURRENT' AND p.namespace=''
          AND c.id=(SELECT id FROM xml_nodes WHERE parent_id=p.id AND namespace='' AND name='UUID' LIMIT 1)
        ORDER BY c.id""", (*ENTITY_KINDS, snapshot))
    for group in batched(rows, 512):
        check()
        occurrences, entities = [], []
        for node, kind, child, raw in group:
            status, value = _identity(db, child, raw)
            if node == root:
                state, uid = status, value
            if value is not None:
                occurrences.append((node, snapshot, value))
            if kind is not None:
                entities.append((node, snapshot, kind, value, status))
        if occurrences:
            db.executemany("INSERT INTO definition_uuid_occurrences VALUES (?,?,?)", occurrences)
        if entities:
            db.executemany("INSERT INTO definition_entities VALUES (?,?,?,?,?)", entities)
    if uid and db.execute("""SELECT 1 FROM definition_uuid_occurrences
            WHERE snapshot_id=? AND uuid=? AND node_id!=? LIMIT 1""", (snapshot, uid, root)).fetchone():
        state = "AMBIGUOUS"
    db.execute("UPDATE snapshots SET root_uuid=?,identity_state=? WHERE id=?", (uid, state, snapshot))
    for kind in ENTITY_KINDS:
        check()
        db.execute("""INSERT INTO definition_entities
            SELECT n.id,n.snapshot_id,n.name,NULL,'ABSENT' FROM xml_nodes n
            WHERE n.snapshot_id=? AND n.section='CURRENT' AND n.namespace='' AND n.name=?
              AND NOT EXISTS (SELECT 1 FROM definition_entities WHERE node_id=n.id)""", (snapshot, kind))
    db.execute("""UPDATE definition_entities AS e SET identity_state='AMBIGUOUS'
                  WHERE snapshot_id=? AND uuid IS NOT NULL AND EXISTS (
                  SELECT 1 FROM definition_uuid_occurrences d WHERE d.snapshot_id=e.snapshot_id
                  AND d.uuid=e.uuid AND d.node_id!=e.node_id)""", (snapshot,))


def _relations(db, snapshot, check):
    # Preserve relation IDs by kind then node ID. All duplicate targets are
    # already AMBIGUOUS across kinds, so no duplicate can be chosen as PRESENT.
    for kind, (reference, target_kind) in RELATION_TYPES.items():
        check()
        rows = db.execute(f"""SELECT p.id,p.parent_id,c.id,{_UUID_FIELDS}
            FROM xml_nodes p LEFT JOIN xml_nodes c ON c.id=(
                SELECT id FROM xml_nodes WHERE parent_id=p.id AND namespace='' AND name=? LIMIT 1)
            WHERE p.snapshot_id=? AND p.section='CURRENT' AND p.namespace='' AND p.name=?
              AND p.parent_id IS NOT NULL ORDER BY p.id""", (reference, snapshot, kind))
        for group in batched(rows, 512):
            check()
            params = []
            for node, parent, child, raw in group:
                state, ref = _identity(db, child, raw)
                params.append((snapshot, parent, node, kind, ref, state, target_kind))
            db.executemany("""INSERT INTO definition_relations
                (snapshot_id,source_node_id,relation_node_id,kind,reference_uuid,target_node_id,state)
                SELECT ?1,?2,?3,?4,?5,CASE WHEN e.identity_state='PRESENT' THEN e.node_id END,
                    CASE WHEN ?6!='PRESENT' THEN ?6 WHEN e.node_id IS NULL THEN 'UNRESOLVED'
                         ELSE e.identity_state END
                FROM (SELECT 1) LEFT JOIN definition_entities e
                  ON e.snapshot_id=?1 AND e.kind=?7 AND e.uuid=?5 LIMIT 1""", params)


def _defaults(db, snapshot):
    db.execute("""WITH resolved AS (
        SELECT e.node_id, v.id AS value_id,
            CASE WHEN r.id IS NULL THEN 'ABSENT'
                 WHEN EXISTS (SELECT 1 FROM definition_relations WHERE source_node_id=e.node_id
                              AND kind='DefinitionValueRelation' LIMIT 1 OFFSET 1) THEN 'AMBIGUOUS'
                 WHEN r.state!='PRESENT' THEN r.state
                 WHEN v.id IS NULL THEN 'ABSENT'
                 WHEN EXISTS (SELECT 1 FROM xml_nodes WHERE parent_id=r.target_node_id
                              AND namespace='' AND name='Value' LIMIT 1 OFFSET 1) THEN 'AMBIGUOUS'
                 WHEN EXISTS (SELECT 1 FROM xml_nodes WHERE parent_id=v.id) THEN 'INDETERMINATE'
                 WHEN EXISTS (SELECT 1 FROM xml_text WHERE node_id=v.id AND value!='') THEN 'PRESENT'
                 ELSE 'EMPTY' END AS state
        FROM definition_entities e
        LEFT JOIN definition_relations r ON r.id=(SELECT id FROM definition_relations
            WHERE source_node_id=e.node_id AND kind='DefinitionValueRelation' LIMIT 1)
        LEFT JOIN xml_nodes v ON v.id=(SELECT id FROM xml_nodes
            WHERE parent_id=r.target_node_id AND namespace='' AND name='Value' LIMIT 1)
        WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute')
        INSERT INTO attribute_defaults
        SELECT node_id,state,CASE WHEN state IN ('PRESENT','EMPTY') THEN value_id END FROM resolved""",
        (snapshot,))


def resolve_snapshot(db, snapshot, check=lambda: None):
    roots = db.execute("""SELECT id,namespace,name FROM xml_nodes
        WHERE snapshot_id=? AND parent_id IS NULL LIMIT 2""", (snapshot,)).fetchall()
    if len(roots) != 1:
        raise IngestError("XML_ROOT_INVALID")
    root, ns, root_name = roots[0]
    if root_name in ("History", "Comments"):
        if ns:
            raise IngestError("XML_ROOT_NAMESPACE_UNCONFIRMED")
        return
    if ns or root_name not in ("Product", "Definition"):
        raise IngestError("DEFINITION_ROOT_UNCONFIRMED")
    _index_identities(db, snapshot, root, check)
    _relations(db, snapshot, check)
    check()
    _defaults(db, snapshot)
    check()


@dataclass(frozen=True,slots=True)
class BatchResult:
    load_id: int
    total: int
    succeeded: int
    failed: int
    cancelled: int


class CatalogService:
    def __init__(self, operational: OperationalService, *, limits=IngestLimits(), opener=open_local_source, report_metric=lambda metric:None):
        self.ops=operational
        self.db=operational._db
        self.limits=limits
        self.opener=opener
        self.report_metric=report_metric
        self.report_stage = lambda stage, nodes: None

    def ingest(self, context: LoadContext, sources, *, progress=lambda done,total:None, cancelled=lambda:False):
        if context.mode is not LoadMode.CATALOG:
            raise ValueError("Selecione uma carga Catálogo.")
        return self._ingest_definitions(context,sources,progress=progress,cancelled=cancelled)

    def _ingest_definitions(self, context, sources, *, progress, cancelled):
        sources=tuple(normalize_source(p,".zip") for p in sources)
        if not 1<=len(sources)<=self.limits.max_files:
            raise ValueError("Selecione uma carga Catálogo e quantidade válida de arquivos.")
        load=self.ops.create_load(context)
        run=self.ops.start_execution(load,"CATALOG_INGEST" if context.mode is LoadMode.CATALOG else "CORRELATION_DEFINITIONS")
        budget=BatchBudget(self.limits)
        success=failed=stopped=0
        def check():
            if cancelled():
                raise Cancelled("CANCELLED")
        try:
            progress(0,len(sources))
            with self.ops._transaction():
                self.db.executemany("INSERT INTO catalog_items(load_id,execution_id,ordinal,original_name,original_path,state) VALUES (?,?,?,?,?,'PENDING')",
                                    ((load,run,ordinal,path.name,path.original_path or "") for ordinal,path in enumerate(sources,1)))
            for ordinal,path in enumerate(sources,1):
                item=self.db.execute("SELECT id FROM catalog_items WHERE load_id=? AND ordinal=?",(load,ordinal)).fetchone()[0]
                started=perf_counter()
                archive_seconds=0.0
                writer=None
                expanded=0
                metric_state="SUCCEEDED"
                try:
                    check()
                    with self.opener(path.path) as source, self.ops._transaction():
                        writer=SnapshotWriter(self.db, item, check, self.report_stage)
                        archive_started=perf_counter()
                        try:
                            result=stream_archive(source,writer.emit,budget=budget,check_cancel=check)
                        finally:
                            archive_seconds=perf_counter()-archive_started
                        check()
                        self.report_stage('finalize', writer.node_count)
                        expanded=result.expanded_bytes
                        root_counts=dict(self.db.execute("""SELECT n.name,count(*) FROM xml_nodes n JOIN snapshots s ON s.id=n.snapshot_id
                            WHERE s.item_id=? AND n.parent_id IS NULL GROUP BY n.name""",(item,)))
                        if root_counts.get("Product",0)+root_counts.get("Definition",0)!=1 or any(root_counts.get(k,0)>1 for k in ("History","Comments")):
                            raise IngestError("DEFINITION_MEMBER_AMBIGUOUS")
                        count=self.db.execute("SELECT count(*) FROM snapshots WHERE item_id=? AND identity_state='PRESENT'",(item,)).fetchone()[0]
                        if count!=1:
                            raise IngestError("DEFINITION_IDENTITY_UNCONFIRMED")
                        if not self.db.execute("""SELECT 1 FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
                                                   WHERE s.item_id=? AND s.identity_state='PRESENT' LIMIT 1""",(item,)).fetchone():
                            raise IngestError("DEFINITION_STRUCTURE_UNCONFIRMED")
                        if not path.matches(result.sha256,result.size_bytes):
                            raise IngestError("UPLOAD_SOURCE_CHANGED")
                        self.db.execute("INSERT INTO artifact_contents VALUES (?,?) ON CONFLICT(sha256) DO NOTHING",(result.sha256,result.size_bytes))
                        if self.db.execute("SELECT size_bytes FROM artifact_contents WHERE sha256=?",(result.sha256,)).fetchone()[0]!=result.size_bytes:
                            raise IngestError("CONTENT_IDENTITY_CONFLICT")
                        artifact=self.db.execute("INSERT INTO load_artifacts(load_id,content_sha256,ordinal,kind,source_kind,original_name,original_path) VALUES (?,?,?,'DEFINITION_ZIP',?,?,?)",
                                                 (load,result.sha256,ordinal,path.kind,path.name,path.original_path)).lastrowid
                        self.db.execute("UPDATE catalog_items SET state='SUCCEEDED',artifact_id=? WHERE id=?",(artifact,item))
                        self.ops._audit(load,"CATALOG_ITEM_SUCCEEDED",utc_now(),run)
                    success+=1
                except (IngestError,OSError,WindowsControlError) as exc:
                    state="CANCELLED" if isinstance(exc,Cancelled) else "FAILED"
                    metric_state=state
                    code=str(exc) if isinstance(exc,IngestError) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}",str(exc)) else "SOURCE_IO_ERROR"
                    with self.ops._transaction():
                        self.db.execute("UPDATE catalog_items SET state=?,error_code=? WHERE id=?",(state,code,item))
                        self.ops._audit(load,"CATALOG_ITEM_"+state,utc_now(),run)
                    if state=="CANCELLED":
                        stopped+=1
                    else:
                        failed+=1
                # Sanitized, bounded telemetry for the active session; no payloads.
                self.report_metric({"ordinal":ordinal,"state":metric_state,
                    "total_ms":round((perf_counter()-started)*1000),
                    "archive_ms":round(archive_seconds*1000),
                    "sqlite_flush_ms":round(writer.flush_seconds*1000) if writer else 0,
                    "resolution_ms":round(writer.resolution_seconds*1000) if writer else 0,
                    "observed_nodes":writer.node_count if writer else 0,
                    "expanded_bytes":expanded})
                progress(ordinal,len(sources))
            self.ops.finish_execution(run,state=ExecutionState.FAILED if failed or stopped else ExecutionState.SUCCEEDED,
                                      error_code="CATALOG_INCOMPLETE" if failed or stopped else None)
        except BaseException:
            with self.ops._transaction():
                self.db.execute("UPDATE catalog_items SET state='FAILED',error_code='CATALOG_ABORTED' WHERE execution_id=? AND state='PENDING'",(run,))
            if run in self.ops._started:
                self.ops.finish_execution(run,state=ExecutionState.FAILED,error_code="CATALOG_ABORTED")
            raise
        return BatchResult(load,len(sources),success,failed,stopped)

    def loads(self, *, after=0, limit=100):
        return self.db.execute("""SELECT l.id,l.definition_origin,l.created_utc,l.actor,
              (SELECT count(*) FROM catalog_items i WHERE i.load_id=l.id),
              (SELECT count(*) FROM catalog_items i WHERE i.load_id=l.id AND i.state='SUCCEEDED')
              FROM loads l WHERE l.mode='CATALOG' AND l.id>? ORDER BY l.id LIMIT ?""",(after,self._limit(limit))).fetchall()

    @staticmethod
    def _limit(limit):
        if type(limit) is not int or not 1<=limit<=500:
            raise ValueError("Limite de consulta inválido.")
        return limit

    def items(self,load,*,after=0,limit=100):
        return self.db.execute("SELECT id,ordinal,original_name,state,error_code FROM catalog_items WHERE load_id=? AND id>? ORDER BY id LIMIT ?",(load,after,self._limit(limit))).fetchall()

    def snapshots(self,item,*,after=0,limit=100):
        return self.db.execute("""SELECT s.id,s.member_name,s.root_uuid,s.identity_state,n.name FROM snapshots s
                                  JOIN catalog_items i ON i.id=s.item_id AND i.state='SUCCEEDED'
                                  JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
                                  WHERE s.item_id=? AND s.id>? ORDER BY s.id LIMIT ?""",(item,after,self._limit(limit))).fetchall()

    def nodes(self,snapshot,*,section="CURRENT",after=0,limit=100):
        if section not in ("CURRENT","HISTORY","COMMENTS"):
            raise ValueError("Seção inválida.")
        return self.db.execute("""SELECT n.id,n.parent_id,n.name,n.namespace,e.uuid,e.identity_state,CASE WHEN e.kind='ProductPolicyAttribute' THEN coalesce(d.state,'INDETERMINATE') ELSE d.state END,d.value_node_id
              FROM xml_nodes n LEFT JOIN definition_entities e ON e.node_id=n.id LEFT JOIN attribute_defaults d ON d.node_id=n.id
              WHERE n.snapshot_id=? AND n.section=? AND n.id>? ORDER BY n.id LIMIT ?""",(snapshot,section,after,self._limit(limit))).fetchall()

    def text_fragments(self,node,*,after=0,limit=100):
        return self.db.execute("SELECT seq,value FROM xml_text WHERE node_id=? AND seq>? ORDER BY seq LIMIT ?",(node,after,self._limit(limit))).fetchall()

    def attributes(self,node):
        return self.db.execute("SELECT name,value FROM xml_attributes WHERE node_id=? ORDER BY name",(node,)).fetchall()

    def relations(self,node,*,after=0,limit=100):
        return self.db.execute("SELECT id,kind,reference_uuid,target_node_id,state FROM definition_relations WHERE source_node_id=? AND id>? ORDER BY id LIMIT ?",(node,after,self._limit(limit))).fetchall()

    def executions(self,load,*,after=0,limit=100):
        return self.db.execute("SELECT id,operation,started_utc,finished_utc,duration_ms,state,error_code FROM executions WHERE load_id=? AND id>? ORDER BY id LIMIT ?",(load,after,self._limit(limit))).fetchall()

    def audit(self,load,*,after=0,limit=100):
        return self.db.execute("SELECT id,occurred_utc,actor,event_code,execution_id FROM audit_events WHERE load_id=? AND id>? ORDER BY id LIMIT ?",(load,after,self._limit(limit))).fetchall()
