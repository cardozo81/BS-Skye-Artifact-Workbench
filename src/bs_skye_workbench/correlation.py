"""Correlação estática provisória; nenhuma decisão de geração é possível."""
from pathlib import Path
from dataclasses import dataclass
import re

from .catalog import CatalogService, Cancelled
from .domain.contracts import LoadContext, LoadMode
from .operational import ExecutionState
from .sql_static import SqlUnsupported, SqlLimits, analyze_sql
from .timekeeping import utc_now
from .transport import open_local_source
from .windows import WindowsControlError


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
        definitions=tuple(Path(p) for p in definitions)
        scripts=tuple(Path(p) for p in scripts)
        if (context.mode is not LoadMode.CORRELATION or not definitions or not scripts
                or len(definitions)+len(scripts)>self.catalog.limits.max_files
                or any(not p.is_absolute() or p.suffix.lower()!=".sql" for p in scripts)):
            raise ValueError("Selecione origem, destino e grupos ZIP/SQL válidos.")
        total=len(definitions)+len(scripts)
        result=self.catalog._ingest_definitions(context,definitions,progress=lambda done,_:progress(done,total),cancelled=cancelled)
        load=result.load_id
        run=self.ops.start_execution(load,"CORRELATION_SQL_ANALYSIS")
        success=failed=stopped=0
        def check():
            if cancelled():
                raise Cancelled("CANCELLED")
        try:
            with self.ops._transaction():
                self.db.executemany("INSERT INTO sql_items(load_id,execution_id,ordinal,original_name,original_path,state) VALUES (?,?,?,?,?,'PENDING')",
                    ((load,run,i,p.name,str(p)) for i,p in enumerate(scripts,len(definitions)+1)))
            for ordinal,path in enumerate(scripts,len(definitions)+1):
                item=self.db.execute("SELECT id FROM sql_items WHERE load_id=? AND ordinal=?",(load,ordinal)).fetchone()[0]
                try:
                    check()
                    with self.opener(path) as stream:
                        analysis=analyze_sql(stream,check_cancel=check)
                    with self.ops._transaction():
                        self.db.execute("INSERT INTO artifact_contents VALUES (?,?) ON CONFLICT(sha256) DO NOTHING",(analysis.sha256,analysis.size_bytes))
                        if self.db.execute("SELECT size_bytes FROM artifact_contents WHERE sha256=?",(analysis.sha256,)).fetchone()!=(analysis.size_bytes,):
                            raise SqlUnsupported("SQL_CONTENT_CONFLICT")
                        artifact=self.db.execute("""INSERT INTO load_artifacts(load_id,content_sha256,ordinal,kind,source_kind,original_name,original_path)
                            VALUES (?,?,?,'SQL_SCRIPT','LOCAL_PATH',?,?)""",(load,analysis.sha256,ordinal,path.name,str(path))).lastrowid
                        for block_no,block in enumerate(analysis.blocks,1):
                            val,guard=block.value_field,block.guard
                            block_id=self.db.execute("""INSERT INTO sql_blocks(item_id,ordinal,marker_start,marker_end,statement_start,statement_end,state,code,
                                 root_observed,attribute_observed,value_state,value_start,value_end,guard_start,guard_end)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                 (item,block_no,block.marker.start,block.marker.end,block.statement.start,block.statement.end,
                                  block.state,block.code,block.root_observed,block.attribute_observed,block.value_state,
                                  val.start if val else None,val.end if val else None,guard.start if guard else None,guard.end if guard else None)).lastrowid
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
            self.ops.finish_execution(run,state=ExecutionState.FAILED if failed or stopped else ExecutionState.SUCCEEDED,
                                      error_code="SQL_ANALYSIS_INCOMPLETE" if failed or stopped else None)
        except BaseException:
            with self.ops._transaction():
                self.db.execute("UPDATE sql_items SET state='FAILED',code='SQL_ANALYSIS_ABORTED' WHERE execution_id=? AND state='PENDING'",(run,))
            if run in self.ops._started:
                self.ops.finish_execution(run,state=ExecutionState.FAILED,error_code="SQL_ANALYSIS_ABORTED")
            raise
        return CorrelationResult(load,result.succeeded+success,result.failed+failed,result.cancelled+stopped,success)

    def loads(self,*,after=0,limit=100):
        return self.db.execute("""SELECT l.id,l.definition_origin,l.sql_destination,l.created_utc,
              (SELECT count(*) FROM catalog_items c WHERE c.load_id=l.id),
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
        defs,sql=counts("catalog_items"),counts("sql_items")
        observed=self.db.execute("""SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                                   WHERE i.load_id=? AND b.root_observed IS NOT NULL AND b.attribute_observed IS NOT NULL""",(load,)).fetchone()[0]
        blocks=self.db.execute("SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id WHERE i.load_id=?",(load,)).fetchone()[0]
        return {"load_id":row[0],"origin":row[1],"destination":row[2],"created_utc":row[3],
                "definitions":defs,"sql":sql,"blocks":blocks,"observed_pairs":observed,
                "coverage":"INDETERMINATE","confirmed_candidates":0,"generation":"BLOCKED",
                "reason":"SQL_ROLES_DIALECT_CODEC_UNCONFIRMED"}

    def scripts(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT id,original_name,state,code,encoding FROM sql_items
                                  WHERE load_id=? AND id>? ORDER BY id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def blocks(self,item,*,after=0,limit=100):
        return self.db.execute("""SELECT id,ordinal,state,code,value_state FROM sql_blocks
                                  WHERE item_id=? AND id>? ORDER BY id LIMIT ?""",(item,after,self.catalog._limit(limit))).fetchall()

    def block_detail(self,block):
        return self.db.execute("""SELECT id,root_observed,attribute_observed,marker_start,marker_end,statement_start,statement_end,
                                  value_start,value_end,guard_start,guard_end FROM sql_blocks WHERE id=?""",(block,)).fetchall()

    def projections(self,block,*,after=0,limit=100):
        return self.db.execute("SELECT ordinal,column_name,start_byte,end_byte FROM sql_projections WHERE block_id=? AND ordinal>? ORDER BY ordinal LIMIT ?",
                               (block,after,self.catalog._limit(limit))).fetchall()

    def sql_coverage(self,load,*,after=0,limit=100):
        # Observed role names are synthetic; even exact UUID hits are not confirmed matches.
        return self.db.execute("""SELECT b.id,i.original_name,b.ordinal,b.value_state,
          CASE WHEN b.root_observed IS NULL OR b.attribute_observed IS NULL THEN 'INDETERMINATE'
               WHEN (SELECT count(*) FROM snapshots s JOIN catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)>1
                    THEN 'AMBIGUOUS_ROOT_OBSERVED'
               WHEN NOT EXISTS (SELECT 1 FROM snapshots s JOIN catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)
                    THEN 'ROOT_NOT_OBSERVED'
               WHEN (SELECT count(*) FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed
                     AND e.kind='ProductPolicyAttribute' AND e.uuid=b.attribute_observed)>1 THEN 'AMBIGUOUS_ATTRIBUTE_OBSERVED'
               WHEN EXISTS (SELECT 1 FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN catalog_items c ON c.id=s.item_id
                     WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed
                     AND e.kind='ProductPolicyAttribute' AND e.uuid=b.attribute_observed AND e.identity_state='PRESENT')
                    THEN CASE WHEN (SELECT count(*) FROM sql_blocks q JOIN sql_items j ON j.id=q.item_id
                                     WHERE j.load_id=i.load_id AND q.root_observed=b.root_observed AND q.attribute_observed=b.attribute_observed)>1
                         THEN 'AMBIGUOUS_SQL_PAIR_OBSERVED' ELSE 'PAIR_OBSERVED_UNCONFIRMED' END
               ELSE 'ATTRIBUTE_NOT_OBSERVED' END
          FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
          WHERE i.load_id=? AND b.id>? ORDER BY b.id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def definition_coverage(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT e.node_id,c.original_name,e.identity_state,coalesce(d.state,'INDETERMINATE'),
          CASE WHEN s.identity_state!='PRESENT' OR e.identity_state!='PRESENT' THEN 'INDETERMINATE'
               WHEN (SELECT count(*) FROM snapshots q JOIN catalog_items x ON x.id=q.item_id
                     WHERE x.load_id=c.load_id AND x.state='SUCCEEDED' AND q.identity_state='PRESENT' AND q.root_uuid=s.root_uuid)>1
                    THEN 'AMBIGUOUS_ROOT_OBSERVED'
               WHEN (SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                      WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid AND b.attribute_observed=e.uuid)>1
                    THEN 'AMBIGUOUS_SQL_PAIR_OBSERVED'
               WHEN EXISTS (SELECT 1 FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                      WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid AND b.attribute_observed=e.uuid)
                    THEN 'PAIR_OBSERVED_UNCONFIRMED'
               ELSE 'NO_PAIR_OBSERVED_INCOMPLETE_SCOPE' END
          FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id JOIN catalog_items c ON c.id=s.item_id
          LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
          WHERE c.load_id=? AND c.state='SUCCEEDED' AND e.kind='ProductPolicyAttribute' AND e.node_id>?
          ORDER BY e.node_id LIMIT ?""",(load,after,self.catalog._limit(limit))).fetchall()

    def root_coverage(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT s.id,c.original_name,s.root_uuid,s.identity_state,
                (SELECT count(*) FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                 WHERE i.load_id=c.load_id AND b.root_observed=s.root_uuid)
                FROM snapshots s JOIN catalog_items c ON c.id=s.item_id
                WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.id>? ORDER BY s.id LIMIT ?""",
                (load,after,self.catalog._limit(limit))).fetchall()

    def sql_roots(self,load,*,after=0,limit=100):
        return self.db.execute("""SELECT b.id,i.original_name,b.ordinal,b.root_observed,
                (SELECT count(*) FROM snapshots s JOIN catalog_items c ON c.id=s.item_id
                 WHERE c.load_id=i.load_id AND c.state='SUCCEEDED' AND s.identity_state='PRESENT' AND s.root_uuid=b.root_observed)
                FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
                WHERE i.load_id=? AND b.id>? ORDER BY b.id LIMIT ?""",
                (load,after,self.catalog._limit(limit))).fetchall()
