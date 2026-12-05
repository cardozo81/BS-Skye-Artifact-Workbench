"""Synthetic Windows HTTP benchmark: same four inputs for baseline/candidate, 40+ for scale."""
import argparse
import base64
import hashlib
import http.client
import json
from pathlib import Path
import random
import shutil
from threading import Thread
import time
from uuid import UUID
import zipfile

from bs_skye_workbench.gate_o1 import PRODUCT, ROOT, require, _peak_working_set
from bs_skye_workbench.operational_workspace import open_analysis_workspace
from bs_skye_workbench.persistence.storage import _open_candidate
from bs_skye_workbench.upload_stage import open_stage
from bs_skye_workbench.web_local import LocalServer, Session


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def generate(inputs):
    require(not inputs.exists(),"PERF_NEW_INPUT_DIRECTORY")
    require(shutil.disk_usage(inputs.parent).free>=8*1024**3,"PERF_DISK_8_GIB")
    inputs.mkdir(mode=0o700)
    rng=random.Random(20261205)
    for index in range(40):
        product=PRODUCT.replace(ROOT.encode(),str(UUID(int=100+index)).encode())
        with zipfile.ZipFile(inputs/f"synthetic-{index:02d}.zip","x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            archive.writestr("Product.xml",product)
            with archive.open("Editor/History.log","w") as out:
                out.write(b"<History>")
                for start in range(0,20000,100):
                    out.write(b"".join(b"<Entry><Description>"+base64.b64encode(rng.randbytes(512))+
                        b"</Description></Entry>" for _ in range(start,start+100)))
                out.write(b"</History>")
            archive.writestr("Editor/Comments.xml",b"<Comments><Comment Uuid='synthetic'><Content>synthetic</Content></Comment></Comments>")
    with zipfile.ZipFile(inputs/"probe-unmarked.zip","x",compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Product.xml",PRODUCT)
    shutil.copyfile(inputs/"probe-unmarked.zip",inputs/"probe-marked.zip")
    Path(str(inputs/"probe-marked.zip")+":Zone.Identifier").write_bytes(b"[ZoneTransfer]\r\nZoneId=3\r\n")
    (inputs/"invalid.zip").write_bytes(b"invalid synthetic ZIP")
    size=sum(p.stat().st_size for p in inputs.glob("synthetic-*.zip"))
    require(size>300*1024**2,"PERF_COMPRESSED_VOLUME")
    print(json.dumps({"fixture_count":40,"compressed_bytes":size,"zone_probe":"CREATED"},sort_keys=True),flush=True)


def run(inputs,workspace,repo,count):
    paths=sorted(inputs.glob("synthetic-*.zip"))[:count]
    require(len(paths)==count,"PERF_FIXTURES_MISSING")
    if count==40:
        paths.insert(20,inputs/"invalid.zip")
        paths.extend([inputs/"probe-marked.zip",inputs/"probe-unmarked.zip"])
    originals={p:digest(p) for p in paths}
    marked=inputs/"probe-marked.zip"
    zone=Path(str(marked)+":Zone.Identifier")
    zone_before=zone.read_bytes()
    require(b"ZoneId=3" in zone_before,"PERF_ZONE_MISSING")
    expected_success=count+(2 if count==40 else 0)
    expected_failed=int(count==40)
    total_bytes=sum(p.stat().st_size for p in paths)
    with open_analysis_workspace(workspace,repo,released=True) as private:
        with open_stage(private) as stage:
            session=Session(private,repo,stage,operational=True,released=True)
            with LocalServer(session,{},stage) as server:
                session.worker.start()
                thread=Thread(target=server.serve_forever,daemon=True)
                thread.start()
                headers={"Origin":"http://"+server.host,"Authorization":"Bearer "+server.token}
                def call(path,body,extra):
                    connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=180)
                    try:
                        connection.request("POST",path,body=body,headers={**headers,**extra})
                        response=connection.getresponse()
                        raw=response.read()
                        require(response.status==200,"PERF_HTTP_"+str(response.status))
                        return json.loads(raw)
                    finally:
                        connection.close()
                def api(req):
                    return call("/api",json.dumps(req),{"Content-Type":"application/json"})
                def wait(ticket=None):
                    deadline=time.monotonic()+3600
                    samples=0
                    last_done=0
                    while time.monotonic()<deadline:
                        state=api({"op":"status"})
                        require(state["phase"] not in ("fatal","error"),"PERF_JOB_ERROR")
                        if ticket is None and state["phase"]=="ready":
                            return state,samples
                        if ticket is not None:
                            require(state["job"]==ticket,"PERF_JOB_CONTEXT")
                            if state["phase"]=="done":
                                return state,samples
                            require(state.get("done",0)>=last_done,"PERF_PROGRESS")
                            last_done=state.get("done",0)
                            samples+=1
                        time.sleep(.2)
                    raise RuntimeError("PERF_JOB_TIMEOUT")
                try:
                    wait()
                    started=time.perf_counter()
                    ids=[api({"op":"upload_check","name":p.name,"size":p.stat().st_size})["id"] for p in paths]
                    for key,p in zip(ids,paths):
                        with p.open("rb") as stream:
                            result=call("/upload",stream,{"Content-Type":"application/octet-stream",
                                "X-Upload-Id":key,"Content-Length":str(p.stat().st_size)})
                        require(result["verified"] and result["bytes"]==p.stat().st_size,"PERF_UPLOAD")
                    transfer_seconds=time.perf_counter()-started
                    started=time.perf_counter()
                    state,polls=wait(api({"op":"ingest","mode":"CATALOG","origin":"DEV",
                        "zips":ids,"scripts":[]})["job"])
                    ingest_seconds=time.perf_counter()-started
                    result=state["result"]
                    require((result["succeeded"],result["failed"],result["cancelled"])==
                        (expected_success,expected_failed,0),"PERF_BATCH")
                    metrics=state.get("file_metrics",[])
                    started=time.perf_counter()
                    versions,_=wait(api({"op":"query","view":"catalog_versions"})["job"])
                    rows=versions["result"]
                    require(bool(rows),"PERF_VERSIONS")
                    fields,_=wait(api({"op":"query","view":"catalog_fields","id":rows[0][0]})["job"])
                    require(fields["result"][0][6]=="PRESENT","PERF_DEFAULT_STATE")
                    query_seconds=time.perf_counter()-started
                    require(not stage.entries and {p.name for p in stage.root.iterdir()}=={"stage.lock"},"PERF_STAGE_CLEANUP")
                finally:
                    server.shutdown()
                    thread.join(10)
                    session.close()
        started=time.perf_counter()
        with _open_candidate(private/"catalog-data",repository_root=repo,app_version="PERF-reopen",analysis_limits=True) as ops:
            db=ops._db
            require(db.execute("SELECT count(*) FROM load_artifacts").fetchone()==(expected_success,),"PERF_PERSISTENCE")
            require(db.execute("SELECT count(*) FROM attribute_defaults WHERE state='PRESENT'").fetchone()==(expected_success,),"PERF_DEFAULT_PERSISTENCE")
            require(db.execute("SELECT count(*) FROM xml_nodes WHERE end_seq IS NULL").fetchone()==(0,),"PERF_OPEN_NODES")
            nodes=db.execute("SELECT count(*) FROM xml_nodes").fetchone()[0]
            require(nodes>=count*40000,"PERF_NODE_VOLUME")
            require(db.execute("PRAGMA quick_check").fetchone()==("ok",) and not db.execute("PRAGMA foreign_key_check").fetchone(),"PERF_INTEGRITY")
        reopen_seconds=time.perf_counter()-started
    require(all(digest(p)==value for p,value in originals.items()),"PERF_ORIGINAL_CHANGED")
    require(zone.read_bytes()==zone_before,"PERF_ZONE_CHANGED")
    require(digest(marked)==digest(inputs/"probe-unmarked.zip"),"PERF_PROBE_BYTES")
    print(json.dumps({"status":"PASS","files":len(paths),"compressed_bytes":total_bytes,
        "succeeded":expected_success,"failed_as_expected":expected_failed,"nodes":nodes,
        "transfer_seconds":round(transfer_seconds,3),"ingest_seconds":round(ingest_seconds,3),
        "transfer_mib_per_second":round(total_bytes/1024**2/max(transfer_seconds,.001),2),
        "query_seconds":round(query_seconds,3),"reopen_seconds":round(reopen_seconds,3),
        "status_polls":polls,"peak_working_set_bytes":_peak_working_set(),
        "database_bytes":(private/"catalog-data"/"workbench.sqlite3").stat().st_size,
        "archive_ms":sum(m["archive_ms"] for m in metrics) if metrics else None,
        "sqlite_flush_ms":sum(m["sqlite_flush_ms"] for m in metrics) if metrics else None,
        "resolution_ms":sum(m["resolution_ms"] for m in metrics) if metrics else None,
        "expanded_bytes":sum(m["expanded_bytes"] for m in metrics) if metrics else None,
        "motw_python_http":"PASS" if count==40 else "NOT_TESTED",
        "motw_browser":"MANUAL_PENDING","generation":"BLOCKED"},sort_keys=True),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--generate",action="store_true")
    parser.add_argument("--workspace",type=Path)
    parser.add_argument("--repo",type=Path)
    parser.add_argument("--count",type=int,choices=(4,40),default=4)
    args=parser.parse_args()
    if args.generate:
        generate(args.inputs.resolve())
    else:
        require(args.workspace is not None and args.repo is not None,"PERF_ARGUMENTS")
        run(args.inputs.resolve(),args.workspace.resolve(),args.repo.resolve(),args.count)
