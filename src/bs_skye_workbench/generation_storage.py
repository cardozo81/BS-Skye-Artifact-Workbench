"""Private operation registry in the released workspace. No arbitrary paths."""
from contextlib import contextmanager, ExitStack
import os
import ctypes
from pathlib import Path
import re

from .generation_bundle import require
from .generation_plan import canonical
from .local_qualification import MAX_EVIDENCE
from .publication import open_publication
from .persistence.storage import _exists, _private_file
from .windows import WindowsApi, local_path
from .config import Settings

ROOT_NAME = "generation-data"
MARKER = "generation-root.v1"
MARKER_BYTES = b"BS_SKYE_GENERATION_ROOT_V1\n"
REQUEST = "request.json"
JOURNAL = "journal"
MAX_RECORD = MAX_EVIDENCE + 32768


def valid_operation(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{32}",value) is not None


def _write_new(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def open_operation(workspace, repository_root, operation, *, create=False):
    require(valid_operation(operation), "GEN_OPERATION_ID")
    root = Path(local_path(Path(workspace)/ROOT_NAME))
    require(Settings.from_path(root,repository_root=repository_root).data_dir == root,"GEN_LOCATION")
    api = WindowsApi()
    if ctypes.windll.shell32.IsUserAnAdmin():
        from .windows import WindowsControlError
        raise WindowsControlError("Execute sem privilégios administrativos.")
    actor = api.actor()
    api.check_volume(root.drive)
    with ExitStack() as stack:
        for parent in reversed(root.parents):
            stack.enter_context(api.handle(parent,directory=True))
        if not _exists(root):
            require(create,"GEN_OPERATION_MISSING")
            root.mkdir(mode=0o700)
        handle = stack.enter_context(api.handle(root,directory=True,security=True))
        api.require_private(handle,actor,protected=True)
        require(root.resolve(strict=True) == root,"GEN_LOCATION")
        marker = root/MARKER
        if not _exists(marker):
            require(create and not list(root.iterdir()),"GEN_ROOT_UNIDENTIFIED")
            _write_new(marker,MARKER_BYTES)
        with api.handle(marker,directory=False,security=True,source=True) as h:
            api.require_private(h,actor)
            with marker.open("rb") as stream:
                require(stream.read(len(MARKER_BYTES)+1) == MARKER_BYTES,"GEN_ROOT_MARKER")
        directory = root/("operation-"+operation)
        if create:
            require(not _exists(directory),"GEN_OPERATION_EXISTS")
            directory.mkdir(mode=0o700)
        else:
            require(_exists(directory),"GEN_OPERATION_MISSING")
        op_handle = stack.enter_context(api.handle(directory,directory=True,security=True))
        api.require_private(op_handle,actor,protected=True)
        require(directory.resolve(strict=True) == directory,"GEN_LOCATION")
        require(all(p.name in (REQUEST,JOURNAL) for p in directory.iterdir()),"GEN_UNKNOWN_OBJECT")
        if create:
            require(not list(directory.iterdir()),"GEN_OPERATION_EXISTS")
        else:
            require(_exists(directory/REQUEST) and _exists(directory/JOURNAL)
                    and _exists(directory/JOURNAL/"publication.v1") and
                    _exists(directory/JOURNAL/"publication.sqlite3") and
                    _exists(directory/JOURNAL/"publication.lock"),"GEN_OPERATION_INCOMPLETE")
        yield directory, api, actor


def write_record(directory, api, actor, record):
    raw = canonical(record)
    require(len(raw) <= MAX_RECORD,"GEN_RECORD_LIMIT")
    path = directory/REQUEST
    _write_new(path,raw)
    _private_file(api,path,actor)


def read_record(directory, api, actor):
    path = directory/REQUEST
    with api.handle(path,directory=False,security=True,source=True) as h:
        api.require_private(h,actor)
        with path.open("rb") as stream:
            raw = stream.read(MAX_RECORD+1)
    require(0 < len(raw) <= MAX_RECORD,"GEN_RECORD_LIMIT")
    return raw
