"""Manifesto fechado de fixtures sintéticas; compartilhado por gates e interface."""
from pathlib import Path
import hashlib
import json
from .windows import local_path

def verify_workspace(workspace: Path, *, repository_root: Path):
    """O gerador sintético cria a lista fechada; não aceitar seleção externa."""
    raw = local_path(workspace)
    if Path(raw).resolve(strict=True) != workspace:
        raise ValueError("Workspace sintético não canônico.")
    if workspace.is_relative_to(repository_root) or repository_root.is_relative_to(workspace):
        raise ValueError("Workspace deve ficar fora do repositório.")
    if workspace.is_symlink() or workspace.is_junction():
        raise ValueError("Workspace inválido.")
    manifest = workspace / "synthetic-manifest.json"
    if manifest.is_symlink() or manifest.is_junction() or manifest.stat().st_size > 16384:
        raise ValueError("Manifesto sintético inválido.")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data.get("kind") not in {"BS_SKYE_O1_SYNTHETIC_V1","BS_SKYE_O2_SYNTHETIC_V1"} or not isinstance(data.get("files"),dict):
        raise ValueError("Workspace sintético inválido.")
    sources = {}
    from .transport import open_local_source
    for name, expected in data["files"].items():
        if name not in {"sample-a.zip","sample-b.zip","sample-invalid.zip","sample-volume.zip","sample-a.sql","sample-b.sql","sample-invalid.sql"}:
            raise ValueError("Nome de fixture inválido.")
        path = workspace / name
        with open_local_source(path) as stream:
            digest = hashlib.file_digest(stream,"sha256").hexdigest()
        if digest != expected:
            raise ValueError("Fixture alterada.")
        sources[str(path).casefold()] = path
    if not sources:
        raise ValueError("Workspace sem fixtures.")
    return sources
