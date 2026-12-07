"""Durable, private Windows package publication primitive.

Internal service, not an authorization gate or a public CLI/HTTP operation.
The caller must supply already authorized bytes. OP7 exercises only synthetic
payloads. One exclusive publication directory per operation; the journal is
the authority for visibility, not the existence of a filename.
"""
from contextlib import ExitStack, contextmanager
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3

from .byte_verification import IntegrityError
from .persistence.storage import _exists, _private_file
from .timekeeping import utc_now
from .windows import WindowsApi, WindowsControlError, local_path

MAX_BYTES = 128 * 1024**2
APP_ID = 0x42535037
MARKER = b"BS_SKYE_PUBLICATION_V1\n"
STAGE = "package.pending"
FINAL = "package.zip"
DB = "publication.sqlite3"
ALLOWED = {"publication.lock", "publication.v1", DB, DB+"-journal", STAGE, FINAL}


def require(ok, code):
    if not ok:
        raise IntegrityError(code)


def digest(raw):
    return sha256(raw).hexdigest()


def hash_ok(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}",value) is not None


class Publication:
    """Single-operation journal. Call only under exclusive validated storage."""
    def __init__(self, root, db, verify):
        self.root, self.db, self.verify = root, db, verify

    @contextmanager
    def transaction(self):
        require(not self.db.in_transaction,"PUB_TRANSACTION")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def row(self):
        return self.db.execute("SELECT plan_hash,package_hash,size,actor,state FROM publication WHERE id=1").fetchone()

    def event(self, code):
        self.db.execute("INSERT INTO publication_events(code,utc) VALUES (?,?)",(code,utc_now()))

    def transition(self, old, new, event):
        with self.transaction():
            require(self.db.execute("UPDATE publication SET state=? WHERE id=1 AND state=?",(new,old)).rowcount==1,
                    "PUB_STATE")
            self.event(event)

    def _read_verified(self, path, row):
        self.verify(path)
        require(path.stat().st_size==row[2],"PUB_SIZE_MISMATCH")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES+1)
        require(len(raw)==row[2] and digest(raw)==row[1],"PUB_HASH_MISMATCH")
        return raw

    def recover(self):
        """Reconcile after restart. Never adopt unknown output or delete foreign objects."""
        require(all(p.name in ALLOWED for p in self.root.iterdir()),"PUB_UNKNOWN_OBJECT")
        row = self.row()
        stage, final = self.root/STAGE, self.root/FINAL
        pending, published = _exists(stage), _exists(final)
        if row is None:
            require(not pending and not published,"PUB_UNTRACKED")
            return "EMPTY"
        state = row[4]
        if state == "COMMITTED":
            require(published and not pending,"PUB_COMMITTED_MISSING_OR_EXTRA")
            self._read_verified(final,row)
            return state
        if state == "ABORTED":
            require(not published and not pending,"PUB_ABORTED_EXTRA")
            return state
        if state=="APPROVED":
            require(not pending and not published,"PUB_APPROVAL_EXTRA")
            return state
        require(state=="PREPARED" and not (pending and published),"PUB_AMBIGUOUS")
        if published:
            # Rename occurred after the verified stage, before journal commit.
            self._read_verified(final,row)
            self.transition("PREPARED","COMMITTED","RECOVERED_COMMIT")
            return "COMMITTED"
        if pending:
            # No rename occurred. Even a partially written stage must not
            # become a package. It belongs to the reserved operation only.
            self.verify(stage)
            stage.unlink()
        self.transition("PREPARED","ABORTED","RECOVERED_ABORT")
        return "ABORTED"

    def approve(self, *, plan_hash, explicit_hash, actor):
        """Persist one exact decision. Qualification is the caller's responsibility."""
        require(hash_ok(plan_hash) and plan_hash==explicit_hash,"PUB_APPROVAL")
        require(type(actor) is str and bool(actor.strip()) and len(actor)<=1024,"PUB_ACTOR")
        require(self.recover()=="EMPTY","PUB_ALREADY_USED")
        with self.transaction():
            self.db.execute("INSERT INTO publication VALUES (1,?,NULL,NULL,?, 'APPROVED')",(plan_hash,actor))
            self.event("APPROVED")

    def revoke(self):
        require(self.recover()=="APPROVED","PUB_STATE")
        self.transition("APPROVED","ABORTED","REVOKED")

    def publish(self, raw, *, plan_hash, approved_hash, actor, checkpoint=None):
        """Durable intent -> verified staging -> no-replace rename -> commit.

        checkpoint is an internal fault-injection hook for synthetic tests.
        No filesystem result is served before COMMITTED and hash verification.
        """
        require(os.name=="nt","PUB_WINDOWS_ONLY")
        require(type(raw) is bytes and 0<len(raw)<=MAX_BYTES,"PUB_SIZE")
        require(hash_ok(plan_hash) and plan_hash==approved_hash,"PUB_APPROVAL")
        require(type(actor) is str and bool(actor.strip()) and len(actor)<=1024,"PUB_ACTOR")
        require(self.recover()=="APPROVED","PUB_ALREADY_USED")
        row=self.row()
        require(row[0]==plan_hash and row[3]==actor,"PUB_APPROVAL_STALE")
        stage, final = self.root/STAGE,self.root/FINAL
        with self.transaction():
            require(self.db.execute("UPDATE publication SET package_hash=?,size=?,state='PREPARED' WHERE id=1 AND state='APPROVED'",
                                    (digest(raw),len(raw))).rowcount==1,"PUB_STATE")
            self.event("PREPARED")
        if checkpoint:
            checkpoint("PREPARED")
        # Deliberately retain intent and any known stage on interruption.
        # Recovery is the only component that resolves interrupted operations.
        with stage.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        self._read_verified(stage,self.row())
        if checkpoint:
            checkpoint("STAGED")
        require(not _exists(final),"PUB_OUTPUT_EXISTS")
        os.rename(stage,final)  # Windows fails if final already exists.
        if checkpoint:
            checkpoint("RENAMED")
        self._read_verified(final,self.row())
        self.transition("PREPARED","COMMITTED","PUBLISHED")
        return self.read_committed()

    def read_committed(self):
        require(all(p.name in ALLOWED for p in self.root.iterdir()),"PUB_UNKNOWN_OBJECT")
        row = self.row()
        require(row is not None and row[4]=="COMMITTED","PUB_NOT_COMMITTED")
        require(not _exists(self.root/STAGE),"PUB_EXTRA_STAGE")
        return self._read_verified(self.root/FINAL,row)


def _initialize(db):
    require(db.execute("PRAGMA journal_mode").fetchone()[0].lower()=="delete","PUB_JOURNAL_MODE")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"PUB_DB_INTEGRITY")
    version=db.execute("PRAGMA user_version").fetchone()[0]
    app=db.execute("PRAGMA application_id").fetchone()[0]
    if version==0:
        require(app==0 and not db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone(),"PUB_DB_FOREIGN")
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("""CREATE TABLE publication (
                id INTEGER PRIMARY KEY CHECK(id=1), plan_hash TEXT NOT NULL CHECK(length(plan_hash)=64),
                package_hash TEXT CHECK(package_hash IS NULL OR length(package_hash)=64), size INTEGER CHECK(size BETWEEN 1 AND 134217728),
                actor TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('APPROVED','PREPARED','COMMITTED','ABORTED')),
                CHECK((package_hash IS NULL AND size IS NULL AND state IN ('APPROVED','ABORTED'))
                    OR (package_hash IS NOT NULL AND size IS NOT NULL AND state IN ('PREPARED','COMMITTED','ABORTED')))) STRICT""")
            db.execute("""CREATE TABLE publication_events (
                id INTEGER PRIMARY KEY, code TEXT NOT NULL, utc TEXT NOT NULL) STRICT""")
            db.execute("""CREATE TRIGGER publication_transition BEFORE UPDATE ON publication
                WHEN NEW.id!=OLD.id OR NEW.plan_hash!=OLD.plan_hash OR NEW.actor!=OLD.actor
                OR NOT ((OLD.state='APPROVED' AND NEW.state='PREPARED' AND NEW.package_hash IS NOT NULL AND NEW.size IS NOT NULL)
                     OR (OLD.state IN ('APPROVED','PREPARED') AND NEW.state='ABORTED'
                         AND NEW.package_hash IS OLD.package_hash AND NEW.size IS OLD.size)
                     OR (OLD.state='PREPARED' AND NEW.state='COMMITTED'
                         AND NEW.package_hash IS OLD.package_hash AND NEW.size IS OLD.size))
                BEGIN SELECT RAISE(ABORT,'invalid transition'); END""")
            for table in ("publication","publication_events"):
                db.execute(f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'immutable'); END")
            db.execute("CREATE TRIGGER publication_events_no_update BEFORE UPDATE ON publication_events BEGIN SELECT RAISE(ABORT,'immutable'); END")
            db.execute("PRAGMA user_version=1")
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
    else:
        require(version==1 and app==APP_ID,"PUB_DB_FOREIGN")
        required={"publication","publication_events","publication_transition","publication_no_delete",
                  "publication_events_no_delete","publication_events_no_update"}
        require(required<={r[0] for r in db.execute("SELECT name FROM sqlite_schema")},"PUB_DB_SCHEMA")


@contextmanager
def open_publication(directory, *, repository_root):
    """Windows NTFS + protected DACL + exclusive lock, no arbitrary file adoption.

    Caller provides a new or previously identified dedicated operation
    directory, outside repository/originals. Never attach to the analysis DB.
    """
    path=Path(local_path(directory))
    repository=Path(repository_root).resolve(strict=True)
    require(not path.is_relative_to(repository) and not repository.is_relative_to(path),"PUB_LOCATION")
    api=WindowsApi()
    actor=api.actor()
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise WindowsControlError("Execute sem privilégios administrativos.")
    api.check_volume(path.drive)
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            stack.enter_context(api.handle(parent,directory=True))
        if not _exists(path):
            path.mkdir(mode=0o700)
        root=stack.enter_context(api.handle(path,directory=True,security=True,publication_root=True))
        api.require_private(root,actor,protected=True)
        require(path.resolve(strict=True)==path,"PUB_LOCATION")
        # Validate names and security before opening the SQLite journal.
        children=list(path.iterdir())
        require(all(p.name in ALLOWED for p in children),"PUB_UNKNOWN_OBJECT")
        for p in children:
            _private_file(api,p,actor)
        marker=path/"publication.v1"
        if not _exists(marker):
            require(not children,"PUB_UNIDENTIFIED_DIRECTORY")
            with marker.open("xb") as stream:
                stream.write(MARKER)
                stream.flush()
                os.fsync(stream.fileno())
        with api.handle(marker,directory=False,security=True,source=True) as handle:
            api.require_private(handle,actor)
            require(marker.read_bytes()==MARKER,"PUB_MARKER")
        lock=stack.enter_context(api.handle(path/"publication.lock",directory=False,security=True,lock=True))
        api.require_private(lock,actor)
        db_path=path/DB
        require(not _exists(path/(DB+"-journal")) or _exists(db_path),"PUB_ORPHAN_JOURNAL")
        if _exists(db_path):
            with db_path.open("rb") as stream:
                header=stream.read(100)
            require(not header or (len(header)==100 and header[:16]==b"SQLite format 3\x00"
                    and header[18:20]==b"\x01\x01" and int.from_bytes(header[68:72],"big")==APP_ID
                    and int.from_bytes(header[60:64],"big")==1),"PUB_DB_HEADER")
        db=sqlite3.connect(db_path.as_uri()+"?mode="+("rw" if _exists(db_path) else "rwc"),
                           uri=True,isolation_level=None,timeout=1)
        try:
            _private_file(api,db_path,actor)
            _initialize(db)
            store=Publication(path,db,lambda p:_private_file(api,p,actor))
            store.recover()
            yield store
        finally:
            db.close()
