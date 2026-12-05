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

VERSION = "O2-candidate-ux2"
PAGE = 100
REPORT_NAV = (
    ("Resumo", "report"), ("Definitions", "items"), ("Scripts SQL", "scripts"),
    ("Cobertura SQL → Definition", "sql_coverage"), ("Cobertura Definition → SQL", "definition_coverage"), ("Raízes ZIP", "root_coverage"),
    ("Raízes SQL", "sql_roots"), ("Execuções", "executions"), ("Auditoria", "audit"),
)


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
    tabs.add(ingest,text="Nova carga")
    tabs.add(consult,text="Relatórios e histórico" if correlation else "Histórico e detalhes")
    status=tk.StringVar(value="Abrindo armazenamento local…")
    ttk.Label(shell,textvariable=status).pack(anchor="w",pady=(10,0))
    environment=tk.StringVar()
    ttk.Label(ingest,text="Ambiente de origem da Definition").pack(anchor="w")
    combo=ttk.Combobox(ingest,values=[e.value for e in Environment],textvariable=environment,state="readonly",width=16)
    combo.pack(anchor="w",pady=(4,12))
    ttk.Label(ingest,text="Arquivos selecionados (originais preservados)").pack(anchor="w")
    listing=tk.Listbox(ingest,selectmode="extended",height=4 if correlation else 10,font=("Segoe UI",10))
    listing.pack(fill="both",expand=True,pady=5)
    selection=Selection()
    sql_selection=Selection()
    destination=tk.StringVar()
    if correlation:
        ttk.Label(ingest,text="Ambiente de destino SQL").pack(anchor="w",pady=(6,0))
        ttk.Combobox(ingest,values=[e.value for e in Environment],textvariable=destination,state="readonly",width=16).pack(anchor="w")
        ttk.Label(ingest,text="Scripts SQL selecionados").pack(anchor="w",pady=(8,0))
        sql_listing=tk.Listbox(ingest,selectmode="extended",height=5,font=("Segoe UI",10))
        sql_listing.pack(fill="both",expand=True,pady=5)
    def render():
        listing.delete(0,"end")
        for p in selection.paths:
            listing.insert("end",f"{p.name}   |   {p.stat().st_size:,} bytes")
        if correlation:
            sql_listing.delete(0,"end")
            for p in sql_selection.paths:
                sql_listing.insert("end",f"{p.name}   |   {p.stat().st_size:,} bytes")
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
    progress=ttk.Progressbar(footer,mode="determinate")
    progress.pack(side="bottom",fill="x",pady=5)
    worker=Worker(workspace/"catalog-data",repository_root,sources,correlation=correlation)
    busy=True
    closing=False

    def start():
        if busy or not selection.paths or not environment.get() or (correlation and (not sql_selection.paths or not destination.get() or len(selection.paths)+len(sql_selection.paths)>IngestLimits().max_files)):
            messagebox.showwarning("Revisar carga","Selecione os ambientes e grupos de arquivos exigidos, respeitando o limite do lote.",parent=root)
            return
        confirmation=f"Processar {len(selection.paths)} ZIP(s), origem {environment.get()}?"
        if correlation:
            confirmation+=f"\n{len(sql_selection.paths)} SQL(s), destino {destination.get()}.\nAnálise somente; geração bloqueada."
        if not messagebox.askyesno("Confirmar carga",confirmation,parent=root):
            return
        worker.cancel.clear()
        progress.configure(value=0,maximum=len(selection.paths)+len(sql_selection.paths))
        set_busy(True)
        status.set("Processando arquivos…")
        if correlation:
            worker.requests.put(("correlate",(selection.paths,sql_selection.paths,environment.get(),destination.get())))
        else:
            worker.requests.put(("ingest",(selection.paths,environment.get())))

    start_button=ttk.Button(footer,text="Processar carga",command=start)
    start_button.pack(side="right")
    cancel_button=ttk.Button(footer,text="Cancelar",command=worker.cancel.set)
    cancel_button.pack(side="right",padx=8)

    trail=ttk.Frame(consult)
    trail.pack(fill="x",pady=(0,4))
    active_load=None
    load_context=tk.StringVar(value="Selecione uma carga no histórico.")
    if correlation:
        ttk.Label(trail,textvariable=load_context,style="Title.TLabel").pack(anchor="w")
        ttk.Label(trail,text="Geração .sql BLOQUEADA — evidência, codec e aprovação pendentes.",foreground="#8a3d00",wraplength=760).pack(anchor="w",pady=(2,4))
    heading=tk.StringVar(value="Cargas")
    ttk.Label(trail,textvariable=heading).pack(anchor="w")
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
    section=tk.StringVar(value="CURRENT")
    section_combo=ttk.Combobox(nav,textvariable=section,values=["CURRENT","HISTORY","COMMENTS"],state="readonly",width=14)
    section_combo.pack(side="left",padx=4)

    def query(method,pos=(),kwargs=None,*,push=False):
        nonlocal view, snapshot_id, rows
        if busy:
            return
        if push:
            back_stack.append(view)
        if method=="loads":
            snapshot_id=None
        view=(method,pos,dict(kwargs or {}))
        rows=[]
        table.delete(*table.get_children())
        heading.set({"loads":"Cargas","items":"Arquivos","snapshots":"Snapshots","nodes":"Estruturas","text_fragments":"Texto","attributes":"Propriedades XML","relations":"Relações","executions":"Execuções","audit":"Auditoria","report":"Resumo funcional da carga","scripts":"Scripts SQL","blocks":"Blocos SQL","block_detail":"Evidência estrutural","projections":"Projeções e offsets","sql_coverage":"SQL → Definition","definition_coverage":"Definition → SQL","root_coverage":"Raízes das Definitions","sql_roots":"Raízes observadas nos SQLs"}[method])
        set_busy(True)
        worker.requests.put(("query",view))

    def refresh():
        query(*view)

    def back():
        if back_stack and not busy:
            method,pos,kw=back_stack.pop()
            query(method,pos,kw)

    def next_page():
        if rows and view[0] not in ("attributes","report","block_detail"):
            method,pos,kw=view
            query(method,pos,{**kw,"after":rows[-1][0]})

    def selected():
        if busy:
            return None
        ids=table.selection()
        return rows[int(ids[0])] if ids else None

    def select_load(load_id):
        nonlocal active_load, snapshot_id
        if active_load!=load_id:
            snapshot_id=None
            back_stack.clear()
        active_load=load_id
        load_context.set(f"Carga ativa: {load_id}")

    def drill(event=None):
        nonlocal snapshot_id
        row=selected()
        if row is None:
            return
        method=view[0]
        if method=="loads":
            if correlation:
                select_load(row[0])
            query("report" if correlation else "items",(row[0],),push=True)
        elif method=="scripts":
            query("blocks",(row[0],),push=True)
        elif method in ("blocks","sql_coverage","sql_roots"):
            query("block_detail",(row[0],),push=True)
        elif method=="block_detail":
            query("projections",(row[0],),push=True)
        elif method=="root_coverage":
            snapshot_id=row[0]
            section.set("CURRENT")
            query("nodes",(row[0],),{"section":section.get()},push=True)
        elif method=="definition_coverage":
            query("text_fragments",(row[0],),push=True)
        elif method=="items":
            query("snapshots",(row[0],),push=True)
        elif method=="snapshots":
            snapshot_id=row[0]
            section.set({"History":"HISTORY","Comments":"COMMENTS"}.get(row[4],"CURRENT"))
            query("nodes",(row[0],),{"section":section.get()},push=True)
        elif method=="nodes":
            query("text_fragments",(row[0],),push=True)
        elif method=="relations" and row[3] is not None:
            query("text_fragments",(row[3],),push=True)

    def node_detail(method):
        row=selected()
        if row is not None and view[0]=="nodes":
            if method=="default":
                if row[7] is not None:
                    query("text_fragments",(row[7],),push=True)
            else:
                query(method,(row[0],),push=True)

    def load_detail(method):
        if busy:
            return
        row=selected()
        if correlation:
            if view[0]=="loads" and row is not None:
                select_load(row[0])
            if active_load is None:
                messagebox.showinfo("Selecionar carga","Selecione uma linha em Histórico e clique em Abrir.",parent=root)
                return
            query(method,(active_load,),push=True)
        elif row is not None and view[0]=="loads":
            query(method,(row[0],),push=True)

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
        if view[0]=="nodes" and snapshot_id is not None:
            query("nodes",(snapshot_id,),{"section":section.get()},push=True)

    section_combo.bind("<<ComboboxSelected>>",section_changed)
    table.bind("<Double-1>",drill)
    table.bind("<Return>",drill)
    buttons=[]
    for label,command in [("Histórico",lambda:query("loads")),("Voltar",back),("Abrir selecionado",drill),("Próxima página",next_page)]:
        button=ttk.Button(nav,text=label,command=command)
        button.pack(side="left",padx=3)
        buttons.append(button)

    secondary=ttk.Frame(consult)
    secondary.pack(fill="x",pady=3)
    for label,command in [("Propriedades",lambda:node_detail("attributes")),("Relações",lambda:node_detail("relations")),("Default",lambda:node_detail("default")),("Registro completo",full_value)]:
        button=ttk.Button(secondary,text=label,command=command)
        button.pack(side="left",padx=3)
        buttons.append(button)

    if correlation:
        reports=ttk.LabelFrame(consult,text="Relatórios da carga ativa",padding=4)
        reports.pack(fill="x",pady=4,after=trail)
        for i,(label,method) in enumerate(REPORT_NAV):
            button=ttk.Button(reports,text=label,command=lambda m=method:load_detail(m))
            button.grid(row=i//3,column=i%3,sticky="ew",padx=2,pady=2)
            buttons.append(button)
        for col in range(3):
            reports.columnconfigure(col,weight=1)
        ttk.Button(reports,text="Gerar arquivos .sql — bloqueado",state="disabled").grid(row=3,column=0,columnspan=3,sticky="ew",padx=2,pady=2)
    else:
        for label,method in [("Execuções","executions"),("Auditoria","audit")]:
            button=ttk.Button(secondary,text=label,command=lambda m=method:load_detail(m))
            button.pack(side="left",padx=3)
            buttons.append(button)
    table_frame.pack(fill="both",expand=True)

    def set_busy(value):
        nonlocal busy
        busy=value
        state="disabled" if value else "normal"
        for button in (add_button,remove_button,start_button,*extra_buttons,*buttons):
            button.configure(state=state)
        cancel_button.configure(state="normal" if value else "disabled")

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
            table.insert("","end",iid=str(i),values=["" if v is None else str(v)[:2048] for v in values])
        if rows:
            table.selection_set("0")
            table.focus("0")
        if view[0]=="loads" and correlation:
            status.set("Selecione a carga e clique em Abrir selecionado ou em Resumo.")
        elif view[0]=="report":
            status.set("Use Relatórios da carga ativa para consultar cobertura, raízes, scripts e evidências.")
        elif view[0] in ("scripts","blocks","sql_coverage","sql_roots","block_detail"):
            status.set(f"{len(rows)} registro(s). Selecione uma linha e clique em Abrir selecionado para aprofundar.")
        else:
            status.set(f"{len(rows)} registro(s) nesta página. Duplo clique para aprofundar.")

    def poll():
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
                    set_busy(False)
                    status.set(f"Carga {payload.load_id}: {payload.succeeded} processado(s), {payload.failed} falha(s), {payload.cancelled} cancelado(s)." + (" Cobertura indeterminada; geração bloqueada." if correlation else ""))
                    messagebox.showinfo("Resultado da carga",status.get(),parent=root)
                    tabs.select(consult)
                    if correlation:
                        select_load(payload.load_id)
                        query("report",(payload.load_id,))
                    else:
                        query("loads")
                elif kind=="rows":
                    show_rows(payload)
                    set_busy(False)
                elif kind=="error":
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
