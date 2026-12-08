from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    DATABASE_NAME: ClassVar[str] = "workbench.sqlite3"
    LOCK_NAME: ClassVar[str] = "workbench.lock"
    LOG_NAME: ClassVar[str] = "technical.log"
    BUSY_TIMEOUT_SECONDS: ClassVar[float] = 5.0
    LOG_MAX_BYTES: ClassVar[int] = 1024 * 1024

    @classmethod
    def from_path(cls, data_dir: Path, *, repository_root: Path) -> "Settings":
        if not data_dir.is_absolute() or not repository_root.is_absolute():
            raise ValueError("Informe um caminho absoluto para os dados.")
        resolved = data_dir.resolve()
        root = repository_root.resolve(strict=True)
        if resolved.is_relative_to(root) or root.is_relative_to(resolved):
            raise ValueError("Selecione um diretório de dados separado do repositório.")
        if any(parent.exists() and not parent.is_dir() for parent in (resolved, *resolved.parents)):
            raise ValueError("O caminho de dados deve ser um diretório.")
        return cls(data_dir=resolved)


@dataclass(frozen=True, slots=True)
class IngestLimits:
    max_files: int = 64
    max_archive_bytes: int = 512 * 1024**2
    max_batch_bytes: int = 2 * 1024**3
    max_members: int = 128
    max_directory_bytes: int = 4 * 1024**2
    max_member_bytes: int = 512 * 1024**2
    max_expanded_bytes: int = 1024**3
    max_batch_expanded_bytes: int = 4 * 1024**3
    max_ratio: int = 1000
    max_depth: int = 128
    max_nodes: int = 8_000_000
    max_attributes: int = 128
    max_token_bytes: int = 1024**2
    # Historical name: decoded character budget; pending raw bytes are separately bounded.
    MAX_HISTORY_TOKEN_CHARS: ClassVar[int] = 4 * 1024**2
    max_history_token_bytes: int = MAX_HISTORY_TOKEN_CHARS
    chunk_bytes: int = 64 * 1024

    def __post_init__(self):
        from dataclasses import fields
        if any(type(getattr(self, f.name)) is not int or getattr(self, f.name) <= 0 for f in fields(self)):
            raise ValueError("Limites de ingestão devem ser inteiros positivos.")
        if (self.chunk_bytes > 1024**2 or self.max_token_bytes > 16 * 1024**2
                or self.max_history_token_bytes > self.MAX_HISTORY_TOKEN_CHARS):
            raise ValueError("Limite de memória de leitura excedido.")
