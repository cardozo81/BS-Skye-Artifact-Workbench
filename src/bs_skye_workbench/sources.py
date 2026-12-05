"""Internal source descriptors. Browser names are metadata, never write paths."""
from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True, slots=True)
class Source:
    path: Path
    name: str
    expected_sha256: str | None = None
    expected_size: int | None = None

    @property
    def browser(self):
        return self.expected_sha256 is not None

    @property
    def kind(self):
        return "BROWSER_UPLOAD" if self.browser else "LOCAL_PATH"

    @property
    def original_path(self):
        return None if self.browser else str(self.path)

    def matches(self, digest, size):
        return not self.browser or (digest==self.expected_sha256 and size==self.expected_size)


def normalize_source(value, suffix):
    if isinstance(value,Source):
        item=value
    else:
        path=Path(value)
        item=Source(path,path.name)
    if not item.path.is_absolute() or item.path.suffix.lower()!=suffix or not item.name.lower().endswith(suffix):
        raise ValueError("Selecione arquivo válido por caminho absoluto.")
    if not item.name or len(item.name)>255 or any(c in item.name for c in "/\\:\x00"):
        raise ValueError("Nome de origem inválido.")
    if item.browser:
        if (re.fullmatch(r"[0-9a-f]{64}",item.expected_sha256) is None or
            type(item.expected_size) is not int or item.expected_size<=0):
            raise ValueError("Transferência sem integridade confirmada.")
    elif item.expected_size is not None or item.name!=item.path.name:
        raise ValueError("Origem local inválida.")
    return item
