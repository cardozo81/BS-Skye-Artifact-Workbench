"""Read-only diagnosis of recorded SQL reviews; no matching by name or generation."""
from .functional_review import classify_default
from .correlation import retained_inventory, retained_available
from .config import IngestLimits
from .lots import SelectionError
from .web_queries import PAGE, default_type_label, text_preview

REASONS = {
    "DEFINITION_NOT_OBSERVED": ("Raiz não encontrada no escopo", "Conferir versões no catálogo; criar nova revisão se o lote estiver incompleto."),
    "DEFINITION_AMBIGUOUS": ("Mais de uma raiz no escopo", "Selecionar uma única versão por raiz em nova revisão."),
    "DEFINITION_IDENTITY_UNCONFIRMED": ("Identidade raiz não confirmada", "Revisar identidade e colisões de UUID."),
    "ATTRIBUTE_MISSING_OR_AMBIGUOUS": ("Atributo ausente ou ambíguo", "Conferir UUID e versão da Definition; não substituir por nome."),
    "BRICK_MISSING_OR_AMBIGUOUS": ("Brick ausente ou ambíguo", "Conferir identidade do brick."),
    "BRICK_CONTEXT_MISMATCH": ("Contexto do brick divergente", "Conferir pai direto e nome literal do brick."),
    "TEXT_ID_MISMATCH": ("Text-ID divergente", "Conferir identificador literal do atributo e cabeçalho SQL."),
    "DEFAULT_ABSENT_IGNORED": ("Sem default direto", "Manter bloco inalterado."),
    "DEFAULT_EMPTY_IGNORED": ("Default vazio", "Manter bloco inalterado."),
    "DEFAULT_NOT_RESOLVED_NONEMPTY": ("Default não resolvido", "Revisar vínculo e estado do valor."),
    "SQL_VALUE_NOT_EMPTY_LITERAL": ("Destino não é literal vazio", "Preservar valor SQL; não preencher automaticamente."),
    "GENERATOR_UNCONFIRMED": ("Expressão geradora não confirmada", "Revisar evidência da expressão geradora."),
    "AMBIGUOUS_SQL_PAIR_OBSERVED": ("Par repetido nos scripts", "Revisar ocorrências repetidas antes de qualquer alteração."),
    "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED": ("Candidato estrutural", "Conferir a prévia do ajuste; qualificação técnica e aprovação específica são necessárias."),
    "LEGACY_OR_UNSUPPORTED": ("Forma não registrada ou não suportada", "Conferir evidência do bloco; sem autorização de alteração."),
}

def reason(code):
    return REASONS.get(code,("Motivo técnico não classificado","Revisar evidência; não alterar."))

_BASE = """FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
    LEFT JOIN sql_observed_evidence e ON e.block_id=b.id
    LEFT JOIN sql_functional_review f ON f.block_id=b.id"""
_STATE = "coalesce(e.review_state,'LEGACY_OR_UNSUPPORTED')"

def review_reasons(db,load):
    rows=db.execute("SELECT "+_STATE+",count(*) "+_BASE+
        " WHERE i.load_id=? GROUP BY "+_STATE+" ORDER BY count(*) DESC,1",(load,)).fetchall()
    return [(code,reason(code)[0],count,reason(code)[1]) for code,count in rows]

def review_scripts(db,load,after=0):
    return db.execute("""SELECT i.id,i.original_name,i.state,count(b.id),
        count(CASE WHEN e.review_state='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED' THEN 1 END),
        count(CASE WHEN e.review_state IN ('DEFAULT_ABSENT_IGNORED','DEFAULT_EMPTY_IGNORED') THEN 1 END),
        count(b.id)-count(CASE WHEN e.review_state IN ('STRUCTURAL_CANDIDATE_REVIEW_REQUIRED',
             'DEFAULT_ABSENT_IGNORED','DEFAULT_EMPTY_IGNORED') THEN 1 END)
        FROM sql_items i LEFT JOIN sql_blocks b ON b.item_id=i.id
        LEFT JOIN sql_observed_evidence e ON e.block_id=b.id
        WHERE i.load_id=? AND i.id>? GROUP BY i.id ORDER BY i.id LIMIT ?""",(load,after,PAGE)).fetchall()

def review_blocks(db,load,after=0,*,state=None,script=None):
    if state is not None:
        if type(state) is not str or not 1<=len(state)<=128:
            raise ValueError("Motivo de revisão inválido.")
        if state not in REASONS and db.execute("SELECT 1 "+_BASE+" WHERE i.load_id=? AND "+_STATE+"=? LIMIT 1",
                                               (load,state)).fetchone() is None:
            raise ValueError("Motivo de revisão inválido.")
    if script is not None and (type(script) is not int or not 0<script<2**63 or
            db.execute("SELECT 1 FROM sql_items WHERE id=? AND load_id=?",(script,load)).fetchone() is None):
        raise ValueError("Script fora da revisão.")
    rows=db.execute("SELECT b.id,i.original_name,b.ordinal,f.start_line,f.end_line,"
        "coalesce(e.value_form,b.value_state),"+_STATE+",f.default_state "+_BASE+
        " WHERE i.load_id=? AND b.id>? AND (? IS NULL OR "+_STATE+"=?)"
        " AND (? IS NULL OR i.id=?) ORDER BY b.id LIMIT ?",
        (load,after,state,state,script,script,PAGE)).fetchall()
    return [(*r,reason(r[6])[0],reason(r[6])[1]) for r in rows]

def _catalog_matches(db,load,root,attribute,script_name,*,by_name=False):
    # Scope is explicit; suggestions are limited to the same origin and never selected.
    stem=script_name[:-4] if script_name.lower().endswith(".sql") else script_name
    # A literal boundary comparison for the conventional MigrationScript_<stem>_... name.
    # SQLite lower is ASCII-only; other cases may be missed, never authorize a match.
    zip_stem="lower(substr(a.original_name,1,length(a.original_name)-4))"
    predicate=("lower(?)="+zip_stem+" OR instr(lower(?),'migrationscript_'||"+zip_stem+"||'_')=1"
        if by_name else "s.root_uuid=?")
    args=(stem,stem) if by_name else (root,)
    if not by_name and root is None:
        return []
    return db.execute("""SELECT a.id,a.original_name,s.id,l.definition_origin,
        EXISTS(SELECT 1 FROM effective_catalog_items x WHERE x.load_id=? AND x.artifact_id=a.id),
        CASE WHEN s.root_uuid=? THEN 1 ELSE 0 END,
        (SELECT count(*) FROM definition_uuid_occurrences u WHERE u.snapshot_id=s.id AND u.uuid=?)
        FROM load_artifacts a JOIN loads l ON l.id=a.load_id
        JOIN catalog_items c ON c.artifact_id=a.id AND c.state='SUCCEEDED'
        JOIN snapshots s ON s.item_id=c.id AND s.identity_state='PRESENT'
        WHERE a.kind='DEFINITION_ZIP' AND l.definition_origin=(SELECT definition_origin FROM loads WHERE id=?)
        AND ("""+predicate+""")
        ORDER BY 5 DESC,a.id DESC,s.id LIMIT 11""",(load,root,attribute,load,*args)).fetchall()

def review_block_detail(db,load,block):
    r=db.execute("SELECT b.id,i.original_name,b.ordinal,b.root_observed,b.attribute_observed,"
        "e.brick_uuid,substr(e.header_text_id,1,512),substr(e.header_brick,1,512),"
        "substr(e.sql_text_id,1,512),coalesce(e.value_form,b.value_state),"+_STATE+
        ",f.default_state,f.start_line,f.end_line,f.value_line,e.block_id "+_BASE+
        " WHERE i.load_id=? AND b.id=?",(load,block)).fetchone()
    if r is None:
        raise ValueError("Bloco fora da revisão.")
    root,attribute,code=r[3],r[4],r[10]
    # Match only the frozen/explicit review scope; no fallback to catalog suggestions.
    roots=db.execute("""SELECT s.id,c.artifact_id,c.original_name,n.id
        FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
        JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
        WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.identity_state='PRESENT'
        AND s.root_uuid=? AND n.name='Product' AND n.namespace='' LIMIT 2""",(load,root)).fetchall()
    field=None
    checks={
        "root":"NOT_OBSERVED" if not roots else "AMBIGUOUS" if len(roots)>1 else "NOT_CONFIRMED",
        "attribute":"NOT_EVALUATED","brick":"NOT_EVALUATED",
        "brick_context":"NOT_EVALUATED","text_id":"NOT_EVALUATED"}
    if r[15] is not None and len(roots)==1:
        sid,aid,name,root_node=roots[0]
        def identity(uid,kind=None):
            hits=db.execute("""SELECT u.node_id,e.kind,e.identity_state
                FROM definition_uuid_occurrences u LEFT JOIN definition_entities e ON e.node_id=u.node_id
                WHERE u.snapshot_id=? AND u.uuid=? LIMIT 2""",(sid,uid)).fetchall()
            if not hits:
                return "NOT_OBSERVED",None
            if len(hits)>1:
                return "AMBIGUOUS",None
            node,actual,state=hits[0]
            if kind is not None and (actual!=kind or state!="PRESENT"):
                return "KIND_OR_IDENTITY_MISMATCH",None
            return "MATCH",node
        root_status,root_id=identity(root)
        checks["root"]="MATCH" if root_status=="MATCH" and root_id==root_node else "NOT_CONFIRMED"
        if checks["root"]=="MATCH":
            checks["attribute"],attribute_node=identity(attribute,"ProductPolicyAttribute")
            checks["brick"],brick_node=identity(r[5],"ProductBrick")
            if attribute_node is not None:
                field=db.execute("""SELECT e.node_id,substr(a.value,1,512),substr(p.value,1,512),
                      coalesce(d.state,'INDETERMINATE'),d.value_node_id
                    FROM definition_entities e JOIN xml_nodes n ON n.id=e.node_id
                    LEFT JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
                    LEFT JOIN xml_attributes p ON p.node_id=n.parent_id AND p.name='name'
                    LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
                    WHERE e.node_id=?""",(attribute_node,)).fetchone()
                # Exact comparisons use complete persisted values, not displayed previews.
                text_ok=db.execute("""SELECT a.value=ev.header_text_id AND a.value=ev.sql_text_id
                    FROM sql_observed_evidence ev LEFT JOIN xml_attributes a
                    ON a.node_id=? AND a.name='name' WHERE ev.block_id=?""",
                    (attribute_node,block)).fetchone()[0]
                checks["text_id"]="MATCH" if text_ok==1 else "MISMATCH"
            if attribute_node is not None and brick_node is not None:
                context_ok=db.execute("""SELECT n.parent_id=? AND a.value=ev.header_brick
                    FROM xml_nodes n JOIN sql_observed_evidence ev ON ev.block_id=?
                    LEFT JOIN xml_attributes a ON a.node_id=? AND a.name='name' WHERE n.id=?""",
                    (brick_node,block,brick_node,attribute_node)).fetchone()[0]
                checks["brick_context"]="MATCH" if context_ok==1 else "MISMATCH"
    info=classify_default(db,field[3],field[4]) if field else None
    # The default is an observed field property, not a proposal when context fails.
    preview=text_preview(db,field[4])[:1] if field and field[4] is not None else []
    action=reason(code)[1]
    if code=="STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":
        if not field or field[3]!="PRESENT" or r[9]!="EMPTY_LITERAL" or any(v!="MATCH" for v in checks.values()):
            action="Evidência atual insuficiente para proposta; revisar."
        elif info["review"] or info["kind"] not in ("STRING","NUMERIC"):
            action="Revisão humana do default antes de avaliar preenchimento e comentário."
    exact=_catalog_matches(db,load,root,attribute,r[1])
    nominal=_catalog_matches(db,load,root,attribute,r[1],by_name=True)
    return {"block":r[:15],"reason":reason(code)[0],"action":action,
            "checks":checks,"scope_roots":len(roots),"scope_roots_capped":len(roots)==2,
            "scope_definition":roots[0][1:3] if len(roots)==1 else None,
            "field":field[:4] if field else None,"default_preview":preview,
            "default_type":default_type_label(info) if info else None,
            "root_suggestions":exact[:10],"root_more":len(exact)>10,
            "name_suggestions":nominal[:10],"name_more":len(nominal)>10,
            "generation":"BLOCKED"}


def attribute_diagnosis(db,load):
    """Aggregate the specific identity failure without disclosing payloads."""
    counts={}
    for root,attribute in db.execute("""SELECT b.root_observed,b.attribute_observed
        FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id
        JOIN sql_observed_evidence e ON e.block_id=b.id
        WHERE i.load_id=? AND e.review_state='ATTRIBUTE_MISSING_OR_AMBIGUOUS'""",(load,)):
        roots=db.execute("""SELECT s.id,n.id FROM snapshots s
            JOIN effective_catalog_items c ON c.id=s.item_id
            JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
            WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.identity_state='PRESENT'
            AND s.root_uuid=? AND n.name='Product' AND n.namespace='' LIMIT 2""",(load,root)).fetchall()
        state="ROOT_NOT_CONFIRMED"
        if len(roots)==1:
            sid,rid=roots[0]
            root_hits=db.execute("SELECT node_id FROM definition_uuid_occurrences WHERE snapshot_id=? AND uuid=? LIMIT 2",(sid,root)).fetchall()
            if root_hits==[(rid,)]:
                hits=db.execute("""SELECT e.kind,e.identity_state FROM definition_uuid_occurrences u
                    LEFT JOIN definition_entities e ON e.node_id=u.node_id
                    WHERE u.snapshot_id=? AND u.uuid=? LIMIT 2""",(sid,attribute)).fetchall()
                if not hits:
                    state="NOT_OBSERVED"
                elif len(hits)>1:
                    state="AMBIGUOUS"
                elif hits[0]!=("ProductPolicyAttribute","PRESENT"):
                    state="KIND_OR_IDENTITY_MISMATCH"
                else:
                    state="HISTORICAL_RESULT_DIFFERS"
        counts[state]=counts.get(state,0)+1
    labels={"ROOT_NOT_CONFIRMED":"Raiz não confirmada na consulta atual",
            "NOT_OBSERVED":"UUID do atributo não encontrado",
            "AMBIGUOUS":"UUID com mais de uma ocorrência",
            "KIND_OR_IDENTITY_MISMATCH":"UUID de outro tipo ou identidade divergente",
            "HISTORICAL_RESULT_DIFFERS":"Resultado histórico diverge da consulta atual"}
    return [(k,labels[k],v) for k,v in sorted(counts.items())]


def reuse_options(db,load,after=0):
    context,rows=retained_inventory(db,load)
    eligible=bool(rows) and len(rows)<=IngestLimits().max_files and all(retained_available(r) for r in rows)
    eligible=eligible and len({r[3] for r in rows})==len(rows)
    lots=db.execute("""SELECT r.id,l.name,r.revision,
          (SELECT count(*) FROM definition_lot_members m WHERE m.revision_id=r.id)
        FROM definition_lot_revisions r JOIN definition_lots l ON l.id=r.lot_id
        WHERE r.state='CONFIRMED' AND l.origin=? AND r.id>? ORDER BY r.id LIMIT ?""",
        (context[0],after,PAGE)).fetchall()
    return {"origin":context[0],"destination":context[1],"eligible":eligible,
            "scripts":[(r[0],r[1],r[2],r[3],r[10],"AVAILABLE" if retained_available(r) else "UNAVAILABLE") for r in rows],
            "lots":lots}


def review_scope(db,load):
    """Display the explicit definition scope; never infer a replacement by root/name."""
    context,_=retained_inventory(db,load)
    lot=db.execute("""SELECT r.id,l.name,r.revision,r.state,l.origin
        FROM sql_review_lots x JOIN definition_lot_revisions r ON r.id=x.revision_id
        JOIN definition_lots l ON l.id=r.lot_id WHERE x.load_id=?""",(load,)).fetchone()
    limit=IngestLimits().max_files
    rows=db.execute("""SELECT c.ordinal,c.artifact_id,c.original_name,c.state,a.load_id,
        m.snapshot_id,coalesce(c.error_code,'')
        FROM effective_catalog_items c LEFT JOIN load_artifacts a ON a.id=c.artifact_id
        LEFT JOIN sql_review_lots x ON x.load_id=c.load_id
        LEFT JOIN definition_lot_members m ON m.revision_id=x.revision_id AND m.artifact_id=c.artifact_id
        WHERE c.load_id=? ORDER BY c.ordinal LIMIT ?""",(load,limit+1)).fetchall()
    # A confirmed lot may not silently lose a member from the effective view.
    expected=db.execute("SELECT count(*) FROM definition_lot_members WHERE revision_id=?",(lot[0],)).fetchone()[0] if lot else len(rows)
    valid=1<=len(rows)<=limit and len(rows)==expected and (lot is None or
        (lot[3:]==("CONFIRMED",context[0]) and all(r[1] is not None and r[5] is not None and r[3]=="SUCCEEDED" for r in rows)))
    return {"kind":"CONFIRMED_LOT" if lot else "COMBINED_LOAD","lot":lot[:3] if lot else None,
            "inventory":"OBSERVED" if valid else "INVALID","definitions":rows if valid else []}


def comparison_options(db,load,after=0):
    context,_=retained_inventory(db,load)
    from .timekeeping import format_utc
    rows=db.execute("""SELECT l.id,l.created_utc,count(i.id),r.id,d.name,r.revision
        FROM loads l JOIN sql_items i ON i.load_id=l.id
        LEFT JOIN sql_review_lots x ON x.load_id=l.id
        LEFT JOIN definition_lot_revisions r ON r.id=x.revision_id
        LEFT JOIN definition_lots d ON d.id=r.lot_id
        WHERE l.mode='CORRELATION' AND l.definition_origin=? AND l.sql_destination=?
        AND l.id<>? AND l.id>? GROUP BY l.id ORDER BY l.id LIMIT ?""",
        (*context,load,after,PAGE)).fetchall()
    return [(row[0],format_utc(row[1]),*row[2:]) for row in rows]


def compare_reviews(db,source,new):
    original,old=retained_inventory(db,source)
    current,now=retained_inventory(db,new)
    if original!=current or source==new:
        raise SelectionError("Selecione revisões distintas no mesmo contexto.")
    # Equality of bytes alone, duplicate references and incomplete inventories
    # cannot establish identical ordered original occurrences.
    def complete(rows):
        return (1<=len(rows)<=IngestLimits().max_files
                and all(retained_available(r) for r in rows)
                and len({r[3] for r in rows})==len(rows))
    same=complete(old) and complete(now) and [r[3] for r in old]==[r[3] for r in now]
    before={r[0]:r[2] for r in review_reasons(db,source)}
    after={r[0]:r[2] for r in review_reasons(db,new)}
    before_scope,after_scope=review_scope(db,source),review_scope(db,new)
    changes=None
    if before_scope["inventory"]==after_scope["inventory"]=="OBSERVED":
        # Exact imported occurrences only, not inferred substitutions by UUID.
        previous={r[1] for r in before_scope["definitions"] if r[1] is not None and r[3]=="SUCCEEDED"}
        present={r[1] for r in after_scope["definitions"] if r[1] is not None and r[3]=="SUCCEEDED"}
        changes={"shared":sorted(previous & present),"removed":sorted(previous-present),"added":sorted(present-previous)}
    per_script=[]
    if same:
        previous=review_inventory(db,source)["scripts"]
        present=review_inventory(db,new)["scripts"]
        per_script=[(a[4],a[2],a[0],b[0],a[6],b[6],a[7],b[7],a[8],b[8],a[10],b[10])
                    for a,b in zip(previous,present)]
    return {"source":source,"new":new,"same_sources":same,
            "reasons":[(k,reason(k)[0],before.get(k,0),after.get(k,0)) for k in sorted(before.keys()|after.keys())],
            "scope_before":before_scope,"scope_after":after_scope,"definition_changes":changes,
            "script_comparison":per_script,"generation":"BLOCKED"}


def review_inventory(db,load):
    """Whole review, one row per selected SQL occurrence, without authorizing edits.

    Counts use the recorded first reason; alert counts overlap reason categories.
    Retention availability is metadata only, never evidence of byte integrity.
    """
    from .source_preflight import verification_history
    context, inventory = retained_inventory(db,load)
    if not 1 <= len(inventory) <= IngestLimits().max_files:
        return {"inventory":"INVALID","origin":context[0],"destination":context[1],
                "scripts":[],"totals":None,"history":verification_history(db,load),"scope":review_scope(db,load),
                "coverage":"INDETERMINATE","generation":"BLOCKED"}
    facts = db.execute("""SELECT i.id,i.ordinal,count(b.id),
        count(CASE WHEN e.review_state='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED' THEN 1 END),
        count(CASE WHEN e.review_state IN ('DEFAULT_ABSENT_IGNORED','DEFAULT_EMPTY_IGNORED') THEN 1 END),
        count(CASE WHEN f.sql_prefix IS NOT NULL OR f.default_prefix IS NOT NULL THEN 1 END),
        count(CASE WHEN b.id IS NOT NULL AND f.block_id IS NULL THEN 1 END)
        FROM sql_items i LEFT JOIN sql_blocks b ON b.item_id=i.id
        LEFT JOIN sql_observed_evidence e ON e.block_id=b.id
        LEFT JOIN sql_functional_review f ON f.block_id=b.id
        WHERE i.load_id=? GROUP BY i.id ORDER BY i.ordinal LIMIT ?""",
        (load,IngestLimits().max_files+1)).fetchall()
    if [r[0] for r in facts] != [r[0] for r in inventory]:
        raise SelectionError("Inventário da revisão divergente.")
    occurrences = {}
    for r in inventory:
        occurrences[r[3]] = occurrences.get(r[3],0)+1
    rows = []
    for source, (item,ordinal,blocks,candidates,ignored,alerts,missing) in zip(inventory,facts):
        retained = ("UNAVAILABLE" if not retained_available(source)
                    else "DUPLICATE_OCCURRENCE" if occurrences[source[3]] != 1
                    else "AVAILABLE_UNVERIFIED")
        rows.append((item,ordinal,source[1],source[2],source[3],retained,
                     blocks,candidates,ignored,blocks-candidates-ignored,alerts,missing))
    totals = {"scripts":len(rows),"retained_available":sum(r[5]=="AVAILABLE_UNVERIFIED" for r in rows),
              "without_blocks":sum(r[6]==0 for r in rows),"blocks":sum(r[6] for r in rows),
              "candidates":sum(r[7] for r in rows),"ignored":sum(r[8] for r in rows),
              "other":sum(r[9] for r in rows),"alerts":sum(r[10] for r in rows),
              "unclassified":sum(r[11] for r in rows)}
    return {"inventory":"OBSERVED","origin":context[0],"destination":context[1],
            "scripts":rows,"totals":totals,"history":verification_history(db,load),"scope":review_scope(db,load),
            "coverage":"INDETERMINATE","generation":"BLOCKED"}
