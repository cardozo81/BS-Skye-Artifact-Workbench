"""Explicit Windows local analysis entry, no SQL generation."""
import ctypes
import json
import re
import os
from pathlib import Path
from .operational_workspace import open_analysis_workspace
from .persistence.storage import _open_candidate
from .upload_stage import open_stage
from .windows import WindowsApi, WindowsControlError

APP_VERSION="UNPACKAGED_SOURCE"

def application_version(repository_root):
    """Report the exact staged manifest identity, not a hardcoded old release.

    The manifest is a local version label, not a substitute for pinned staging.
    Source checkouts have no certified package identity.
    """
    path = repository_root / "manifest.json"
    try:
        with path.open("rb") as stream:
            raw = stream.read(1024**2 + 1)
    except FileNotFoundError:
        return APP_VERSION
    if len(raw) > 1024**2:
        raise ValueError("Manifesto de versão inválido.")
    manifest = json.loads(raw)
    if (type(manifest) is not dict
            or manifest.get("kind") != "BS_SKYE_OP1_LOCAL_ANALYSIS"
            or type(manifest.get("commit")) is not str
            or re.fullmatch(r"[0-9a-f]{40}", manifest["commit"]) is None):
        raise ValueError("Manifesto de versão inválido.")
    return manifest["commit"]


def default_workspace():
    value=os.environ.get("LOCALAPPDATA")
    if not value or not Path(value).is_absolute():
        raise WindowsControlError("Informe --workspace com caminho local absoluto.")
    return Path(value)/"BS-Skye-Workbench-Data"


def run(workspace,repository_root,*,verify_only=False,ui="legacy"):
    if ui not in ("legacy","v2"):
        raise ValueError("Interface desconhecida.")
    WindowsApi().actor()
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise WindowsControlError("Execute sem privilégios administrativos.")
    version=application_version(repository_root)
    root=workspace if workspace is not None else default_workspace()
    with open_analysis_workspace(root,repository_root,released=True) as private:
        with open_stage(private) as stage:
            if verify_only:
                # Normal exclusive open, including safe recovery if necessary;
                # no ingestion or disclosure of identifiers/payloads.
                with _open_candidate(private/"catalog-data",repository_root=repository_root,
                                     app_version=version,analysis_limits=True) as ops:
                    db=ops._db
                    counts={table:db.execute("SELECT count(*) FROM "+table).fetchone()[0]
                            for table in ("loads","load_artifacts","definition_lot_revisions","sql_blocks",
                                          "sql_functional_review","retained_sql_sources")}
                    defaults=dict(db.execute("""SELECT coalesce(d.state,'MISSING_RESOLUTION'),count(*)
                        FROM definition_entities e LEFT JOIN attribute_defaults d ON d.node_id=e.node_id
                        JOIN snapshots s ON s.id=e.snapshot_id JOIN catalog_items c ON c.id=s.item_id
                        WHERE e.kind='ProductPolicyAttribute' AND c.state='SUCCEEDED'
                        GROUP BY coalesce(d.state,'MISSING_RESOLUTION')"""))
                    return {"status":"PASS","schema":db.execute("PRAGMA user_version").fetchone()[0],
                            "counts":counts,"default_states":defaults,"generation":"BLOCKED"}
            from .web_local import Session, _serve
            _serve(Session(private,repository_root,stage,operational=True,released=True,app_version=version),{},stage,ui=ui)
