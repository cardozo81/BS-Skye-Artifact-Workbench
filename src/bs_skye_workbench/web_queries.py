"""Read-only functional projections for the local web candidate."""
from .timekeeping import format_utc

PAGE = 40
PREVIEW = 1000


def fields(db, load, after=0, snapshot=None):
    return db.execute("""SELECT e.node_id,c.original_name,coalesce(b.value,'—'),coalesce(a.value,'—'),
                e.uuid,e.identity_state,coalesce(d.state,'ABSENT'),
                CASE WHEN d.value_node_id IS NULL THEN NULL ELSE
                    (SELECT substr(t.value,1,?) FROM xml_text t WHERE t.node_id=d.value_node_id ORDER BY seq LIMIT 1) END
        FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
        JOIN catalog_items c ON c.id=s.item_id JOIN xml_nodes n ON n.id=e.node_id
        LEFT JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
        LEFT JOIN xml_attributes b ON b.node_id=n.parent_id AND b.name='name'
        LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
        WHERE c.load_id=? AND c.state='SUCCEEDED' AND e.kind='ProductPolicyAttribute'
        AND e.node_id>? AND (? IS NULL OR s.id=?)
        ORDER BY e.node_id LIMIT ?""",(PREVIEW,load,after,snapshot,snapshot,PAGE)).fetchall()


def field_detail(db, node):
    identity=db.execute("""SELECT e.node_id,c.original_name,e.uuid,e.identity_state,coalesce(a.value,'—'),
        coalesce(b.value,'—'),coalesce(d.state,'ABSENT'),d.value_node_id,s.id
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
            "default_preview":text_preview(db,identity[7]) if identity[7] is not None else None}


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
        LEFT JOIN sql_items si ON si.artifact_id=a.id
        WHERE a.id>? AND (?='ALL' OR a.kind=?) AND (? IS NULL OR a.original_name=?)
        AND (? IS NULL OR EXISTS(SELECT 1 FROM snapshots s WHERE s.item_id=ci.id
            AND s.identity_state='PRESENT' AND s.root_uuid=?))
        ORDER BY a.id LIMIT ?""",(after,kind,kind,name,name,root,root,PAGE)).fetchall()
    return [(*row[:8],format_utc(row[8]),*row[9:]) for row in rows]
