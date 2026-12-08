"""Private workspace; separate synthetic and released analysis identities."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os

from .config import Settings
from .persistence.storage import _exists
from .windows import WindowsApi, WindowsControlError, local_path


MARKER_NAME="analysis-workspace.v1"
MARKER_CONTENT=b"BS_SKYE_LOCAL_ANALYSIS_V1\n"


@contextmanager
def open_analysis_workspace(workspace, repository_root, *, released=False):
    # Validate separation before any mkdir, then pin every ancestor.
    path=Path(local_path(workspace))
    api=WindowsApi()
    actor=api.actor()
    api.check_volume(path.drive)
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            stack.enter_context(api.handle(parent,directory=True))
        if Settings.from_path(path,repository_root=repository_root).data_dir!=path:
            raise WindowsControlError("Use diretório dedicado canônico.")
        if not _exists(path):
            path.mkdir(mode=0o700)
        root=stack.enter_context(api.handle(path,directory=True,security=True))
        api.require_private(root,actor,protected=True)
        if path.resolve(strict=True)!=path:
            raise WindowsControlError("Diretório não canônico.")
        # Never accept a fixture workspace, arbitrary existing files or originals.
        children=list(path.iterdir())
        allowed={"catalog-data","upload-stage"}
        if released:
            allowed.update((MARKER_NAME,"generation-data"))
        if any(item.name not in allowed for item in children):
            raise WindowsControlError("Diretório de análise deve ser dedicado.")
        if released:
            marker=path/MARKER_NAME
            if not _exists(marker):
                # Never silently adopt a previous preview/gate workspace.
                if children:
                    raise WindowsControlError("Diretório existente não identificado como operacional.")
                with marker.open("xb") as stream:
                    stream.write(MARKER_CONTENT)
                    stream.flush()
                    os.fsync(stream.fileno())
            handle=stack.enter_context(api.handle(marker,directory=False,security=True,source=True))
            api.require_private(handle,actor)
            with marker.open("rb") as stream:
                if stream.read(len(MARKER_CONTENT)+1)!=MARKER_CONTENT:
                    raise WindowsControlError("Identidade operacional inválida.")
        for child in children:
            if child.name==MARKER_NAME:
                continue
            with api.handle(child,directory=True,security=True) as handle:
                api.require_private(handle,actor,protected=True)
        yield path
