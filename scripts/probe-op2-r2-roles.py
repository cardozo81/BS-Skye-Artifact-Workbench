"""OP2-R2 role/lineage evidence; no SQL source execution or correlation fallback."""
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
TOKEN = re.compile(r"(?<![0-9a-fA-F])(?:" + UUID.pattern + r"|[0-9a-fA-F]{32})(?![0-9a-fA-F])")
LIMIT = 1048576


def scan_item(db, item, targets):
    hits = defaultdict(set)
    skipped = 0
    def inspect(section, value):
        for match in TOKEN.finditer(value):
            token = match.group().lower()
            uid = token.replace('-', '')
            if uid not in targets:
                continue
            if section != 'CURRENT':
                hits[uid].add(section + '_UUID_TOKEN')
            elif '-' not in token:
                hits[uid].add('CURRENT_COMPACT_UUID')
            elif value.strip(' \t\r\n').lower() != token:
                hits[uid].add('CURRENT_COMPOUND_UUID')
    rows = db.execute('''SELECT n.id,n.section,length(t.value),substr(t.value,1,?)
        FROM snapshots s JOIN xml_nodes n ON n.snapshot_id=s.id JOIN xml_text t ON t.node_id=n.id
        WHERE s.item_id=? ORDER BY n.id,t.seq''', (LIMIT+1,item))
    for _, group in groupby(rows, key=lambda r:r[0]):
        size, parts = 0, []
        for _, section, length, piece in group:
            size += length
            if size <= LIMIT:
                parts.append(piece)
        if size > LIMIT:
            skipped += 1
        else:
            inspect(section, ''.join(parts))
    for section,length,value in db.execute('''SELECT n.section,length(a.value),substr(a.value,1,?)
        FROM snapshots s JOIN xml_nodes n ON n.snapshot_id=s.id JOIN xml_attributes a ON a.node_id=n.id
        WHERE s.item_id=?''',(LIMIT+1,item)):
        if length > LIMIT:
            skipped += 1
        else:
            inspect(section,value)
    return hits, skipped


def role(db, snapshot, uid, kind):
    rows = db.execute('''SELECT e.kind,e.identity_state FROM definition_uuid_occurrences u
        LEFT JOIN definition_entities e ON e.node_id=u.node_id
        WHERE u.snapshot_id=? AND u.uuid=? LIMIT 2''',(snapshot,uid)).fetchall()
    if not rows:
        return 'ABSENT'
    if len(rows) != 1:
        return 'COLLISION'
    if rows[0] == (kind,'PRESENT'):
        return 'EXPECTED_KIND'
    if rows[0] == ('ProductPolicyAttribute' if kind=='ProductBrick' else 'ProductBrick','PRESENT'):
        return 'OPPOSITE_KIND'
    return 'OTHER_OR_UNCONFIRMED'


def diagnose(db, load):
    context = db.execute("SELECT definition_origin FROM loads WHERE id=? AND mode='CORRELATION'",(load,)).fetchone()
    if context is None:
        raise ValueError('LOAD_INVALID')
    rows = db.execute('''SELECT b.root_observed,b.attribute_observed,e.brick_uuid,e.header_brick,e.header_text_id,e.sql_text_id
        FROM sql_blocks b JOIN sql_items i ON i.id=b.item_id JOIN sql_observed_evidence e ON e.block_id=b.id
        WHERE i.load_id=? AND e.review_state='ATTRIBUTE_MISSING_OR_AMBIGUOUS' ''',(load,)).fetchall()
    counts, groups = Counter(), defaultdict(list)
    for root,attr,brick,brick_name,header,text in rows:
        roots = db.execute('''SELECT s.id,s.item_id FROM snapshots s JOIN effective_catalog_items c ON c.id=s.item_id
            JOIN xml_nodes n ON n.snapshot_id=s.id AND n.parent_id IS NULL
            WHERE c.load_id=? AND c.state='SUCCEEDED' AND s.identity_state='PRESENT'
            AND s.root_uuid=? AND n.name='Product' AND n.namespace='' LIMIT 2''',(load,root)).fetchall()
        if len(roots)!=1 or not all(isinstance(x,str) and UUID.fullmatch(x) for x in (root,attr,brick)):
            counts['SCOPE_UNCONFIRMED']+=1
            continue
        groups[tuple(roots[0])].append((root,attr,brick,brick_name,header,text))
    skipped = 0
    for (sid,item),blocks in groups.items():
        targets = {v.lower().replace('-','') for b in blocks for v in b[1:3]}
        hits, missing = scan_item(db,item,targets)
        skipped += missing
        for root,attr,brick,brick_name,header,text in blocks:
            marks = set()
            for label,uid,kind in (('ATTRIBUTE',attr,'ProductPolicyAttribute'),('BRICK',brick,'ProductBrick')):
                marks.add(label+'_INDEX_'+role(db,sid,uid,kind))
                marks.update(label+'_'+h for h in hits.get(uid.lower().replace('-',''),()))
                for same_root,same_origin in db.execute('''SELECT DISTINCT s.root_uuid=?,l.definition_origin=?
                    FROM definition_entities e JOIN snapshots s ON s.id=e.snapshot_id
                    JOIN catalog_items c ON c.id=s.item_id JOIN loads l ON l.id=c.load_id
                    WHERE e.uuid=? AND e.kind=? AND e.identity_state='PRESENT' AND s.id<>?
                    AND s.identity_state='PRESENT' AND c.state='SUCCEEDED'
                    AND (SELECT count(*) FROM definition_uuid_occurrences u WHERE u.snapshot_id=s.id AND u.uuid=e.uuid)=1''',
                    (root,context[0],uid,kind,sid)):
                    marks.add(label+'_ELSEWHERE_'+('SAME_ROOT' if same_root else 'OTHER_ROOT')+'_'+('SAME_ORIGIN' if same_origin else 'OTHER_ORIGIN'))
            if header==text and text:
                # Exact value in any XML attribute directly on an indexed policy attribute.
                if db.execute('''SELECT 1 FROM definition_entities e JOIN xml_attributes a ON a.node_id=e.node_id
                    WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute' AND a.value=? AND a.name<>'name' LIMIT 1''',(sid,text)).fetchone():
                    marks.add('TEXT_ID_OTHER_XML_ATTRIBUTE')
                # Exact single text event on a direct child; not a full arbitrary subtree scan.
                if db.execute('''SELECT 1 FROM definition_entities e JOIN xml_nodes n ON n.parent_id=e.node_id
                    JOIN xml_text t ON t.node_id=n.id WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute'
                    AND t.value=? AND (SELECT count(*) FROM xml_text q WHERE q.node_id=n.id)=1
                    AND NOT EXISTS (SELECT 1 FROM xml_nodes q WHERE q.parent_id=n.id) LIMIT 1''',(sid,text)).fetchone():
                    marks.add('TEXT_ID_DIRECT_CHILD_SCALAR')
                if db.execute('''SELECT 1 FROM definition_entities e JOIN xml_attributes a ON a.node_id=e.node_id
                    WHERE e.snapshot_id=? AND e.kind='ProductPolicyAttribute' AND a.name='name' AND a.value=? LIMIT 1''',(sid,text)).fetchone():
                    marks.add('TEXT_ID_NAME_INDEPENDENT')
            if brick_name and db.execute('''SELECT 1 FROM definition_entities e JOIN xml_attributes a ON a.node_id=e.node_id
                WHERE e.snapshot_id=? AND e.kind='ProductBrick' AND a.name='name' AND a.value=? LIMIT 1''',(sid,brick_name)).fetchone():
                marks.add('BRICK_NAME_INDEPENDENT')
            counts.update(marks)
    return {'blocks':len(rows),'scoped_blocks':sum(map(len,groups.values())),
            'selected_items':len(groups),'oversize_scalars_skipped':skipped,
            'nonexclusive_counts':dict(sorted(counts.items())),
            'scope':'SELECTED_ZIP_XML_MEMBERS_TOKEN_AND_ROLE_MATRIX_ALL_INDEXED_ORIGINS', 'generation':'BLOCKED'}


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


def self_test():
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript('''CREATE TABLE loads(id,mode,definition_origin);
        CREATE TABLE snapshots(id,item_id,root_uuid,identity_state);
        CREATE TABLE xml_nodes(id,snapshot_id,parent_id,name,namespace,section);
        CREATE TABLE xml_text(node_id,seq,value);
        CREATE TABLE xml_attributes(node_id,name,value);
        CREATE TABLE definition_entities(node_id,snapshot_id,kind,uuid,identity_state);
        CREATE TABLE definition_uuid_occurrences(node_id,snapshot_id,uuid);
        CREATE TABLE catalog_items(id,load_id,state);
        CREATE TABLE effective_catalog_items(id,load_id,state);
        CREATE TABLE sql_blocks(id,item_id,root_observed,attribute_observed);
        CREATE TABLE sql_items(id,load_id);
        CREATE TABLE sql_observed_evidence(block_id,brick_uuid,header_brick,header_text_id,sql_text_id,review_state);''')
        root,attr,brick,other = [str(i)*8+'-0000-0000-0000-000000000000' for i in range(1,5)]
        db.executemany('INSERT INTO loads VALUES (?,?,?)',[(1,'CORRELATION','DEV'),(2,'CATALOG','UAT')])
        db.executemany('INSERT INTO catalog_items VALUES (?,?,?)',[(1,1,'SUCCEEDED'),(2,2,'SUCCEEDED')])
        db.execute("INSERT INTO effective_catalog_items VALUES (1,1,'SUCCEEDED')")
        db.executemany('INSERT INTO snapshots VALUES (?,?,?,?)',[(1,1,root,'PRESENT'),(2,1,None,'INDETERMINATE'),(3,2,other,'PRESENT')])
        db.executemany('INSERT INTO xml_nodes VALUES (?,?,?,?,?,?)',[(1,1,None,'Product','','CURRENT'),(2,2,None,'History','','HISTORY'),(3,1,1,'ProductPolicyAttribute','','CURRENT'),(4,1,3,'TextID','','CURRENT')])
        db.executemany('INSERT INTO xml_text VALUES (?,?,?)',[(2,1,'old: '+attr[:20]),(2,2,attr[20:]),(4,1,'example')])
        db.executemany('INSERT INTO xml_attributes VALUES (?,?,?)',[(3,'external','example'),(3,'ref',brick.replace('-',''))])
        db.executemany('INSERT INTO definition_entities VALUES (?,?,?,?,?)',[(3,1,'ProductPolicyAttribute',brick,'PRESENT'),(5,3,'ProductPolicyAttribute',attr,'PRESENT')])
        db.executemany('INSERT INTO definition_uuid_occurrences VALUES (?,?,?)',[(3,1,brick),(5,3,attr)])
        db.execute('INSERT INTO sql_items VALUES (1,1)')
        db.execute('INSERT INTO sql_blocks VALUES (1,1,?,?)',(root,attr))
        db.execute("INSERT INTO sql_observed_evidence VALUES (1,?,'brick','example','example','ATTRIBUTE_MISSING_OR_AMBIGUOUS')",(brick,))
        db.execute('PRAGMA query_only=ON')
        result=diagnose(db,1)
        assert result['blocks']==result['scoped_blocks']==1 and result['generation']=='BLOCKED'
        assert result['nonexclusive_counts']=={k:1 for k in ('ATTRIBUTE_INDEX_ABSENT','ATTRIBUTE_HISTORY_UUID_TOKEN','ATTRIBUTE_ELSEWHERE_OTHER_ROOT_OTHER_ORIGIN','BRICK_INDEX_OPPOSITE_KIND','BRICK_CURRENT_COMPACT_UUID','TEXT_ID_OTHER_XML_ATTRIBUTE','TEXT_ID_DIRECT_CHILD_SCALAR')}
        assert result['oversize_scalars_skipped']==0
        assert role(db,1,brick,'ProductPolicyAttribute')=='EXPECTED_KIND'
        assert not TOKEN.search('a'+attr+'f')
        assert attr not in json.dumps(result) and brick not in json.dumps(result)
    print('SELF_TEST PASS')


def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--load',type=int)
    group.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    try:
        if args.self_test:
            self_test()
        else:
            if not 0<args.load<2**63:
                raise ValueError('LOAD_INVALID')
            print(json.dumps(run(args.load),sort_keys=True))
        return 0
    except Exception:
        print('R2_ROLE_PROBE_FAILED: close Workbench; check workspace, runtime and read-only query limits.',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
