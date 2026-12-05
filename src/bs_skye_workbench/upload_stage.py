"""Private bounded upload staging; Windows authorization is acquired by open_stage."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os
import hashlib
import re
import shutil
from uuid import uuid4

from .config import IngestLimits
from .persistence.storage import _exists, _private_file
from .sources import Source
from .windows import WindowsApi, WindowsControlError, local_path

_INTERNAL = re.compile(r"[0-9a-f]{32}\.(?:zip|sql)")
RESERVE_BYTES = 256*1024**2


class StageError(ValueError):
    pass


class StageStore:
    """Owned by the local HTTP session; detach transfers file ownership to the worker."""
    def __init__(self, root, *, verify=lambda path:None, free=lambda path:shutil.disk_usage(path).free):
        self.root=Path(root)
        self.verify=verify
        self.free=free
        self.entries={}
        self.broken=False
        self.limits=IngestLimits()

    def budget(self, name, size):
        if self.broken:
            raise StageError("Reabra a sessão para recuperar a área de transferência.")
        entries=[s for n,s in self.entries.items() if n!=name]
        if len(entries)>=self.limits.max_files or sum(s.expected_size for s in entries)+size>self.limits.max_batch_bytes:
            raise StageError("Limite de quantidade ou tamanho total excedido.")
        if self.free(self.root)<size+RESERVE_BYTES:
            raise StageError("Espaço local insuficiente para a transferência.")

    def path(self, name):
        suffix=Path(name).suffix.lower()
        if suffix not in (".zip",".sql"):
            raise StageError("Tipo de arquivo inválido.")
        return self.root/(uuid4().hex+suffix)

    def _delete(self,path):
        if path.parent!=self.root or _INTERNAL.fullmatch(path.name) is None:
            raise StageError("Arquivo temporário fora da área autorizada.")
        try:
            if _exists(path):
                self.verify(path)
                path.unlink()
        except (OSError,WindowsControlError):
            self.broken=True
            raise

    def remove(self,name):
        item=self.entries.get(name)
        if item is not None:
            self._delete(item.path)
            del self.entries[name]

    def reset(self):
        for name in list(self.entries):
            self.remove(name)

    def recover(self):
        files=[p for p in self.root.iterdir() if p.name!="stage.lock"]
        for p in files:
            if _INTERNAL.fullmatch(p.name) is None:
                raise WindowsControlError("Objeto estranho na área de transferência.")
            self.verify(p)
        for p in files:
            self._delete(p)

    @contextmanager
    def writer(self,name,size,digest,*,key=None):
        key=name if key is None else key
        self.remove(key)
        self.budget(key,size)
        path=self.path(name)
        created=False
        try:
            with path.open("xb") as stream:
                created=True
                yield stream
                stream.flush()
                os.fsync(stream.fileno())
            self.verify(path)
            if path.stat().st_size!=size:
                raise StageError("Tamanho temporário divergente.")
            if digest is None:
                with path.open("rb") as received:
                    digest=hashlib.file_digest(received,"sha256").hexdigest()
            self.entries[key]=Source(path,name,digest,size)
        except BaseException:
            if created:
                self._delete(path)
            raise

    def select(self,names):
        if self.broken:
            raise StageError("Reabra a sessão para recuperar a área de transferência.")
        if len(set(names))!=len(names) or set(names)!=set(self.entries):
            raise StageError("Seleção não corresponde aos arquivos transferidos.")
        return {n:self.entries[n] for n in names}

    def detach(self):
        self.entries.clear()

    def release(self,sources):
        error=None
        for item in sources.values():
            try:
                self._delete(item.path)
            except (OSError,StageError,WindowsControlError) as exc:
                error=exc
        if error is not None:
            self.broken=True
            raise error


@contextmanager
def open_stage(workspace):
    """Exclusive staging area, separate from DB and fixture originals."""
    path=Path(local_path(workspace))/"upload-stage"
    api=WindowsApi()
    actor=api.actor()
    api.check_volume(path.drive)
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            handle=stack.enter_context(api.handle(parent,directory=True,security=parent==workspace))
            if parent==workspace:
                api.require_private(handle,actor,protected=True)
        if not _exists(path):
            path.mkdir(mode=0o700)
        root=stack.enter_context(api.handle(path,directory=True,security=True))
        api.require_private(root,actor,protected=True)
        if path.resolve(strict=True)!=path:
            raise WindowsControlError("Área de transferência não canônica.")
        lock=stack.enter_context(api.handle(path/"stage.lock",directory=False,security=True,lock=True))
        api.require_private(lock,actor)
        store=StageStore(path,verify=lambda p:_private_file(api,p,actor))
        store.recover()
        try:
            yield store
        finally:
            store.reset()
