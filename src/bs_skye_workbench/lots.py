"""Reusable catalog selection and immutable confirmed revisions."""
import json

from .domain.contracts import Environment
from .timekeeping import utc_now, format_utc
from .web_queries import catalog_versions, PAGE

MAX_MEMBERS = 32


class SelectionError(ValueError):
    """Fixed, user-actionable message, without source data."""


def key(value):
    if type(value) is not int or not 1<=value<2**63:
        raise SelectionError("Identificador inválido.")
    return value


def label(value, limit=120, required=True):
    if type(value) is not str or len(value)>limit or (required and not value.strip()):
        raise SelectionError("Informe um nome válido ou revise o tamanho da descrição.")
    return value.strip()


class LotService:
    def __init__(self, ops):
        self.ops=ops
        self.db=ops._db

    def _event(self, code, *, filter_id=None, revision_id=None):
        self.db.execute("""INSERT INTO workspace_events(event_code,filter_id,revision_id,actor,occurred_utc,app_version)
            VALUES (?,?,?,?,?,?)""",(code,filter_id,revision_id,self.ops._actor,utc_now(),self.ops._app_version))

    def save_filter(self, name, criteria):
        name=label(name)
        if type(criteria) is not dict or not set(criteria)<=set(("search","root","origin","day","version")):
            raise SelectionError("Critérios de filtro inválidos.")
        catalog_versions(self.db,**criteria)  # single validation contract
        with self.ops._transaction():
            fid=self.db.execute("INSERT INTO saved_catalog_filters(name,criteria,actor,created_utc) VALUES (?,?,?,?)",
                                (name,json.dumps(criteria,ensure_ascii=True),self.ops._actor,utc_now())).lastrowid
            self._event("FILTER_SAVED",filter_id=fid)
        return fid

    def filters(self, after=0):
        rows=self.db.execute("SELECT id,name,criteria,created_utc,actor FROM saved_catalog_filters WHERE id>? ORDER BY id LIMIT ?",(after,PAGE))
        return [(i,n,json.loads(c),format_utc(d),a) for i,n,c,d,a in rows]

    def _members(self, ids, origin):
        if type(ids) is not list or not 1<=len(ids)<=MAX_MEMBERS:
            raise SelectionError("Selecione entre 1 e 32 versões.")
        for aid in ids:
            key(aid)
        if len(set(ids))!=len(ids):
            raise SelectionError("Seleção contém versão duplicada.")
        members=[]
        roots=set()
        for aid in ids:
            rows=self.db.execute("""SELECT s.id,s.root_uuid,l.definition_origin FROM load_artifacts a
                JOIN loads l ON l.id=a.load_id JOIN catalog_items c ON c.artifact_id=a.id AND c.state='SUCCEEDED'
                JOIN snapshots s ON s.item_id=c.id AND s.identity_state='PRESENT'
                WHERE a.kind='DEFINITION_ZIP' AND a.id=?""",(aid,)).fetchall()
            if len(rows)!=1 or not rows[0][1]:
                raise SelectionError("Uma versão não possui identidade de Definition válida.")
            snapshot,root,actual=rows[0]
            if self.db.execute("SELECT count(*) FROM definition_uuid_occurrences WHERE snapshot_id=? AND uuid=?",(snapshot,root)).fetchone()[0]>1:
                raise SelectionError("Identidade raiz ambígua dentro de uma versão.")
            if actual!=origin:
                raise SelectionError("Todas as versões devem pertencer ao mesmo ambiente de origem.")
            if root in roots:
                raise SelectionError("Selecione somente uma versão por UUID raiz.")
            roots.add(root)
            members.append((aid,snapshot,root))
        return members

    def _write_members(self, revision, ids, origin):
        members=self._members(ids,origin)
        self.db.execute("DELETE FROM definition_lot_members WHERE revision_id=?",(revision,))
        self.db.executemany("INSERT INTO definition_lot_members VALUES (?,?,?,?,?)",
                            ((revision,*m,i) for i,m in enumerate(members,1)))

    def create(self, name, description, origin, ids):
        name,description=label(name),label(description,1000,False)
        origin=Environment(origin).value
        now=utc_now()
        with self.ops._transaction():
            lot=self.db.execute("INSERT INTO definition_lots(name,description,origin,actor,created_utc) VALUES (?,?,?,?,?)",
                                (name,description,origin,self.ops._actor,now)).lastrowid
            rev=self.db.execute("INSERT INTO definition_lot_revisions(lot_id,revision,state,actor,created_utc) VALUES (?,1,'DRAFT',?,?)",
                                (lot,self.ops._actor,now)).lastrowid
            self._write_members(rev,ids,origin)
            self._event("LOT_CREATED",revision_id=rev)
        return rev

    def detail(self, revision):
        row=self.db.execute("""SELECT r.id,l.id,l.name,l.description,l.origin,r.revision,r.state,r.created_utc,r.actor,
            r.confirmed_utc,r.confirmed_actor FROM definition_lot_revisions r JOIN definition_lots l ON l.id=r.lot_id WHERE r.id=?""",
            (key(revision),)).fetchone()
        if row is None:
            raise SelectionError("Revisão de lote inexistente.")
        members=self.db.execute("""SELECT m.artifact_id,a.original_name,m.root_uuid,m.snapshot_id,m.ordinal
            FROM definition_lot_members m JOIN load_artifacts a ON a.id=m.artifact_id
            WHERE m.revision_id=? ORDER BY m.ordinal""",(revision,)).fetchall()
        uses=self.db.execute("""SELECT x.load_id,l.sql_destination,l.created_utc,l.actor
            FROM sql_review_lots x JOIN loads l ON l.id=x.load_id WHERE x.revision_id=? ORDER BY x.load_id LIMIT ?""",(revision,PAGE)).fetchall()
        return {"revision":(*row[:7],format_utc(row[7]),row[8],format_utc(row[9]) if row[9] else None,row[10]),
                "members":members,"uses":[(i,d,format_utc(t),a) for i,d,t,a in uses]}

    def list(self, after=0, confirmed=False):
        return [(i,n,o,v,s,c,format_utc(t)) for i,n,o,v,s,c,t in self.db.execute("""SELECT r.id,l.name,l.origin,r.revision,r.state,
            (SELECT count(*) FROM definition_lot_members m WHERE m.revision_id=r.id),r.created_utc
            FROM definition_lot_revisions r JOIN definition_lots l ON l.id=r.lot_id
            WHERE r.id>? AND (?=0 OR r.state='CONFIRMED') ORDER BY r.id LIMIT ?""",(after,int(confirmed),PAGE))]

    def edit(self, revision, ids):
        with self.ops._transaction():
            row=self.db.execute("""SELECT l.origin,r.state FROM definition_lot_revisions r
                JOIN definition_lots l ON l.id=r.lot_id WHERE r.id=?""",(key(revision),)).fetchone()
            if row is None or row[1]!="DRAFT":
                raise SelectionError("Somente rascunhos podem ser editados.")
            self._write_members(revision,ids,row[0])
            self._event("LOT_DRAFT_SAVED",revision_id=revision)
        return revision

    def confirm(self, revision):
        with self.ops._transaction():
            row=self.db.execute("SELECT state FROM definition_lot_revisions WHERE id=?",(key(revision),)).fetchone()
            if row!=("DRAFT",):
                raise SelectionError("Somente rascunhos podem ser confirmados.")
            self.db.execute("UPDATE definition_lot_revisions SET state='CONFIRMED',confirmed_utc=?,confirmed_actor=? WHERE id=?",
                            (utc_now(),self.ops._actor,revision))
            self._event("LOT_CONFIRMED",revision_id=revision)
        return revision

    def revise(self, revision):
        with self.ops._transaction():
            row=self.db.execute("SELECT lot_id,revision,state FROM definition_lot_revisions WHERE id=?",(key(revision),)).fetchone()
            if row is None or row[2]!="CONFIRMED":
                raise SelectionError("Selecione um lote confirmado.")
            latest=self.db.execute("SELECT max(revision) FROM definition_lot_revisions WHERE lot_id=?",(row[0],)).fetchone()[0]
            if latest!=row[1]:
                raise SelectionError("Abra a revisão mais recente deste lote.")
            rev=self.db.execute("INSERT INTO definition_lot_revisions(lot_id,revision,state,actor,created_utc) VALUES (?,?,'DRAFT',?,?)",
                                (row[0],latest+1,self.ops._actor,utc_now())).lastrowid
            self.db.execute("""INSERT INTO definition_lot_members SELECT ?,artifact_id,snapshot_id,root_uuid,ordinal
                FROM definition_lot_members WHERE revision_id=?""",(rev,revision))
            self._event("LOT_REVISED",revision_id=rev)
        return rev

    def events(self, after=0):
        return [(*row[:4],format_utc(row[4]),*row[5:]) for row in self.db.execute("""SELECT id,event_code,filter_id,revision_id,
            occurred_utc,actor,app_version FROM workspace_events WHERE id>? ORDER BY id LIMIT ?""",(after,PAGE))]

    def create_review(self, revision, destination):
        dest=Environment(destination).value
        with self.ops._transaction():
            row=self.db.execute("""SELECT l.origin FROM definition_lot_revisions r JOIN definition_lots l ON l.id=r.lot_id
                WHERE r.id=? AND r.state='CONFIRMED'""",(key(revision),)).fetchone()
            if row is None:
                raise SelectionError("Selecione uma revisão de lote confirmada.")
            now=utc_now()
            load=self.db.execute("INSERT INTO loads(mode,definition_origin,sql_destination,created_utc,actor) VALUES ('CORRELATION',?,?,?,?)",
                                 (row[0],dest,now,self.ops._actor)).lastrowid
            self.db.execute("INSERT INTO sql_review_lots VALUES (?,?)",(load,revision))
            self.ops._audit(load,"LOAD_CREATED",now)
            self.ops._audit(load,"LOT_REUSED",now)
        return load
