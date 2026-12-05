"""One synthetic DS2 acceptance gate: volume baseline, real loopback HTTP and private staging."""
from pathlib import Path
import hashlib
import http.client
import json
import os
import time
from threading import Thread
from uuid import uuid4

from .gate_o1 import require
from .gate_o2 import run as run_o2
from .fixtures import verify_workspace
from .persistence.storage import _open_candidate
from .upload_stage import open_stage
from .web_local import Session, LocalServer
from .windows import WindowsControlError


def run(workspace,repository_root):
    started=time.perf_counter()
    workspace=Path(workspace)
    baseline=run_o2(workspace,repository_root,ds2=True)
    allowed=verify_workspace(workspace,repository_root=repository_root)
    with open_stage(workspace) as stage:
        try:
            with open_stage(workspace):
                raise RuntimeError("DS2_STAGE_LOCK")
        except WindowsControlError:
            pass
        session=Session(workspace,repository_root,stage)
        with LocalServer(session,allowed,stage) as server:
            session.worker.start()
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            headers={"Origin":"http://"+server.host,"Authorization":"Bearer "+server.token}

            def call(path,body,extra):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=15)
                try:
                    connection.request("POST",path,body=body,headers={**headers,**extra})
                    response=connection.getresponse()
                    return response.status,json.loads(response.read())
                finally:
                    connection.close()

            def api(req):
                status,result=call("/api",json.dumps(req),{"Content-Type":"application/json"})
                require(status==200,"DS2_API")
                return result

            def wait_ready():
                deadline=time.monotonic()+120
                while time.monotonic()<deadline:
                    status=api({"op":"status"})
                    if status["phase"]=="ready":
                        return
                    require(status["phase"]!="fatal","DS2_SESSION")
                    time.sleep(.05)
                raise RuntimeError("DS2_SESSION_TIMEOUT")

            def job(req):
                ticket=api(req)["job"]
                deadline=time.monotonic()+120
                while time.monotonic()<deadline:
                    status=api({"op":"status"})
                    require(status["job"]==ticket,"DS2_JOB_CONTEXT")
                    if status["phase"]=="done":
                        return status["result"]
                    require(status["phase"] not in ("error","fatal"),"DS2_JOB_FAILED")
                    time.sleep(.05)
                raise RuntimeError("DS2_JOB_TIMEOUT")

            def query(view,**kwargs):
                return job({"op":"query","view":view,**kwargs})

            def upload(name,raw=None):
                if raw is None:
                    raw=(workspace/name).read_bytes()
                return call("/upload",raw,{"Content-Type":"application/octet-stream","X-Artifact-Name":name})

            def transfer(names):
                api({"op":"upload_reset"})
                for name in names:
                    raw=(workspace/name).read_bytes()
                    api({"op":"upload_check","name":name,"size":len(raw)})
                    status,data=upload(name,raw)
                    require(status==200 and data["verified"],"DS2_UPLOAD")
                    staged=stage.entries[name]
                    require(staged.path.name!=name and staged.path.read_bytes()==raw,"DS2_STAGE_BYTES")

            try:
                wait_ready()
                raw=(workspace/"sample-a.zip").read_bytes()
                status,data=upload("sample-a.zip",raw+b"x")
                require(status==400 and data["code"]=="UPLOAD_SIZE","DS2_HTTP_SIZE")
                status,data=upload("sample-a.zip",bytes([raw[0]^1])+raw[1:])
                require(status==400 and data["code"]=="UPLOAD_HASH","DS2_HTTP_HASH")
                require(not stage.entries,"DS2_HASH_CLEANUP")
                transfer(["sample-a.zip"])
                api({"op":"upload_reset"})
                require(not stage.entries and {p.name for p in stage.root.iterdir()}=={"stage.lock"},"DS2_RESET_CLEANUP")

                transfer(["sample-a.zip","sample-a.sql"])
                combined=job({"op":"ingest","mode":"CORRELATION","origin":"DEV","destination":"UAT",
                              "zips":["sample-a.zip"],"scripts":["sample-a.sql"]})
                require(combined["succeeded"]==2 and combined["failed"]==0,"DS2_COMBINED")
                versions=query("catalog_versions",search="sample-a.zip")
                require(len(versions)==1 and versions[0][4]==combined["load"] and versions[0][13]=="BROWSER_UPLOAD","DS2_CATALOG_SHARED")
                first=versions[0][0]
                require(len(query("catalog_fields",id=first))==1,"DS2_PROPERTIES")

                transfer(["sample-b.zip"])
                created=job({"op":"ingest","mode":"CATALOG","origin":"DEV","zips":["sample-b.zip"],"scripts":[]})
                require(created["succeeded"]==1,"DS2_SECOND_DEFINITION")
                second=query("catalog_versions",search="sample-b.zip")[0][0]

                job({"op":"lot","action":"filter_save","name":"Synthetic DEV","criteria":{"origin":"DEV","search":"sample-a.zip"}})
                fid=query("saved_filters")[0]
                require(len(query("catalog_versions",**fid[2]))==1,"DS2_FILTER")
                rev=job({"op":"lot","action":"create","name":"Synthetic lot","description":"","origin":"DEV","ids":[first,second]})
                job({"op":"lot","action":"confirm","id":rev})
                frozen=query("lot_detail",id=rev)
                require([m[0] for m in frozen["members"]]==[first,second],"DS2_FROZEN")

                transfer(["sample-a.zip"])
                job({"op":"ingest","mode":"CATALOG","origin":"DEV","zips":["sample-a.zip"],"scripts":[]})
                repeated=query("catalog_versions",**fid[2])
                require(len(repeated)==2 and repeated[0][0]!=repeated[1][0] and repeated[0][10]==repeated[1][10],"DS2_REPEAT_VERSION")
                before=query("catalog_versions")
                transfer(["sample-a.sql","sample-b.sql"])
                review=job({"op":"ingest","mode":"CORRELATION","origin":"DEV","destination":"PRD","revision":rev,
                            "zips":[],"scripts":["sample-a.sql","sample-b.sql"]})
                require(review["succeeded"]==2 and review["failed"]==0,"DS2_REUSE")
                links=query("block_links",mode="CORRELATION",id=review["load"])
                require([(r[1],r[4]) for r in links]==[("sample-a.sql",first),("sample-b.sql",first),("sample-b.sql",second)],"DS2_NN")
                require(query("catalog_versions")==before,"DS2_NO_REINGEST")
                require(query("lot_detail",id=rev)["members"]==frozen["members"],"DS2_FROZEN_AFTER_REIMPORT")
                require(len(query("fields",mode="CORRELATION",id=review["load"]))==2,"DS2_REVIEW_FIELDS")
                report=dict(query("report",mode="CORRELATION",id=review["load"]))
                require(report["Candidatos confirmados"]==0 and "BLOQUEADA" in report["Geração .sql"],"DS2_GENERATION")
                newer=job({"op":"lot","action":"revise","id":rev})
                job({"op":"lot","action":"edit","id":newer,"ids":[repeated[1][0],second]})
                job({"op":"lot","action":"confirm","id":newer})
                require(query("lot_detail",id=rev)["members"]==frozen["members"],"DS2_HISTORY")
                require(len(query("workspace_events"))>=5,"DS2_AUDIT")
                require({p.name for p in stage.root.iterdir()}=={"stage.lock"},"DS2_STAGE_CLEANUP")
            finally:
                server.shutdown()
                thread.join(10)
                session.close()

        stale=stage.root/(uuid4().hex+".zip")
        with stale.open("xb") as stream:
            stream.write(b"synthetic interrupted upload")
    with open_stage(workspace) as stage:
        require(not stale.exists(),"DS2_STAGE_RECOVERY")
        unexpected=stage.root/"unexpected.tmp"
        with unexpected.open("xb") as stream:
            stream.write(b"synthetic unexpected object")
    try:
        try:
            with open_stage(workspace):
                raise RuntimeError("DS2_STAGE_UNEXPECTED")
        except WindowsControlError:
            require(unexpected.exists(),"DS2_STAGE_UNEXPECTED_PRESERVED")
    finally:
        unexpected.unlink()
    hard=workspace/"upload-stage"/(uuid4().hex+".zip")
    os.link(workspace/"sample-a.zip",hard)
    try:
        try:
            with open_stage(workspace):
                raise RuntimeError("DS2_STAGE_HARDLINK")
        except WindowsControlError:
            require(hard.exists(),"DS2_STAGE_HARDLINK_PRESERVED")
    finally:
        hard.unlink()

    with _open_candidate(workspace/"catalog-data",repository_root=repository_root,app_version="DS2-gate") as ops:
        db=ops._db
        require(db.execute("SELECT count(*) FROM catalog_items WHERE load_id=?",(review["load"],)).fetchone()==(0,),"DS2_REINGEST_DB")
        require(db.execute("SELECT count(*) FROM sql_review_block_links").fetchone()==(3,),"DS2_LINK_PERSISTENCE")
        for name in ("sample-a.sql","sample-b.sql"):
            raw=(workspace/name).read_bytes()
            digest=hashlib.sha256(raw).hexdigest()
            require(db.execute("SELECT payload FROM retained_sql_sources WHERE content_sha256=?",(digest,)).fetchone()==(raw,),"DS2_RETAINED_BYTES")
        require(db.execute("SELECT count(*) FROM load_artifacts WHERE source_kind='BROWSER_UPLOAD' AND original_path IS NOT NULL").fetchone()==(0,),"DS2_PROVENANCE")
        require(not db.execute("PRAGMA foreign_key_check").fetchone() and db.execute("PRAGMA quick_check").fetchone()==("ok",),"DS2_INTEGRITY")
    require(len(verify_workspace(workspace,repository_root=repository_root))==7,"DS2_ORIGINALS")
    require({p.name for p in workspace.glob("*.sql")}=={"sample-a.sql","sample-b.sql","sample-invalid.sql"},"DS2_NO_OUTPUT")
    return {"status":"PASS","baseline_o2":baseline,"http_upload":"PASS","stage_controls":"PASS","reused_versions":2,
            "scripts":2,"block_links":3,"new_zip_occurrences_in_review":0,"generation":"BLOCKED",
            "seconds":round(time.perf_counter()-started,2),"manual_ui":"PENDING"}
