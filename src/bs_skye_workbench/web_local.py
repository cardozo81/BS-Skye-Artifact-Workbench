"""Offline loopback HTML candidate. Only manifest-verified synthetic fixtures."""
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
from .domain.contracts import LoadMode, LoadContext, Environment
from .persistence.storage import _open_candidate
from .reporting import report_rows
from .web_queries import fields, field_detail, properties, text_preview, batch_review, audit_overview, element_attributes, artifact_versions, catalog_versions, catalog_fields, PAGE
from .timekeeping import format_utc
from .config import IngestLimits

VERSION = "O2-web-ds1-upload-fix"
MAX_REQUEST = 16 * 1024
MAX_RESPONSE = 8 * 1024**2
MAX_REJECT_DRAIN = 64 * 1024
REJECT_DRAIN_SECONDS = 2.0
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def authorized(headers, host, token):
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
    if method=="catalog_versions":
        return catalog_versions(ops._db,after=after,search=request.get("search"),root=request.get("root"),
                                origin=request.get("origin"),day=request.get("day"),version=request.get("version"))
    if method=="catalog_fields":
        return catalog_fields(ops._db,identifier(request.get("id")),after)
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
    if method in ("fields","items","batch","scripts","sql_coverage","definition_coverage","root_coverage","sql_roots","executions","audit"):
        if ops._db.execute("SELECT mode FROM loads WHERE id=?",(key,)).fetchone()!=(mode.value,):
            raise ValueError("Carga não pertence ao módulo.")
    if method=="fields":
        return fields(ops._db,key,after)
    if method=="field_detail":
        return field_detail(ops._db,key)
    if method=="properties":
        return properties(ops._db,key,after)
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
        rows=getattr(catalog,method)(key,after=after,limit=PAGE)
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
                                                     "definition_coverage","root_coverage","sql_roots"):
        return getattr(correlation,method)(key,after=after,limit=PAGE)
    raise ValueError("Consulta indisponível.")


class Session:
    """One connection, one queued operation; UI may poll/cancel while processing."""
    def __init__(self,workspace,repository_root):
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
        state=self.status()
        if state["phase"]=="busy" and state.get("operation")=="ingest":
            self.cancel.set()

    def run(self):
        try:
            with _open_candidate(self.workspace/"catalog-data",repository_root=self.repository_root,app_version=VERSION) as ops:
                catalog=CatalogService(ops)
                correlation=CorrelationService(ops)
                self.change(phase="ready")
                while True:
                    request=self.queue.get()
                    if request is None:
                        return
                    try:
                        if request["op"]=="query":
                            result=query(ops,catalog,correlation,request)
                        elif request["op"]=="ingest":
                            mode=LoadMode(request.get("mode"))
                            context=LoadContext(mode,Environment(request.get("origin")),
                                Environment(request.get("destination")) if mode is LoadMode.CORRELATION else None)
                            allowed=verify_workspace(self.workspace,repository_root=self.repository_root)
                            zips=selected_paths(request.get("zips"),allowed,".zip")
                            scripts=selected_paths(request.get("scripts"),allowed,".sql") if mode is LoadMode.CORRELATION else []
                            if len(zips)+len(scripts)>IngestLimits().max_files:
                                raise ValueError("Limite de lote.")
                            options={"progress":lambda done,total:self.change(done=done,total=total),
                                     "cancelled":self.cancel.is_set}
                            result=(catalog.ingest(context,zips,**options) if mode is LoadMode.CATALOG
                                    else correlation.ingest(context,zips,scripts,**options))
                            result={"load":result.load_id,"succeeded":result.succeeded,"failed":result.failed,
                                    "cancelled":result.cancelled}
                        else:
                            raise ValueError("Operação inválida.")
                        self.change(phase="done",result=result)
                    except Exception:
                        self.change(phase="error",message="Operação não concluída. Confira a seleção ou o armazenamento local.")
        except Exception:
            self.change(phase="fatal",message="Não foi possível abrir o armazenamento sintético.")

    def close(self):
        self.cancel.set()
        if self.worker.is_alive():
            self.queue.put(None)
            self.worker.join()


class LocalServer(HTTPServer):
    def __init__(self,session,sources):
        self.session=session
        self.token=token_urlsafe(32)
        from .transport import open_local_source
        self.approved={}
        for p in sources.values():
            with open_local_source(p) as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
                size=stream.tell()
            self.approved[p.name]=(size,digest)
        self.verified=set()
        self.assets={route:((Path(__file__).with_name("web_assets")/name).read_bytes(),mime)
                     for route,(name,mime) in ASSETS.items()}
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
        if self.headers.get("Host")!=self.server.host:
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
        if self.path not in ("/api","/upload") or not authorized(self.headers,self.server.host,self.server.token):
            self.reject(403,"SESSION_REFUSED","Sessão local recusada.")
            return
        try:
            if self.path=="/upload":
                self.receive_fixture()
                return
            if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
                raise ValueError("Formato recusado.")
            size=self._body_length()
            if not 0<size<=MAX_REQUEST:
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
            if op=="status":
                value=session.status()
            elif op=="fixtures":
                value={"environments":[e.value for e in Environment],"max_files":IngestLimits().max_files}
            elif op=="upload_reset":
                if session.status()["phase"] not in ("ready","done","error"):
                    raise UploadRejected("UPLOAD_BUSY","Existe uma operação em andamento.")
                self.server.verified.clear()
                value={"ok":True}
            elif op=="upload_check":
                name=req.get("name")
                if type(name) is not str:
                    raise UploadRejected("UPLOAD_NAME","Nome de arquivo inválido.")
                self.server.verified.discard(name)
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
            elif op in ("ingest","query"):
                if op=="ingest":
                    zips,scripts=req.get("zips",[]),req.get("scripts",[])
                    if type(zips) is not list or type(scripts) is not list:
                        raise ValueError("Seleção inválida.")
                    names=zips+scripts
                    if not names or len(names)>IngestLimits().max_files or not all(type(n) is str and n in self.server.verified for n in names):
                        raise ValueError("Arquivo não enviado.")
                value={"job":session.submit(req)}
                if op=="ingest":
                    self.server.verified.clear()
            else:
                raise ValueError("Operação indisponível.")
            self.json_reply(200,value)
        except UploadRejected as exc:
            self.reject(400,exc.code,str(exc))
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
        return digest

    def receive_fixture(self):
        # Real transfer of approved synthetic bytes, with no untrusted staging.
        name=self.headers.get("X-Artifact-Name")
        self.server.verified.discard(name)
        if self.headers.get_content_type()!="application/octet-stream":
            raise UploadRejected("UPLOAD_FORMAT","Formato de transferência inválido.")
        try:
            size=self._body_length()
        except ValueError:
            raise UploadRejected("UPLOAD_LENGTH","Comprimento da transferência inválido.") from None
        digest=self.check_fixture(name,size)
        actual=hashlib.sha256()
        deadline=time.monotonic()+120
        while self._body_remaining:
            if time.monotonic()>deadline:
                raise UploadRejected("UPLOAD_TIMEOUT","Tempo de transferência excedido.")
            block=self._read_body(min(self._body_remaining,64*1024))
            if not block:
                raise UploadRejected("UPLOAD_INCOMPLETE","Transferência incompleta.")
            actual.update(block)
        if not compare_digest(actual.hexdigest(),digest):
            raise UploadRejected("UPLOAD_HASH","O conteúdo difere da fixture autorizada. Selecione o arquivo original deste workspace.")
        self.server.verified.add(name)
        self.json_reply(200,{"name":name,"bytes":size,"verified":True})


def launch(workspace,repository_root):
    sources=verify_workspace(workspace,repository_root=repository_root)
    session=Session(workspace,repository_root)
    with LocalServer(session,sources) as server:
        session.worker.start()
        try:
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
