"""Correlação estática provisória; nenhuma decisão de geração é possível."""
import io
import hashlib
from dataclasses import dataclass
import re

from .catalog import CatalogService, Cancelled
from .functional_review import default_expression, sql_expression, source_lines
from .lots import LotService, SelectionError
from .domain.contracts import LoadContext, LoadMode, Environment
from .operational import ExecutionState
from .sql_static import SqlUnsupported, SqlLimits, analyze_sql
from .timekeeping import utc_now
from .transport import open_local_source
from .sources import normalize_source
from .config import IngestLimits
from .windows import WindowsControlError


def _review_observed(db,load,block,details):
    """Provisional structural checks only, never an authorization."""
    evidence=block.observed
    roots=db.execute("""SELECT s.id,n.id FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
                     JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
                     WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.identity_state='PRESENT'
                     AND s.root_uuid=? AND n.name='Product' AND n.namespace='' LIMIT 2""",
                     (load,block.root_observed)).fetchall()
    if not roots:
        return "DEFINITION_NOT_OBSERVED"
    if len(roots)!=1:
        return "DEFINITION_AMBIGUOUS"
    snapshot,root=roots[0]
    def unique(uid):
        rows=db.execute("SELECT node_id FROM definition_uuid_occurrences WHERE snapshot_id=? AND uuid=? LIMIT 2",(snapshot,uid)).fetchall()
        return rows[0][0] if len(rows)==1 else None
    if unique(block.root_observed)!=root:
        return "DEFINITION_IDENTITY_UNCONFIRMED"
    def entity(kind,uid):
        node=unique(uid)
        if node is None:
            return None
        return db.execute("""SELECT e.node_id,n.parent_id,a.value FROM definition_entities e
                             JOIN xml_nodes n ON n.id=e.node_id
                             LEFT JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
                             WHERE e.snapshot_id=? AND e.node_id=? AND e.kind=? AND e.identity_state='PRESENT'""",
                          (snapshot,node,kind)).fetchone()
    attribute=entity("ProductPolicyAttribute",block.attribute_observed)
    if attribute is None:
        return "ATTRIBUTE_MISSING_OR_AMBIGUOUS"
    brick=entity("ProductBrick",evidence.brick_uuid)
    if brick is None:
        return "BRICK_MISSING_OR_AMBIGUOUS"
    if attribute[1]!=brick[0] or brick[2]!=evidence.header_brick:
        return "BRICK_CONTEXT_MISMATCH"
    if attribute[2]!=evidence.header_text_id or attribute[2]!=evidence.sql_text_id:
        return "TEXT_ID_MISMATCH"
    default=db.execute("SELECT state,value_node_id FROM attribute_defaults WHERE node_id=?",(attribute[0],)).fetchone()
    if default is not None:
        details["default_state"]=default[0]
        if default[0]=="PRESENT":
            details["default_node"]=default[1]
            details["default_prefix"]=default_expression(db,default[1])
        if default[0]=="ABSENT":
            return "DEFAULT_ABSENT_IGNORED"
        if default[0]=="EMPTY":
            return "DEFAULT_EMPTY_IGNORED"
    if default is None or default[0]!="PRESENT":
        return "DEFAULT_NOT_RESOLVED_NONEMPTY"
    if evidence.value_form!="EMPTY_LITERAL":
        return "SQL_VALUE_NOT_EMPTY_LITERAL"
    if not evidence.generator_is_uuid:
        return "GENERATOR_UNCONFIRMED"
    return "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED"


@dataclass(frozen=True, slots=True)
class RetainedScript:
    """Reference to the original import occurrence; never a filesystem path."""
    artifact: int
    name: str
    original_path: str | None
    digest: str
    size: int

    def matches(self,digest,size):
        return self.digest==digest and self.size==size


def retained_inventory(db,load):
    if type(load) is not int or not 0<load<2**63:
        raise SelectionError("Carga de origem inválida.")
    context=db.execute("SELECT definition_origin,sql_destination FROM loads WHERE id=? AND mode='CORRELATION'",(load,)).fetchone()
    if context is None:
        raise SelectionError("Carga de origem não pertence à revisão SQL.")
    rows=db.execute("""SELECT i.id,i.original_name,i.state,a.id,a.content_sha256,c.size_bytes,
           length(r.payload),a.original_name,a.original_path,a.kind,a.load_id,
           CASE WHEN o.mode='CORRELATION' AND o.definition_origin=l.definition_origin
                AND o.sql_destination=l.sql_destination
                AND EXISTS(SELECT 1 FROM sql_items original
                    WHERE original.load_id=a.load_id AND original.artifact_id=a.id
                    AND original.ordinal=a.ordinal AND original.original_name=a.original_name
                    AND original.state IN ('INDETERMINATE','UNSUPPORTED'))
                THEN 1 ELSE 0 END
        FROM sql_items i JOIN loads l ON l.id=i.load_id
        LEFT JOIN load_artifacts a ON a.id=i.artifact_id
        LEFT JOIN loads o ON o.id=a.load_id
        LEFT JOIN artifact_contents c ON c.sha256=a.content_sha256
        LEFT JOIN retained_sql_sources r ON r.content_sha256=a.content_sha256
        WHERE i.load_id=? ORDER BY i.ordinal LIMIT ?""",(load,IngestLimits().max_files+1)).fetchall()
    return context,rows


def retained_available(row):
    return (row[2] in ("INDETERMINATE","UNSUPPORTED") and row[3] is not None
            and row[9]=="SQL_SCRIPT" and row[1]==row[7] and row[11]==1
            and type(row[5]) is int and 0<row[5]<=SqlLimits().max_bytes and row[5]==row[6])


@dataclass(frozen=True, slots=True)
class CorrelationResult:
    load_id: int
    succeeded: int
    failed: int
    cancelled: int
    observed_sql: int


class CorrelationService:
    def __init__(self, ops, *, opener=open_local_source):
        self.ops=ops
        self.db=ops._db
        self.opener=opener
        self.catalog=CatalogService(ops,opener=opener)

    def ingest(self, context: LoadContext, definitions, scripts, *, progress=lambda done,total:None, cancelled=lambda:False):
        definitions=tuple(normalize_source(p,".zip") for p in definitions)
        scripts=tuple(normalize_source(p,".sql") for p in scripts)
        if (context.mode is not LoadMode.CORRELATION or not definitions or not scripts
                or len(definitions)+len(scripts)>self.catalog.limits.max_files):
            raise ValueError("Selecione origem, destino e grupos ZIP/SQL válidos.")
        total=len(definitions)+len(scripts)
        result=self.catalog._ingest_definitions(context,definitions,progress=lambda done,_:progress(done,total),cancelled=cancelled)
        return self._analyze(result.load_id,scripts,len(definitions),result.succeeded,result.failed,result.cancelled,
                             progress=progress,cancelled=cancelled)

    def ingest_lot(self, revision, destination, scripts, *, progress=lambda done,total:None, cancelled=lambda:False):
        scripts=tuple(normalize_source(p,".sql") for p in scripts)
        if not 1<=len(scripts)<=self.catalog.limits.max_files:
            raise ValueError("Selecione arquivos SQL válidos.")
        load=LotService(self.ops).create_review(revision,destination)
        return self._analyze(load,scripts,0,0,0,0,progress=progress,cancelled=cancelled)

    def _retained_bytes(self,source):
        row=self.db.execute("SELECT payload FROM retained_sql_sources WHERE content_sha256=?",(source.digest,)).fetchone()
        if row is None or not source.matches(hashlib.sha256(row[0]).hexdigest(),len(row[0])):
            raise SqlUnsupported("SQL_RETAINED_INTEGRITY")
        return row[0]

    def reanalyze_retained(self,source_load,revision,*,progress=lambda done,total:None,cancelled=lambda:False):
        context,rows=retained_inventory(self.db,source_load)
        if not 1<=len(rows)<=self.catalog.limits.max_files or not all(retained_available(r) for r in rows):
            raise SelectionError("Nem todos os scripts da carga possuem fonte retida válida. Importe as fontes faltantes em nova revisão.")
        if len({r[3] for r in rows})!=len(rows):
            raise SelectionError("Ocorrências repetidas na seleção de fontes.")
        detail=LotService(self.ops).detail(revision)["revision"]
        if detail[6]!="CONFIRMED" or detail[4]!=context[0]:
            raise SelectionError("Escolha lote confirmado do mesmo ambiente de origem.")
        scripts=tuple(RetainedScript(r[3],r[1],r[8],r[4],r[5]) for r in rows)
        # Check every source before creating a new load; at most one BLOB in memory.
        for script in scripts:
            if cancelled():
                raise SelectionError("Reanálise cancelada antes de criar carga.")
            try:
                self._retained_bytes(script)
            except SqlUnsupported:
                raise SelectionError("Integridade da fonte SQL retida não confirmada.") from None
        load=LotService(self.ops).create_review(revision,Environment(context[1]))
        return self._analyze(load,scripts,0,0,0,0,progress=progress,cancelled=cancelled,reused=True)

    def _analyze(self,load,scripts,offset,prior_success,prior_failed,prior_cancelled,*,progress,cancelled,reused=False):
        total=offset+len(scripts)
        run=self.ops.start_execution(load,"CORRELATION_SQL_REANALYSIS" if reused else "CORRELATION_SQL_ANALYSIS")
        success=failed=stopped=0
        def check():
            if cancelled():
                raise Cancelled("CANCELLED")
        try:
            with self.ops._transaction():
                self.db.executemany("INSERT INTO sql_items(load_id,execution_id,ordinal,original_name,original_path,state) VALUES (?,?,?,?,?,'PENDING')",
                    ((load,run,i,p.name,p.original_path or "") for i,p in enumerate(scripts,offset+1)))
            for ordinal,path in enumerate(scripts,offset+1):
                item=self.db.execute("SELECT id FROM sql_items WHERE load_id=? AND ordinal=?",(load,ordinal)).fetchone()[0]
                try:
                    check()
                    if reused:
                        raw=self._retained_bytes(path)
                    else:
                        with self.opener(path.path) as stream:
                            stream.seek(0,2)
                            size=stream.tell()
                            if not 0<size<=SqlLimits().max_bytes:
                                raise SqlUnsupported("SQL_FILE_SIZE")
                            stream.seek(0)
                            raw=stream.read(SqlLimits().max_bytes+1)
                        if len(raw)!=size:
                            raise SqlUnsupported("SQL_SOURCE_CHANGED")
                    analysis=analyze_sql(io.BytesIO(raw),check_cancel=check)
                    lines=source_lines(raw,analysis.encoding,analysis.blocks)
                    if not path.matches(analysis.sha256,analysis.size_bytes):
                        raise SqlUnsupported("UPLOAD_SOURCE_CHANGED")
                    with self.ops._transaction():
                        self.db.execute("INSERT INTO artifact_contents VALUES (?,?) ON CONFLICT(sha256) DO NOTHING",(analysis.sha256,analysis.size_bytes))
                        if self.db.execute("SELECT size_bytes FROM artifact_contents WHERE sha256=?",(analysis.sha256,)).fetchone()!=(analysis.size_bytes,):
                            raise SqlUnsupported("SQL_CONTENT_CONFLICT")
                        self.db.execute("INSERT INTO retained_sql_sources VALUES (?,?) ON CONFLICT(content_sha256) DO NOTHING",(analysis.sha256,raw))
                        retained=self.db.execute("SELECT payload FROM retained_sql_sources WHERE content_sha256=?",(analysis.sha256,)).fetchone()
                        if retained is None or retained[0]!=raw:
                            raise SqlUnsupported("SQL_RETAINED_CONTENT_CONFLICT")
                        if reused:
                            artifact=path.artifact
                            self.ops._audit(load,"SQL_SOURCE_REUSED",utc_now(),run)
                        else:
                            artifact=self.db.execute("""INSERT INTO load_artifacts(load_id,content_sha256,ordinal,kind,source_kind,original_name,original_path)
                                VALUES (?,?,?,'SQL_SCRIPT',?,?,?)""",(load,analysis.sha256,ordinal,path.kind,path.name,path.original_path)).lastrowid
                        for block_no,block in enumerate(analysis.blocks,1):
                            val,guard=block.value_field,block.guard
                            block_id=self.db.execute("""INSERT INTO sql_blocks(item_id,ordinal,marker_start,marker_end,statement_start,statement_end,state,code,
                                 root_observed,attribute_observed,value_state,value_start,value_end,guard_start,guard_end)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                 (item,block_no,block.marker.start,block.marker.end,block.statement.start,block.statement.end,
                                  block.state,block.code,block.root_observed,block.attribute_observed,block.value_state,
                                  val.start if val else None,val.end if val else None,guard.start if guard else None,guard.end if guard else None)).lastrowid
                            self._link_block(load,block_id,block.root_observed)
                            details={"default_state":"INDETERMINATE","default_prefix":None}
                            if block.observed is not None:
                                e=block.observed
                                review=_review_observed(self.db,load,block,details)
                                self.db.execute("INSERT INTO sql_observed_evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (block_id,e.brick_uuid,e.header_text_id,e.header_brick,e.sql_text_id,int(e.generator_is_uuid),
                                     e.generator.start,e.generator.end,e.comment.start,e.comment.end,e.value_form,review))
                            self.db.execute("INSERT INTO sql_functional_review VALUES (?,?,?,?,?,?,?)",
                                (block_id,lines[block.marker.start],
                                 lines[block.observed.comment.end if block.observed else block.statement.end],
                                 lines[val.start] if val else None,details["default_state"],
                                 details["default_prefix"],sql_expression(raw,analysis.encoding,block)))
                            self.db.executemany("INSERT INTO sql_projections VALUES (?,?,?,?,?)",
                                 ((block_id,i,name,span.start,span.end) for i,(name,span) in enumerate(zip(block.columns,block.projections),1)))
                        state="UNSUPPORTED" if analysis.state=="UNSUPPORTED" or any(b.state=="UNSUPPORTED" for b in analysis.blocks) else "INDETERMINATE"
                        code="SQL_BLOCK_UNSUPPORTED" if state=="UNSUPPORTED" and analysis.state!="UNSUPPORTED" else analysis.code
                        self.db.execute("UPDATE sql_items SET artifact_id=?,encoding=?,state=?,code=? WHERE id=?",
                                        (artifact,analysis.encoding,state,code,item))
                        self.ops._audit(load,"SQL_ANALYSIS_"+state,utc_now(),run)
                    success+=1
                except (SqlUnsupported,Cancelled,OSError,WindowsControlError) as exc:
                    state="CANCELLED" if isinstance(exc,Cancelled) else "FAILED"
                    code=str(exc) if isinstance(exc,(SqlUnsupported,Cancelled)) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}",str(exc)) else "SQL_SOURCE_IO_ERROR"
                    with self.ops._transaction():
                        self.db.execute("UPDATE sql_items SET state=?,code=? WHERE id=?",(state,code,item))
                        self.ops._audit(load,"SQL_ANALYSIS_"+state,utc_now(),run)
                    if state=="CANCELLED":
                        stopped+=1
                    else:
                        failed+=1
                progress(ordinal,total)
            with self.ops._transaction():
                self.db.execute("""UPDATE sql_observed_evidence AS ev SET review_state='AMBIGUOUS_SQL_PAIR_OBSERVED'
                    WHERE ev.review_state='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED' AND ev.block_id IN (
                    SELECT b.id FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id WHERE i.load_id=?
                    AND (SELECT count(*) FROM sql_blocks q JOIN sql_items j ON j.id=q.item_id
                         WHERE j.load_id=i.load_id AND q.root_observed=b.root_observed AND q.attribute_observed=b.attribute_observed)>1)""",(load,))
            self.ops.finish_execution(run,state=ExecutionState.FAILED if failed or stopped else ExecutionState.SUCCEEDED,
                                      error_code="SQL_ANALYSIS_INCOMPLETE" if failed or stopped else None)
        except BaseException:
            with self.ops._transaction():
                self.db.execute("UPDATE sql_items SET state='FAILED',code='SQL_ANALYSIS_ABORTED' WHERE execution_id=? AND state='PENDING'",(run,))
            if run in self.ops._started:
                self.ops.finish_execution(run,state=ExecutionState.FAILED,error_code="SQL_ANALYSIS_ABORTED")
            raise
        return CorrelationResult(load,prior_success+success,prior_failed+failed,prior_cancelled+stopped,success)

    def _link_block(self,load,block_id,root):
        revision=self.db.execute("SELECT revision_id FROM sql_review_lots WHERE load_id=?",(load,)).fetchone()
        if revision is None:
            return
        member=self.db.execute("SELECT artifact_id FROM definition_lot_members WHERE revision_id=? AND root_uuid=?",(revision[0],root)).fetchone()
        state="ROOT_OBSERVED_UNCONFIRMED" if member else ("INDETERMINATE" if root is None else "ROOT_NOT_IN_LOT")
        self.db.execute("INSERT INTO sql_review_block_links VALUES (?,?,?,?)",(block_id,revision[0],member[0] if member else None,state))

    def block_links(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT b.id,i.original_name,b.ordinal,b.root_observed,x.artifact_id,a.original_name,x.state,
            coalesce(e.review_state,'LEGACY_OR_UNSUPPORTED') FROM sql_review_block_links x
            JOIN sql_blocks b ON b.id=x.block_id JOIN sql_items i ON i.id=b.item_id
            LEFT JOIN load_artifacts a ON a.id=x.artifact_id LEFT JOIN sql_observed_evidence e ON e.block_id=b.id
            WHERE i.load_id=? AND b.id>? ORDER BY b.id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def loads(self,*,after=0,limit=100):
        return self.db.execute("""SELECT l.id,l.definition_origin,l.sql_destination,l.created_utc,
              (SELECT count(*) FROM effective_catalog_items c WHERE c.load_id=l.id),
              (SELECT count(*) FROM sql_items s WHERE s.load_id=l.id),'INDETERMINATE'
              FROM loads l WHERE l.mode='CORRELATION' AND l.id>? ORDER BY l.id LIMIT ?""",
              (after,self.catalog._limit(limit))).fetchall()

    def summary(self,load):
        row=self.db.execute("SELECT id,definition_origin,sql_destination,created_utc FROM loads WHERE id=? AND mode='CORRELATION'",(load,)).fetchone()
        if row is None:
            raise ValueError("Carga de correlação inexistente.")
        def counts(table):
            # table is an internal constant, not user supplied.
            return dict(self.db.execute(f"SELECT state,count(*) FROM {table} WHERE load_id=? GROUP BY state",(load,)))
        defs,sql=counts("effective_catalog_items"),counts("sql_items")
        observed=self.db.execute("""SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                                   WHERE i.load_id=? AND b.root_observed IS NOT NULL AND b.attribute_observed IS NOT NULL""",(load,)).fetchone()[0]
        blocks=self.db.execute("SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id WHERE i.load_id=?",(load,)).fetchone()[0]
        reviews=dict(self.db.execute("""SELECT e.review_state,count(*) FROM sql_observed_evidence e
                      JOIN sql_blocks b ON b.id=e.block_id JOIN sql_items i ON i.id=b.item_id
                      WHERE i.load_id=? GROUP BY e.review_state""",(load,)))
        lot=self.db.execute("""SELECT r.id,l.name,r.revision FROM sql_review_lots x JOIN definition_lot_revisions r ON r.id=x.revision_id
            JOIN definition_lots l ON l.id=r.lot_id WHERE x.load_id=?""",(load,)).fetchone()
        functional=self.db.execute("""SELECT count(f.block_id),
              count(CASE WHEN f.default_prefix IS NOT NULL OR f.sql_prefix IS NOT NULL THEN 1 END)
              FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
              LEFT JOIN sql_functional_review f ON f.block_id=b.id WHERE i.load_id=?""",(load,)).fetchone()
        return {"load_id":row[0],"origin":row[1],"destination":row[2],"created_utc":row[3],"lot":lot,
                "functional_blocks":functional[0],"expression_alert_blocks":functional[1],
                "definitions":defs,"sql":sql,"blocks":blocks,"observed_pairs":observed,
                "observed_shape_reviews":reviews,
                "coverage":"INDETERMINATE","confirmed_candidates":0,"generation":"BLOCKED",
                "reason":"SQL_ROLES_DIALECT_CODEC_UNCONFIRMED"}

    def expression_alerts(self,load,*,after=0,limit=100):
        """One row per block, with independent origins; legacy not backfilled."""
        return self.db.execute("""SELECT b.id,i.original_name,i.artifact_id,b.ordinal,
             f.start_line,f.end_line,f.value_line,f.sql_prefix,f.default_prefix,
             f.default_state,'HUMAN_REVIEW'
             FROM sql_functional_review f JOIN sql_blocks b ON b.id=f.block_id
             JOIN sql_items i ON i.id=b.item_id
             WHERE i.load_id=? AND b.id>? AND (f.sql_prefix IS NOT NULL OR f.default_prefix IS NOT NULL)
             ORDER BY b.id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def items(self,load,*,after=0,limit=100):
        return self.db.execute("SELECT id,ordinal,original_name,state,error_code FROM effective_catalog_items WHERE load_id=? AND id>? ORDER BY id LIMIT ?",
                               (load,after,self.catalog._limit(limit))).fetchall()

    def scripts(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT id,original_name,state,code,encoding FROM sql_items
                                  WHERE load_id=? AND id>? ORDER BY id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def blocks(self,item,*,after=0,limit=100):
        return self.db.execute("""SELECT b.id,b.ordinal,b.state,b.code,coalesce(e.value_form,b.value_state)
                                  FROM sql_blocks b LEFT JOIN sql_observed_evidence e ON e.block_id=b.id
                                  WHERE b.item_id=? AND b.id>? ORDER BY b.id LIMIT ?""",(item,after,self.catalog._limit(limit))).fetchall()

    def block_detail(self,block):
        return self.db.execute("""SELECT b.id,b.root_observed,b.attribute_observed,b.marker_start,b.marker_end,b.statement_start,b.statement_end,
                                  b.value_start,b.value_end,b.guard_start,b.guard_end,
                                  e.brick_uuid,e.header_text_id,e.header_brick,e.sql_text_id,e.value_form,e.review_state,
                                  e.generator_start,e.generator_end,e.comment_start,e.comment_end
                                  FROM sql_blocks b LEFT JOIN sql_observed_evidence e ON e.block_id=b.id WHERE b.id=?""",(block,)).fetchall()

    def projections(self,block,*,after=0,limit=100):
        return self.db.execute("SELECT ordinal,column_name,start_byte,end_byte FROM sql_projections WHERE block_id=? AND ordinal>? ORDER BY ordinal LIMIT ?",
                               (block,after,self.catalog._limit(limit))).fetchall()

    def sql_coverage(self,load,*,after=0,limit=100):
        # Both recovered structural roles and legacy synthetic observations remain provisional.
        return self.db.execute("""SELECT b.id,i.original_name,b.ordinal,coalesce(ev.value_form,b.value_state),
          CASE WHEN b.root_observed IS NULL OR b.attribute_observed IS NULL THEN 'INDETERMINATE'
               WHEN (SELECT count(*) FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)>1
                    THEN 'AMBIGUOUS_ROOT_OBSERVED'
               WHEN NOT EXISTS (SELECT 1 FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)
                    THEN 'ROOT_NOT_OBSERVED'
               WHEN (SELECT count(*) FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN effective_catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed
                     AND e.kind='ProductPolicyAttribute' AND e.uuid=b.attribute_observed)>1 THEN 'AMBIGUOUS_ATTRIBUTE_OBSERVED'
               WHEN EXISTS (SELECT 1 FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN effective_catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed
                     AND e.kind='ProductPolicyAttribute' AND e.uuid=b.attribute_observed AND e.identity_state='PRESENT')
                    THEN CASE WHEN (SELECT count(*) FROM sql_blocks q JOIN sql_items j ON j.id=q.item_id
                                     WHERE j.load_id=i.load_id AND q.root_observed=b.root_observed AND q.attribute_observed=b.attribute_observed)>1
                         THEN 'AMBIGUOUS_SQL_PAIR_OBSERVED' ELSE 'PAIR_OBSERVED_UNCONFIRMED' END
               ELSE 'ATTRIBUTE_NOT_OBSERVED' END,
          coalesce(ev.review_state,'LEGACY_OR_UNSUPPORTED')
          FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
          LEFT JOIN sql_observed_evidence ev ON ev.block_id=b.id
          WHERE i.load_id=? AND b.id>? ORDER BY b.id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def definition_coverage(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT e.node_id,c.original_name,e.identity_state,coalesce(d.state,'INDETERMINATE'),
          CASE WHEN s.identity_state!='PRESENT' OR e.identity_state!='PRESENT' THEN 'INDETERMINATE'
               WHEN (SELECT count(*) FROM snapshots q JOIN effective_catalog_items x ON x.id=q.item_id
                     WHERE x.load_id=c.load_id AND x.state='SUCCEEDED' AND q.identity_state='PRESENT' AND q.root_uuid=s.root_uuid)>1
                    THEN 'AMBIGUOUS_ROOT_OBSERVED'
               WHEN (SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                      WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid AND b.attribute_observed=e.uuid)>1
                    THEN 'AMBIGUOUS_SQL_PAIR_OBSERVED'
               WHEN EXISTS (SELECT 1 FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                      WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid AND b.attribute_observed=e.uuid)
                    THEN 'PAIR_OBSERVED_UNCONFIRMED'
               ELSE 'NO_PAIR_OBSERVED_INCOMPLETE_SCOPE' END
          FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN effective_catalog_items c ON c.id=s.item_id
          LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
          WHERE c.load_id=? AND c.state='SUCCEEDED' AND e.kind='ProductPolicyAttribute' AND e.node_id>?
          ORDER BY e.node_id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def root_coverage(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT s.id,c.original_name,s.root_uuid,s.identity_state,
                (SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                 WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid)
                FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
                JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
                WHERE c.load_id=? AND c.state='SUCCEEDED' AND n.name IN ('Product','Definition') AND s.id>? ORDER BY s.id LIMIT ?""",
                (load,after,self.catalog._limit(limit))).fetchall()

    def sql_roots(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT b.id,i.original_name,b.ordinal,b.root_observed,
                (SELECT count(*) FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
                 WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)
                FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                WHERE i.load_id=? AND b.id>? ORDER BY b.id LIMIT ?""",
                (load,after,self.catalog._limit(limit))).fetchall()
