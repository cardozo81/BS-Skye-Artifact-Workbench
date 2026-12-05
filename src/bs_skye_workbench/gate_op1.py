"""OP1 candidate: new synthetic workspace, real HTTP and DS2 baseline."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import http.client
import json
import re
import time
import zipfile
from threading import Thread

from .analysis_capacity import MAX_DB_BYTES, require_space
from .gate_o1 import ROOT, ATTRIBUTE, PRODUCT, require
from .gate_o2 import observed_statement
from .gate_ds2 import run as run_ds2
from .operational_workspace import open_analysis_workspace
from .persistence.storage import _open_candidate
from .upload_stage import open_stage
from .web_local import Session, LocalServer
from .windows import WindowsApi, WindowsControlError, local_path

SECOND="55555555-5555-5555-5555-555555555555"


def run(workspace,repository_root):
    start=time.perf_counter()
    root=Path(local_path(workspace))
    api=WindowsApi()
    actor=api.actor()
    api.check_volume(root.drive)
    require(not root.exists() and root.parent.resolve(strict=True)==root.parent,"OP1_NEW_WORKSPACE")
    require(not root.is_relative_to(repository_root) and not repository_root.is_relative_to(root),"OP1_WORKSPACE_SEPARATION")
    require_space(root.parent)
    with ExitStack() as stack:
        for parent in reversed(root.parents):
            stack.enter_context(api.handle(parent,directory=True))
        root.mkdir(mode=0o700)
        handle=stack.enter_context(api.handle(root,directory=True,security=True))
        api.require_private(handle,actor,protected=True)
        baseline=run_ds2(root/"baseline",repository_root)
        inputs=root/"inputs"
        inputs.mkdir(mode=0o700)
        products=(re.sub(br"<Value>.*?</Value>",b"<Value>%{{synthetic}}</Value>",PRODUCT),
                  re.sub(br"<DefinitionValueRelation>.*?</DefinitionValueRelation>",b"",PRODUCT.replace(ROOT.encode(),SECOND.encode())))
        for name,product in zip(("definition-a.zip","definition-b.zip"),products):
            with zipfile.ZipFile(inputs/name,"x",compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("Product.xml",product)
                archive.writestr("Editor/History.log","<History/>")
                archive.writestr("Editor/Comments.xml","<Comments/>")
        (inputs/"invalid.zip").write_bytes(b"not a synthetic archive")
        (inputs/"script-a.sql").write_bytes(observed_statement(ROOT,ATTRIBUTE,"'%(synthetic)'").encode())
        (inputs/"script-b.sql").write_bytes(b"\xef\xbb\xbf"+observed_statement(SECOND,ATTRIBUTE).encode())
        (inputs/"invalid.sql").write_bytes(b"\xff")
        sources={p.name:p.read_bytes() for p in inputs.iterdir()}
        analysis=root/"analysis"
        try:
            with open_analysis_workspace(inputs,repository_root):
                raise RuntimeError("OP1_FOREIGN_WORKSPACE")
        except WindowsControlError:
            pass

        with open_analysis_workspace(analysis,repository_root) as private:
            with open_stage(private) as stage:
                session=Session(private,repository_root,stage,operational=True)
                with LocalServer(session,{},stage) as server:
                    session.worker.start()
                    thread=Thread(target=server.serve_forever,daemon=True)
                    thread.start()
                    headers={"Origin":"http://"+server.host,"Authorization":"Bearer "+server.token}
                    def call(path,body,extra):
                        connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=20)
                        try:
                            connection.request("POST",path,body=body,headers={**headers,**extra})
                            response=connection.getresponse()
                            return response.status,json.loads(response.read())
                        finally:
                            connection.close()
                    def request(req):
                        return call("/api",json.dumps(req),{"Content-Type":"application/json"})
                    def api_call(req):
                        status,result=request(req)
                        require(status==200,"OP1_API")
                        return result
                    def wait(ticket=None):
                        deadline=time.monotonic()+120
                        while time.monotonic()<deadline:
                            status=api_call({"op":"status"})
                            if ticket is None and status["phase"]=="ready":
                                return
                            if ticket is not None:
                                require(status["job"]==ticket,"OP1_JOB_CONTEXT")
                                if status["phase"]=="done":
                                    return status["result"]
                            require(status["phase"] not in ("error","fatal"),"OP1_JOB_FAILED")
                            time.sleep(.05)
                        raise RuntimeError("OP1_JOB_TIMEOUT")
                    def job(req):
                        return wait(api_call(req)["job"])
                    def query(view,**kwargs):
                        return job({"op":"query","view":view,**kwargs})
                    def reserve(name,raw):
                        return api_call({"op":"upload_check","name":name,"size":len(raw)})["id"]
                    def upload(key,raw):
                        return call("/upload",raw,{"Content-Type":"application/octet-stream","X-Upload-Id":key})
                    try:
                        wait()
                        require(api_call({"op":"fixtures"})["operational"],"OP1_MODE")
                        raw=sources["definition-a.zip"]
                        require(upload("0"*32,raw)[0]==400,"OP1_UNRESERVED")
                        require(request({"op":"upload_check","name":"../bad.zip","size":1})[0]==400,"OP1_INVALID_NAME")
                        key=reserve("reset.zip",raw)
                        api_call({"op":"upload_reset"})
                        require(upload(key,raw)[0]==400,"OP1_RESET_RESERVATION")
                        key=reserve("size.zip",raw)
                        require(upload(key,raw+b"x")[0]==400 and upload(key,raw)[0]==400,"OP1_WRONG_SIZE")
                        selection=[("versão.zip","definition-a.zip"),("versão.zip","definition-b.zip"),
                                   ("invalid.zip","invalid.zip"),("revisão.sql","script-a.sql"),
                                   ("revisão.sql","script-b.sql"),("invalid.sql","invalid.sql")]
                        ids=[reserve(name,sources[original]) for name,original in selection]
                        require(len(set(ids))==6,"OP1_OCCURRENCE_IDS")
                        for key,(name,original) in zip(ids,selection):
                            status,result=upload(key,sources[original])
                            require(status==200 and result["verified"],"OP1_UPLOAD")
                            item=stage.entries[key]
                            require(item.name==name and item.path.name!=name and item.path.read_bytes()==sources[original],"OP1_STAGE_BYTES")
                        require(upload(ids[0],raw)[0]==400,"OP1_REPLAY")
                        result=job({"op":"ingest","mode":"CORRELATION","origin":"DEV","destination":"UAT",
                                    "zips":ids[:3],"scripts":ids[3:]})
                        load=result["load"]
                        require((result["succeeded"],result["failed"],result["cancelled"])==(5,1,0),"OP1_BATCH")
                        versions=query("catalog_versions",search="versão.zip")
                        require(len(versions)==2 and versions[0][0]!=versions[1][0],"OP1_DUPLICATE_NAMES")
                        report=dict(query("report",mode="CORRELATION",id=load))
                        require(report["Sem default direto (ignorar)"]==1 and report["Blocos com possíveis expressões Skye"]==1,
                                "OP1_FUNCTIONAL_COUNTS")
                        alerts=query("expression_alerts",mode="CORRELATION",id=load)
                        require(len(alerts)==1 and alerts[0][4:11]==[1,7,3,"%(","%{{","PRESENT","HUMAN_REVIEW"],"OP1_ALERT_LINES")
                        require(report["Candidatos confirmados"]==0 and "BLOQUEADA" in report["Geração .sql"],"OP1_NO_GENERATION")
                        require(request({"op":"generate"})[0]==400,"OP1_GENERATION_ROUTE")
                        require(not stage.entries and {p.name for p in stage.root.iterdir()}=={"stage.lock"},"OP1_CLEANUP")
                    finally:
                        server.shutdown()
                        thread.join(10)
                        session.close()
            with _open_candidate(private/"catalog-data",repository_root=repository_root,
                                 app_version="OP1-reopen",analysis_limits=True) as ops:
                db=ops._db
                require(db.execute("SELECT count(*) FROM sql_functional_review").fetchone()==(2,),"OP1_PERSISTED_REVIEW")
                require(db.execute("SELECT count(*) FROM load_artifacts WHERE original_name=? AND kind='SQL_SCRIPT'",("revisão.sql",)).fetchone()==(2,),"OP1_PERSISTED_SQL_NAMES")
                require(db.execute("PRAGMA max_page_count").fetchone()[0]*db.execute("PRAGMA page_size").fetchone()[0]<=MAX_DB_BYTES,"OP1_DB_LIMIT")
                for original in ("script-a.sql","script-b.sql","invalid.sql"):
                    raw=sources[original]
                    require(db.execute("SELECT payload FROM retained_sql_sources WHERE content_sha256=?",(hashlib.sha256(raw).hexdigest(),)).fetchone()==(raw,),"OP1_RETAINED")
                require(not db.execute("PRAGMA foreign_key_check").fetchone() and db.execute("PRAGMA quick_check").fetchone()==("ok",),"OP1_DB_INTEGRITY")
        require({p.name:p.read_bytes() for p in inputs.iterdir()}==sources,"OP1_ORIGINALS")
        require(not list(analysis.rglob("*.sql")),"OP1_OUTPUT")
    return {"status":"PASS","baseline_ds2":baseline,"operational_http":"PASS","occurrence_upload":"PASS",
            "functional_report":"PASS","ignored_absent_default":1,"expression_alert_blocks":1,
            "confirmed_candidates":0,"generation":"BLOCKED","private_reopen":"PASS",
            "seconds":round(time.perf_counter()-start,2),"manual_ui":"PENDING","real_data":"NOT_AUTHORIZED"}
