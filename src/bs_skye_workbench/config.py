from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path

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
