"""Gate macro O2: somente dados integralmente sintéticos, sem execução SQL."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
from time import perf_counter

from .correlation import CorrelationService
from .domain.contracts import Environment, LoadContext, LoadMode
from .gate_o1 import generate, ROOT, ATTRIBUTE, BRICK, require, _peak_working_set
import zipfile
from .persistence.storage import _open_candidate
from .preview import verify_workspace
from .reporting import report_rows
from .windows import WindowsApi


def statement(root,attribute,value="''"):
    return (f"/* -- Add attribute synthetic */\r\n"
            f"INSERT INTO synthetic_target (attribute_uuid, value_field, definition_uuid) "
            f"SELECT '{attribute}', {value}, '{root}' FROM DUAL "
            f"WHERE NOT EXISTS (SELECT 1 FROM synthetic_target);\r\n")


def observed_statement(root,attribute,value="''",*,brick=BRICK,header_text="A",header_brick="B",sql_text="A"):
    # Synthetic names, not schema names from an actual export.
    return (f"/* -- Add attribute '{header_text}' on brick '{header_brick}'\r\n"
            "INSERT INTO synthetic_target (uuid,text_id,parent_uuid,definition_uuid,root_uuid,value_field,flag)\r\n"
            f"SELECT uuid_to_bin(uuid()), '{sql_text}', b.uuid, uuid_to_bin('{attribute}'), r.uuid, {value}, 0\r\n"
            "FROM synthetic_root r INNER JOIN synthetic_brick b ON r.uuid=b.root_uuid\r\n"
            f"WHERE b.definition_uuid=uuid_to_bin('{brick}') AND r.definition_uuid=uuid_to_bin('{root}')\r\n"
            f"AND NOT EXISTS (SELECT x.definition_uuid FROM synthetic_target x WHERE x.root_uuid=r.uuid AND x.text_id='{sql_text}' AND x.definition_uuid=uuid_to_bin('{attribute}'));\r\n*/\r\n")


def run(workspace,repository_root):
    started=perf_counter()
    workspace=Path(workspace)
    hashes=generate(workspace,repository_root,observed_product=True)
    api=WindowsApi()
    actor=api.actor()
    with ExitStack() as stack:
        for parent in reversed(workspace.parents):
            stack.enter_context(api.handle(parent,directory=True))
        root=stack.enter_context(api.handle(workspace,directory=True,security=True))
        api.require_private(root,actor,protected=True)
        # One positive-looking pair is only an observed synthetic match; no semantic confirmation.
        scripts={
            "sample-a.sql":observed_statement(ROOT,ATTRIBUTE).encode("ascii"),
            "sample-b.sql":(observed_statement(ROOT,"44444444-4444-4444-4444-444444444444","'filled'")+
                            observed_statement("55555555-5555-5555-5555-555555555555",ATTRIBUTE)).encode("ascii"),
            "sample-invalid.sql":observed_statement(ROOT,ATTRIBUTE).replace("INNER JOIN","LEFT JOIN").encode("ascii"),
        }
        for name,raw in scripts.items():
            with (workspace/name).open("xb") as stream:
                stream.write(raw)
            hashes[name]=hashlib.sha256(raw).hexdigest()
        (workspace/"synthetic-manifest.json").write_text(json.dumps({"kind":"BS_SKYE_O2_SYNTHETIC_V1","files":hashes}),encoding="utf-8")
    require(len(verify_workspace(workspace,repository_root=repository_root))==7,"O2_FIXTURES")
    with zipfile.ZipFile(workspace/"sample-volume.zip") as z:
        volume=z.getinfo("Editor/History.log").file_size
    require(volume>200*1024**2,"O2_VOLUME")
    data=workspace/"catalog-data"
    with _open_candidate(data,repository_root=repository_root,app_version="O2-macro") as ops:
        svc=CorrelationService(ops)
        result=svc.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),
                         [workspace/"sample-volume.zip",workspace/"sample-invalid.zip"],
                         [workspace/n for n in scripts])
        summary=svc.summary(result.load_id)
        require((result.succeeded,result.failed,result.cancelled)==(4,1,0),"O2_BATCH")
        require(summary["definitions"]=={"FAILED":1,"SUCCEEDED":1},"O2_DEFINITIONS")
        require(summary["sql"]=={"INDETERMINATE":2,"UNSUPPORTED":1},"O2_SCRIPTS")
        require(summary["blocks"]==3 and summary["observed_pairs"]==3,"O2_BLOCKS")
        require(summary["coverage"]=="INDETERMINATE" and summary["confirmed_candidates"]==0 and summary["generation"]=="BLOCKED","O2_FALSE_ELIGIBILITY")
        states={row[4] for row in svc.sql_coverage(result.load_id)}
        require(states=={"PAIR_OBSERVED_UNCONFIRMED","ATTRIBUTE_NOT_OBSERVED","ROOT_NOT_OBSERVED"},"O2_COVERAGE")
        require(len(svc.definition_coverage(result.load_id))==1,"O2_REVERSE")
        require(summary["observed_shape_reviews"]=={"STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":1,"ATTRIBUTE_MISSING_OR_AMBIGUOUS":1,"DEFINITION_NOT_OBSERVED":1},"O2_OBSERVED_REVIEW")
        require(len(svc.root_coverage(result.load_id))==1,"O2_ROOTS")
        require(ops._db.execute("SELECT count(*) FROM xml_nodes WHERE section='HISTORY' AND name='Entry'").fetchone()[0]>50000,"O2_HISTORY_VOLUME")
        require(ops._db.execute("SELECT count(*) FROM xml_nodes WHERE section='COMMENTS' AND name='Comment'").fetchone()==(1,),"O2_COMMENTS")
        require(not ops._db.execute("PRAGMA foreign_key_check").fetchone(),"O2_FOREIGN_KEYS")
        require(ops._db.execute("PRAGMA quick_check").fetchone()==("ok",),"O2_INTEGRITY")
        rows=report_rows(summary)
        require(rows[-1][0]=="Geração .sql" and "BLOQUEADA" in rows[-1][1],"O2_REPORT")
        # Verify span and bytes on original SQL (no writes).
        item=svc.scripts(result.load_id)[0][0]
        block=svc.blocks(item)[0][0]
        detail=svc.block_detail(block)[0]
        require(scripts["sample-a.sql"][detail[7]:detail[8]]==b"''","O2_VALUE_SPAN")
    with _open_candidate(data,repository_root=repository_root,app_version="O2-macro") as ops:
        svc=CorrelationService(ops)
        require(svc.summary(result.load_id)==summary,"O2_REOPEN")
        require(len(svc.scripts(result.load_id))==3,"O2_HISTORY")
    require(len(verify_workspace(workspace,repository_root=repository_root))==7,"O2_ORIGINALS")
    require({p.name for p in workspace.glob("*.sql")}==set(scripts),"O2_OUTPUT_UNEXPECTED")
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
    return {"status":"PASS","coverage":summary["coverage"],"generation":summary["generation"],
            "definitions":summary["definitions"],"sql":summary["sql"],"blocks":summary["blocks"],
            "observed_pairs":summary["observed_pairs"],"confirmed_candidates":0,
            "observed_shape_reviews":summary["observed_shape_reviews"],"volume_bytes":volume,
            "seconds":round(perf_counter()-started,2),"peak_working_set_bytes":_peak_working_set(),
            "database_directory_bytes":sum(p.stat().st_size for p in data.iterdir() if p.is_file()),
            "tcl":tcl,"manual_ui":"PENDING"}
