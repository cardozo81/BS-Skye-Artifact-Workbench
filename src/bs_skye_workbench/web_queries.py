"""Read-only functional projections for the local web candidate."""
from datetime import UTC, date, datetime, time, timedelta

from .timekeeping import format_utc, sao_paulo_zone
from .functional_review import classify_default

PAGE = 40
PREVIEW = 1000

DEFAULT_TYPES = {"STRING":"String", "NUMERIC":"Numérico", "FUNCTION":"Função (possível)",
                 "INDETERMINATE":"Indeterminado", "NOT_APPLICABLE":"Não aplicável"}


def default_type_label(info):
    label=DEFAULT_TYPES[info["kind"]]
    if info["suggestion"] is not None:
        label+=" · ponto sugerido: "+(info["suggestion"] if len(info["suggestion"])<=80 else "ver propriedades")
    if info["review"]:
        label+=" · revisar"
    return label


def fields(db, load, after=0, snapshot=None, *, artifact=None, default_state=None, default_type=None, artifacts=None):
    if default_type is not None and (type(default_type) is not str or default_type not in DEFAULT_TYPES):
        raise ValueError("Filtro de tipo provável inválido.")
    if default_state is not None and default_state not in ('PRESENT','EMPTY','ABSENT','UNRESOLVED','AMBIGUOUS','INDETERMINATE'):
        raise ValueError("Filtro de Default Value inválido.")
    if load is None and artifact is None and artifacts is None:
        raise ValueError("Selecione uma versão ou carga.")
    # The multi-version caller validates all IDs before constructing this scope.
    selection_sql="" if artifacts is None else " AND c.artifact_id IN ("+",".join("?" for _ in artifacts)+")"
    selection_args=() if artifacts is None else tuple(artifacts)
    sql="""SELECT e.node_id,c.original_name,coalesce(b.value,'—'),coalesce(a.value,'—'),
                e.uuid,e.identity_state,coalesce(d.state,'INDETERMINATE'),
                CASE WHEN d.value_node_id IS NULL THEN NULL ELSE
                    (SELECT substr(group_concat(piece,''),1,?) FROM
                        (SELECT substr(t.value,1,?) AS piece FROM xml_text t WHERE t.node_id=d.value_node_id ORDER BY seq LIMIT 40)) END,
                d.value_node_id,c.artifact_id
        FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
        JOIN catalog_items c ON c.id=s.item_id JOIN xml_nodes n ON n.id=e.node_id
        LEFT JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
        LEFT JOIN xml_attributes b ON b.node_id=n.parent_id AND b.name='name'
        LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
        WHERE (? IS NULL OR c.id IN (SELECT x.id FROM effective_catalog_items x WHERE x.load_id=?)) AND (? IS NULL OR c.artifact_id=?)
        AND c.state='SUCCEEDED' AND e.kind='ProductPolicyAttribute'
        AND e.node_id>? AND (? IS NULL OR s.id=?)
        AND (? IS NULL OR coalesce(d.state,'INDETERMINATE')=?)"""+selection_sql+" ORDER BY e.node_id LIMIT ?"
    # Apply the type filter to the entire selected scope, not just the first
    # displayed page. Advance by node ID and retain at most PAGE matches.
    result=[]
    while True:
        rows=db.execute(sql,(PREVIEW,PREVIEW,load,load,artifact,artifact,after,
                            snapshot,snapshot,default_state,default_state,*selection_args,PAGE)).fetchall()
        for row in rows:
            info=classify_default(db,row[6],row[8])
            if default_type is None or info["kind"]==default_type:
                projected=(*row[:8],default_type_label(info))
                result.append(projected if artifacts is None else (*projected,row[9]))
                if len(result)==PAGE:
                    return result
        if len(rows)<PAGE:
            return result
        after=rows[-1][0]


def field_detail(db, node):
    identity=db.execute("""SELECT e.node_id,c.original_name,e.uuid,e.identity_state,coalesce(a.value,'—'),
        coalesce(b.value,'—'),coalesce(d.state,'INDETERMINATE'),d.value_node_id,s.id,c.artifact_id,
        (SELECT definition_origin FROM loads WHERE id=c.load_id)
        FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
        JOIN catalog_items c ON c.id=s.item_id JOIN xml_nodes n ON n.id=e.node_id
        LEFT JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
        LEFT JOIN xml_attributes b ON b.node_id=n.parent_id AND b.name='name'
        LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
        WHERE e.node_id=? AND e.kind='ProductPolicyAttribute' AND c.state='SUCCEEDED'""",(node,)).fetchone()
    if identity is None:
        raise ValueError("Campo inexistente.")
    return {"identity":identity,"properties":properties(db,node),"xml_attributes":element_attributes(db,node),
            "relations":db.execute("""SELECT id,kind,reference_uuid,target_node_id,state
                FROM definition_relations WHERE source_node_id=? ORDER BY id LIMIT ?""",(node,PAGE)).fetchall(),
            "default_preview":text_preview(db,identity[7]) if identity[7] is not None else None,
            "default_type":classify_default(db,identity[6],identity[7])}


def properties(db,node,after=0):
    # All direct child elements, including unknown properties; no inference of meaning.
    return db.execute("""SELECT n.id,n.name,n.namespace,
        (SELECT substr(t.value,1,?) FROM xml_text t WHERE t.node_id=n.id ORDER BY seq LIMIT 1),
        (SELECT count(*) FROM xml_nodes c WHERE c.parent_id=n.id)
        FROM xml_nodes n WHERE n.parent_id=? AND n.id>? ORDER BY n.id LIMIT ?""",
        (PREVIEW,node,after,PAGE)).fetchall()


def text_preview(db,node,after=0):
    # Limit each fragment and label truncation, never normalize literal whitespace.
    return db.execute("""SELECT seq,substr(value,1,?),length(value)
        FROM xml_text WHERE node_id=? AND seq>? ORDER BY seq LIMIT ?""",(PREVIEW,node,after,PAGE)).fetchall()


def literal_piece(db,node,seq=0,offset=0):
    """Read one exact, bounded slice without joining/truncating hidden gaps."""
    if type(seq) is not int or not 0<=seq<2**63 or type(offset) is not int or not 0<=offset<2**63-1:
        raise ValueError("Posição de texto inválida.")
    row=db.execute("""SELECT seq,length(value),substr(value,?,4096) FROM xml_text
        WHERE node_id=? AND seq>=? ORDER BY seq LIMIT 1""",(offset+1,node,seq)).fetchone()
    if row is None:
        if offset:
            raise ValueError("Posição de texto inválida.")
        return {"text":"","seq":None,"offset":0,"length":0,"next":None}
    actual,length,value=row
    if offset and (actual!=seq or offset>=length):
        raise ValueError("Posição de texto inválida.")
    next_offset=offset+len(value)
    if next_offset<length:
        next_piece={"seq":actual,"offset":next_offset}
    else:
        following=db.execute("SELECT seq FROM xml_text WHERE node_id=? AND seq>? ORDER BY seq LIMIT 1",
                             (node,actual)).fetchone()
        next_piece={"seq":following[0],"offset":0} if following else None
    return {"text":value,"seq":actual,"offset":offset,"length":length,"next":next_piece}


def batch_review(db,load,after=0):
    # Not a generation plan: derived counts only; no codec or output bytes.
    return db.execute("""SELECT i.id,i.original_name,i.state,i.code,
        (SELECT count(*) FROM sql_blocks b WHERE b.item_id=i.id),
        (SELECT count(*) FROM sql_blocks b JOIN sql_observed_evidence e ON e.block_id=b.id
            WHERE b.item_id=i.id AND e.review_state='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED'),
        (SELECT count(*) FROM sql_blocks b WHERE b.item_id=i.id AND b.value_state='NONEMPTY_LITERAL'),
        'BLOCKED'
        FROM sql_items i WHERE i.load_id=? AND i.id>? ORDER BY i.id LIMIT ?""",(load,after,PAGE)).fetchall()

def element_attributes(db,node):
    return db.execute("SELECT name,substr(value,1,?),length(value) FROM xml_attributes WHERE node_id=? ORDER BY name",(PREVIEW,node)).fetchall()


def audit_overview(db,scope="ALL",after=0):
    rows=db.execute("""SELECT a.id,l.mode,a.load_id,a.occurred_utc,a.actor,a.event_code,a.execution_id,
        l.definition_origin,l.sql_destination FROM audit_events a JOIN loads l ON l.id=a.load_id
        WHERE a.id>? AND (?='ALL' OR l.mode=?) ORDER BY a.id LIMIT ?""",(after,scope,scope,PAGE)).fetchall()
    return [(*row[:3],format_utc(row[3]),*row[4:]) for row in rows]

def artifact_versions(db,kind="ALL",after=0,name=None,root=None):
    """One version per imported occurrence. Name series is not semantic identity."""
    rows=db.execute("""SELECT a.id,a.kind,a.original_name,
        (SELECT count(*) FROM load_artifacts p WHERE p.kind=a.kind
            AND p.original_name=a.original_name AND p.id<=a.id),
        l.id,l.mode,l.definition_origin,l.sql_destination,l.created_utc,l.actor,
        a.content_sha256,c.size_bytes,
        CASE WHEN EXISTS(SELECT 1 FROM load_artifacts p WHERE p.kind=a.kind
             AND p.content_sha256=a.content_sha256 AND p.id<a.id) THEN 1 ELSE 0 END,
        ci.id,si.id,
        (SELECT s.root_uuid FROM snapshots s WHERE s.item_id=ci.id AND s.identity_state='PRESENT' LIMIT 1),
        coalesce(ci.state,si.state)
        FROM load_artifacts a JOIN loads l ON l.id=a.load_id
        JOIN artifact_contents c ON c.sha256=a.content_sha256
        LEFT JOIN catalog_items ci ON ci.artifact_id=a.id
        LEFT JOIN sql_items si ON si.artifact_id=a.id AND si.load_id=a.load_id
        WHERE a.id>? AND (?='ALL' OR a.kind=?) AND (? IS NULL OR a.original_name=?)
        AND (? IS NULL OR EXISTS(SELECT 1 FROM snapshots s WHERE s.item_id=ci.id
            AND s.identity_state='PRESENT' AND s.root_uuid=?))
        ORDER BY a.id LIMIT ?""",(after,kind,kind,name,name,root,root,PAGE)).fetchall()
    return [(*row[:8],format_utc(row[8]),*row[9:]) for row in rows]


def catalog_versions(db, *, after=0, search=None, root=None, origin=None, day=None, version=None):
    """Definitions only, one row per successful import, without SQL-specific context.

    Search is literal substring (SQLite lower: ASCII case folding). Day is a
    São Paulo civil date in ISO form; bounds are calculated with local TZif.
    """
    for value in (search, root):
        if value is not None and (type(value) is not str or len(value)>512):
            raise ValueError("Filtro inválido.")
    if origin is not None and origin not in ("DEV","UAT","SIT","HF","PRD"):
        raise ValueError("Ambiente inválido.")
    if version is not None and (type(version) is not int or not 1<=version<2**63):
        raise ValueError("Versão inválida.")
    start=end=None
    if day is not None:
        if type(day) is not str or len(day)!=10:
            raise ValueError("Data inválida.")
        try:
            selected=date.fromisoformat(day)
            if selected.isoformat()!=day:
                raise ValueError("Data inválida.")
            def bound(d):
                return datetime.combine(d,time.min,sao_paulo_zone()).astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00","Z")
            start,end=bound(selected),bound(selected+timedelta(days=1))
        except (ValueError,OverflowError):
            raise ValueError("Data inválida.") from None
    rows=db.execute("""WITH versions AS (
        SELECT a.id,a.original_name,
            (SELECT count(*) FROM load_artifacts p WHERE p.kind=a.kind
             AND p.original_name=a.original_name AND p.id<=a.id) AS version,
            s.root_uuid,l.id AS load_id,l.definition_origin,l.created_utc,l.actor,
            c.id AS item_id,s.id AS snapshot_id,a.content_sha256,b.size_bytes,
            c.state,a.source_kind
        FROM load_artifacts a JOIN loads l ON l.id=a.load_id
        JOIN artifact_contents b ON b.sha256=a.content_sha256
        JOIN catalog_items c ON c.artifact_id=a.id AND c.state='SUCCEEDED'
        JOIN snapshots s ON s.item_id=c.id AND s.identity_state='PRESENT'
        WHERE a.kind='DEFINITION_ZIP' AND a.id>?
        AND (? IS NULL OR l.definition_origin=?)
        AND (? IS NULL OR l.created_utc>=?) AND (? IS NULL OR l.created_utc<?)
        AND (? IS NULL OR s.root_uuid=?)
        AND (? IS NULL OR instr(lower(a.original_name),lower(?))>0
             OR instr(lower(s.root_uuid),lower(?))>0)
    ) SELECT * FROM versions WHERE (? IS NULL OR version=?)
        ORDER BY id LIMIT ?""",
        (after,origin,origin,start,start,end,end,root,root,search,search,search,version,version,PAGE)).fetchall()
    return [(*row[:6],format_utc(row[6]),*row[7:]) for row in rows]


def catalog_fields(db, artifact, after=0, *, default_state=None, default_type=None):
    if db.execute("""SELECT 1 FROM load_artifacts a JOIN catalog_items c ON c.artifact_id=a.id
        WHERE a.id=? AND a.kind='DEFINITION_ZIP' AND c.state='SUCCEEDED'""",(artifact,)).fetchone() is None:
        raise ValueError("Versão Definition inexistente.")
    return fields(db,None,after,artifact=artifact,default_state=default_state,default_type=default_type)


def catalog_selection_fields(db, ids, after=0, *, definition=None, default_state=None, default_type=None):
    """Read-only, explicit occurrence selection; independent of saved SQL lots."""
    if (type(ids) is not list or not 1<=len(ids)<=32
            or any(type(i) is not int or not 0<i<2**63 for i in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError("Selecione de 1 a 32 versões distintas.")
    if definition is not None and (type(definition) is not int or definition not in ids):
        raise ValueError("Definition fora da seleção.")
    marks=",".join("?" for _ in ids)
    valid={r[0] for r in db.execute("""SELECT DISTINCT a.id
        FROM load_artifacts a JOIN catalog_items c ON c.artifact_id=a.id
        JOIN snapshots s ON s.item_id=c.id AND s.identity_state='PRESENT'
        WHERE a.kind='DEFINITION_ZIP' AND c.state='SUCCEEDED' AND a.id IN ("""+marks+")",ids)}
    if valid!=set(ids):
        raise ValueError("Versão Definition inexistente ou indisponível no catálogo.")
    return fields(db,None,after,artifact=definition,artifacts=ids,
                  default_state=default_state,default_type=default_type)


def catalog_history(db, *, after=0):
    """Actual ZIP import attempts across modules, not virtual reused items."""
    rows=db.execute("""SELECT l.id,l.definition_origin,l.created_utc,l.actor,
        count(c.id),sum(c.state='SUCCEEDED'),sum(c.state='FAILED'),sum(c.state='CANCELLED'),sum(c.state='PENDING')
        FROM loads l JOIN catalog_items c ON c.load_id=l.id WHERE l.id>?
        GROUP BY l.id ORDER BY l.id LIMIT ?""",(after,PAGE)).fetchall()
    return [(*r[:2],format_utc(r[2]),*r[3:]) for r in rows]


def catalog_attempts(db, load, *, after=0):
    return db.execute("""SELECT id,ordinal,original_name,state,error_code,artifact_id
        FROM catalog_items WHERE load_id=? AND id>? ORDER BY id LIMIT ?""",(load,after,PAGE)).fetchall()


def catalog_history_executions(db, load, *, after=0):
    rows=db.execute("""SELECT id,operation,started_utc,finished_utc,duration_ms,state,error_code
        FROM executions WHERE load_id=? AND id>?
        AND operation IN ('CATALOG_INGEST','CORRELATION_DEFINITIONS') ORDER BY id LIMIT ?""",(load,after,PAGE)).fetchall()
    return [(r[0],"Importação de Definitions",format_utc(r[2]),format_utc(r[3]) if r[3] else None,*r[4:]) for r in rows]
