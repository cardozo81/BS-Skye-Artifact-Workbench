"""Gate macro O1: somente fixtures sintéticas, geradas localmente."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import shutil
import sqlite3
from time import perf_counter
import zipfile

from .catalog import CatalogService
from .domain.contracts import Environment, LoadContext, LoadMode
from .persistence.storage import _open_candidate
from .preview import verify_workspace
from .windows import WindowsApi, local_path

ROOT="11111111-1111-1111-1111-111111111111"
ATTRIBUTE="22222222-2222-2222-2222-222222222222"
VALUE="33333333-3333-3333-3333-333333333333"
PREFIX=(f"<Definition><UUID>{ROOT}</UUID><ProductPolicyAttribute><UUID>{ATTRIBUTE}</UUID>"
        f"<DefinitionValueRelation><DefinitionValueUUID>{VALUE}</DefinitionValueUUID></DefinitionValueRelation>"
        "<Unknown>synthetic</Unknown></ProductPolicyAttribute>"
        f"<ProductValue><UUID>{VALUE}</UUID><Value> 0 false &amp; ' </Value></ProductValue>").encode()
SUFFIX=b"</Definition>"
BRICK="66666666-6666-4666-8666-666666666666"
PRODUCT=(f"<Product modelType='generic'><UUID>{ROOT}</UUID><ProductBrick name='B'><UUID>{BRICK}</UUID>"
         f"<ProductPolicyAttribute name='A'><UUID>{ATTRIBUTE}</UUID><DefinitionValueRelation><DefinitionValueUUID>{VALUE}</DefinitionValueUUID></DefinitionValueRelation></ProductPolicyAttribute></ProductBrick>"
         f"<ProductValue><UUID>{VALUE}</UUID><Value> 0 false &amp; ' </Value></ProductValue></Product>").encode()
VOLUME_TARGET=205*1024**2


def require(value,code):
    if not value:
        raise RuntimeError(code)


def generate(workspace,repository_root,*,observed_product=False):
    raw=local_path(workspace)
    api=WindowsApi()
    actor=api.actor()
    api.check_volume(raw.drive)
    workspace=Path(raw)
    require(not workspace.exists() and workspace.parent.resolve(strict=True)==workspace.parent,"WORKSPACE_INVALID")
    require(not workspace.is_relative_to(repository_root) and not repository_root.is_relative_to(workspace),"WORKSPACE_REPOSITORY")
    require(shutil.disk_usage(workspace.parent).free >= 2*1024**3,"DISK_SPACE_2_GIB_REQUIRED")
    with ExitStack() as stack:
        for parent in reversed(workspace.parents):
            stack.enter_context(api.handle(parent,directory=True))
        workspace.mkdir(mode=0o700)
        root=stack.enter_context(api.handle(workspace,directory=True,security=True))
        api.require_private(root,actor,protected=True)
        small=PREFIX+b"<History><Entry>synthetic</Entry></History><Comments><Comment Uuid='synthetic'><Content>comment</Content></Comment></Comments>"+SUFFIX
        for name,data in (("sample-a.zip",small),("sample-b.zip",small.replace(b"synthetic",b"synthetic-b")),
                          ("sample-invalid.zip",b"<broken>")):
            with zipfile.ZipFile(workspace/name,"w",compression=zipfile.ZIP_DEFLATED) as archive:
                if observed_product and name!="sample-invalid.zip":
                    archive.writestr("arbitrary.xml",PRODUCT)
                    archive.writestr("Editor/History.log",b"<History><Entry Op='synthetic'/></History>")
                    archive.writestr("Editor/Comments.xml",f"<Comments><Comment Uuid='{ATTRIBUTE}'><Content>{name}</Content></Comment></Comments>")
                else:
                    archive.writestr("definition.xml",data)
        with zipfile.ZipFile(workspace/"sample-volume.zip","w",compression=zipfile.ZIP_STORED) as archive:
            if observed_product:
                archive.writestr("arbitrary.xml",PRODUCT)
                archive.writestr("Editor/Comments.xml",f"<Comments><Comment Uuid='{ATTRIBUTE}'><Content>synthetic</Content></Comment></Comments>")
            with archive.open("Editor/History.log" if observed_product else "definition.xml","w") as stream:
                stream.write(b"<History>" if observed_product else PREFIX+b"<History>")
                entry=b"<Entry><Description>"+b"x"*4096+b"</Description></Entry>"
                for i in range(VOLUME_TARGET//len(entry)+1):
                    stream.write(entry)
                stream.write(b"</History>"+(b"" if observed_product else SUFFIX))
        hashes={}
        for path in sorted(workspace.glob("*.zip")):
            with path.open("rb") as stream:
                hashes[path.name]=hashlib.file_digest(stream,"sha256").hexdigest()
        (workspace/"synthetic-manifest.json").write_text(json.dumps({"kind":"BS_SKYE_O1_SYNTHETIC_V1","files":hashes}),encoding="utf-8")
    return hashes


def _peak_working_set():
    import ctypes as C
    from ctypes import wintypes as W

    class Counters(C.Structure):
        _fields_=[("cb",W.DWORD),("PageFaultCount",W.DWORD)]+[(name,C.c_size_t) for name in
                  ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage",
                   "QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    kernel=C.WinDLL("kernel32",use_last_error=True)
    kernel.GetCurrentProcess.restype=W.HANDLE
    fn=C.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
    fn.argtypes=[W.HANDLE,C.POINTER(Counters),W.DWORD]
    fn.restype=W.BOOL
    info=Counters()
    info.cb=C.sizeof(info)
    require(fn(kernel.GetCurrentProcess(),C.byref(info),info.cb),"MEMORY_METRICS_UNAVAILABLE")
    return info.PeakWorkingSetSize


def run(workspace,repository_root):
    started=perf_counter()
    hashes=generate(workspace,repository_root)
    allowed=verify_workspace(workspace,repository_root=repository_root)
    paths=[workspace/name for name in ("sample-a.zip","sample-invalid.zip","sample-b.zip","sample-volume.zip")]
    require(len(allowed)==4,"FIXTURES_MISSING")
    with zipfile.ZipFile(paths[-1]) as z:
        volume=z.getinfo("definition.xml").file_size
    require(volume>200*1024**2,"VOLUME_INSUFFICIENT")
    data=workspace/"catalog-data"
    with _open_candidate(data,repository_root=repository_root,app_version="O1-macro") as ops:
        catalog=CatalogService(ops)
        result=catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.DEV),paths)
        require((result.total,result.succeeded,result.failed,result.cancelled)==(4,3,1,0),"BATCH_RESULT")
        db=ops._db
        require(db.execute("SELECT count(*) FROM snapshots").fetchone()==(3,),"SNAPSHOTS")
        require(db.execute("SELECT count(*) FROM xml_nodes WHERE section='HISTORY' AND name='Entry'").fetchone()[0]>50000,"HISTORY_VOLUME")
        require(db.execute("SELECT count(*) FROM attribute_defaults WHERE state='PRESENT'").fetchone()==(3,),"DEFAULTS")
        require(db.execute("SELECT state FROM executions WHERE load_id=?",(result.load_id,)).fetchone()==("FAILED",),"PARTIAL_FALSE_SUCCESS")
        require(not db.execute("PRAGMA foreign_key_check").fetchone(),"FOREIGN_KEYS")
        require(db.execute("PRAGMA quick_check").fetchone()==("ok",),"SQLITE_INTEGRITY")
        require(len(catalog.loads(limit=1))==1,"PAGINATION")
    with _open_candidate(data,repository_root=repository_root,app_version="O1-macro") as ops:
        catalog=CatalogService(ops)
        require(len(catalog.items(result.load_id))==4,"REOPEN")
        other=catalog.ingest(LoadContext(LoadMode.CATALOG,Environment.UAT),[paths[0]])
        require(other.succeeded==1,"SECOND_LOAD")
        require(ops._db.execute("SELECT count(*) FROM artifact_contents").fetchone()==(3,),"DEDUP")
        require(ops._db.execute("SELECT count(*) FROM load_artifacts").fetchone()==(4,),"OCCURRENCES")
    for name,digest in hashes.items():
        with (workspace/name).open("rb") as stream:
            require(hashlib.file_digest(stream,"sha256").hexdigest()==digest,"ORIGINAL_CHANGED")
    import tkinter as tk
    from tkinter import ttk
    root=tk.Tk()
    try:
        root.withdraw()
        ttk.Treeview(root)
        root.update_idletasks()
        tcl=str(root.tk.call("info","patchlevel"))
    finally:
        root.destroy()
    return {"status":"PASS","volume_bytes":volume,"items":4,"succeeded":3,"failed_as_expected":1,
            "dedup_contents":3,"occurrences":4,"sqlite":sqlite3.sqlite_version,"tcl":tcl,
            "seconds":round(perf_counter()-started,2),"peak_working_set_bytes":_peak_working_set(),
            "database_directory_bytes":sum(p.stat().st_size for p in data.iterdir() if p.is_file()),
            "manual_ui":"PENDING"}
