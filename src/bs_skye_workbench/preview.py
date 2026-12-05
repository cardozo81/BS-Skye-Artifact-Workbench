"""Interface candidata nativa, exclusivamente para workspace sintético."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import queue
import threading

from .catalog import CatalogService
from .config import IngestLimits
from .domain.contracts import Environment, LoadContext, LoadMode
from .persistence.storage import _open_candidate
from .timekeeping import format_utc
from .windows import local_path

VERSION = "O2-candidate-ux3"
PAGE = 100
SECTION_LABELS = {"CURRENT":"Estrutura atual","HISTORY":"Histórico do Editor","COMMENTS":"Comentários do Editor"}
STATE_LABELS = {"SUCCEEDED":"Processado","FAILED":"Falhou","CANCELLED":"Cancelado","PENDING":"Pendente",
                "INDETERMINATE":"Indeterminado","UNSUPPORTED":"Não suportado","PRESENT":"Presente",
                "ABSENT":"Ausente","EMPTY":"Vazio","AMBIGUOUS":"Ambíguo","UNRESOLVED":"Não resolvido",
                "EMPTY_LITERAL":"Literal vazio","NONEMPTY_LITERAL":"Literal preenchido","EXPRESSION":"Expressão",
                "NULL":"NULL","UNKNOWN":"Desconhecido", "STRUCTURAL_CANDIDATE_REVIEW_REQUIRED":"Candidato estrutural — revisar",
                "PAIR_OBSERVED_UNCONFIRMED":"Par observado — não confirmado","ATTRIBUTE_NOT_OBSERVED":"Atributo não observado",
                "ROOT_NOT_OBSERVED":"Raiz não observada","NO_PAIR_OBSERVED_INCOMPLETE_SCOPE":"Sem par observado — escopo incompleto",
                "AMBIGUOUS_ROOT_OBSERVED":"Raiz ambígua","AMBIGUOUS_ATTRIBUTE_OBSERVED":"Atributo ambíguo",
                "AMBIGUOUS_SQL_PAIR_OBSERVED":"Par SQL ambíguo","BRICK_CONTEXT_MISMATCH":"Brick divergente",
                "TEXT_ID_MISMATCH":"Text-ID divergente","ATTRIBUTE_MISSING_OR_AMBIGUOUS":"Atributo ausente ou ambíguo",
                "BRICK_MISSING_OR_AMBIGUOUS":"Brick ausente ou ambíguo","DEFINITION_NOT_OBSERVED":"Definition não observada",
                "DEFINITION_AMBIGUOUS":"Definition ambígua","DEFINITION_IDENTITY_UNCONFIRMED":"Identidade da Definition não confirmada",
                "DEFAULT_NOT_RESOLVED_NONEMPTY":"Default direto não resolvido ou vazio","SQL_VALUE_NOT_EMPTY_LITERAL":"Valor SQL não é literal vazio",
                "GENERATOR_UNCONFIRMED":"Gerador não confirmado","LEGACY_OR_UNSUPPORTED":"Formato anterior ou não suportado"}
REPORT_NAV = (
    ("Resumo do resultado", "report"), ("Arquivos Definition (ZIP)", "items"),
    ("Arquivos SQL", "scripts"), ("Comparação: SQL → Definition", "sql_coverage"),
    ("Comparação: Definition → SQL", "definition_coverage"),
    ("Identidades das Definitions (raízes)", "root_coverage"),
    ("Identidades nos SQLs (raízes)", "sql_roots"),
    ("Diagnóstico: execuções", "executions"), ("Diagnóstico: auditoria", "audit"),
)
CATALOG_NAV = (("Arquivos Definition (ZIP)", "items"),
               ("Diagnóstico: execuções", "executions"), ("Diagnóstico: auditoria", "audit"))
VIEW_HELP = {
    "loads": ("Histórico de cargas", "Escolha uma carga para consultar seus resultados. Cada carga preserva os arquivos e o ambiente usados."),
    "report": ("Resumo da correlação", "Confira os resultados antes de investigar divergências. Candidato estrutural não significa autorização de geração."),
    "items": ("Arquivos Definition (ZIP)", "Confira o resultado por arquivo. Abra um ZIP processado para consultar seus documentos."),
    "snapshots": ("Documentos do ZIP", "Selecione Product/Definition para estruturas atuais, History para histórico do Editor ou Comments para comentários."),
    "nodes": ("Elementos do documento", "Selecione um elemento para consultar texto, propriedades, relações ou o valor default resolvido."),
    "text_fragments": ("Texto / valor literal", "O texto é preservado; espaços, zero e false não são valores ausentes. Fragmentos longos podem ocupar várias páginas."),
    "attributes": ("Propriedades XML", "Atributos XML do elemento selecionado, como nome ou classificação."),
    "relations": ("Relações da Definition", "Referências locais e estado de resolução. Abra o destino quando houver referência resolvida."),
    "executions": ("Execuções da carga", "Tempos, estados e códigos de processamento desta carga."),
    "audit": ("Auditoria da carga", "Eventos registrados, operador Windows e data/hora."),
    "scripts": ("Arquivos SQL", "Confira quais scripts foram analisados. Abra um arquivo para ver os blocos reconhecidos."),
    "blocks": ("Blocos reconhecidos", "Selecione um bloco para ver os papéis observados e a evidência estrutural."),
    "block_detail": ("Evidência do bloco", "Identidades, Text-ID, brick e intervalos de bytes. Use Registro completo para ler todos os campos."),
    "projections": ("Colunas e projeções", "Associação das colunas às expressões originais; intervalos em bytes, sem alteração do script."),
    "sql_coverage": ("SQL → Definition", "Para cada bloco SQL, veja se a identidade foi observada na Definition e o resultado da revisão estrutural."),
    "definition_coverage": ("Definition → SQL", "Para cada atributo da Definition, veja se foi observado um par SQL; ausência não prova divergência se o escopo é incompleto."),
    "root_coverage": ("Identidades das Definitions", "Compare as identidades raiz dos ZIPs com os blocos SQL observados."),
    "sql_roots": ("Identidades nos SQLs", "Veja as raízes observadas em cada bloco SQL e quantas Definitions correspondem."),
}
# Ação primária depende da visão e do registro, nunca de um botão genérico.
def primary_action(method, row, correlation=False):
    if row is None:
        return None
    if method=="loads":
        return ("Abrir resultado da carga", "report" if correlation else "items", (row[0],), {})
    if method=="items" and row[3]=="SUCCEEDED":
        return ("Ver documentos do ZIP", "snapshots", (row[0],), {})
    if method=="snapshots":
        section={"History":"HISTORY","Comments":"COMMENTS"}.get(row[4],"CURRENT")
        return ("Ver conteúdo do documento", "nodes", (row[0],), {"section":section})
    if method=="nodes":
        return ("Ver texto do elemento", "text_fragments", (row[0],), {})
    if method=="relations" and row[3] is not None:
        return ("Ver texto da referência", "text_fragments", (row[3],), {})
    if method=="scripts" and row[2] in ("INDETERMINATE","UNSUPPORTED"):
        return ("Ver blocos do script", "blocks", (row[0],), {})
    if method in ("blocks","sql_coverage","sql_roots"):
        return ("Ver evidência do bloco", "block_detail", (row[0],), {})
    if method=="block_detail":
        return ("Ver colunas e projeções", "projections", (row[0],), {})
    if method=="root_coverage":
        return ("Ver estrutura da Definition", "nodes", (row[0],), {"section":"CURRENT"})
    if method=="definition_coverage":
        return ("Ver propriedades do atributo", "attributes", (row[0],), {})
    return None


def input_ready(origin, zips, correlation=False, destination="", scripts=()):
    return bool(origin and zips and (not correlation or (destination and scripts))
                and len(zips)+len(scripts)<=IngestLimits().max_files)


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


@dataclass(frozen=True)
class Selection:
    paths: tuple[Path,...] = ()

    def add(self, values, allowed):
        paths = list(self.paths)
        for value in values:
            key = str(Path(value)).casefold()
            if key not in allowed:
                raise ValueError("Selecione somente fixtures do workspace de teste.")
            path = allowed[key]
            if path not in paths:
                paths.append(path)
        if len(paths)>IngestLimits().max_files:
            raise ValueError("Quantidade de arquivos acima do limite.")
        return Selection(tuple(paths))

    def remove(self, indices):
        excluded=set(indices)
        return Selection(tuple(path for i,path in enumerate(self.paths) if i not in excluded))


class Worker(threading.Thread):
    """A conexão SQLite é criada e usada exclusivamente nesta thread."""
    def __init__(self, data_dir, repository_root, sources, *, correlation=False):
        super().__init__(daemon=False)
        self.data_dir,self.repository_root,self.sources=data_dir,repository_root,sources
        self.correlation=correlation
        self.requests=queue.Queue()
        self.events=queue.Queue()
        self.cancel=threading.Event()

    def run(self):
        try:
            with _open_candidate(self.data_dir,repository_root=self.repository_root,app_version=VERSION) as ops:
                service=CatalogService(ops)
                from .correlation import CorrelationService
                correlation_service=CorrelationService(ops) if self.correlation else None
                self.events.put(("ready",None))
                while True:
                    action,args=self.requests.get()
                    if action=="stop":
                        return
                    try:
                        if action=="ingest":
                            paths,environment=args
                            # Revalidar integridade imediatamente antes de consumir.
                            allowed=verify_workspace(self.data_dir.parent,repository_root=self.repository_root)
                            paths=Selection().add(paths,allowed).paths
                            result=service.ingest(
                                LoadContext(LoadMode.CATALOG,Environment(environment)),paths,
                                progress=lambda done,total:self.events.put(("progress",(done,total))),
                                cancelled=self.cancel.is_set)
                            self.events.put(("result",result))
                        elif action=="correlate" and self.correlation:
                            definitions,scripts,origin,destination=args
                            allowed=verify_workspace(self.data_dir.parent,repository_root=self.repository_root)
                            definitions=Selection().add(definitions,allowed).paths
                            scripts=Selection().add(scripts,allowed).paths
                            result=correlation_service.ingest(
                                LoadContext(LoadMode.CORRELATION,Environment(origin),Environment(destination)),
                                definitions,scripts,
                                progress=lambda done,total:self.events.put(("progress",(done,total))),
                                cancelled=self.cancel.is_set)
                            self.events.put(("result",result))
                        elif action=="query":
                            method,pos,kwargs=args
                            correlation_methods={"loads","scripts","blocks","block_detail","projections","sql_coverage","definition_coverage","root_coverage","sql_roots","report"}
                            catalog_methods={"loads","items","snapshots","nodes","text_fragments","attributes","relations","executions","audit"}
                            if self.correlation and method in correlation_methods:
                                if method=="report":
                                    from .reporting import report_rows
                                    data=report_rows(correlation_service.summary(*pos))
                                else:
                                    data=getattr(correlation_service,method)(*pos,**kwargs)
                            elif method in catalog_methods:
                                data=getattr(service,method)(*pos,**kwargs)
                            else:
                                raise ValueError("Consulta não autorizada.")
                            self.events.put(("rows",data))
                    except Exception:
                        self.events.put(("error","Operação não concluída. Verifique o workspace e o estado da carga."))
        except Exception:
            self.events.put(("fatal","Não foi possível abrir o armazenamento sintético."))
        finally:
            self.events.put(("stopped",None))


def launch(workspace: Path, *, repository_root: Path, correlation=False):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    workspace=Path(workspace)
    sources=verify_workspace(workspace,repository_root=repository_root)
    zip_sources={k:p for k,p in sources.items() if p.suffix.lower()==".zip"}
    sql_sources={k:p for k,p in sources.items() if p.suffix.lower()==".sql"}
    if correlation and not sql_sources:
        raise ValueError("Workspace O2 sem fixtures SQL.")
    root=tk.Tk()
    root.title("BS Skye | Correlação Definition × SQL — validação sintética" if correlation else "BS Skye | Catálogo de Definitions — validação sintética")
    root.geometry("1180x760")
    root.minsize(930,640)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame",background="#f2f5f8")
    style.configure("TLabel",background="#f2f5f8",foreground="#24364a",font=("Segoe UI",10))
    style.configure("Title.TLabel",font=("Segoe UI Semibold",20),foreground="#17354b")
    style.configure("TButton",font=("Segoe UI",10),padding=7)
    style.configure("Treeview",rowheight=27,font=("Segoe UI",10))
    style.configure("Treeview.Heading",font=("Segoe UI Semibold",10))
    shell=ttk.Frame(root,padding=22)
    shell.pack(fill="both",expand=True)
    ttk.Label(shell,text="Correlação Definition × SQL" if correlation else "Catálogo de Definitions",style="Title.TLabel").pack(anchor="w")
    ttk.Label(shell,text="Somente fixtures sintéticas • análise estática • geração SQL bloqueada").pack(anchor="w",pady=(3,14))
    tabs=ttk.Notebook(shell)
    tabs.pack(fill="both",expand=True)
    ingest=ttk.Frame(tabs,padding=16)
    consult=ttk.Frame(tabs,padding=16)
    tabs.add(ingest,text="1. Preparar carga")
    tabs.add(consult,text="2. Consultar resultados")
    status=tk.StringVar(value="Abrindo armazenamento local…")
    ttk.Label(shell,textvariable=status).pack(anchor="w",pady=(10,0))
    environment=tk.StringVar()
    ttk.Label(ingest,text="Etapa 1 — Origem e arquivos Definition (ZIP)",style="Title.TLabel").pack(anchor="w")
    ttk.Label(ingest,text="Informe o ambiente de onde vieram as Definitions; adicione os ZIPs a analisar.").pack(anchor="w")
    ttk.Label(ingest,text="Ambiente de origem").pack(anchor="w")
    combo=ttk.Combobox(ingest,values=[e.value for e in Environment],textvariable=environment,state="readonly",width=16)
    combo.pack(anchor="w",pady=(4,12))
    ttk.Label(ingest,text="Arquivos selecionados (originais preservados)").pack(anchor="w")
    listing=tk.Listbox(ingest,selectmode="extended",exportselection=False,height=4 if correlation else 10,font=("Segoe UI",10))
    listing.pack(fill="both",expand=True,pady=5)
    selection=Selection()
    sql_selection=Selection()
    destination=tk.StringVar()
    if correlation:
        ttk.Label(ingest,text="Etapa 2 — Destino e scripts SQL",style="Title.TLabel").pack(anchor="w",pady=(6,0))
        ttk.Label(ingest,text="Informe o ambiente ao qual os scripts se destinam; adicione os SQLs para comparar.").pack(anchor="w")
        destination_combo=ttk.Combobox(ingest,values=[e.value for e in Environment],textvariable=destination,state="readonly",width=16)
        destination_combo.pack(anchor="w")
        ttk.Label(ingest,text="Scripts SQL selecionados").pack(anchor="w",pady=(8,0))
        sql_listing=tk.Listbox(ingest,selectmode="extended",exportselection=False,height=4,font=("Segoe UI",10))
        sql_listing.pack(fill="both",expand=True,pady=5)
    def render():
        listing.delete(0,"end")
        for p in selection.paths:
            listing.insert("end",f"{p.name}   |   {p.stat().st_size:,} bytes")
        if correlation:
            sql_listing.delete(0,"end")
            for p in sql_selection.paths:
                sql_listing.insert("end",f"{p.name}   |   {p.stat().st_size:,} bytes")
        update_controls()
    def add():
        nonlocal selection
        chosen=filedialog.askopenfilenames(parent=root,initialdir=str(workspace),filetypes=[("Definition ZIP","*.zip")])
        try:
            selection=selection.add(chosen,zip_sources)
            render()
        except (ValueError,OSError):
            messagebox.showerror("Seleção inválida","Use exclusivamente as fixtures sintéticas autorizadas.",parent=root)
    def remove():
        nonlocal selection
        selection=selection.remove(listing.curselection())
        render()

    def add_sql():
        nonlocal sql_selection
        chosen=filedialog.askopenfilenames(parent=root,initialdir=str(workspace),filetypes=[("Script SQL","*.sql")])
        try:
            sql_selection=sql_selection.add(chosen,sql_sources)
            render()
        except (ValueError,OSError):
            messagebox.showerror("Seleção inválida","Use exclusivamente fixtures SQL.",parent=root)

    def remove_sql():
        nonlocal sql_selection
        sql_selection=sql_selection.remove(sql_listing.curselection())
        render()

    controls=ttk.Frame(ingest)
    controls.pack(fill="x",pady=8,before=listing)
    add_button=ttk.Button(controls,text="Adicionar ZIPs",command=add)
    add_button.pack(side="left")
    remove_button=ttk.Button(controls,text="Remover ZIPs",command=remove)
    remove_button.pack(side="left",padx=8)
    extra_buttons=[]
    if correlation:
        sql_controls=ttk.Frame(ingest)
        sql_controls.pack(fill="x",before=sql_listing)
        for label,command in [("Adicionar SQLs",add_sql),("Remover SQLs",remove_sql)]:
            button=ttk.Button(sql_controls,text=label,command=command)
            button.pack(side="left",padx=4)
            extra_buttons.append(button)
    footer=ttk.Frame(ingest)
    footer.pack(side="bottom",fill="x",pady=5,before=combo)
    readiness=tk.StringVar(value="")
    ttk.Label(footer,textvariable=readiness,wraplength=700).pack(anchor="w",pady=3)
    progress=ttk.Progressbar(footer,mode="determinate")
    progress.pack(side="bottom",fill="x",pady=5)
    worker=Worker(workspace/"catalog-data",repository_root,sources,correlation=correlation)
    busy=True
    processing=False
    closing=False

    def start():
        nonlocal processing
        if busy or not input_ready(environment.get(),selection.paths,correlation,destination.get(),sql_selection.paths):
            messagebox.showwarning("Revisar carga","Selecione os ambientes e grupos de arquivos exigidos, respeitando o limite do lote.",parent=root)
            return
        confirmation=f"Processar {len(selection.paths)} ZIP(s), origem {environment.get()}?"
        if correlation:
            confirmation+=f"\n{len(sql_selection.paths)} SQL(s), destino {destination.get()}.\nAnálise somente; geração bloqueada."
        if not messagebox.askyesno("Confirmar carga",confirmation,parent=root):
            return
        worker.cancel.clear()
        progress.configure(value=0,maximum=len(selection.paths)+len(sql_selection.paths))
        processing=True
        set_busy(True)
        status.set("Processando arquivos…")
        if correlation:
            worker.requests.put(("correlate",(selection.paths,sql_selection.paths,environment.get(),destination.get())))
        else:
            worker.requests.put(("ingest",(selection.paths,environment.get())))

    start_button=ttk.Button(footer,text="Revisar e processar carga",command=start)
    start_button.pack(side="right")
    cancel_button=ttk.Button(footer,text="Cancelar processamento",command=worker.cancel.set)
    cancel_button.pack(side="right",padx=8)

    trail=ttk.Frame(consult)
    trail.pack(fill="x",pady=(0,4))
    active_load=None
    load_context=tk.StringVar(value="Selecione uma carga no histórico.")
    ttk.Label(trail,textvariable=load_context).pack(anchor="w")
    heading=tk.StringVar(value="Histórico de cargas")
    ttk.Label(trail,textvariable=heading,style="Title.TLabel").pack(anchor="w")
    help_text=tk.StringVar(value=VIEW_HELP["loads"][1])
    ttk.Label(trail,textvariable=help_text,wraplength=820).pack(anchor="w",pady=(2,4))
    breadcrumb=tk.StringVar(value="Histórico")
    ttk.Label(trail,textvariable=breadcrumb,wraplength=820).pack(anchor="w")
    table_frame=ttk.Frame(consult)
    # A tabela recebe apenas o espaço restante após os controles de navegação.
    table=ttk.Treeview(table_frame,show="headings",selectmode="browse")
    vertical=ttk.Scrollbar(table_frame,orient="vertical",command=table.yview)
    horizontal=ttk.Scrollbar(table_frame,orient="horizontal",command=table.xview)
    table.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
    table.grid(row=0,column=0,sticky="nsew")
    vertical.grid(row=0,column=1,sticky="ns")
    horizontal.grid(row=1,column=0,sticky="ew")
    table_frame.rowconfigure(0,weight=1)
    table_frame.columnconfigure(0,weight=1)
    nav=ttk.Frame(consult)
    nav.pack(fill="x",pady=(2,4))
    specs={
        "loads":("ID","Ambiente","Criação (São Paulo)","Operador","Itens","Aprovados"),
        "items":("ID","Ordem","Arquivo","Estado","Código"),
        "snapshots":("ID","Membro","UUID raiz","Identidade","Documento"),
        "nodes":("ID","Pai","Elemento","Namespace","UUID","Identidade","Default","Nó de valor"),
        "text_fragments":("Sequência","Texto"),
        "attributes":("Propriedade","Valor"),
        "relations":("ID","Relação","UUID referência","Nó destino","Estado"),
        "executions":("ID","Operação","Início","Término","Duração (ms)","Estado","Código"),
        "audit":("ID","Data","Operador","Evento","Execução"),
    }
    if correlation:
        specs.update({
            "loads":("ID","Origem","Destino","Criação (São Paulo)","ZIPs","SQLs","Cobertura"),
            "report":("Indicador","Resultado"),
            "scripts":("ID","Script","Estado","Código","Encoding"),
            "blocks":("ID","Bloco","Estado","Código","Valor SQL"),
            "block_detail":("ID","UUID raiz observado","UUID atributo observado","Marcador início","Marcador fim","SQL início","SQL fim","Valor início","Valor fim","Guard início","Guard fim","UUID brick","Text-ID cabeçalho","Brick cabeçalho","Text-ID SQL","Forma do valor","Revisão estrutural","Gerador início","Gerador fim","Comentário início","Comentário fim"),
            "projections":("Ordem","Coluna","Início byte","Fim byte"),
            "sql_coverage":("ID","Script","Bloco","Valor SQL","Observação SQL → Definition","Revisão estrutural"),
            "definition_coverage":("Nó","Definition","Identidade","Default","Observação Definition → SQL"),
            "root_coverage":("Snapshot","Definition","UUID raiz","Identidade","Blocos observados (não confirmados)"),
            "sql_roots":("ID","Script","Bloco","UUID raiz observado","Snapshots observados (não confirmados)"),
        })
    view=("loads",(),{})
    back_stack=[]
    rows=[]
    snapshot_id=None
    section=tk.StringVar(value=SECTION_LABELS["CURRENT"])
    section_label=ttk.Label(nav,text="Seção XML:")
    section_combo=ttk.Combobox(nav,textvariable=section,values=list(SECTION_LABELS.values()),state="readonly",width=21)

    def query(method,pos=(),kwargs=None,*,push=False):
        nonlocal view, snapshot_id, rows, active_load
        if busy:
            return
        if push:
            back_stack.append(view)
        if method=="loads":
            snapshot_id=None
            active_load=None
            back_stack.clear()
            load_context.set("Nenhuma carga aberta — escolha uma no histórico.")
        elif method=="nodes":
            snapshot_id=pos[0]
            section.set(SECTION_LABELS[(kwargs or {}).get("section","CURRENT")])
        view=(method,pos,dict(kwargs or {}))
        rows=[]
        table.delete(*table.get_children())
        heading.set(VIEW_HELP[method][0])
        help_text.set(VIEW_HELP[method][1])
        breadcrumb.set("  ›  ".join([VIEW_HELP[v[0]][0] for v in back_stack[-3:]]+[VIEW_HELP[method][0]]))
        if method in dict(nav_options).values():
            report_choice.set(next(label for label,key in nav_options if key==method))
        set_busy(True)
        worker.requests.put(("query",view))

    def refresh():
        query(*view)

    def back():
        if back_stack and not busy:
            method,pos,kw=back_stack.pop()
            query(method,pos,kw)

    def next_page():
        if len(rows)>=PAGE and view[0] not in ("attributes","report","block_detail"):
            method,pos,kw=view
            query(method,pos,{**kw,"after":rows[-1][0]},push=True)

    def selected():
        if busy:
            return None
        ids=table.selection()
        return rows[int(ids[0])] if ids and int(ids[0])<len(rows) else None

    def select_load(load_id,origin="",dest=""):
        nonlocal active_load, snapshot_id
        if active_load!=load_id:
            snapshot_id=None
            back_stack.clear()
        active_load=load_id
        load_context.set(f"Carga {load_id}"+(f"  |  Origem: {origin}" if origin else "")+(f"  |  Destino SQL: {dest}" if dest else ""))

    def drill(event=None):
        row=selected()
        action=primary_action(view[0],row,correlation)
        if action is None:
            return
        if view[0]=="loads":
            select_load(row[0],row[1],row[2] if correlation else "")
        _,method,pos,kw=action
        query(method,pos,kw,push=True)

    def node_detail(method):
        row=selected()
        if row is not None and view[0]=="nodes":
            if method=="default":
                if row[7] is not None:
                    query("text_fragments",(row[7],),push=True)
            else:
                query(method,(row[0],),push=True)

    def load_detail(method):
        if busy or active_load is None:
            return
        back_stack.clear()
        query(method,(active_load,))

    def choose_report(event=None):
        method=dict(nav_options).get(report_choice.get())
        if method is not None:
            load_detail(method)

    def full_value():
        row=selected()
        if row is None:
            return
        detail=tk.Toplevel(root)
        detail.title("Detalhes do registro")
        detail.geometry("750x460")
        text=tk.Text(detail,wrap="word",font=("Segoe UI",10))
        bar=ttk.Scrollbar(detail,orient="vertical",command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        text.pack(fill="both",expand=True)
        text.insert("1.0","\n\n".join(f"{title}:\n{'' if value is None else value}" for title,value in zip(specs[view[0]],row)))
        text.configure(state="disabled")

    def section_changed(event=None):
        if view[0]=="nodes" and not busy:
            query("nodes",view[1],{"section":next(k for k,v in SECTION_LABELS.items() if v==section.get())},push=True)

    section_combo.bind("<<ComboboxSelected>>",section_changed)
    table.bind("<Double-1>",drill)
    table.bind("<Return>",drill)
    table.bind("<<TreeviewSelect>>",lambda event:update_controls())
    nav_options=REPORT_NAV if correlation else CATALOG_NAV
    report_choice=tk.StringVar(value=nav_options[0][0])
    load_nav=ttk.LabelFrame(consult,text="Consultar nesta carga",padding=4)
    load_nav.pack(fill="x",after=trail,pady=4)
    report_combo=ttk.Combobox(load_nav,textvariable=report_choice,values=[label for label,_ in nav_options],
                              state="readonly",width=40)
    report_combo.pack(side="left",fill="x",expand=True,padx=3)
    report_button=ttk.Button(load_nav,text="Exibir consulta",command=choose_report)
    report_button.pack(side="left",padx=3)
    if correlation:
        ttk.Button(load_nav,text="Gerar .sql (bloqueado)",state="disabled").pack(side="right",padx=4)
    history_button=ttk.Button(nav,text="Todas as cargas",command=lambda:query("loads"))
    history_button.pack(side="left",padx=3)
    back_button=ttk.Button(nav,text="Voltar",command=back)
    back_button.pack(side="left",padx=3)
    next_button=ttk.Button(nav,text="Próxima página",command=next_page)
    next_button.pack(side="right",padx=3)

    secondary=ttk.Frame(consult)
    secondary.pack(fill="x",pady=3)
    action_button=ttk.Button(secondary,text="Abrir",command=drill)
    node_buttons={method:ttk.Button(secondary,text=label,command=lambda m=method:node_detail(m))
                  for label,method in (("Propriedades XML","attributes"),("Relações","relations"),("Valor default","default"))}
    record_button=ttk.Button(secondary,text="Registro completo",command=full_value)
    table_frame.pack(fill="both",expand=True)

    def show_action(widget,visible,*,side="left"):
        if visible:
            if not widget.winfo_manager():
                widget.pack(side=side,padx=3)
        else:
            widget.pack_forget()

    def update_controls():
        row=selected()
        method=view[0]
        action=primary_action(method,row,correlation)
        show_action(action_button,action is not None)
        if action is not None:
            action_button.configure(text=action[0],state="normal")
        for key,button in node_buttons.items():
            show_action(button,method=="nodes" and row is not None and (key!="default" or row[7] is not None))
        show_action(record_button,row is not None)
        show_action(section_label,method=="nodes")
        show_action(section_combo,method=="nodes")
        if method=="loads":
            load_nav.pack_forget()
        elif not load_nav.winfo_manager():
            load_nav.pack(fill="x",after=trail,pady=4)
        report_combo.configure(state="readonly" if active_load is not None and not busy else "disabled")
        report_button.configure(state="normal" if active_load is not None and not busy else "disabled")
        section_combo.configure(state="disabled" if busy else "readonly")
        history_button.configure(state="normal" if method!="loads" and not busy else "disabled")
        back_button.configure(state="normal" if back_stack and not busy else "disabled")
        next_button.configure(state="normal" if not busy and len(rows)>=PAGE and method not in ("attributes","report","block_detail") else "disabled")
        editable="disabled" if busy else "normal"
        for button in (add_button,*extra_buttons):
            button.configure(state=editable)
        remove_button.configure(state="normal" if not busy and listing.curselection() else "disabled")
        if correlation:
            extra_buttons[1].configure(state="normal" if not busy and sql_listing.curselection() else "disabled")
            destination_combo.configure(state="disabled" if busy else "readonly")
        combo.configure(state="disabled" if busy else "readonly")
        start_button.configure(state="normal" if not busy and input_ready(environment.get(),selection.paths,correlation,destination.get(),sql_selection.paths) else "disabled")
        cancel_button.configure(state="normal" if processing and busy else "disabled")
        if processing:
            readiness.set("Processamento em andamento. Aguarde ou cancele.")
        else:
            missing=[]
            if not environment.get(): missing.append("origem")
            if not selection.paths: missing.append("ZIPs")
            if correlation and not destination.get(): missing.append("destino")
            if correlation and not sql_selection.paths: missing.append("SQLs")
            if len(selection.paths)+len(sql_selection.paths)>IngestLimits().max_files:
                missing.append("reduzir quantidade de arquivos")
            readiness.set("Falta selecionar: "+", ".join(missing) if missing else "Pronto para revisar e processar a carga.")
        if correlation:
            sql_listing.configure(state=editable)
        listing.configure(state=editable)

    def set_busy(value):
        nonlocal busy
        busy=value
        update_controls()

    environment.trace_add("write",lambda *_:update_controls())
    destination.trace_add("write",lambda *_:update_controls())
    listing.bind("<<ListboxSelect>>",lambda event:update_controls())
    if correlation:
        sql_listing.bind("<<ListboxSelect>>",lambda event:update_controls())

    def show_rows(data):
        nonlocal rows
        rows=data
        table.delete(*table.get_children())
        cols=specs[view[0]]
        table.configure(columns=tuple(str(i) for i in range(len(cols))))
        for i,title in enumerate(cols):
            table.heading(str(i),text=title)
            table.column(str(i),width=(350 if i==0 else 680) if view[0]=="report" else (155 if i else 70),minwidth=60,stretch=True)
        for i,row in enumerate(rows):
            values=list(row)
            if view[0]=="loads":
                values[3 if correlation else 2]=format_utc(values[3 if correlation else 2])
            elif view[0]=="executions":
                for index in (2,3):
                    if values[index] is not None:
                        values[index]=format_utc(values[index])
            elif view[0]=="audit":
                values[1]=format_utc(values[1])
            # Translate only known state columns, never literal XML/SQL values.
            for index,title in enumerate(cols):
                if title in ("Estado","Identidade","Default","Cobertura","Valor SQL","Forma do valor","Revisão estrutural","Observação SQL → Definition","Observação Definition → SQL") and isinstance(values[index],str):
                    values[index]=STATE_LABELS.get(values[index],values[index])
            table.insert("","end",iid=str(i),values=["" if v is None else str(v)[:2048] for v in values])
        if rows:
            table.selection_set("0")
            table.focus("0")
        status.set(f"{len(rows)} registro(s) nesta página." if rows else "Nenhum registro nesta visão. Use Voltar ou escolha outra consulta da carga.")

    def poll():
        nonlocal processing
        try:
            while True:
                kind,payload=worker.events.get_nowait()
                if kind=="ready":
                    set_busy(False)
                    status.set("Pronto. Selecione arquivos sintéticos e ambiente.")
                    query("loads")
                elif kind=="progress":
                    progress.configure(value=payload[0],maximum=payload[1])
                    status.set(f"Arquivos concluídos: {payload[0]} de {payload[1]}")
                elif kind=="result":
                    processing=False
                    set_busy(False)
                    status.set(f"Carga {payload.load_id}: {payload.succeeded} processado(s), {payload.failed} falha(s), {payload.cancelled} cancelado(s)." + (" Cobertura indeterminada; geração bloqueada." if correlation else ""))
                    messagebox.showinfo("Resultado da carga",status.get(),parent=root)
                    tabs.select(consult)
                    select_load(payload.load_id,environment.get(),destination.get() if correlation else "")
                    environment.set("")
                    if correlation:
                        destination.set("")
                    query("report" if correlation else "items",(payload.load_id,))
                elif kind=="rows":
                    show_rows(payload)
                    set_busy(False)
                elif kind=="error":
                    processing=False
                    set_busy(False)
                    status.set(payload)
                    messagebox.showerror("Falha",payload,parent=root)
                elif kind=="fatal":
                    status.set(payload)
                    messagebox.showerror("Armazenamento",payload,parent=root)
                    root.destroy()
                    return
                elif kind=="stopped":
                    root.destroy()
                    return
        except queue.Empty:
            pass
        root.after(100,poll)

    def close():
        nonlocal closing
        if not closing:
            closing=True
            worker.cancel.set()
            worker.requests.put(("stop",()))
            status.set("Finalizando a sessão local…")
            set_busy(True)

    root.protocol("WM_DELETE_WINDOW",close)
    set_busy(True)
    worker.start()
    root.after(100,poll)
    root.mainloop()
    worker.cancel.set()
    worker.requests.put(("stop",()))
    worker.join()
