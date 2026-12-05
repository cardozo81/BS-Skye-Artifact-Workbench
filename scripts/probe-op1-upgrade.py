"""Focused synthetic upgrade probe: approved v7 writer, new released entry."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile


def require(ok,code):
    if not ok:
        raise RuntimeError(code)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def verify(exe,workspace):
    result=subprocess.run([str(exe),"-B","-m","bs_skye_workbench","workbench-analysis",
                           "--workspace",str(workspace),"--verify-only"],capture_output=True,check=True)
    return json.loads(result.stdout)


def main():
    baseline,package,base=(Path(x).resolve(strict=True) for x in sys.argv[1:])
    exe=package/"runtime"/"python.exe"
    workspace=base/"upgrade-data"
    require(not workspace.exists(),"UPGRADE_NEW_WORKSPACE")
    empty=verify(exe,workspace)
    require(empty["status"]=="PASS" and empty["schema"]==7 and not any(empty["counts"].values()),"UPGRADE_INIT")
    sys.path.insert(0,str(baseline/"src"))
    import bs_skye_workbench
    require(Path(bs_skye_workbench.__file__).resolve().is_relative_to(baseline),"UPGRADE_BASELINE_IMPORT")
    from bs_skye_workbench.gate_o1 import PRODUCT,ROOT,ATTRIBUTE
    from bs_skye_workbench.gate_o2 import observed_statement
    from bs_skye_workbench.correlation import CorrelationService
    from bs_skye_workbench.lots import LotService
    from bs_skye_workbench.domain.contracts import Environment,LoadContext,LoadMode
    from bs_skye_workbench.persistence.storage import _open_candidate
    source=base/"synthetic-inputs"
    source.mkdir(mode=0o700)
    z,s=source/"definition.zip",source/"migration.sql"
    with zipfile.ZipFile(z,"x") as archive:
        archive.writestr("Product.xml",PRODUCT)
        archive.writestr("Editor/History.log","<History/>")
        archive.writestr("Editor/Comments.xml","<Comments/>")
    s.write_bytes(observed_statement(ROOT,ATTRIBUTE,"'%(synthetic)'").encode("ascii"))
    originals={p:digest(p) for p in (z,s)}
    with _open_candidate(workspace/"catalog-data",repository_root=baseline,app_version="approved-OP1",
                         analysis_limits=True) as ops:
        service=CorrelationService(ops)
        result=service.ingest(LoadContext(LoadMode.CORRELATION,Environment.DEV,Environment.UAT),[z],[s])
        require((result.succeeded,result.failed)==(2,0),"UPGRADE_SEED")
        require(service.summary(result.load_id)["generation"]=="BLOCKED","UPGRADE_SEED_GENERATION")
        artifact=ops._db.execute("SELECT id FROM load_artifacts WHERE kind='DEFINITION_ZIP'").fetchone()[0]
        lots=LotService(ops)
        lots.save_filter("Synthetic filter",{"origin":"DEV"})
        rev=lots.create("Synthetic lot","","DEV",[artifact])
        lots.confirm(rev)
        review=service.ingest_lot(rev,Environment.PRD,[s])
        require(review.succeeded==1,"UPGRADE_SEED_LOT")
    db=workspace/"catalog-data"/"workbench.sqlite3"
    def logical_hash():
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as conn:
            h=hashlib.sha256()
            for line in conn.iterdump():
                h.update(line.encode("utf-8")+b"\n")
            return h.hexdigest()
    before=logical_hash()
    reopened=verify(exe,workspace)
    require(reopened["status"]=="PASS" and reopened["schema"]==7 and reopened["generation"]=="BLOCKED","UPGRADE_REOPEN")
    require(reopened["counts"]=={"loads":2,"load_artifacts":3,"definition_lot_revisions":1,"sql_blocks":2,
                                "sql_functional_review":2,"retained_sql_sources":1},"UPGRADE_COUNTS")
    require(logical_hash()==before,"UPGRADE_DATA_CHANGED")
    require(verify(exe,workspace)==reopened and logical_hash()==before,"UPGRADE_REPEAT")
    require(all(digest(p)==h for p,h in originals.items()),"UPGRADE_ORIGINALS")
    require(not list(workspace.rglob("*.sql")),"UPGRADE_OUTPUT")
    # A synthetic/unmarked or foreign workspace must never be silently adopted.
    unmarked=base/"unmarked"
    unmarked.mkdir(mode=0o700)
    (unmarked/"catalog-data").mkdir(mode=0o700)
    for invalid in (unmarked,source,package):
        result=subprocess.run([str(exe),"-B","-m","bs_skye_workbench","workbench-analysis",
                              "--workspace",str(invalid),"--verify-only"],capture_output=True)
        require(result.returncode==2,"UPGRADE_INVALID_WORKSPACE")
    require(not (unmarked/"analysis-workspace.v1").exists(),"UPGRADE_MARKER")
    print(json.dumps({"status":"PASS","baseline_v7_preserved":True,"logical_database_unchanged":True,
                      "reopen":reopened,"workspace_separation":"PASS","originals":"PASS"},ensure_ascii=True))


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        code=str(exc)
        print("OP1_RELEASE_PROBE_FAILED",code if code.startswith("UPGRADE_") and code.isascii() else type(exc).__name__)
        raise SystemExit(2) from None
