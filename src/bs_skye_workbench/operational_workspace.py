"""Private workspace for OP1; internal candidate until Windows acceptance."""
from contextlib import contextmanager, ExitStack
from pathlib import Path

from .config import Settings
from .persistence.storage import _exists
from .windows import WindowsApi, WindowsControlError, local_path


@contextmanager
def open_analysis_workspace(workspace, repository_root):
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
        if any(item.name not in {"catalog-data","upload-stage"} for item in path.iterdir()):
            raise WindowsControlError("Diretório de análise deve ser dedicado.")
        for child in path.iterdir():
            with api.handle(child,directory=True,security=True) as handle:
                api.require_private(handle,actor,protected=True)
        yield path
