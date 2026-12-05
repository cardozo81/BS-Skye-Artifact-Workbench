"""Catálogo local: persistência incremental e resolução semântica por snapshot."""
from dataclasses import dataclass
import re
import sqlite3
from time import perf_counter
from uuid import UUID

from .config import IngestLimits
from .domain.contracts import LoadContext, LoadMode
from .ingestion import BatchBudget, IngestError, XmlEvent, inspect_archive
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

    def __init__(self, db, item_id):
        self.db, self.item_id = db, item_id
        self.snapshot = None
        self.stack = []
        self.seq = 0
        self.next_id = db.execute("SELECT coalesce(max(id),0)+1 FROM xml_nodes").fetchone()[0]
        self.nodes = []
        self.pending = {}
        self.attributes = []
        self.text = []
        self.namespaces = []
        self.ends = []
        self.chars = 0
        self.flush_seconds = 0.0
        self.resolution_seconds = 0.0
        self.node_count = 0

    def flush(self):
        started = perf_counter()
        self.db.executemany(
            "INSERT INTO xml_nodes(id,snapshot_id,parent_id,seq,end_seq,namespace,name,section) VALUES (?,?,?,?,?,?,?,?)",
            self.nodes)
        self.db.executemany("INSERT INTO xml_attributes VALUES (?,?,?)", self.attributes)
        self.db.executemany("INSERT INTO xml_text VALUES (?,?,?)", self.text)
        self.db.executemany("INSERT INTO xml_namespaces VALUES (?,?,?,?)", self.namespaces)
        self.db.executemany("UPDATE xml_nodes SET end_seq=? WHERE id=?", self.ends)
        self.nodes.clear()
        self.pending.clear()
        self.attributes.clear()
        self.text.clear()
        self.namespaces.clear()
        self.ends.clear()
        self.chars = 0
        self.flush_seconds += perf_counter() - started

    def emit(self, event: XmlEvent):
        if self.snapshot is None:
            self.snapshot = self.db.execute("INSERT INTO snapshots(item_id,member_name) VALUES (?,?)",
                                            (self.item_id,event.member)).lastrowid
            self.seq = 0
        self.seq += 1
        if event.kind == "namespace":
            self.namespaces.append((self.snapshot,self.seq,event.name,event.text))
            self.chars += len(event.name) + len(event.text)
        elif event.kind == "start":
            ns, name = _qualified(event.name)
            parent = self.stack[-1] if self.stack else None
            section = parent[1] if parent else "CURRENT"
            if section == "CURRENT" and name in ("History","Comments"):
                section = "HISTORY" if name == "History" else "COMMENTS"
            node = self.next_id
            self.next_id += 1
            self.node_count += 1
            row = [node,self.snapshot,parent[0] if parent else None,self.seq,None,ns,name,section]
            self.nodes.append(row)
            self.pending[node] = row
            self.attributes.extend((node,k,v) for k,v in event.attributes)
            self.chars += len(ns) + len(name) + sum(len(k)+len(v) for k,v in event.attributes)
            self.stack.append((node,section))
        elif event.kind == "text":
            if self.stack:
                self.text.append((self.stack[-1][0],self.seq,event.text))
                self.chars += len(event.text)
        elif event.kind == "end":
            node,_ = self.stack.pop()
            if node in self.pending:
                self.pending[node][4] = self.seq
            else:
                self.ends.append((self.seq,node))
        elif event.kind == "document_end":
            if self.stack:
                raise IngestError("XML_INCOMPLETE")
            self.flush()
            started = perf_counter()
            try:
                resolve_snapshot(self.db,self.snapshot)
            finally:
                self.resolution_seconds += perf_counter() - started
            self.snapshot = None
        if (len(self.nodes)+len(self.attributes)+len(self.text)+len(self.namespaces)+len(self.ends)
                >= self.MAX_ROWS or self.chars >= self.MAX_CHARS):
            self.flush()


def _children(db, node, ns, name):
    return [r[0] for r in db.execute("SELECT id FROM xml_nodes WHERE parent_id=? AND namespace=? AND name=? ORDER BY seq LIMIT 2",
                                    (node,ns,name))]


def _scalar_state(db, nodes, *, uuid=False):
    if not nodes:
        return "ABSENT",None
    if len(nodes)>1:
        return "AMBIGUOUS",None
    node=nodes[0]
    if db.execute("SELECT 1 FROM xml_nodes WHERE parent_id=? LIMIT 1",(node,)).fetchone():
        return "INDETERMINATE",None
    length=db.execute("SELECT coalesce(sum(length(value)),0) FROM xml_text WHERE node_id=?",(node,)).fetchone()[0]
    if not length:
        return "EMPTY",None
    if uuid:
        if length!=36:
            return "INDETERMINATE",None
        value="".join(r[0] for r in db.execute("SELECT value FROM xml_text WHERE node_id=? ORDER BY seq",(node,)))
        return ("PRESENT",str(UUID(value))) if _UUID.fullmatch(value) else ("INDETERMINATE",None)
    return "PRESENT",None


def resolve_snapshot(db, snapshot):
    roots=db.execute("SELECT id,namespace,name FROM xml_nodes WHERE snapshot_id=? AND parent_id IS NULL LIMIT 2",(snapshot,)).fetchall()
    if len(roots)!=1:
        raise IngestError("XML_ROOT_INVALID")
    root,ns,root_name=roots[0]
    if root_name in ("History","Comments"):
        if ns:
            raise IngestError("XML_ROOT_NAMESPACE_UNCONFIRMED")
        return
    # Definition is the legacy synthetic root; Product is the recovered shape.
    if ns or root_name not in ("Product","Definition"):
        raise IngestError("DEFINITION_ROOT_UNCONFIRMED")
    state,uuid=_scalar_state(db,_children(db,root,ns,"UUID"),uuid=True)
    db.execute("UPDATE snapshots SET root_uuid=?,identity_state=? WHERE id=?",(uuid,state,snapshot))
    # Index every current direct UUID, including unknown element types.
    # A cross-kind collision is ambiguous; no fallback by name.
    for (node,) in db.execute("""SELECT DISTINCT p.id FROM xml_nodes p JOIN xml_nodes child
                ON child.parent_id=p.id AND child.namespace=? AND child.name='UUID'
                WHERE p.snapshot_id=? AND p.section='CURRENT' AND p.namespace=?""",(ns,snapshot,ns)):
        ist,uid=_scalar_state(db,_children(db,node,ns,"UUID"),uuid=True)
        if ist=="PRESENT":
            db.execute("INSERT INTO definition_uuid_occurrences VALUES (?,?,?)",(node,snapshot,uid))
    if uuid is not None and db.execute("SELECT count(*) FROM definition_uuid_occurrences WHERE snapshot_id=? AND uuid=?",(snapshot,uuid)).fetchone()[0]!=1:
        db.execute("UPDATE snapshots SET identity_state='AMBIGUOUS' WHERE id=?",(snapshot,))
    placeholders=",".join("?" for _ in ENTITY_KINDS)
    for node,kind in db.execute(f"SELECT id,name FROM xml_nodes WHERE snapshot_id=? AND section='CURRENT' AND namespace=? AND name IN ({placeholders}) ORDER BY id",(snapshot,ns,*ENTITY_KINDS)):
        est,euuid=_scalar_state(db,_children(db,node,ns,"UUID"),uuid=True)
        db.execute("INSERT INTO definition_entities VALUES (?,?,?,?,?)",(node,snapshot,kind,euuid,est))
    db.execute("""UPDATE definition_entities AS e SET identity_state='AMBIGUOUS'
                  WHERE snapshot_id=? AND uuid IS NOT NULL AND EXISTS (
                  SELECT 1 FROM definition_uuid_occurrences d WHERE d.snapshot_id=e.snapshot_id
                  AND d.uuid=e.uuid AND d.node_id!=e.node_id)""",(snapshot,))
    for kind,(reference,target_kind) in RELATION_TYPES.items():
        for node,parent in db.execute("SELECT id,parent_id FROM xml_nodes WHERE snapshot_id=? AND section='CURRENT' AND namespace=? AND name=? AND parent_id IS NOT NULL ORDER BY id",(snapshot,ns,kind)):
            rs,ref=_scalar_state(db,_children(db,node,ns,reference),uuid=True)
            target=None
            if rs=="PRESENT":
                hits=db.execute("SELECT node_id,identity_state FROM definition_entities WHERE snapshot_id=? AND kind=? AND uuid=? LIMIT 2",(snapshot,target_kind,ref)).fetchall()
                if len(hits)==1 and hits[0][1]=="PRESENT":
                    target=hits[0][0]
                else:
                    rs="AMBIGUOUS" if hits else "UNRESOLVED"
            db.execute("INSERT INTO definition_relations(snapshot_id,source_node_id,relation_node_id,kind,reference_uuid,target_node_id,state) VALUES (?,?,?,?,?,?,?)",
                       (snapshot,parent,node,kind,ref,target,rs))
    for (node,) in db.execute("SELECT node_id FROM definition_entities WHERE snapshot_id=? AND kind='ProductPolicyAttribute'",(snapshot,)):
        rows=db.execute("SELECT state,target_node_id FROM definition_relations WHERE source_node_id=? AND kind='DefinitionValueRelation' LIMIT 2",(node,)).fetchall()
        value_node=None
        if len(rows)>1:
            ds="AMBIGUOUS"
        elif not rows:
            ds="ABSENT"
        else:
            ds,target=rows[0]
            if ds=="PRESENT":
                children=_children(db,target,ns,"Value")
                ds,_=_scalar_state(db,children)
                if ds in ("PRESENT","EMPTY"):
                    value_node=children[0]
        db.execute("INSERT INTO attribute_defaults VALUES (?,?,?)",(node,ds,value_node))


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
                        writer=SnapshotWriter(self.db,item)
                        archive_started=perf_counter()
                        try:
                            result=inspect_archive(source,writer.emit,budget=budget,check_cancel=check)
                        finally:
                            archive_seconds=perf_counter()-archive_started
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
