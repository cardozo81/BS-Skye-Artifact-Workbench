"""Offline loopback HTML. Synthetic preview and explicit local analysis."""
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from queue import Queue
from threading import Thread, Event, Lock
from secrets import token_urlsafe, compare_digest
import json
import hashlib
import time
import webbrowser

from .fixtures import verify_workspace
from .catalog import CatalogService
from .correlation import CorrelationService
from .lots import LotService, SelectionError
from .upload_stage import StageError, open_stage
from .upload_contract import UploadReservations
from .windows import WindowsControlError
from .domain.contracts import LoadMode, LoadContext, Environment
from .persistence.storage import _open_candidate
from .reporting import report_rows
from .sql_viewer import source_view
from .construction_preview import preview_view, preview_batch
from .generation_plan import plan_summary
from .qualification_observations import qualification_observations
from .review_plan import review_reasons, review_scripts, review_blocks, review_block_detail, attribute_diagnosis, reuse_options, compare_reviews, review_inventory, comparison_options
from .web_queries import fields, field_detail, properties, text_preview, literal_piece, batch_review, audit_overview, element_attributes, artifact_versions, catalog_versions, catalog_fields, catalog_selection_fields, catalog_history, catalog_attempts, catalog_history_executions, PAGE
from .timekeeping import format_utc
from .config import IngestLimits

VERSION = "O2-web-ds2"
MAX_REQUEST = 16 * 1024
MAX_QUAL_REQUEST = 1024 * 1024
MAX_RESPONSE = 8 * 1024**2
MAX_REJECT_DRAIN = 64 * 1024
REJECT_DRAIN_SECONDS = 2.0
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}

# Presentation-only override. The request handlers and legacy route map stay unchanged.
UI_V2_ASSETS = {**ASSETS,
    "/": ("ui-v2/index.html", "text/html; charset=utf-8"),
    "/ui-v2.css": ("ui-v2/style.css", "text/css; charset=utf-8"),
    "/ui-v2.js": ("ui-v2/shell.js", "text/javascript; charset=utf-8"),
}


def authorized(headers, host, token):
    if hasattr(headers,"get_all") and any(len(headers.get_all(k,[]))!=1 for k in ("Host","Origin","Authorization")):
        return False
    return (headers.get("Host")==host and headers.get("Origin")=="http://"+host
            and compare_digest(headers.get("Authorization","").encode("utf-8"),("Bearer "+token).encode("ascii")))


def identifier(value, *, zero=False):
    if type(value) is not int or not (0 if zero else 1)<=value<2**63:
        raise ValueError("Identificador inválido.")
    return value


def selected_paths(names, allowed, suffix):
    if not isinstance(names,list) or not names or len(names)>IngestLimits().max_files or any(type(n) is not str for n in names):
        raise ValueError("Seleção inválida.")
    if len(set(names))!=len(names):
        raise ValueError("Seleção duplicada.")
    paths={p.name:p for p in allowed.values() if p.suffix.lower()==suffix}
    if not all(n in paths for n in names):
        raise ValueError("Selecione somente arquivos sintéticos autorizados.")
    return [paths[n] for n in names]


def query(ops, catalog, correlation, request):
    method=request.get("view")
    after=identifier(request.get("after",0),zero=True)
    if method in ("lot_list","lot_detail","saved_filters","workspace_events"):
        lots=LotService(ops)
        if method=="lot_list":
            return lots.list(after,confirmed=request.get("confirmed") is True)
        if method=="lot_detail":
            return lots.detail(identifier(request.get("id")))
        return lots.filters(after) if method=="saved_filters" else lots.events(after)
    if method=="catalog_versions":
        return catalog_versions(ops._db,after=after,search=request.get("search"),root=request.get("root"),
                                origin=request.get("origin"),day=request.get("day"),version=request.get("version"))
    if method=="catalog_selection_fields":
        return catalog_selection_fields(ops._db,request.get("ids"),after,definition=request.get("definition"),
                                        default_state=request.get("default_state"),default_type=request.get("default_type"))
    if method=="catalog_fields":
        return catalog_fields(ops._db,identifier(request.get("id")),after,default_state=request.get("default_state"),default_type=request.get("default_type"))
    if method=="catalog_history":
        return catalog_history(ops._db,after=after)
    if method in ("catalog_attempts","catalog_history_executions"):
        fn=catalog_attempts if method=="catalog_attempts" else catalog_history_executions
        return fn(ops._db,identifier(request.get("id")),after=after)
    if method=="catalog_version":
        aid=identifier(request.get("id"))
        rows=catalog_versions(ops._db,after=aid-1)
        if not rows or rows[0][0]!=aid:
            raise ValueError("Versão Definition inexistente.")
        return rows[0]
    if method=="versions":
        kind=request.get("kind","ALL")
        name=request.get("name")
        root=request.get("root")
        if kind not in ("ALL","DEFINITION_ZIP","SQL_SCRIPT") or any(v is not None and (type(v) is not str or len(v)>512) for v in (name,root)):
            raise ValueError("Filtro inválido.")
        return artifact_versions(ops._db,kind,after,name,root)
    if method=="audit_overview":
        scope=request.get("scope","ALL")
        if scope not in ("ALL","CATALOG","CORRELATION"):
            raise ValueError("Filtro inválido.")
        return audit_overview(ops._db,scope,after)
    mode=LoadMode(request.get("mode"))
    if method=="loads":
        rows=(catalog if mode is LoadMode.CATALOG else correlation).loads(after=after,limit=PAGE)
        result=[]
        for row in rows:
            r=list(row)
            index=2 if mode is LoadMode.CATALOG else 3
            r[index]=format_utc(r[index])
            result.append(r)
        return result
    if method=="report" and mode is LoadMode.CORRELATION:
        return report_rows(correlation.summary(identifier(request.get("id"))))
    key=identifier(request.get("id"))
    if method in ("fields","items","batch","scripts","sql_coverage","definition_coverage","root_coverage","sql_roots","block_links","expression_alerts","executions","audit"):
        if ops._db.execute("SELECT mode FROM loads WHERE id=?",(key,)).fetchone()!=(mode.value,):
            raise ValueError("Carga não pertence ao módulo.")
    if method in ("review_reasons","review_scripts","review_blocks","review_block_detail","attribute_diagnosis","reuse_options","compare_reviews","review_inventory","comparison_options","sql_source","construction_preview","construction_batch","construction_plan","qualification_observations"):
        if mode is not LoadMode.CORRELATION or ops._db.execute("SELECT mode FROM loads WHERE id=?",(key,)).fetchone()!=("CORRELATION",):
            raise ValueError("Revisão SQL inexistente.")
        if method=="qualification_observations":
            return qualification_observations(correlation,key)
        if method=="construction_plan":
            return plan_summary(correlation,key)
        if method=="construction_batch":
            return preview_batch(correlation,key)
        if method=="construction_preview":
            return preview_view(correlation,key,identifier(request.get("script")),
                                side=request.get("side","result"),page=request.get("page",0),
                                line=request.get("line"))
        if method=="sql_source":
            return source_view(correlation,key,identifier(request.get("script")),page=request.get("page",0),
                               line=request.get("line"),block_page=request.get("block_page",0),
                               review_only=request.get("review_only",False))
        if method=="review_inventory":
            return review_inventory(ops._db,key)
        if method=="comparison_options":
            return comparison_options(ops._db,key,after)
        if method=="attribute_diagnosis":
            return attribute_diagnosis(ops._db,key)
        if method=="reuse_options":
            return reuse_options(ops._db,key,after)
        if method=="compare_reviews":
            return compare_reviews(ops._db,identifier(request.get("source")),key)
        if method=="review_reasons":
            return review_reasons(ops._db,key)
        if method=="review_scripts":
            return review_scripts(ops._db,key,after)
        if method=="review_blocks":
            return review_blocks(ops._db,key,after,state=request.get("review_state"),script=request.get("script"))
        return review_block_detail(ops._db,key,identifier(request.get("block")))
    if method=="fields":
        return fields(ops._db,key,after,default_state=request.get("default_state"),default_type=request.get("default_type"))
    if method=="field_detail":
        return field_detail(ops._db,key)
    if method=="properties":
        return properties(ops._db,key,after)
    if method=="literal_piece":
        return literal_piece(ops._db,key,request.get("seq",0),request.get("offset",0))
    if method=="text_fragments":
        return text_preview(ops._db,key,after)
    if method=="batch" and mode is LoadMode.CORRELATION:
        return batch_review(ops._db,key,after)
    if method=="nodes":
        return catalog.nodes(key,section=request.get("section","CURRENT"),after=after,limit=PAGE)
    if method=="attributes":
        # Cap display payload; full XML remains in private SQLite.
        return element_attributes(ops._db,key)
    if method=="block_detail" and mode is LoadMode.CORRELATION:
        return correlation.block_detail(key)
    if method in ("items","snapshots","relations","executions","audit"):
        service=correlation if method=="items" and mode is LoadMode.CORRELATION else catalog
        rows=getattr(service,method)(key,after=after,limit=PAGE)
        if method in ("executions","audit"):
            result=[]
            for row in rows:
                r=list(row)
                for i in ((2,3) if method=="executions" else (1,)):
                    if r[i] is not None:
                        r[i]=format_utc(r[i])
                result.append(r)
            return result
        return rows
    if mode is LoadMode.CORRELATION and method in ("scripts","blocks","projections","sql_coverage",
                                                     "definition_coverage","root_coverage","sql_roots","block_links","expression_alerts"):
        return getattr(correlation,method)(key,after=after,limit=PAGE)
    raise ValueError("Consulta indisponível.")


class Session:
    """One connection, one queued operation; UI may poll/cancel while processing."""
    def __init__(self,workspace,repository_root,stage,*,operational=False,released=False,app_version=None):
        if released and not operational:
            raise ValueError("Modo de sessão incompatível.")
        self.operational=operational
        self.released=released
        self.app_version=app_version
        self.stage=stage
        self.workspace=workspace
        self.repository_root=repository_root
        self.queue=Queue(maxsize=1)
        self.lock=Lock()
        self.cancel=Event()
        self.state={"phase":"opening","job":0}
        self.worker=Thread(target=self.run,daemon=False)

    def status(self):
        with self.lock:
            return dict(self.state)

    def change(self,**kw):
        with self.lock:
            self.state.update(kw)

    def submit(self,request):
        with self.lock:
            if self.state["phase"] not in ("ready","done","error"):
                raise ValueError("Operação em andamento.")
            job=self.state["job"]+1
            self.cancel.clear()
            self.state={"phase":"busy","job":job,"operation":request["op"],"done":0,"total":0}
            self.queue.put_nowait(request)
            return job

    def request_cancel(self):
        with self.lock:
            if self.state["phase"]=="busy" and self.state.get("operation") in ("ingest","reanalyze","verify_sources"):
                self.cancel.set()
                self.state["cancelling"] = True

    def run(self):
        try:
            from .analysis_entry import application_version
            version=(self.app_version or application_version(self.repository_root)) if self.released else VERSION
            with _open_candidate(self.workspace/"catalog-data",repository_root=self.repository_root,app_version=version,
                                 analysis_limits=self.operational) as ops:
                catalog=CatalogService(ops)
                correlation=CorrelationService(ops)
                from .generation_workflow import GenerationWorkflow, OPERATIONS, history as generation_history
                from .byte_verification import IntegrityError
                generation = GenerationWorkflow(correlation,self.workspace,self.repository_root) if self.released else None
                self.change(phase="ready")
                while True:
                    request=self.queue.get()
                    if request is None:
                        return
                    try:
                        if generation is not None and request["op"] not in OPERATIONS:
                            generation.pending = None
                        if request["op"]=="query":
                            if generation is not None and request.get("view") == "report" and request.get("mode") == "CORRELATION":
                                result=report_rows(correlation.summary(identifier(request.get("id"))),generation_available=True)
                            else:
                                result=query(ops,catalog,correlation,request)
                            if generation is not None and request.get("view") == "construction_plan":
                                result["generation_workflow"] = generation_history(correlation,request["id"])
                        elif request["op"] in OPERATIONS:
                            if generation is None:
                                raise SelectionError("Geração indisponível nesta sessão.")
                            try:
                                result=generation.run(request)
                            except IntegrityError as exc:
                                # Fixed internal reason code, never external evidence contents.
                                import re
                                code=str(exc)
                                if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}",code):
                                    code="GEN_VERIFICATION_FAILED"
                                raise SelectionError("Geração recusada. Confira evidência, plano e histórico. ["+code+"]") from None
                        elif request["op"]=="lot":
                            lots=LotService(ops)
                            action=request.get("action")
                            if action=="filter_save":
                                result=lots.save_filter(request.get("name"),request.get("criteria"))
                            elif action=="create":
                                result=lots.create(request.get("name"),request.get("description"),request.get("origin"),request.get("ids"))
                            elif action=="edit":
                                result=lots.edit(request.get("id"),request.get("ids"))
                            elif action=="confirm":
                                result=lots.confirm(request.get("id"))
                            elif action=="revise":
                                result=lots.revise(request.get("id"))
                            else:
                                raise ValueError("Operação inválida.")
                        elif request["op"]=="controlled_memory_check":
                            if not self.released:
                                raise SelectionError("Conferência controlada indisponível.")
                            from .controlled_memory import run_controlled_check
                            result=run_controlled_check(correlation,request)
                        elif request["op"]=="verify_sources":
                            from .source_preflight import run_audited_verification, VerificationCancelled
                            load_id=identifier(request.get("id"))
                            try:
                                result=run_audited_verification(correlation,load_id,cancelled=self.cancel.is_set,
                                    progress=lambda done,total:self.change(done=done,total=total))
                            except VerificationCancelled:
                                raise SelectionError("Verificação cancelada; tentativa registrada, sem resultado parcial.") from None
                        elif request["op"]=="reanalyze":
                            if not self.released:
                                raise SelectionError("Reanálise retida disponível somente na análise operacional.")
                            from .analysis_capacity import require_space
                            require_space(self.workspace)
                            source=identifier(request.get("source"))
                            result=correlation.reanalyze_retained(source,identifier(request.get("revision")),
                                progress=lambda done,total:self.change(done=done,total=total),
                                cancelled=self.cancel.is_set)
                            result={"load":result.load_id,"succeeded":result.succeeded,"failed":result.failed,
                                    "cancelled":result.cancelled}
                        elif request["op"]=="ingest":
                            mode=LoadMode(request.get("mode"))
                            context=LoadContext(mode,Environment(request.get("origin")),
                                Environment(request.get("destination")) if mode is LoadMode.CORRELATION else None)
                            staged=request["_staged"]
                            if self.operational:
                                from .analysis_capacity import require_space
                                require_space(self.workspace)
                            allowed=None if self.operational else verify_workspace(self.workspace,repository_root=self.repository_root)
                            revision=request.get("revision")
                            if revision is not None and (mode is not LoadMode.CORRELATION or request.get("zips")!=[]):
                                raise SelectionError("Uma revisão de lote recebe somente scripts SQL.")
                            zip_names=[] if revision is not None else request.get("zips")
                            script_names=request.get("scripts") if mode is LoadMode.CORRELATION else []
                            # Revalidate manifest; process the received bytes, never the fixture path.
                            if self.operational:
                                for names,suffix,required in ((zip_names,".zip",revision is None),
                                        (script_names,".sql",mode is LoadMode.CORRELATION)):
                                    if (type(names) is not list or (required and not names)
                                            or (not required and names)
                                            or len(set(names))!=len(names)
                                            or any(n not in staged or not staged[n].name.lower().endswith(suffix) for n in names)):
                                        raise SelectionError("Seleção inválida.")
                            else:
                                if revision is None:
                                    selected_paths(zip_names,allowed,".zip")
                                if mode is LoadMode.CORRELATION:
                                    selected_paths(script_names,allowed,".sql")
                            if set(zip_names+script_names)!=set(staged):
                                raise SelectionError("Seleção não corresponde à transferência.")
                            zips=[staged[n] for n in zip_names]
                            scripts=[staged[n] for n in script_names]
                            if len(zips)+len(scripts)>IngestLimits().max_files:
                                raise ValueError("Limite de lote.")
                            file_metrics=[]
                            def report_metric(metric):
                                file_metrics.append(metric)
                                self.change(file_metrics=list(file_metrics))
                            catalog.report_metric=report_metric
                            correlation.catalog.report_metric=report_metric
                            def report_stage(stage_name, nodes):
                                self.change(stage=stage_name, nodes=nodes)
                            def progress(done, total):
                                stage_name = "zip" if done < len(zips) else "sql" if done < total else "finish"
                                self.change(done=done, total=total, stage=stage_name, nodes=0)
                            catalog.report_stage = correlation.catalog.report_stage = report_stage
                            if revision is not None:
                                progress(0, len(scripts))
                            options={"progress":progress, "cancelled":self.cancel.is_set}
                            if revision is not None:
                                if LotService(ops).detail(identifier(revision))["revision"][4]!=context.definition_origin.value:
                                    raise SelectionError("Origem informada não corresponde ao lote confirmado.")
                                result=correlation.ingest_lot(identifier(revision),context.sql_destination,scripts,**options)
                            else:
                                result=(catalog.ingest(context,zips,**options) if mode is LoadMode.CATALOG
                                        else correlation.ingest(context,zips,scripts,**options))
                            result={"load":result.load_id,"succeeded":result.succeeded,"failed":result.failed,
                                    "cancelled":result.cancelled}
                        else:
                            raise ValueError("Operação inválida.")
                        outcome={"phase":"done","result":result}
                    except SelectionError as exc:
                        outcome={"phase":"error","message":str(exc)}
                    except Exception:
                        outcome={"phase":"error","message":"Operação não concluída. Confira a seleção ou o armazenamento local."}
                    finally:
                        if request.get("op")=="ingest":
                            try:
                                self.stage.release(request["_staged"])
                            except (OSError,StageError,WindowsControlError):
                                outcome={"phase":"error","message":"Limpeza temporária não confirmada. Os resultados persistidos permanecem; encerre e reabra a sessão."}
                    self.change(**outcome)
        except Exception:
            self.change(phase="fatal",message="Não foi possível abrir o armazenamento local.")

    def close(self):
        self.cancel.set()
        if self.worker.is_alive():
            self.queue.put(None)
            self.worker.join()


class LocalServer(HTTPServer):
    def __init__(self,session,sources,stage,*,ui="legacy"):
        if ui not in ("legacy","v2"):
            raise ValueError("Interface desconhecida.")
        self.session=session
        self.stage=stage
        self.token=token_urlsafe(32)
        from .transport import open_local_source
        self.operational=getattr(session,"operational",False)
        if self.operational and sources:
            raise ValueError("Modos de origem incompatíveis.")
        self.reservations=UploadReservations(stage) if self.operational else None
        self.approved={}
        for p in sources.values():
            with open_local_source(p) as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
                size=stream.tell()
            self.approved[p.name]=(size,digest)
        self.assets={route:((Path(__file__).with_name("web_assets")/name).read_bytes(),mime)
                     for route,(name,mime) in (UI_V2_ASSETS if ui=="v2" else ASSETS).items()}
        super().__init__(("127.0.0.1",0),Handler)
        self.host="127.0.0.1:"+str(self.server_port)
        self.closing=False

    def get_request(self):
        sock,address=super().get_request()
        sock.settimeout(5)
        return sock,address


class UploadRejected(ValueError):
    """Only fixed, sanitized transport error codes."""
    def __init__(self,code,message):
        super().__init__(message)
        self.code=code


class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"

    def _body_length(self):
        values=self.headers.get_all("Content-Length",[])
        if (self.headers.get("Transfer-Encoding") is not None or len(values)!=1
                or not values[0].isascii() or not values[0].isdigit() or len(values[0])>12):
            raise ValueError("Tamanho inválido.")
        return int(values[0])

    def _read_body(self,size):
        data=self.rfile.read1(size)
        self._body_remaining-=len(data)
        return data

    def _discard_rejected_body(self):
        # A Windows TCP close with unread request bytes can reset the response.
        # Drain only small, framed rejections; never consume a huge unknown body.
        remaining=self._body_remaining
        if remaining is None or not 0<remaining<=MAX_REJECT_DRAIN:
            return
        deadline=time.monotonic()+REJECT_DRAIN_SECONDS
        previous=self.connection.gettimeout()
        try:
            while self._body_remaining:
                left=deadline-time.monotonic()
                if left<=0:
                    return
                self.connection.settimeout(left)
                if not self._read_body(min(self._body_remaining,16*1024)):
                    return
        except OSError:
            pass
        finally:
            self.connection.settimeout(previous)

    def reject(self,status,code,message):
        self._discard_rejected_body()
        self.json_reply(status,{"code":code,"error":message})

    def log_message(self,*args):
        pass

    def reply(self,status,body,kind="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Connection","close")
        self.end_headers()
        self.wfile.write(body)

    def json_reply(self,status,value):
        body=json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")
        if len(body)>MAX_RESPONSE:
            status,body=413,b'{"error":"Consulta excede o limite de resposta."}'
        try:
            self.reply(status,body)
        except OSError:
            # Peer disconnected: never attempt a second HTTP response.
            self.close_connection=True

    def do_GET(self):
        if self.headers.get_all("Host",[])!=[self.server.host]:
            self.json_reply(403,{"error":"Host recusado."})
        elif self.path in self.server.assets:
            body,mime=self.server.assets[self.path]
            self.reply(200,body,mime)
        else:
            self.json_reply(404,{"error":"Recurso inexistente."})

    def do_POST(self):
        self._body_remaining=None
        try:
            self._body_remaining=self._body_length()
        except ValueError:
            pass
        if self.path not in ("/api","/upload","/qualification") or not authorized(self.headers,self.server.host,self.server.token):
            self.reject(403,"SESSION_REFUSED","Sessão local recusada.")
            return
        try:
            if self.path=="/upload":
                if self.server.operational:
                    self.receive_operational()
                else:
                    self.receive_fixture()
                return
            if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
                raise ValueError("Formato recusado.")
            size=self._body_length()
            if not 0<size<=(MAX_QUAL_REQUEST if self.path=="/qualification" else MAX_REQUEST):
                raise ValueError("Tamanho inválido.")
            body=bytearray()
            deadline=time.monotonic()+5
            while self._body_remaining:
                if time.monotonic()>deadline:
                    raise ValueError("Tempo de solicitação excedido.")
                chunk=self._read_body(self._body_remaining)
                if not chunk:
                    raise ValueError("Corpo incompleto.")
                body.extend(chunk)
            req=json.loads(body)
            if type(req) is not dict:
                raise ValueError("Solicitação inválida.")
            op=req.get("op")
            session=self.server.session
            from .generation_workflow import OPERATIONS, PREPARE, validate_request as validate_generation_request
            if (self.path=="/qualification") != (op==PREPARE):
                raise ValueError("Canal de qualificação inválido.")
            if op in OPERATIONS:
                if not getattr(session,"released",False):
                    raise ValueError("Geração indisponível.")
                validate_generation_request(req)
                value={"job":session.submit(req)}
            elif op=="status":
                value=session.status()
            elif op=="fixtures":
                value={"environments":[e.value for e in Environment],"max_files":IngestLimits().max_files,
                       "operational":self.server.operational,"released":getattr(session,"released",False)}
            elif op=="upload_reset":
                if session.status()["phase"] not in ("ready","done","error"):
                    raise UploadRejected("UPLOAD_BUSY","Existe uma operação em andamento.")
                self.server.stage.reset()
                if self.server.reservations is not None:
                    self.server.reservations.reset()
                value={"ok":True}
            elif op=="upload_check":
                name=req.get("name")
                if type(name) is not str:
                    raise UploadRejected("UPLOAD_NAME","Nome de arquivo inválido.")
                if self.server.operational:
                    if session.status()["phase"] not in ("ready","done","error"):
                        raise UploadRejected("UPLOAD_BUSY","Existe uma operação em andamento.")
                    value={"ok":True,"id":self.server.reservations.reserve(name,req.get("size"))}
                else:
                    self.server.stage.remove(name)
                    self.check_fixture(name,req.get("size"))
                    value={"ok":True}
            elif op=="cancel":
                session.request_cancel()
                value={"ok":True}
            elif op=="close":
                if session.status()["phase"] in ("busy","opening"):
                    raise ValueError("Finalize ou cancele a operação antes de sair.")
                self.server.closing=True
                value={"ok":True}
            elif op in ("ingest","query","lot","reanalyze","verify_sources","controlled_memory_check"):
                if op=="controlled_memory_check":
                    if not getattr(session,"released",False):
                        raise ValueError("Operação indisponível.")
                    from .controlled_memory import validate_request
                    validate_request(req)
                if op=="verify_sources":
                    identifier(req.get("id"))
                if op=="reanalyze" and not getattr(session,"released",False):
                    raise ValueError("Operação indisponível.")
                if op=="ingest":
                    zips,scripts=req.get("zips",[]),req.get("scripts",[])
                    if type(zips) is not list or type(scripts) is not list:
                        raise ValueError("Seleção inválida.")
                    names=zips+scripts
                    if not names or len(names)>IngestLimits().max_files or not all(type(n) is str and n in self.server.stage.entries for n in names):
                        raise ValueError("Arquivo não enviado.")
                    if self.server.reservations is not None and self.server.reservations.pending:
                        raise ValueError("Transferências pendentes.")
                    req["_staged"]=self.server.stage.select(names)
                value={"job":session.submit(req)}
                if op=="ingest":
                    self.server.stage.detach()
            else:
                raise ValueError("Operação indisponível.")
            self.json_reply(200,value)
        except UploadRejected as exc:
            self.reject(400,exc.code,str(exc))
        except (StageError,WindowsControlError):
            self.reject(400,"UPLOAD_STORAGE","Área privada ou limite de armazenamento indisponível. Confira o espaço e reinicie a sessão se necessário.")
        except (ValueError,KeyError,TypeError,UnicodeError,RecursionError):
            self.reject(400,"REQUEST_INVALID","Solicitação inválida ou operação indisponível.")
        except OSError:
            self.close_connection=True
            self.reject(400,"TRANSFER_INTERRUPTED","Transferência interrompida. Selecione os arquivos e tente novamente.")

    def check_fixture(self,name,size):
        if self.server.session.status()["phase"] not in ("ready","done","error"):
            raise UploadRejected("UPLOAD_BUSY","Existe uma operação em andamento.")
        if name not in self.server.approved:
            raise UploadRejected("UPLOAD_NOT_APPROVED","Use o arquivo sintético original do workspace deste gate. Arquivos externos ainda não estão liberados.")
        expected,digest=self.server.approved[name]
        limit=IngestLimits().max_archive_bytes if name.endswith(".zip") else 8*1024**2
        if type(size) is not int or not 0<size<=limit:
            raise UploadRejected("UPLOAD_LIMIT","Tamanho do arquivo fora do limite permitido.")
        if size!=expected:
            raise UploadRejected("UPLOAD_SIZE","O tamanho difere do arquivo sintético autorizado. Selecione a fixture deste workspace.")
        self.server.stage.budget(name,size)
        return digest

    def receive_operational(self):
        if self.server.session.status()["phase"] not in ("ready","done","error"):
            raise UploadRejected("UPLOAD_BUSY","Existe uma operação em andamento.")
        ids=self.headers.get_all("X-Upload-Id",[])
        if len(ids)!=1 or self.headers.get_content_type()!="application/octet-stream":
            raise UploadRejected("UPLOAD_FORMAT","Transferência inválida.")
        size=self._body_length()
        try:
            name=self.server.reservations.consume(ids[0],size)
        except ValueError:
            raise UploadRejected("UPLOAD_NOT_APPROVED","Transferência não autorizada ou expirada.") from None
        actual=hashlib.sha256()
        deadline=time.monotonic()+120
        with self.server.stage.writer(name,size,None,key=ids[0]) as stream:
            while self._body_remaining:
                remaining=deadline-time.monotonic()
                if remaining<=0:
                    raise UploadRejected("UPLOAD_TIMEOUT","Tempo de transferência excedido.")
                self.connection.settimeout(min(5,remaining))
                block=self._read_body(min(self._body_remaining,64*1024))
                if not block:
                    raise UploadRejected("UPLOAD_INCOMPLETE","Transferência incompleta.")
                stream.write(block)
                actual.update(block)
        if not compare_digest(self.server.stage.entries[ids[0]].expected_sha256,actual.hexdigest()):
            self.server.stage.remove(ids[0])
            raise UploadRejected("UPLOAD_HASH","Integridade da transferência não confirmada.")
        self.json_reply(200,{"id":ids[0],"bytes":size,"verified":True})

    def receive_fixture(self):
        # The candidate keeps the manifest gate, but processes the uploaded bytes.
        names=self.headers.get_all("X-Artifact-Name",[])
        if len(names)!=1:
            raise UploadRejected("UPLOAD_NAME","Nome de arquivo inválido.")
        name=names[0]
        self.server.stage.remove(name)
        if self.headers.get_content_type()!="application/octet-stream":
            raise UploadRejected("UPLOAD_FORMAT","Formato de transferência inválido.")
        try:
            size=self._body_length()
        except ValueError:
            raise UploadRejected("UPLOAD_LENGTH","Comprimento da transferência inválido.") from None
        digest=self.check_fixture(name,size)
        actual=hashlib.sha256()
        deadline=time.monotonic()+120
        with self.server.stage.writer(name,size,digest) as stream:
            while self._body_remaining:
                remaining=deadline-time.monotonic()
                if remaining<=0:
                    raise UploadRejected("UPLOAD_TIMEOUT","Tempo de transferência excedido.")
                self.connection.settimeout(min(5,remaining))
                block=self._read_body(min(self._body_remaining,64*1024))
                if not block:
                    raise UploadRejected("UPLOAD_INCOMPLETE","Transferência incompleta.")
                stream.write(block)
                actual.update(block)
            if not compare_digest(actual.hexdigest(),digest):
                raise UploadRejected("UPLOAD_HASH","O conteúdo difere da fixture autorizada. Selecione o arquivo original deste workspace.")
        self.json_reply(200,{"name":name,"bytes":size,"verified":True})


def launch(workspace,repository_root,*,ui="legacy"):
    sources=verify_workspace(workspace,repository_root=repository_root)
    with open_stage(workspace) as stage:
        session=Session(workspace,repository_root,stage)
        _serve(session,sources,stage,ui=ui)


def _launch_analysis_candidate(workspace,repository_root):
    """Synthetic OP1 acceptance entry; never use for operational data."""
    from .operational_workspace import open_analysis_workspace
    with open_analysis_workspace(workspace,repository_root) as root:
        with open_stage(root) as stage:
            _serve(Session(root,repository_root,stage,operational=True),{},stage)


def _serve(session,sources,stage,*,ui="legacy"):
    with LocalServer(session,sources,stage,ui=ui) as server:
        session.worker.start()
        try:
            if session.released:
                while session.status()["phase"]=="opening":
                    time.sleep(.05)
                if session.status()["phase"]!="ready":
                    raise RuntimeError("Armazenamento de análise indisponível.")
            url="http://"+server.host+"/#"+server.token
            print("Workbench local iniciado. Use Encerrar sessão na interface ou Ctrl+C neste console.",flush=True)
            if not webbrowser.open(url,new=1):
                print("Abra o endereço local exibido nesta sessão:",url,flush=True)
            while not server.closing:
                server.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            session.close()
