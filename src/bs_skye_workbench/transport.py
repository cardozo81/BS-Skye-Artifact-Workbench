"""Transporte nativo Windows somente leitura; não usa nomes de membros como caminhos."""
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .windows import WindowsApi, WindowsControlError, local_path


@contextmanager
def open_local_source(value: Path):
    raw = local_path(value)
    api = WindowsApi()
    api.check_volume(raw.drive)
    path = Path(raw)
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            stack.enter_context(api.handle(parent, directory=True))
        stack.enter_context(api.handle(path, directory=False, source=True))
        if path.resolve(strict=True) != path:
            raise WindowsControlError("Caminho de origem não canônico.")
        with path.open("rb") as stream:
            yield stream
