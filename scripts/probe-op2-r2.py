"""R2 evidence only: fixed SELECTs against the private v7 catalog; no imported SQL execution."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from itertools import groupby
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import monotonic

UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
WS = " \t\r\n"
LIMIT = 128


def canonical(value):
    core = value.strip(WS)
    return core.lower() if UUID.fullmatch(core) else None


def raw_locations(db, snapshot, targets):
    """Exact UUID after ASCII trim; never a substring match or inferred identity."""
    hits = defaultdict(set)
    rows = db.execute("""SELECT n.id,n.name,n.namespace,length(t.value),substr(t.value,1,129)
        FROM xml_nodes n JOIN xml_text t ON t.node_id=n.id
        WHERE n.snapshot_id=? AND n.section='CURRENT' ORDER BY n.id,t.seq""", (snapshot,))
    for _, group in groupby(rows, key=lambda r:r[0]):
        parts, size = [], 0
        for _, name, namespace, length, piece in group:
            size += length
            if size <= LIMIT:
                parts.append(piece)
        if not 36 <= size <= LIMIT:
            continue
        value = "".join(parts)
        uid = canonical(value)
        if uid not in targets:
            continue
        if name == "UUID" and not namespace:
            hits[uid].add("RAW_UUID_ELEMENT")
        elif name == "UUID":
            hits[uid].add("RAW_UUID_NAMESPACED")
        else:
            hits[uid].add("RAW_OTHER_ELEMENT_TEXT")
        if value != value.strip(WS):
            hits[uid].add("RAW_OUTER_WHITESPACE")
    for value, in db.execute("""SELECT a.value FROM xml_nodes n JOIN xml_attributes a ON a.node_id=n.id
        WHERE n.snapshot_id=? AND n.section='CURRENT' AND length(a.value) BETWEEN 36 AND 128""", (snapshot,)):
        uid = canonical(value)
        if uid in targets:
            hits[uid].add("RAW_XML_ATTRIBUTE")
            if value != value.strip(WS):
                hits[uid].add("RAW_OUTER_WHITESPACE")
    return hits


def diagnose(db, load):
    context = db.execute("SELECT definition_origin FROM loads WHERE id=? AND mode='CORRELATION'", (load,)).fetchone()
    if context is None:
        raise ValueError("LOAD_INVALID")
    rows = db.execute("""SELECT b.root_observed,b.attribute_observed,e.brick_uuid,e.header_brick,e.header_text_id,e.sql_text_id
        FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id JOIN sql_observed_evidence e ON e.block_id=b.id
        WHERE i.load_id=? AND e.review_state='ATTRIBUTE_MISSING_OR_AMBIGUOUS'""", (load,)).fetchall()
    groups = defaultdict(list)
    counts = Counter()
    for row in rows:
        roots = db.execute("""SELECT s.id FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
            JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
            WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.identity_state='PRESENT'
            AND s.root_uuid=? AND n.name='Product' AND n.namespace='' LIMIT 2""", (load,row[0])).fetchall()
        if len(roots) != 1 or not all(isinstance(x,str) and UUID.fullmatch(x) for x in (row[0],row[1],row[2])):
            counts['SCOPE_OR_UUID_UNCONFIRMED'] += 1
            continue
        groups[roots[0][0]].append(row)
    for sid, items in groups.items():
        raw = raw_locations(db, sid, {r[1].lower() for r in items})
        for root, attribute, brick, brick_name, text_id, sql_text_id in items:
            marks = set(raw.get(attribute.lower(), ()))
            if not marks:
                marks.add('NO_EXACT_UUID_IN_SCANNED_CURRENT_XML')
            # Independently inspect the exact text-id and brick context. This is NOT a fallback.
            named = db.execute("""SELECT e.uuid,e.identity_state,coalesce(d.state,'INDETERMINATE'),
                    p.uuid,p.identity_state,pa.value
                FROM definition_entities e JOIN xml_nodes n ON n.id=e.node_id
                JOIN xml_attributes a ON a.node_id=e.node_id AND a.name='name'
                LEFT JOIN definition_entities p ON p.node_id=n.parent_id AND p.kind='ProductBrick'
                LEFT JOIN xml_attributes pa ON pa.node_id=n.parent_id AND pa.name='name'
                LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
                WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute' AND a.value=?""", (sid,text_id)).fetchall() if text_id == sql_text_id else []
            if text_id != sql_text_id:
                marks.add('SQL_HEADER_TEXT_ID_DISAGREES')
            if named:
                marks.add('EXACT_TEXT_ID_FOUND')
            contextual = [r for r in named if r[3:]==(brick,'PRESENT',brick_name)]
            if len(contextual)==1:
                marks.add('UNIQUE_EXACT_TEXT_ID_AND_BRICK')
                r=contextual[0]
                if r[0] is not None and r[0]!=attribute and r[1]=='PRESENT':
                    marks.add('CONTEXT_MATCH_DIFFERENT_ATTRIBUTE_UUID')
                    if r[2]=='PRESENT':
                        marks.add('CONTEXT_MATCH_DIFFERENT_UUID_DEFAULT_PRESENT')
            elif len(contextual)>1:
                marks.add('MULTIPLE_TEXT_ID_AND_BRICK_MATCHES')
            # Other catalog versions in the same origin/root only; no cross-environment inference.
            alt = db.execute("""SELECT 1 FROM snapshots s JOIN catalog_items c ON c.id=s.item_id
                JOIN loads l ON l.id=c.load_id JOIN definition_entities e ON e.snapshot_id=s.id
                WHERE s.id<>? AND s.root_uuid=? AND s.identity_state='PRESENT' AND c.state='SUCCEEDED'
                AND l.definition_origin=? AND e.uuid=? AND e.kind='ProductPolicyAttribute' AND e.identity_state='PRESENT'
                LIMIT 1""", (sid,root,context[0],attribute)).fetchone()
            if alt:
                marks.add('EXACT_ATTRIBUTE_IN_OTHER_VERSION')
            counts.update(marks)
    return {'blocks':len(rows),'selected_product_snapshots':len(groups),'nonexclusive_counts':dict(sorted(counts.items())),
            'scope':'CURRENT_XML_SCALARS_UP_TO_128_CHARS_AND_INDEXED_SAME_ORIGIN_VERSIONS','generation':'BLOCKED'}


def run(load):
    from bs_skye_workbench.operational_workspace import open_analysis_workspace
    from bs_skye_workbench.windows import WindowsApi
    workspace = Path(os.environ['LOCALAPPDATA'])/'BS-Skye-Workbench-Data'
    root = Path(sys.executable).resolve().parents[1]
    data = workspace/'catalog-data'
    path = data/'workbench.sqlite3'
    lock = data/'workbench.lock'
    if not all(p.is_file() for p in (workspace/'analysis-workspace.v1',path,lock)):
        raise ValueError('WORKSPACE_NOT_FOUND')
    api=WindowsApi()
    actor=api.actor()
    with open_analysis_workspace(workspace,root,released=True):
        with api.handle(lock,directory=False,security=True,lock=True) as h:
            api.require_private(h,actor)
            if any(Path(str(path)+suffix).exists() for suffix in ('-journal','-wal','-shm')):
                raise ValueError('DATABASE_NOT_CLEAN')
            with api.handle(path,directory=False,security=True,source=True) as h:
                api.require_private(h,actor)
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)) as db:
                    db.execute('PRAGMA trusted_schema=OFF')
                    db.execute('PRAGMA query_only=ON')
                    if db.execute('PRAGMA application_id').fetchone()!=(0x42535742,) or db.execute('PRAGMA user_version').fetchone()!=(7,):
                        raise ValueError('SCHEMA_MISMATCH')
                    deadline=monotonic()+180
                    db.set_progress_handler(lambda: int(monotonic()>deadline),10000)
                    db.execute('BEGIN')
                    return diagnose(db,load)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--load',required=True,type=int)
    args=parser.parse_args()
    try:
        if not 0<args.load<2**63:
            raise ValueError('LOAD_INVALID')
        result=run(args.load)
        print(json.dumps(result,sort_keys=True))
        return 0
    except Exception:
        print('R2_PROBE_FAILED: close Workbench; check workspace, runtime and read-only query limits.',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
