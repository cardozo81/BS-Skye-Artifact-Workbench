"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("workbenchToken")||"";
if(location.hash){sessionStorage.setItem("workbenchToken",token);history.replaceState(null,"",location.pathname);}
let operational=false, released=false, mode=null, area="home", load=null, loadLabel="", envs=[], maxFiles=32, busy=false, ingesting=false, closed=false, stack=[], current=null;
let catalogFilters={}, catalogAfter=0, catalogFocus=null, editingLot=null;
const catalogSelection=new Map();
const ICONS={catalog:"M4 5h6l2 2h8v12H4z M4 9h16",correlation:"M8 4h10v16H6V6z M9 10h6 M9 14h6 M9 17h4",home:"M3 11l9-8 9 8 M5 10v10h14V10 M10 20v-6h4v6",lotsNav:"M4 5h16v4H4z M4 12h16v7H4z M8 15h8",versions:"M6 4h12v13H6z M3 7v13h12 M9 8h6 M9 12h6",auditAll:"M12 3l8 4v6c0 4-5 7-8 8-3-1-8-4-8-8V7z M8 12l3 3 5-6"};
function icon(key){const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),path=document.createElementNS(ns,"path");svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.setAttribute("class","nav-icon");path.setAttribute("d",ICONS[key]);path.setAttribute("fill","none");path.setAttribute("stroke","currentColor");path.setAttribute("stroke-width","1.7");path.setAttribute("stroke-linejoin","round");path.setAttribute("stroke-linecap","round");svg.append(path);return svg;}
const MODULES = [
  {id:"catalog",mode:"CATALOG",title:"Catálogo de Definitions",subtitle:"ZIP · extração e propriedades",description:"Importe Definitions e consulte campos, defaults, relações, histórico e comentários."},
  {id:"correlation",mode:"CORRELATION",title:"Revisão de scripts SQL",subtitle:"ZIP + SQL · cruzamento e lote",description:"Compare Definitions e scripts, revise divergências e consulte o lote de saída. Geração operacional ainda bloqueada."}
];
const stateLabels={DEFAULT_ABSENT_IGNORED:"Sem default — ignorar",DEFAULT_EMPTY_IGNORED:"Default vazio — ignorar",HUMAN_REVIEW:"Revisão humana",ROOT_OBSERVED_UNCONFIRMED:"Raiz vinculada — não confirmada",ROOT_NOT_IN_LOT:"Raiz fora do lote",DRAFT:"Rascunho",CONFIRMED:"Confirmado",SUCCEEDED:"Processado",FAILED:"Falhou",CANCELLED:"Cancelado",PENDING:"Pendente",INDETERMINATE:"Indeterminado",UNSUPPORTED:"Não suportado",PRESENT:"Presente",ABSENT:"Ausente",EMPTY:"Vazio",AMBIGUOUS:"Ambíguo",UNRESOLVED:"Não resolvido",EMPTY_LITERAL:"Literal vazio",NONEMPTY_LITERAL:"Literal preenchido",EXPRESSION:"Expressão",UNKNOWN:"Desconhecido",BLOCKED:"Bloqueado",STRUCTURAL_CANDIDATE_REVIEW_REQUIRED:"Candidato estrutural — revisar",PAIR_OBSERVED_UNCONFIRMED:"Par observado — não confirmado",ATTRIBUTE_NOT_OBSERVED:"Atributo não observado",ROOT_NOT_OBSERVED:"Raiz não observada",NO_PAIR_OBSERVED_INCOMPLETE_SCOPE:"Sem par observado — escopo incompleto",AMBIGUOUS_ROOT_OBSERVED:"Raiz ambígua",AMBIGUOUS_ATTRIBUTE_OBSERVED:"Atributo ambíguo",AMBIGUOUS_SQL_PAIR_OBSERVED:"Par SQL ambíguo",BRICK_CONTEXT_MISMATCH:"Brick divergente",TEXT_ID_MISMATCH:"Text-ID divergente",ATTRIBUTE_MISSING_OR_AMBIGUOUS:"Atributo ausente ou ambíguo",BRICK_MISSING_OR_AMBIGUOUS:"Brick ausente ou ambíguo",DEFINITION_NOT_OBSERVED:"Definition não observada",DEFINITION_AMBIGUOUS:"Definition ambígua",DEFINITION_IDENTITY_UNCONFIRMED:"Identidade não confirmada",DEFAULT_NOT_RESOLVED_NONEMPTY:"Default direto não resolvido ou vazio",SQL_VALUE_NOT_EMPTY_LITERAL:"Valor SQL não é literal vazio",GENERATOR_UNCONFIRMED:"Gerador não confirmado",LEGACY_OR_UNSUPPORTED:"Formato anterior ou não suportado"};
const labels={field_detail:["Propriedades do campo","Identidade e propriedades"],items:["Arquivos Definition (ZIP)","Resultado da extração por arquivo. Abra um ZIP processado para consultar os documentos anexos."],snapshots:["Documentos do ZIP","Product/Definition contém a estrutura atual. History e Comments são documentos separados."],fields:["Campos e propriedades","Selecione um campo para ver identidade, brick, valor default, propriedades e referências."],nodes:["Estrutura do documento","Consulte elementos XML e aprofunde propriedades de qualquer nó."],properties:["Propriedades do elemento","Elementos filhos diretos. Abra os elementos complexos para aprofundar."],attributes:["Atributos XML","Propriedades XML e comprimento original dos valores."],text_fragments:["Texto / valor literal","Prévia paginada dos fragmentos. Espaços, quebras de linha, zero e false são preservados."],relations:["Relações e referências","Estado das referências locais; não há inferência por nome."],scripts:["Scripts SQL","Resultado de análise por arquivo. Abra um script para ver os blocos identificados."],blocks:["Blocos SQL","Selecione um bloco para investigar suas identidades e evidências."],block_detail:["Evidência estrutural do bloco","Dados técnicos, incluindo papéis observados e offsets em bytes."],projections:["Projeções e colunas","Posição original de cada projeção; o SQL original não foi alterado."],sql_coverage:["Comparação: SQL → Definition","Verifique o atributo referenciado por cada bloco SQL e a revisão estrutural."],definition_coverage:["Comparação: Definition → SQL","Verifique quais campos têm pares observados nos scripts. Ausência não prova divergência com escopo indeterminado."],root_coverage:["Raízes das Definitions","Identidades das Definitions e quantidade de blocos observados."],sql_roots:["Raízes nos scripts","Identidades raiz observadas em cada bloco."],batch:["Revisão do lote SQL","Inventário completo de scripts desta carga. Nenhum arquivo de saída foi criado."],executions:["Execuções","Tempos e estados de processamento desta carga."],audit:["Auditoria","Eventos operacionais registrados localmente."]};
labels.expression_alerts=["Possíveis expressões Skye","Alertas funcionais por bloco, não erros. Prefixos identificados no SQL e/ou default associado; ausência de alerta não comprova ausência de expressão em scripts não suportados ou cargas antigas."];
labels.literal_piece=["Default Value · texto integral","Navegue pelos trechos exatos do XML persistido, sem normalizar espaços ou quebras de linha."];labels.attribute_diagnosis=["Diagnóstico de identidade dos atributos","Contagem consolidada das causas da falha de identidade, sem divulgar valores ou UUIDs."];labels.reuse_options=["Reanalisar SQLs armazenados","Escolha um lote confirmado do mesmo ambiente. Nenhum novo upload ou extração XML."];labels.compare_reviews=["Comparar revisões","Resultados anteriores e atuais; não autoriza geração."];labels.review_reasons=["Diagnóstico da correlação","Motivos registrados na revisão, sem reimportar nem alterar os scripts."];
labels.sql_source=["Código SQL original","Visualização privada somente leitura, com numeração e destaque sintático conservador."];
labels.comparison_options=["Selecionar revisão para comparar","Apenas cargas existentes do mesmo contexto de origem e destino. Nenhuma reanálise."];
labels.review_scripts=["Diagnóstico por script","Inclui todos os scripts, mesmo sem blocos reconhecidos."];
labels.review_blocks=["Plano de revisão por bloco","Primeiro motivo estrutural registrado e ação sugerida. Nenhuma alteração autorizada."];
labels.review_block_detail=["Diagnóstico do bloco","Evidências no escopo congelado e sugestões de catálogo somente para investigação."];
labels.catalog_fields=labels.fields;labels.catalog_selection_fields=["Campos das Definitions selecionadas","Consulta consolidada das versões selecionadas, sem criar lote ou importar novamente."];labels.block_links=["Vínculos por bloco","Associação de raiz à versão explícita do lote. Não confirma elegibilidade. Cargas legadas não possuem vínculo de lote."];
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function btn(text,fn,cls=""){const n=el("button",text,cls);n.type="button";n.addEventListener("click",()=>{if(!busy&&!closed)Promise.resolve().then(fn).catch(fail);});return n;}
function fail(e){$("status").replaceChildren(el("div",e.message||"Operação não concluída.","error"));}
function card(title){const n=el("section",undefined,"card");n.append(el("h2",title));return n;}
function title(t,desc){const screen=$("screen");screen.dataset.view="";screen.replaceChildren(el("h1",t),el("p",desc,"lead"));context();}
function context(){
  const selected=MODULES.find(m=>m.mode===mode);
  $("context").textContent=area==="catalog"?"Catálogo de Definitions"+(catalogFocus?"  ›  "+catalogFocus[1]+" · v"+catalogFocus[2]:""):area==="audit"?"Governança  ›  Auditoria geral":area==="versions"?"Acervo  ›  Versões importadas":(selected?.title||"Visão geral")+(load===null?"":("  ›  "+loadLabel))+(current&&current.view&&load!==null?"  ›  "+(labels[current.view]?.[0]||"Resultado"):"");
  for(const m of MODULES)$(m.id).classList.toggle("active",(area==="module"||area==="catalog")&&mode===m.mode);
  $("home").classList.toggle("active",area==="home");$("auditAll").classList.toggle("active",area==="audit");$("versions").classList.toggle("active",area==="versions");$("lotsNav").classList.toggle("active",area==="catalog"&&$("screen").dataset.view==="lots");
  for(const id of ["new","history"])$(id).hidden=area!=="module"&&area!=="catalog";
  $("history").textContent=mode==="CATALOG"?"Histórico de importações":"Histórico de revisões";
}
async function api(req){
  let response,data;
  try{response=await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},body:JSON.stringify(req),cache:"no-store",redirect:"error"});}
  catch(e){throw Error("Não foi possível comunicar com o servidor local ("+req.op+"). Confira se o Workbench continua aberto. "+(["ingest","status"].includes(req.op)?"Antes de repetir a importação, consulte o histórico para verificar o resultado. ":"")+"[LOCAL_CONNECTION]");}
  try{data=await response.json();}catch(e){throw Error("Resposta inválida do servidor local. Consulte o histórico antes de repetir uma carga. [LOCAL_RESPONSE]");}
  if(!response.ok)throw Error((data.error||"Falha de comunicação local.")+(data.code?" ["+data.code+"]":""));
  return data;
}
const pause=()=>new Promise(resolve=>setTimeout(resolve,200));
const lockedControls=new Map();
function lock(value){
  busy=value;
  for(const id of ["home",...MODULES.map(m=>m.id),"auditAll","versions","lotsNav","new","history","exit"])$(id).disabled=value;
  if(value){
    for(const n of $("screen").querySelectorAll("input,select,button")){
      if(!lockedControls.has(n))lockedControls.set(n,n.disabled);
      n.disabled=true;
    }
  }else{
    for(const [n,disabled] of lockedControls)n.disabled=disabled;
    lockedControls.clear();
  }
}
async function job(req,files=[]){
  if(busy)throw Error("Já existe uma operação em andamento.");
  lock(true);ingesting=req.op==="ingest"||req.op==="reanalyze";
  const verifying=req.op==="verify_sources";
  const started=performance.now();const progress=el("progress");const box=el("div",undefined,"info");const label=el("div",verifying?"Verificando fontes SQL retidas…":ingesting?"Preparando e processando arquivos…":"Consultando resultados…");
  box.append(label,progress);
  if(ingesting||verifying){const cancel=el("button",verifying?"Cancelar verificação":"Cancelar processamento");cancel.onclick=async()=>{cancel.disabled=true;try{await api({op:"cancel"});label.textContent="Cancelamento solicitado.";}catch(e){fail(e);}};box.append(cancel);}
  $("status").replaceChildren(box);
  try{const start=await api(req);for(;;){const s=await api({op:"status"});if(s.job!==start.job)throw Error("Contexto da operação alterado.");
    if(s.phase==="done"){$("status").replaceChildren();return ingesting?{...s.result,processing_ms:Math.round(performance.now()-started),file_metrics:s.file_metrics||[]}:s.result;}
    if(s.phase==="error"||s.phase==="fatal")throw Error(s.message);
    const elapsed=Math.floor((performance.now()-started)/1000)+" s";
    if(s.total){
      progress.max=s.total;progress.value=s.done;
      const stages={zip:"Verificando ZIP",xml:"Lendo e gravando XML",resolution:"Resolvendo referências",finalize:"Concluindo ZIP",sql:"Analisando SQL"};
      const current=s.done<s.total?" · "+(stages[s.stage]||(verifying?"Verificando":"Processando"))+" · Arquivo "+(s.done+1)+(files[s.done]?" · "+files[s.done].name:""):"";
      const nodes=s.nodes?" · "+s.nodes.toLocaleString("pt-BR")+" nós observados":"";
      label.textContent="Arquivos concluídos: "+s.done+" de "+s.total+current+nodes+" · "+elapsed;
    }else if(ingesting||verifying){label.textContent="Preparando… · "+elapsed;}
    if(s.cancelling)label.textContent="Cancelamento solicitado · "+label.textContent;
    await pause();
  }}finally{ingesting=false;lock(false);}
}
function q(view,id=null,after=0,extra={}){return job({op:"query",mode,view,id,after,...extra});}
function size(n){const fmt=new Intl.NumberFormat("pt-BR",{maximumFractionDigits:1});return n<1024?fmt.format(n)+" B":n<1024*1024?fmt.format(n/1024)+" KiB":fmt.format(n/1024/1024)+" MiB";}
function envSelect(title){const l=el("label",title,"field"),s=el("select");s.append(new Option("Selecione explicitamente…",""));for(const e of envs)s.append(new Option(e,e));l.append(s);return [l,s];}
function fileList(c,kind){
  const picker=el("input");picker.type="file";picker.accept=kind;picker.multiple=true;picker.className="file-picker";
  picker.setAttribute("aria-label",kind===".zip"?"Selecionar Definitions ZIP":"Selecionar scripts SQL");
  const zone=el("div",undefined,"dropzone"),label=el("label","Selecionar arquivos "+kind.toUpperCase(),"upload-label");
  label.append(picker);zone.append(el("strong","Adicione seus arquivos"),el("p","Arraste e solte ou selecione um ou vários arquivos no computador.","muted"),label);
  const list=el("div",undefined,"file-list");c.append(zone,list);const group={files:[],onchange:()=>{}};
  function render(){
    list.replaceChildren();
    for(const file of group.files){
      const row=el("div",undefined,"file-row");
      const details=el("div");details.append(el("strong",file.name),el("small",size(file.size),"muted"));
      row.append(el("span",kind.slice(1).toUpperCase(),"file-type"),details,btn("Remover",()=>{group.files=group.files.filter(f=>f!==file);render();group.onchange();},"text-button"));list.append(row);
    }
    if(group.files.length){const total=group.files.reduce((n,f)=>n+f.size,0);list.append(el("p",group.files.length+" arquivo(s) · "+size(total),"muted"));}
    group.onchange();
  }
  function add(added){
    if(busy||closed)return;
    if(added.some(f=>!f.name.toLowerCase().endsWith(kind))){fail(Error("Selecione somente arquivos "+kind+"."));return;}
    const merged=[...group.files];
    for(const file of added)if(operational||!merged.some(f=>f.name===file.name))merged.push(file);
    if(merged.length>maxFiles){fail(Error("Limite de "+maxFiles+" arquivos por lote."));return;}
    group.files=merged;render();
  }
  picker.onchange=()=>{const added=Array.from(picker.files);picker.value="";add(added);};
  zone.addEventListener("dragover",e=>{e.preventDefault();e.dataTransfer.dropEffect=busy||closed?"none":"copy";if(!busy&&!closed)zone.classList.add("drag-active");});
  zone.addEventListener("dragleave",e=>{if(!zone.contains(e.relatedTarget))zone.classList.remove("drag-active");});
  zone.addEventListener("drop",e=>{e.preventDefault();zone.classList.remove("drag-active");add(Array.from(e.dataTransfer.files));});
  return group;
}
async function uploadFiles(files){
  lock(true);
  const box=el("div",undefined,"info"),label=el("p","Validando seleção…"),totalLabel=el("p"),individual=el("progress"),total=el("progress");
  const cancel=el("button","Cancelar transferência");cancel.type="button";
  individual.setAttribute("aria-label","Progresso do arquivo atual");total.setAttribute("aria-label","Progresso consolidado");
  const bytes=files.reduce((n,f)=>n+f.size,0);total.max=Math.max(1,bytes);total.value=0;individual.max=1;individual.value=0;
  box.append(label,individual,totalLabel,total,cancel);$("status").replaceChildren(box);
  let active=null,cancelled=false,completed=0;
  const started=performance.now();
  const check=()=>{if(cancelled)throw Error("Transferência cancelada. Nenhuma importação foi iniciada.");};
  cancel.onclick=()=>{cancelled=true;cancel.disabled=true;label.textContent="Cancelando transferência…";if(active)active.abort();};
  function update(file,loaded){
    individual.max=Math.max(1,file.size);individual.value=loaded;total.value=completed+loaded;
    const elapsed=(performance.now()-started)/1000;
    totalLabel.textContent=size(completed+loaded)+" de "+size(bytes)+" transferidos · "+elapsed.toFixed(1)+" s"+(elapsed>0.2?" · "+size((completed+loaded)/elapsed)+"/s (média)":"");
    label.textContent=loaded===file.size?"Verificando integridade de "+file.name+"…":"Enviando "+file.name+" · "+size(loaded)+" de "+size(file.size);
  }
  const ids=[];
  function transfer(file,id){
    return new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();active=xhr;
      xhr.open("POST","/upload");xhr.timeout=130000;
      xhr.setRequestHeader("Content-Type","application/octet-stream");
      xhr.setRequestHeader("Authorization","Bearer "+token);
      xhr.setRequestHeader(operational?"X-Upload-Id":"X-Artifact-Name",id);
      xhr.upload.onprogress=e=>update(file,Math.min(file.size,e.loaded));
      xhr.onload=()=>{
        let data;try{data=JSON.parse(xhr.responseText);}catch(e){reject(Error("Resposta de upload inválida. [UPLOAD_RESPONSE]"));return;}
        if(xhr.status!==200||!data.verified){reject(Error("Arquivo recusado: "+file.name+". "+(data.error||"Transferência não confirmada.")+(data.code?" ["+data.code+"]":"")));return;}
        resolve();
      };
      xhr.onerror=()=>reject(Error("Transferência interrompida: "+file.name+". Verifique se o arquivo continua acessível e se o servidor local está aberto. Se houver restrição do Windows, confira as propriedades do arquivo. [UPLOAD_CONNECTION]"));
      xhr.ontimeout=()=>reject(Error("Tempo de transferência excedido: "+file.name+". [UPLOAD_TIMEOUT]"));
      xhr.onabort=()=>reject(Error("Transferência cancelada. Nenhuma importação foi iniciada."));
      xhr.onloadend=()=>{if(active===xhr)active=null;};
      try{xhr.send(file);}catch(e){active=null;reject(Error("Não foi possível iniciar a transferência de "+file.name+". Verifique o acesso ao arquivo e ao servidor local. [UPLOAD_CONNECTION]"));}
    });
  }
  try{
    // File API deliberately exposes neither the original NTFS path nor Zone.Identifier.
    // Probe bounded slices; a successful probe is not proof that the full file stays readable.
    for(const file of files){
      check();label.textContent="Verificando acesso: "+file.name+"…";
      try{
        const n=Math.min(file.size,65536);
        if((await file.slice(0,n).arrayBuffer()).byteLength!==n)throw Error("short read");
        if(file.size>n&&(await file.slice(file.size-n).arrayBuffer()).byteLength!==n)throw Error("short read");
      }catch(e){
        throw Error("Não foi possível ler "+file.name+". Verifique se o arquivo ainda existe, está em uso ou tem acesso restrito pelo Windows. Se foi recebido por e-mail ou baixado, e a origem é confiável, consulte a opção Desbloquear nas propriedades, se permitido. [FILE_READ]");
      }
    }
    await api({op:"upload_reset"});check();
    for(const file of files){
      label.textContent="Validando seleção: "+file.name+"…";check();
      const reservation=await api({op:"upload_check",name:file.name,size:file.size});check();
      ids.push(operational?reservation.id:file.name);
    }
    for(const [index,file] of files.entries()){check();update(file,0);await transfer(file,ids[index]);check();update(file,file.size);completed+=file.size;}
    $("status").replaceChildren();
    return ids;
  }catch(e){
    // Server is serial: after abort, reset the session's earlier verified names.
    try{await api({op:"upload_reset"});}catch(resetError){throw Error(e.message+" A limpeza da autorização não foi confirmada; reinicie a sessão local. [UPLOAD_RESET]");}
    throw e;
  }finally{lock(false);}
}
function prepare(){
  if(!mode)return home();
  area="module";load=null;loadLabel="";stack=[];current=null;
  title(mode==="CATALOG"?"Importar Definitions":"Analisar Definitions e scripts SQL",mode==="CATALOG"?"Importe os ZIPs para consultar campos, valores, relações, histórico e comentários.":"Informe os ambientes e os arquivos. A análise cruza as identidades e prepara a revisão do lote de scripts.");
  const steps=el("div",undefined,"steps");for(const [i,t] of ["1 · Preparar arquivos","2 · Analisar","3 · Consultar resultados",...(mode==="CORRELATION"?["4 · Revisar lote SQL"]:[])].entries())steps.append(el("span",t,"step"+(i===0?" current":"")));$("screen").append(steps);
  const grid=el("div",undefined,"grid"),z=card("Definitions de origem"),[ol,o]=envSelect("Ambiente de origem");z.append(ol,el("p","Selecione os arquivos ZIP para enviar:","muted"));const zi=fileList(z,".zip");grid.append(z);let d=null,si={files:[],onchange:()=>{}};
  if(mode==="CORRELATION"){const s=card("Scripts SQL de destino"),[dl,ds]=envSelect("Ambiente de destino");d=ds;s.append(dl,el("p","Selecione os arquivos SQL para enviar:","muted"));si=fileList(s,".sql");grid.append(s);}
  $("screen").append(grid);
  const review=card("Revisão da carga"),msg=el("p"),run=btn("Revisar e processar",async()=>{
    const nz=zi.files.length,ns=si.files.length;
    const origin=o.value,destination=d?.value||null;
    if(!confirm("Processar "+nz+" ZIP(s), origem "+origin+(d?" e "+ns+" SQL(s), destino "+destination:"")+"? Os originais não serão modificados."))return;
    const transferStart=performance.now();
    const files=[...zi.files,...si.files];
    const ids=await uploadFiles(files);
    const transferMs=Math.round(performance.now()-transferStart);
    const zips=ids.slice(0,nz),scripts=ids.slice(nz);
    const result=await job({op:"ingest",mode,origin,destination,zips,scripts},files);
    load=result.load;loadLabel="Carga "+load+" | "+origin+(d?" → "+destination:"");stack=[];await openView(mode==="CORRELATION"?"report":"items",load,0,{},false);
    showImportTiming(result,transferMs);
  },"primary");
  review.append(msg,run,el("p",operational?(released?"Selecione somente arquivos autorizados. Análise local, sem geração ou execução SQL. Cada importação cria uma versão.":"Candidato OP1 — use somente arquivos sintéticos do gate. Sem geração ou execução SQL. Cada importação cria uma versão."):"Upload local habilitado para teste: somente os arquivos sintéticos originais do gate serão aceitos. Cada nova importação cria uma versão, mesmo com conteúdo idêntico.","muted"));$("screen").append(review);
  function check(){const nz=zi.files.length,ns=si.files.length;msg.textContent=nz+" ZIP(s)"+(d?" · "+ns+" SQL(s)":"")+" · "+size([...zi.files,...si.files].reduce((n,f)=>n+f.size,0))+" selecionado(s). "+(!o.value||!nz||(d&&(!d.value||!ns))?"Preencha os ambientes e selecione os arquivos obrigatórios.":"Pronto para revisar e processar.");run.disabled=!o.value||!nz||(d&&(!d.value||!ns))||nz+ns>maxFiles;}
  zi.onchange=check;si.onchange=check;for(const input of [o,...(d?[d]:[])])input.addEventListener("change",check);check();
}
function showImportTiming(result,transferMs){
  const root=el("div",undefined,(result.failed||result.cancelled)?"warning":"info");
  const secs=ms=>Number.isFinite(ms)?(ms/1000).toFixed(2)+" s":"—";
  root.append(el("p","Carga concluída: "+result.succeeded+" processado(s), "+result.failed+" falha(s), "+result.cancelled+" cancelado(s)."),
    el("p","Preparação/transferência: "+secs(transferMs)+" · Processamento: "+secs(result.processing_ms)));
  const details=el("details");details.append(el("summary","Detalhes de desempenho desta sessão"));
  details.append(el("p","Arquivo por ordem de importação ZIP. O tempo do arquivo inclui leitura, hash, parser, SQLite e resolução; flush e resolução são componentes, não tempos adicionais. Os detalhes não são armazenados no histórico.","muted"));
  if(result.file_metrics.length)details.append(table(["Ordem ZIP","Estado","Total","ZIP completo (inclui flush e resolução)","Flush SQLite","Resolução","Nós observados"],
    result.file_metrics.map(m=>[m.ordinal,m.state,secs(m.total_ms),secs(m.archive_ms),secs(m.sqlite_flush_ms),secs(m.resolution_ms),m.observed_nodes]),null,[1]));
  root.append(details);$("status").replaceChildren(root);
}
function table(headers,rows,action,stateCols=[]){
  const w=el("div",undefined,"tablewrap"),t=el("table"),thead=el("thead"),hr=el("tr");for(const h of headers)hr.append(el("th",h));if(action)hr.append(el("th","Ação"));thead.append(hr);t.append(thead);const body=el("tbody");
  for(const row of rows){const tr=el("tr");row.forEach((v,i)=>{const td=el("td");if(stateCols.includes(i)&&v!=null){const tone=["SUCCEEDED","PRESENT"].includes(v)?"success":["FAILED","UNSUPPORTED"].includes(v)?"danger":["INDETERMINATE","BLOCKED","AMBIGUOUS","STRUCTURAL_CANDIDATE_REVIEW_REQUIRED"].includes(v)?"warning":"neutral";td.append(el("span",stateLabels[v]||String(v),"badge "+tone));}else td.textContent=v==null?"—":String(v);tr.append(td);});if(action){const td=el("td"),a=action(row);if(a)td.append(a);tr.append(td);}body.append(tr);}
  if(!rows.length){const tr=el("tr"),td=el("td","Nenhum registro nesta consulta.");td.colSpan=headers.length+(action?1:0);tr.append(td);body.append(tr);}t.append(body);w.append(t);return w;
}
function pairs(values){const dl=el("dl",undefined,"pairs");for(const [k,v] of values){dl.append(el("dt",k),el("dd",v==null?"—":String(v)));}return dl;}
function nav(){const n=el("div",undefined,"subnav");const selectionView=[current,...stack.slice().reverse()].find(v=>v?.view==="catalog_selection_fields");if(area==="catalog"&&selectionView){n.append(btn("← Acervo",()=>catalogBrowse(catalogFilters,catalogAfter)),btn("Revisar seleção",catalogReview),btn("Campos selecionados",()=>{stack=[];return openView("catalog_selection_fields",null,0,selectionView.extra,false);},current?.view==="catalog_selection_fields"?"active":""));return n;}if(area==="catalog"&&catalogFocus){n.append(btn("← Acervo",()=>catalogBrowse(catalogFilters,catalogAfter)),btn("Campos",()=>openView("catalog_fields",catalogFocus[0],0,{},false)),btn("Documentos",()=>openView("snapshots",catalogFocus[8],0,{},false)));return n;}if(mode==="CATALOG")n.append(btn("Acervo completo",()=>catalogBrowse(catalogFilters)));const choices=mode==="CATALOG"?[["Campos","fields"],["Arquivos e documentos","items"],["Execuções","executions"],["Auditoria","audit"]]:[["Resumo","report"],["Campos","fields"],["Definitions e documentos","items"],["SQL → Definition","sql_coverage"],["Definition → SQL","definition_coverage"],["Diagnóstico","review_reasons"],["Revisar lote .sql","batch"]];for(const [name,view] of choices)n.append(btn(name,()=>{stack=[];return openView(view,load,0,{},false);},current?.view===view?"active":""));if(mode==="CORRELATION"){const extra=el("select");extra.setAttribute("aria-label","Consultas complementares");extra.append(new Option("Consultas complementares…",""));for(const v of ["scripts","root_coverage","sql_roots","block_links","expression_alerts","executions","audit"])extra.append(new Option(labels[v][0],v));extra.onchange=()=>{if(extra.value&&!busy){stack=[];openView(extra.value,load,0,{},false).catch(fail);}};n.append(extra);}return n;}
function paging(rows,view,id,after,extra){const n=el("div",undefined,"actions");if(stack.length)n.append(btn("← Voltar",goBack));if(rows.length>=40&&view!=="attributes")n.append(btn("Próxima página",()=>openView(view,id,rows.at(-1)[0],extra)));n.append(el("span",rows.length+" registro(s) nesta página","muted"));return n;}
async function goBack(){const last=stack.pop();if(last)await openView(last.view,last.id,last.after,last.extra,false);}
function link(label,view,id,extra={}){return btn(label,()=>openView(view,id,0,extra));}
async function openView(view,id,after=0,extra={},push=true){
  const data=await q(view==="batch"?"review_inventory":view,id,after,extra);
  if(push&&current)stack.push(current);
  current={view,id,after,extra};
  if(view==="report"){renderReport(data);return;}
  if(view==="sql_source"){renderSqlSource(data,id);return;}
  if(view==="construction_preview"){renderConstructionPreview(data,id);return;}
  if(view==="qualification_observations"){renderQualificationObservations(data,id);return;}
  if(view==="construction_batch"||view==="construction_plan"){renderConstructionBatch(data,id);return;}
  if(view==="batch"){renderReviewInventory(data,id);return;}
  if(view==="field_detail"){renderField(data);return;}
  if(view==="review_block_detail"){renderReviewDetail(data,id,extra.block);return;}
  if(view==="reuse_options"){renderReuse(data,id,after);return;}
  if(view==="compare_reviews"){renderComparison(data);return;}
  if(view==="comparison_options"){renderComparisonOptions(data,id,after);return;}
  if(view==="literal_piece"){
    title(...labels[view]);$("screen").append(nav());
    const c=card("Trecho literal");c.append(el("div",data.text,"value"),
      el("p",data.seq==null?"Nenhum fragmento textual.":"Fragmento "+data.seq+" · posição "+data.offset+" · "+data.length+" caracteres no fragmento.","muted"));
    if(data.next)c.append(btn("Próximo trecho",()=>openView(view,id,0,data.next)));
    if(stack.length)c.append(btn("← Voltar",goBack));
    $("screen").append(c);return;
  }
  title(...labels[view]);$("screen").append(nav());
  if(view==="fields"||view==="catalog_fields"||view==="catalog_selection_fields"){
    const filters=card("Default Value"),bar=el("div",undefined,"actions"),label=el("label","Situação do default","field"),select=el("select");
    for(const [value,text] of [["","Todos"],["PRESENT","Preenchido"],["EMPTY","Vazio"],["ABSENT","Sem default direto"],["UNRESOLVED","Referência não resolvida"],["AMBIGUOUS","Ambíguo"],["INDETERMINATE","Indeterminado"]])select.append(new Option(text,value));
    select.value=extra.default_state||"";label.append(select);
    const typeLabel=el("label","Tipo provável","field"),typeSelect=el("select");
    for(const [value,text] of [["","Todos"],["STRING","String"],["NUMERIC","Numérico"],["FUNCTION","Função (possível)"],["INDETERMINATE","Indeterminado"],["NOT_APPLICABLE","Não aplicável"]])typeSelect.append(new Option(text,value));
    typeSelect.value=extra.default_type||"";typeLabel.append(typeSelect);
    let definitionSelect=null;
    if(view==="catalog_selection_fields"){
      const definitionLabel=el("label","Definition / versão","field");
      definitionSelect=el("select");definitionSelect.append(new Option("Todas as selecionadas ("+extra.ids.length+")",""));
      for(const aid of extra.ids){
        const r=catalogSelection.get(aid);
        definitionSelect.append(new Option(r?r[1]+" · "+(r[2]==null?"":"v"+r[2]+" · ")+r[5]+" · ID "+aid:"Versão ID "+aid,String(aid)));
      }
      definitionSelect.value=extra.definition==null?"":String(extra.definition);
      definitionLabel.append(definitionSelect);bar.append(definitionLabel);
    }
    const definitionFilter=()=>definitionSelect?{definition:definitionSelect.value?Number(definitionSelect.value):null}:{};
    bar.append(label,typeLabel,btn("Aplicar",()=>{if(definitionSelect)stack=[];return openView(view,id,0,{...extra,...definitionFilter(),default_state:select.value||null,default_type:typeSelect.value||null},false);},"primary"),
      btn("Limpar filtros",()=>{if(definitionSelect)stack=[];return openView(view,id,0,{...extra,...(definitionSelect?{definition:null}:{}),default_state:null,default_type:null},false);}));
    filters.append(bar,el("p","O valor original é preservado. O tipo provável é apenas uma inferência; funções e formatos ambíguos exigem revisão humana. Use Ver propriedades para conferir espaços externos, sugestão decimal e origem.","muted"));$("screen").append(filters);
  }
  if(view==="review_reasons"){
    const c=card("Motivos da revisão");c.append(el("p","Cada bloco é contado uma vez, pelo primeiro motivo registrado. Ausência de default não é erro. A associação por nome não autoriza alterações.","muted"),
      table(["Código","Motivo","Blocos","Ação sugerida"],data,r=>btn("Ver blocos",()=>openView("review_blocks",id,0,{review_state:r[0]}))));
    $("screen").append(c,btn("Todos os blocos",()=>openView("review_blocks",id), "primary"),btn("Por script",()=>openView("review_scripts",id)),
      btn("Diagnóstico de atributos",()=>openView("attribute_diagnosis",id)));
    if(released)$("screen").append(btn("Reanalisar SQLs armazenados",()=>openView("reuse_options",id)));
    return;
  }
  if(view==="attribute_diagnosis"){
    const c=card("Causas específicas dos atributos ausentes ou ambíguos");
    c.append(table(["Código","Causa","Blocos"],data,null));
    const output=el("textarea");output.readOnly=true;output.rows=6;output.style.width="100%";
    output.setAttribute("aria-label","Contagens sanitizadas para compartilhar");
    output.value=data.map(r=>r[0]+": "+r[2]).join("\n")||"Nenhum bloco com falha de identidade do atributo.";
    c.append(el("p","Copie apenas as contagens abaixo para compartilhar o diagnóstico, sem nomes, valores ou UUIDs.","muted"),output);
    $("screen").append(c,btn("Ver blocos afetados",()=>openView("review_blocks",id,0,{review_state:"ATTRIBUTE_MISSING_OR_AMBIGUOUS"}),"primary"),btn("← Diagnóstico",()=>openView("review_reasons",id,0,{},false)));return;
  }
  if(view==="review_blocks"){
    const c=card("Escopo da consulta");
    c.append(pairs([["Motivo",extra.review_state||"Todos"],["Script ID",extra.script||"Todos"]]),
      btn("Limpar filtros",()=>openView(view,id,0,{},false)),btn("Por motivo",()=>openView("review_reasons",id,0,{},false)),btn("Por script",()=>openView("review_scripts",id,0,{},false)));
    $("screen").append(c);
  }
  const specs={
    review_scripts:[["ID","Script","Análise","Blocos","Candidatos estruturais","Ignorar: sem default/vazio","Demais motivos"],r=>btn("Ver blocos",()=>openView("review_blocks",id,0,{script:r[0]})),[2]],
    review_blocks:[["ID","Script","Bloco","Linha inicial","Linha final","Valor SQL","Código","Default registrado","Motivo","Ação sugerida"],r=>link("Detalhar","review_block_detail",id,{block:r[0]}),[5,7]],
    items:[["ID","Ordem","Arquivo","Estado","Código"],r=>r[3]==="SUCCEEDED"?link("Ver documentos","snapshots",r[0]):null,[3]],
    snapshots:[["ID","Membro","UUID raiz","Identidade","Documento"],r=>link("Ver estrutura","nodes",r[0],{section:({History:"HISTORY",Comments:"COMMENTS"})[r[4]]||"CURRENT"}),[3]],
    fields:[["ID","Definition","Brick","Campo / nome observado","UUID","Identidade","Situação do default","Default Value (prévia)","Tipo provável"],r=>link("Ver propriedades","field_detail",r[0]),[5,6]],
    catalog_fields:[["ID","Definition","Brick","Campo / nome observado","UUID","Identidade","Situação do default","Default Value (prévia)","Tipo provável"],r=>link("Ver propriedades","field_detail",r[0]),[5,6]],
    catalog_selection_fields:[["ID","Definition","Brick","Campo / nome observado","UUID","Identidade","Situação do default","Default Value (prévia)","Tipo provável","Versão ID"],r=>link("Ver propriedades","field_detail",r[0]),[5,6]],
    nodes:[["ID","Pai","Elemento","Namespace","UUID","Identidade","Default","Nó de valor"],r=>r[6]!=null?link("Ver Default Value","field_detail",r[0]):link("Detalhar elemento","properties",r[0]),[5,6]],
    properties:[["ID","Propriedade","Namespace","Prévia textual","Filhos"],r=>link(r[4]?"Ver filhos":"Ver texto",r[4]?"properties":"text_fragments",r[0]),[]],
    attributes:[["Nome","Valor (prévia)","Comprimento"],null,[]],
    text_fragments:[["Sequência","Prévia textual (até 1.000 caracteres)","Comprimento original"],null,[]],
    relations:[["ID","Relação","UUID de referência","Destino","Estado"],r=>r[3]?link("Ver destino","properties",r[3]):null,[4]],
    scripts:[["ID","Arquivo","Estado","Código","Encoding"],r=>btn("Ver código SQL",()=>openView("sql_source",id,0,{script:r[0]})),[2]],
    blocks:[["ID","Bloco","Estado","Código","Valor SQL"],r=>link("Ver evidência","block_detail",r[0]),[2,4]],
    projections:[["Ordem","Coluna","Byte inicial","Byte final"],null,[]],
    sql_coverage:[["ID","Arquivo","Bloco","Valor SQL","Correspondência observada","Revisão estrutural"],r=>link("Ver evidência","block_detail",r[0]),[3,4,5]],
    definition_coverage:[["Nó","Definition","Identidade","Default","Observação"],r=>link("Ver propriedades","field_detail",r[0]),[2,3,4]],
    root_coverage:[["Snapshot","Definition","UUID raiz","Identidade","Blocos observados"],r=>link("Ver estrutura","nodes",r[0],{section:"CURRENT"}),[3]],
    sql_roots:[["ID","Script","Bloco","Raiz observada","Snapshots observados"],r=>link("Ver evidência","block_detail",r[0]),[]],
    expression_alerts:[["ID","Script","Ocorrência SQL","Bloco","Linha inicial","Linha final","Linha do valor","Prefixo SQL","Prefixo default","Default","Situação"],r=>link("Ver evidência","block_detail",r[0]),[9,10]],
    block_links:[["ID","Script","Bloco","UUID raiz","Versão ID","Definition","Vínculo","Revisão estrutural"],r=>link("Ver evidência","block_detail",r[0]),[6,7]],
    executions:[["ID","Operação","Início","Término","Duração (ms)","Estado","Código"],null,[5]],
    audit:[["ID","Data","Operador","Evento","Execução"],null,[]]
  };
  if(view==="block_detail"){
    const c=card("Evidência técnica — somente leitura");const r=data[0];if(r){c.append(pairs(["ID","UUID raiz","UUID atributo","Marcador início","Marcador fim","SQL início","SQL fim","Valor início","Valor fim","Guard início","Guard fim","UUID brick","Text-ID cabeçalho","Brick cabeçalho","Text-ID SQL","Forma do valor","Revisão","Gerador início","Gerador fim","Comentário início","Comentário fim"].map((name,i)=>[name,r[i]])),link("Ver projeções","projections",r[0]));}else c.append(el("p","Nenhuma evidência disponível."));$("screen").append(c,paging([],view,id,after,extra));return;
  }
  if(view==="items"&&mode==="CATALOG"){const actions=el("div",undefined,"actions");actions.append(btn("Consultar campos importados",()=>openView("fields",id,0,{},false),"primary"),btn("Histórico de importações",()=>catalogHistory()));$("screen").append(actions);if(data.some(r=>r[3]!=="SUCCEEDED"))$("screen").append(el("div","Arquivos com falha ou cancelados não geram versão no acervo. A tentativa e seu código ficam preservados no histórico.","warning"));}
  if(view==="properties"){const a=el("div",undefined,"actions");a.append(link("Atributos XML do elemento","attributes",id),link("Texto do elemento","text_fragments",id),link("Relações do elemento","relations",id));$("screen").append(a);}
  const [heads,action,states]=specs[view];$("screen").append(table(heads,data,action,states),paging(data,view,id,after,extra));
}
function renderReviewDetail(data,id,block){
  const r=data.block;
  title("Diagnóstico do bloco "+r[2],"Revisão somente leitura; não há autorização de preenchimento ou ativação.");
  $("screen").append(nav());
  const c=card("Motivo registrado e próxima ação");
  c.append(el("strong",data.reason),el("p",data.action,"info"),pairs([["Script",r[1]],["Código",r[10]],["Linhas",r[12]==null?"—":r[12]+"–"+r[13]],["Linha do valor",r[14]],["Valor SQL",r[9]],["Default registrado",r[11]]]),
    link("Ver evidência SQL / offsets","block_detail",block));
  const scope=card("Identidade e escopo da revisão");
  scope.append(pairs([["UUID raiz",r[3]],["UUID atributo",r[4]],["UUID brick",r[5]],["Text-ID cabeçalho (prévia)",r[6]],["Brick cabeçalho (prévia)",r[7]],["Text-ID SQL (prévia)",r[8]],["Raízes Product válidas no escopo",data.scope_roots_capped?"2 ou mais":data.scope_roots],["Definition no escopo",data.scope_definition?data.scope_definition[1]+" · ID "+data.scope_definition[0]:null]]));
  const checkLabels={MATCH:"Correspondência observada",NOT_OBSERVED:"Não localizado",AMBIGUOUS:"Ambíguo",NOT_CONFIRMED:"Não confirmado",KIND_OR_IDENTITY_MISMATCH:"Tipo de elemento ou identidade divergente",MISMATCH:"Divergente",NOT_EVALUATED:"Não avaliado"};
  scope.append(pairs([["Identidade raiz",checkLabels[data.checks.root]],["Identidade atributo",checkLabels[data.checks.attribute]],["Identidade brick",checkLabels[data.checks.brick]],["Contexto do brick",checkLabels[data.checks.brick_context]],["Text-ID",checkLabels[data.checks.text_id]]]));
  if(data.field){
    const f=data.field;scope.append(pairs([["Atributo observado",f[1]],["Brick observado",f[2]],["Default do campo observado",f[3]],["Tipo provável",data.default_type]]));
    if(data.default_preview.length)scope.append(el("div",data.default_preview[0][1],"value"));
    scope.append(el("p","A propriedade do campo observado não comprova o vínculo completo do bloco; consulte o motivo acima.","muted"),link("Ver propriedades do campo","field_detail",f[0]));
  }else scope.append(el("p","Nenhum atributo único foi comprovado no escopo desta revisão.","muted"));
  $("screen").append(c,scope);
  function suggestions(titleText,rows,more){
    const cardBox=card(titleText);
    cardBox.append(el("p","Mesmo ambiente de origem. Indícios somente para investigação; não alteram a seleção nem autorizam geração. Até 10 resultados.","muted"),
      table(["Versão ID","Definition","Snapshot ID","Origem","No escopo","Raiz igual","Ocorrências do UUID atributo"],rows.map(x=>[...x.slice(0,4),x[4]?"Sim":"Não",x[5]?"Sim":"Não",x[6]]),null));
    if(more)cardBox.append(el("p","Há mais resultados no catálogo; refine a consulta no acervo.","muted"));
    return cardBox;
  }
  $("screen").append(suggestions("Versões com UUID raiz observado",data.root_suggestions,data.root_more),
    suggestions("Indícios pelo nome do arquivo",data.name_suggestions,data.name_more),btn("← Voltar",goBack));
}
function renderReuse(data,id,after){
  title(...labels.reuse_options);$("screen").append(nav());
  const c=card("Fontes da revisão "+id);
  c.append(pairs([["Ambiente de origem",data.origin],["Ambiente de destino (preservado)",data.destination],["Scripts",data.scripts.length]]),
    table(["Item SQL","Script","Análise","Versão original ID","Carga de importação","Fonte retida"],data.scripts.map(r=>[...r.slice(0,5),r[5]==="AVAILABLE"?"Disponível para verificação":"Indisponível"]),null,[2]));
  if(!data.eligible)c.append(el("p","Reuso integral indisponível: há fontes faltantes, inválidas ou seleção incompleta. Não omita scripts silenciosamente; prepare nova revisão com todas as fontes autorizadas.","warning"));
  $("screen").append(c);
  const l=card("Escolha o lote confirmado");
  l.append(el("p","A reanálise cria nova carga, conserva o ambiente de destino, verifica os bytes retidos e mantém as versões e resultados anteriores. Não gera SQL.","muted"),
    table(["Revisão ID","Lote","Revisão","Definitions"],data.lots,r=>{
      const b=btn("Reanalisar",async()=>{
        if(!confirm("Reanalisar todos os "+data.scripts.length+" scripts da carga "+id+" usando o lote "+r[0]+"? Nenhum arquivo será alterado."))return;
        const result=await job({op:"reanalyze",source:id,revision:r[0]});
        load=result.load;loadLabel="Carga "+load+" | "+data.origin+" → "+data.destination;stack=[];current=null;
        await openView("compare_reviews",load,0,{source:id},false);
        const status=el("div","Reanálise concluída: "+result.succeeded+" analisado(s), "+result.failed+" falha(s), "+result.cancelled+" cancelado(s) · "+(result.processing_ms/1000).toFixed(2)+" s.",(result.failed||result.cancelled)?"warning":"info");
        $("status").replaceChildren(status);
      },"primary");b.disabled=!data.eligible;return b;
    }));
  if(after)l.append(btn("Primeira página",()=>openView("reuse_options",id,0,{},false)));
  if(data.lots.length>=40)l.append(btn("Próxima página",()=>openView("reuse_options",id,data.lots.at(-1)[0],{},false)));
  l.append(btn("Abrir lotes no Catálogo",()=>lotList()));$("screen").append(l);
}
function definitionScopeCard(scope,heading="Definitions da revisão"){
  const c=card(heading);
  c.append(el("p",scope.lot?"Lote "+scope.lot[1]+" · revisão "+scope.lot[2]+" (ID "+scope.lot[0]+")":"Carga combinada original, sem lote confirmado reutilizável.","muted"));
  if(scope.inventory!=="OBSERVED"){c.append(el("p","Escopo indisponível ou incompleto; não foi exibida uma seleção parcial.","warning"));return c;}
  c.append(table(["Ordem","Ocorrência ZIP ID","Definition","Estado","Carga original","Snapshot do lote","Código"],scope.definitions,null,[3]));
  return c;
}
function renderComparisonOptions(rows,id,after){
  title(...labels.comparison_options);$("screen").append(nav());
  const c=card("Revisões do mesmo contexto");
  c.append(el("p","A comparação confirma somente as ocorrências de origem registradas. Não cria uma nova carga nem comprova identidade de atributos.","muted"),
    table(["Carga","Criação (São Paulo)","Scripts","Lote revisão ID","Lote","Revisão"],rows,
      r=>btn("Comparar com a atual",()=>openView("compare_reviews",id,0,{source:r[0]}))));
  $("screen").append(c,paging(rows,"comparison_options",id,after,{}));
}
function renderComparison(data){
  title(...labels.compare_reviews);$("screen").append(nav());
  const c=card("Resultado comparativo");
  c.append(pairs([["Carga anterior",data.source],["Nova carga",data.new],["Mesmo conjunto ordenado de fontes",data.same_sources?"Mesmas ocorrências originais registradas, na mesma ordem":"Não confirmado: fontes diferentes, incompletas ou sem proveniência válida"]]),
    table(["Código","Motivo","Antes","Agora"],data.reasons,null));
  $("screen").append(c);
  const scope=card("Diferenças no conjunto de Definitions");
  if(data.definition_changes){
    const d=data.definition_changes;
    scope.append(pairs([["Ocorrências mantidas",d.shared.length],["Ocorrências removidas",d.removed.length],["Ocorrências adicionadas",d.added.length]]),
      el("p","Comparação por ocorrência importada, não por nome ou equivalência de UUID. Tentativas sem versão aparecem nas listas de escopo.","muted"));
  }else scope.append(el("p","Comparação de escopos incompleta.","warning"));
  $("screen").append(scope,definitionScopeCard(data.scope_before,"Definitions — revisão comparada"),definitionScopeCard(data.scope_after,"Definitions — revisão atual"));
  const scripts=card("Comparação por ocorrência SQL");
  if(data.same_sources)scripts.append(table(["Ocorrência original","Script","Item anterior","Item atual","Blocos antes","Agora","Candidatos antes","Agora","Ignorados antes","Agora","Alertas antes","Agora"],data.script_comparison,null),
    el("p","Contagens de registros por ocorrência, sem presumir equivalência individual dos blocos ou integridade binária.","muted"));
  else scripts.append(el("p","Comparação por ocorrência não disponível. As contagens gerais não representam evolução controlada do mesmo conjunto.","warning"));
  $("screen").append(scripts,btn("Abrir resultado da revisão atual",()=>openView("report",data.new,0,{},false),"primary"),
    btn("Diagnóstico de atributos",()=>openView("attribute_diagnosis",data.new)),btn("Abrir carga anterior",()=>{load=data.source;loadLabel="Carga "+load;stack=[];return openView("report",load,0,{},false);}));
}
const verificationOutcomes={
  SOURCE_VERIFY_OBSERVED:"Registros da forma observada reproduzidos",
  SOURCE_VERIFY_LIMITED:"Registros reproduzidos — forma limitada ou não suportada",
  SOURCE_VERIFY_DIVERGENT:"Fontes indisponíveis ou registros divergentes",
  SOURCE_VERIFY_INVENTORY_INVALID:"Inventário inválido",
  SOURCE_VERIFY_CANCELLED:"Cancelada",
  SOURCE_VERIFY_FAILED:"Falha técnica",
  SESSION_INTERRUPTED:"Interrompida pela sessão"
};
function renderReviewInventory(data,id){
  title("Revisão do lote SQL","Inventário completo por ocorrência e verificação de fontes, sem geração.");
  $("screen").append(nav(),el("div","Geração bloqueada. A integridade das fontes não comprova identidade, codec ou autorização de alteração.","warning"));
  const c=card("Inventário do lote");
  c.append(pairs([["Origem",data.origin],["Destino",data.destination]]));
  if(data.inventory!=="OBSERVED"){
    c.append(el("p","Inventário vazio ou fora do limite. Não será apresentado um conjunto parcial.","warning"));
  }else{
    const t=data.totals, availability={AVAILABLE_UNVERIFIED:"Retida — não verificada",UNAVAILABLE:"Indisponível",DUPLICATE_OCCURRENCE:"Ocorrência duplicada"};
    c.append(pairs([["Scripts",t.scripts],["Fontes retidas (metadados)",t.retained_available],["Scripts sem blocos",t.without_blocks],
      ["Blocos",t.blocks],["Candidatos estruturais",t.candidates],["Ignorar — sem default/vazio",t.ignored],
      ["Demais motivos",t.other],["Blocos com alertas Skye",t.alerts],["Sem classificação funcional",t.unclassified]]),
      el("p","As três categorias de revisão somam todos os blocos. Alertas Skye e ausência de classificação são contagens independentes. Fonte retida não significa integridade verificada.","muted"),
      table(["Ordem","Script","Análise","Ocorrência original ID","Fonte","Blocos","Candidatos","Ignorar","Demais","Alertas","Sem classificação"],
        data.scripts.map(r=>[r[1],r[2],r[3],r[4],availability[r[5]]||r[5],...r.slice(6)]),
        r=>{const item=data.scripts.find(s=>s[1]===r[0])[0];const a=el("div",undefined,"actions");a.append(btn("Ver código SQL",()=>openView("sql_source",id,0,{script:item})),btn("Revisar blocos",()=>openView("review_blocks",id,0,{script:item})));return a;},[2]));
  }
  $("screen").append(c,definitionScopeCard(data.scope),btn("Simular construção do lote",()=>openView("construction_batch",id)),btn("Conferir plano e qualificação",()=>openView("construction_plan",id)),btn("Evidências de qualificação",()=>openView("qualification_observations",id)),btn("Comparar com revisão existente",()=>openView("comparison_options",id)),sourceIntegrityCard(id));
  const h=card("Últimas verificações");
  h.append(el("p","Até dez execuções mais recentes, com resultado e operador registrados. O detalhe por script é transitório e não autoriza geração.","muted"),
    table(["Execução","Início (São Paulo)","Término","Duração (ms)","Operador","Versão","Estado","Resultado"],
      data.history.map(r=>[...r.slice(0,7),verificationOutcomes[r[8]||r[7]]||r[8]||r[7]||"Sem resultado"]),null,[6]),
    btn("Atualizar inventário e histórico",()=>openView("batch",id,0,{},false)),
    btn("Todas as execuções",()=>openView("executions",id)),
    btn("Auditoria da revisão",()=>openView("audit",id)));
  $("screen").append(h);
}
const sqlReviewReasons={
  ACTIVE_SHAPE_UNCONFIRMED:"Forma ativa não reconhecida — revisão humana",
  TEXT_ID_MISMATCH:"Text-ID do cabeçalho e SQL divergentes",
  GENERATOR_UNCONFIRMED:"Gerador não confirmado",
  VALUE_NULL_OR_EMPTY:"Valor NULL ou literal vazio",
  POSSIBLE_SKYE_EXPRESSION:"Possível expressão Skye",
  VALUE_LEXICAL_REVIEW:"Valor requer revisão lexical",
  COMMENTED_SHAPE_UNCONFIRMED:"Forma comentada não reconhecida",
  ACTIVE_MARKER_UNRESOLVED:"Marcador ativo sem bloco delimitado",
  COMMENT_MARKER_UNRESOLVED:"Marcador comentado sem envelope comprovado"
};

const constructionAlerts={WHITESPACE_ONLY:"Somente espaços/brancos",LEADING_WHITESPACE:"Branco inicial",TRAILING_WHITESPACE:"Branco final",CONTROL_OR_FORMAT:"Controle/formato invisível"};
const constructionStatus={SIMULATION_ONLY:"Simulação disponível",BATCH_SIMULATION_ONLY:"Simulação do inventário",SIMULATED:"Alteração simulada",UNCHANGED:"Mantido",STRUCTURAL_ONLY:"Correspondência estrutural — não aprovada",QUOTED_ASCII:"Literal entre aspas",UTF8MB4_HEX:"Literal hexadecimal UTF-8",POSSIBLE_SKYE_EXPRESSION:"Possível expressão Skye — mantida",PREVIEW_BLOCK_LIMIT:"Limite por script excedido",BATCH_LIMIT_OR_EMPTY:"Inventário vazio ou limite interativo excedido",REPLAY_MATCH_UNSUPPORTED:"Forma não suportada",REPLAY_MATCH_LIMITED:"Forma limitada",UNAVAILABLE:"Fonte indisponível",PREVIEW_INTEGRITY_OR_ENCODING_FAILED:"Falha de integridade ou encoding",PLAN_INTEGRITY_FAILED:"Plano indisponível: verificação de integridade não concluída",PLAN_SCOPE_INVALID:"Escopo do plano inválido"};
function constructionName(code){return constructionStatus[code]||code||"—";}
function constructionSummary(t){
  return pairs([["Blocos observados na simulação",t.blocks],["Alterações simuladas",t.simulated],["Blocos mantidos",t.unchanged],["Blocos com alertas",t.with_alerts],...Object.keys(constructionAlerts).map(k=>[constructionAlerts[k],t.alerts[k]||0])]);
}
function renderQualificationObservations(data,id){
  title("Evidências de qualificação","Consulta delimitada da revisão persistida, independente da prévia de construção.");
  $("screen").append(nav(),el("div","E07 não comprovado · E08 indeterminado · Geração bloqueada. Nenhuma fonte SQL é relida nesta consulta.","warning"));
  const a=data.E07,b=data.E08,c=card("Escopo e inventário");
  c.append(pairs([["Definitions registradas / concluídas",b.definition_attempts+" / "+b.definitions_succeeded],
    ["Scripts registrados",b.sql_attempts],["Fontes retidas disponíveis (metadados)",b.retained_metadata_available],
    ["Inventário Definition",b.scope_inventory],["Inventário SQL",b.retained_inventory],
    ["Integridade atual dos bytes","Não verificada"],["Pares observados",a.recorded_pair_observations],
    ["Candidatos estruturais registrados",a.recorded_structural_candidates],["Candidatos confirmados",a.confirmed_candidates]]),
    el("p","Uma fonte retida não comprova bytes íntegros; um par observado não comprova identidade, revisão ou autorização.","muted"),
    btn("Conferir plano e bytes",()=>openView("construction_plan",id)));
  $("screen").append(c);
  const statuses={QUERY_EXHAUSTED:"Consulta esgotada — contagem observada",LIMIT_REACHED:"Limite atingido — observação parcial",ROW_COUNT_MISMATCH:"Contagem divergente",QUERY_INCONSISTENT:"Consulta inconsistente"};
  for(const [label,key,view] of [["SQL → Definition","sql_to_definition","sql_coverage"],["Definition → SQL","definition_to_sql","definition_coverage"]]){
    const d=b[key],section=card(label);
    section.append(pairs([["Estado",statuses[d.status]||"Indeterminado"],["Registros no recorte",d.recorded],["Registros observados",d.observed],
      ["Limite de observação",b.observation_limit_per_direction]]),
      el("p","A contagem não representa cobertura funcional determinada, mesmo se todos os registros do recorte foram observados.","muted"));
    if(d.counts) section.append(table(["Classificação observada","Quantidade"],Object.entries(d.counts),null));
    section.append(btn("Consultar detalhes",()=>openView(view,id)));
    $("screen").append(section);
  }
  const details=el("details");details.append(el("summary","Retorno sanitizado para avaliação técnica"),el("pre",JSON.stringify(data,null,2),"value"));
  $("screen").append(details,btn("← Voltar",goBack));
}
function renderReviewQueue(queue,id){
  const c=card("Fila de conferência do plano"), select=el("select");
  select.setAttribute("aria-label","Filtrar blocos do plano");
  for(const [value,label] of [["ALL","Todos"],["REVIEW_ALERT","Alterações com alerta"],["REVIEW_SIMULATION","Alterações sem alerta"],["REVIEW_KEEP","Mantidos"]])select.append(new Option(label,value));
  const body=el("div");
  const labels={REVIEW_ALERT:"Conferir alerta",REVIEW_SIMULATION:"Conferir simulação",REVIEW_KEEP:"Conferir manutenção"};
  const render=()=>{
    const rows=queue.rows.filter(row=>select.value==="ALL"||row.review_action===select.value);
    body.replaceChildren(el("p",rows.length+" de "+queue.rows.length+" blocos observados","muted"),
      table(["Ordem","Script","Bloco","Linha","Linha do valor","Conferência","Motivo","Alertas"],
        rows.map(x=>[x.script_order,x.script_name,x.ordinal,x.line,x.value_line,labels[x.review_action],constructionName(x.reason),x.alerts.map(a=>constructionAlerts[a]||a).join("; ")]),
        row=>{const x=rows.find(v=>v.script_order===row[0]&&v.ordinal===row[2]);
          return btn("Conferir trecho",()=>openView("construction_preview",id,0,{script:x.item,line:x.value_line||x.line}));}));
  };
  select.onchange=render;
  c.append(el("p","Lista derivada do plano candidato exibido. Abrir um trecho faz nova consulta da fonte; não grava decisão, não aprova SQL nem certifica que a revisão humana ocorreu.","warning"),select,body);
  render();return c;
}
function renderOperationalReadiness(data,id){
  const c=card("Fluxo operacional e qualificação"), f=data.flow;
  const stages=[["Carga","load"],["Correlação","correlation"],["Revisão","review"],["Plano","plan"],["Qualificação","qualification"],["Aprovação específica","approval"],["Construção","construction"],["Verificação","verification"],["Publicação","publication"],["Histórico","history"]];
  const states={RECORDED:"Registrada",INCOMPLETE:"Incompleta",INDETERMINATE:"Indeterminada",OBSERVATIONS_ONLY:"Observações, sem aprovação",FROZEN_CANDIDATE_ONLY:"Candidato congelado",NOT_AVAILABLE:"Indisponível",E07_E08_REQUIRED:"E07/E08 pendentes",SIMULATION_ONLY:"Somente simulação",NOT_COMPLETE:"Prévia completa indisponível",STATIC_BYTES_PASS:"Bytes estáticos verificados",NOT_PROVEN:"Não comprovado",BLOCKED:"Bloqueada",AVAILABLE:"Disponível",NO_RECORDS:"Sem registros"};
  c.append(el("p","Etapas observadas nesta consulta; não são uma execução de geração nem autorização de SQL.","warning"),
    pairs(stages.map(([label,key])=>[label,states[f[key]]||"Indeterminado"])));
  const e=data.evidence, a=e.E07, b=e.E08;
  const details=el("details");details.append(el("summary","E07/E08 — evidências e requisitos faltantes"),
    el("p","As contagens vêm da revisão persistida; somente a prévia completa usa o replay atual. Nenhuma delas prova caso real autorizado ou cobertura bidirecional.","muted"),
    pairs([["E07","Não comprovado"],["Blocos registrados",a.recorded_blocks],["Pares observados",a.observed_pairs],["Candidatos estruturais registrados",a.recorded_structural_candidates],["Alterações simuladas no plano completo",a.simulated_changes_complete_plan],["Candidatos confirmados",a.confirmed_candidates],
      ["E08","Indeterminado"],["Definitions registradas / concluídas",b.definitions_recorded+" / "+b.definitions_succeeded],["Scripts registrados",b.scripts_recorded],["Escopo aprovado e cobertura bidirecional","Não comprovados"]]),
    el("p","Retorno sanitizado para revisão técnica: apenas estados e contagens, sem nomes, identificadores, valores, hashes ou caminhos. Não substitui os comprovantes privados.","muted"),
    el("pre",JSON.stringify(data,null,2),"value"));
  c.append(details,pairs([["Execuções registradas",data.history_counts.executions],["Eventos de auditoria",data.history_counts.audit_events]]),
    btn("Evidências bidirecionais",()=>openView("qualification_observations",id)),btn("Ver execuções",()=>openView("executions",id)),btn("Ver auditoria",()=>openView("audit",id)));
  return c;
}
function renderConstructionBatch(data,id){
  title("Simulação de construção do lote","Consulta transitória, sem exportação, aprovação ou liberação de SQL.");
  $("screen").append(nav(),el("div","Geração BLOCKED · Cobertura INDETERMINATE. A simulação não comprova a identidade semântica nem compatibilidade com o banco ou importador de terceiro.","warning"));
  if(data.operational_readiness)$("screen").append(renderOperationalReadiness(data.operational_readiness,id));
  if(data.construction_outcome){
    const o=data.construction_outcome, c=card("Resultado da construção — alterações e preservação");
    const labels={PREVIEW_INCOMPLETE:"Prévia incompleta — não é possível contar todos os scripts",
      ZERO_WITH_PENDING_REVIEW:"Zero alterações simuladas, com pendências de revisão",
      ZERO_CHANGES_OBSERVED:"Zero alterações observadas — não é conclusão de cobertura",
      CHANGES_WITH_PENDING_REVIEW:"Alterações simuladas, com pendências de revisão",
      CHANGES_OBSERVED:"Alterações observadas — ainda não qualificadas"};
    c.append(el("p",labels[o.status]||"Estado não reconhecido","warning"),
      pairs([["SQLs no plano completo",o.scripts],["SQLs com ajustes simulados",o.changed_scripts],
        ["SQLs preservados na prévia",o.preserved_scripts],["Blocos com ausência/default vazio",o.legitimate_no_default_blocks],
        ["Blocos com valor existente protegido",o.protected_value_blocks],["Expressões para revisão",o.expression_review_blocks],
        ["Blocos não resolvidos/outros",o.unresolved_blocks],["Scripts com marcador indeterminado",o.unknown_marker_scripts]]),
      el("p","O pacote final deverá conter todos os scripts, mesmo quando nenhum exigir alteração. A exportação real permanece bloqueada; zero alterações não prova ausência de defaults.","muted"));
    const safe=el("pre",JSON.stringify({construction_outcome:o,evidence:data.operational_readiness?.evidence},null,2));
    const details=el("details");details.append(el("summary","Resultado sanitizado para suporte (somente estados e contagens)"),safe);
    c.append(details);$("screen").append(c);
  }
  if(!data.totals){
    $("screen").append(el("p",constructionName(data.status),"warning"));
    if(!data.operational_readiness)$("screen").append(btn("Conferir plano e qualificação",()=>openView("construction_plan",id)));
    $("screen").append(btn("← Voltar",goBack));return;
  }
  const c=card("Inventário e contagens de simulação");
  c.append(pairs([["Scripts no inventário",data.totals.scripts],["Scripts com prévia disponível",data.totals.previewed]]),
    el("p",data.all_sources_previewed?"Prévia disponível para todo o inventário; não equivale à cobertura funcional.":"Contagens somente dos scripts simulados; há fontes sem prévia.","warning"),
    constructionSummary(data.totals),
    table(["Ordem","Script","Estado","Blocos","Simulados","Mantidos","Com alertas"],data.scripts.map(x=>[x.order,x.name,constructionName(x.status),x.totals?.blocks,x.totals?.simulated,x.totals?.unchanged,x.totals?.with_alerts]),r=>btn("Abrir script",()=>openView("construction_preview",id,0,{script:data.scripts.find(x=>x.order===r[0]).item}))));
  if(data.plan_status==="FROZEN_CANDIDATE_ONLY"){
    const p=card("Plano candidato congelado");
    p.append(el("p","Impressão digital do escopo, insumos, regras e mudanças observadas nesta consulta. Não é aprovação nem cobertura determinada. Nenhum plano é persistido ou exportado.","warning"),
      pairs([["Regra",data.plan_rule],["SHA-256 do plano",data.plan_sha256],["Gate operacional","E07/E08 pendentes"]]),
      table(["Ordem","Comentados originais","Ativos originais","Marcadores indeterminados","Simulados","Comentados mantidos","Simulados com alerta"],data.construction_counts.map(x=>[x.order,x.original?.commented,x.original?.active,x.original?.unknown,x.simulated,x.commented_maintained,x.with_review_alert]),null));
    const g=card("Motivos da construção simulada"),r=data.readiness;
    g.append(el("p","Os números abaixo classificam os blocos comentados observados na prévia completa, não o SQL ativo.","muted"),
      pairs([["Ausência legítima/default vazio",r.legitimate_ignored],["Valor existente protegido",r.existing_value_protected],["Expressões para revisão",r.expression_review],["Não resolvidos/demais",r.unresolved_or_other]]),
      table(["Motivo","Blocos"],Object.entries(r.reason_counts).map(([k,v])=>[constructionName(k),v]),null));
    const v=card("Revisão necessária"),rr=data.review_requirements;
    v.append(el("p","Classificação das decisões esperadas, ainda sem autorização. Alertas não equivalem a revisão humana concluída.","warning"),
      pairs([["Alterações simuladas sem alerta",rr.simulated_without_alert],["Alterações simuladas com alerta",rr.simulated_with_alert],
        ["Blocos observados mantidos",rr.maintained_observed],["Revisões humanas concluídas",rr.human_review_completed],["Aprovação","Indisponível"]]));
    $("screen").append(c,p,g,v);
    if(data.review_queue)$("screen").append(renderReviewQueue(data.review_queue,id));
    $("screen").append(btn("← Voltar",goBack));return;
  }
  if(data.plan_status)c.append(el("p","Plano completo indisponível: "+data.plan_status,"warning"));
  $("screen").append(c);
  if(!data.operational_readiness)$("screen").append(btn("Conferir plano candidato",()=>openView("construction_plan",id)));
  $("screen").append(btn("← Voltar",goBack));
}
function renderConstructionPreview(data,id){
  title("Prévia de construção SQL","Simulação transitória · "+(data.name||"Script"));
  $("screen").append(nav(),el("div","NÃO QUALIFICADO PARA EXECUÇÃO. Geração BLOCKED; cobertura INDETERMINATE. Nenhum arquivo é criado ou autorizado.","warning"));
  if(!data.totals){$("screen").append(el("p",constructionName(data.status),"warning"),btn("← Voltar",goBack));return;}
  const report=card("Construção simulada e alertas");
  report.append(constructionSummary(data.totals),el("p","Branco significa caractere existente, não string vazia. Alertas são cumulativos; valores e espaços não são normalizados. O limite interativo não é capacidade do banco.","muted"));
  const go=extra=>openView("construction_preview",id,0,{script:data.item,side:data.side,page:data.page,...extra},false);
  report.append(table(["Bloco","Linha","Linha do valor","Resultado","Motivo","Representação","Alertas","Revisão lexical"],data.blocks.map(b=>[b.ordinal,b.line,b.value_line,constructionName(b.state),constructionName(b.reason),constructionName(b.form),(b.alerts.length?(b.alert_origin==="ORIGINAL_SQL"?"SQL mantido: ":"Default: ")+b.alerts.map(a=>constructionAlerts[a]||a).join("; "):"—"),b.lexical_review?"Sim":"—"]),r=>btn("Ir à linha",()=>go({line:r[2]||r[1]}))));
  const c=card((data.side==="original"?"Original":"Resultado simulado")+" · "+data.encoding+(data.bom?" · BOM":""));
  const controls=el("div",undefined,"actions");
  const input=el("input");input.type="number";input.min="1";input.max=String(data.line_count);input.value=String(data.lines[0][0]);input.setAttribute("aria-label","Linha da prévia");
  const prev=btn("← Página",()=>go({page:data.page-1})),next=btn("Página →",()=>go({page:data.page+1}));
  prev.disabled=data.page===0;next.disabled=!data.has_next;
  controls.append(btn("Original",()=>go({side:"original",line:Number(input.value)}),data.side==="original"?"active":""),
    btn("Resultado simulado",()=>go({side:"result",line:Number(input.value)}),data.side==="result"?"active":""),
    prev,next,input,btn("Ir à linha",()=>go({line:Number(input.value)})),el("span","Página "+(data.page+1)+" · "+data.line_count+" linhas","muted"));
  const code=el("div",undefined,"sql-code");code.tabIndex=0;code.setAttribute("aria-label","Prévia SQL somente leitura");
  for(const [number,parts] of data.lines){const row=el("div",undefined,"sql-line"),n=el("span",String(number),"sql-line-number"),content=el("code");if(number===data.target_line)row.classList.add("sql-target-line");for(const [,fragment] of parts)content.append(el("span",fragment,"sql-plain"));row.append(n,content);code.append(row);}
  c.append(controls,code);$("screen").append(report,c,btn("← Voltar",goBack));
  const target=code.querySelector(".sql-target-line");if(target)code.scrollTop+=target.getBoundingClientRect().top-code.getBoundingClientRect().top-8;
}

function renderSqlSource(data,id){
  title(...labels.sql_source);$("screen").append(nav());
  const selector=el("select");selector.setAttribute("aria-label","Script da revisão");
  for(const [item,name] of data.siblings)selector.append(new Option(name+" · item "+item,String(item),false,item===data.item));
  selector.onchange=()=>{if(!busy)openView("sql_source",id,0,{script:Number(selector.value)},false).catch(fail);};
  const toolbar=card("Arquivo e ocorrência");
  const index=data.siblings.findIndex(r=>r[0]===data.item),jumpScript=(i)=>openView("sql_source",id,0,{script:data.siblings[i][0]},false);
  const a=el("div",undefined,"actions");a.append(selector);
  const before=btn("← Script anterior",()=>jumpScript(index-1)),after=btn("Próximo script →",()=>jumpScript(index+1));
  before.disabled=index<=0;after.disabled=index>=data.siblings.length-1;
  a.append(before,after,btn("Ver diagnóstico dos blocos registrados",()=>openView("review_blocks",id,0,{script:data.item})),btn("Simular construção",()=>openView("construction_preview",id,0,{script:data.item})));
  if(stack.length)a.append(btn("← Voltar",goBack));toolbar.append(a);$("screen").append(toolbar);
  if(data.source!=="VERIFIED"){
    const messages={UNAVAILABLE:"Fonte retida indisponível ou ocorrência/proveniência inválida.",INTEGRITY_FAILED:"A fonte não passou na verificação de integridade.",ENCODING_UNCONFIRMED:"Encoding não confirmado ou inválido; não será exibido texto presumido."};
    $("screen").append(el("div",messages[data.source]||"Fonte indisponível.","warning"));return;
  }
  const metrics=el("div",undefined,"metrics"),values=data.totals;
  for(const [name,value] of [["Comentados na origem",values?.commented],["Ativos na origem",values?.active],["Ativos com alerta de revisão",values?.active_review],["Marcadores indeterminados",values?.unknown]]){
    const m=el("div",undefined,"metric");m.append(el("small",name),el("strong",value==null?"—":String(value)));metrics.append(m);
  }
  $("screen").append(metrics,el("p","Contagem de seções com marcador Add attribute reconhecido, não de todos os comandos SQL. Ativo na origem não significa descomentado pelo Workbench. Alertas são lexicais e não aprovam a execução. Geração bloqueada.","muted"));
  if(data.lexical!=="OBSERVED")$("screen").append(el("div","Classificação e destaque indisponíveis no subconjunto lexical: "+data.lexical+". Texto original decodificado exibido sem inferência.","warning"));
  const c=card("Código original · "+data.encoding+(data.bom?" · BOM":""));
  const controls=el("div",undefined,"actions");
  const input=el("input");input.type="number";input.min="1";input.max=String(data.line_count);input.value=String(data.lines[0][0]);input.setAttribute("aria-label","Número da linha");
  const go=(extra)=>openView("sql_source",id,0,{script:data.item,page:data.page,block_page:data.block_page,review_only:data.review_only,...extra},false);
  const prev=btn("← Página anterior",()=>go({page:data.page-1})),next=btn("Próxima página →",()=>go({page:data.page+1}));
  prev.disabled=data.page===0;next.disabled=!data.has_next;
  controls.append(prev,next,input,btn("Ir à linha",()=>go({line:Number(input.value)})),
    el("span","Página "+(data.page+1)+" · "+data.line_count+" linhas"+(data.continued?" · início de trecho continuado":"")+(data.continues?" · linha continua":"") ,"muted"));
  c.append(controls);
  const code=el("div",undefined,"sql-code");code.tabIndex=0;code.setAttribute("aria-label","Código SQL somente leitura");
  for(const [number,parts] of data.lines){
    const row=el("div",undefined,"sql-line"),n=el("span",String(number),"sql-line-number"),content=el("code");
    n.setAttribute("aria-hidden","true");
    const alerted=data.alerts[String(number)];
    if(alerted){row.classList.add("sql-review-line");n.title="Revisão humana · bloco(s) "+alerted.join(", ");}
    if(data.target_line===number)row.classList.add("sql-target-line");
    for(const [tone,fragment] of parts)content.append(el("span",fragment,"sql-"+(["comment","string","identifier","number","keyword","function"].includes(tone)?tone:"plain")));
    row.append(n,content);code.append(row);
  }
  c.append(code);$("screen").append(c);
  const target=code.querySelector(".sql-target-line");
  if(target)code.scrollTop+=target.getBoundingClientRect().top-code.getBoundingClientRect().top-8;
  if(data.lexical==="OBSERVED"){
    const b=card("Blocos identificados e pontos de revisão");
    b.append(el("p","A numeração pertence à visualização do arquivo original. Selecione a linha para localizar o bloco. Nenhuma ação altera o código.","muted"));
    const filter=el("div",undefined,"actions");filter.append(btn(data.review_only?"Mostrar todos os blocos":"Somente ativos com alerta",()=>go({review_only:!data.review_only,block_page:0})));
    const bp=btn("← Blocos anteriores",()=>go({block_page:data.block_page-1})),bn=btn("Próximos blocos →",()=>go({block_page:data.block_page+1}));
    bp.disabled=data.block_page===0;bn.disabled=(data.block_page+1)*40>=data.block_count;filter.append(bp,bn,el("span",data.block_count+" bloco(s) no filtro","muted"));
    const kinds={COMMENTED:"Comentado original",ACTIVE:"Ativo original",UNKNOWN:"Indeterminado"};
    b.append(filter,table(["Bloco","Estado original","Linha inicial","Linha final","Linha do valor","Revisão humana sinalizada","Motivos"],data.blocks.map(x=>[x.ordinal,kinds[x.kind],x.start_line,x.end_line,x.value_line,x.kind==="ACTIVE"?(x.review?"Sim":"Sem alerta lexical"):"—",x.reasons.map(r=>sqlReviewReasons[r]||r).join("; ")||"—"]),r=>btn("Ir à linha",()=>go({line:r[2]}))));
    $("screen").append(b);
  }
}
function sourceIntegrityCard(id){
  const c=card("Integridade das fontes SQL");
  const result=el("div");
  const states={
    REPLAY_MATCH_OBSERVED:"Registros estruturais reproduzidos",
    REPLAY_MATCH_LIMITED:"Registros reproduzidos — forma limitada",
    REPLAY_MATCH_UNSUPPORTED:"Registros reproduzidos — SQL não suportado",
    SOURCE_UNAVAILABLE:"Fonte retida indisponível",
    DUPLICATE_OCCURRENCE:"Ocorrência duplicada",
    SOURCE_INTEGRITY_OR_PARSE_FAILED:"Falha na integridade ou análise",
    SCRIPT_RECORD_MISMATCH:"Registro do script divergente",
    BLOCK_COUNT_MISMATCH:"Quantidade de blocos divergente",
    SOURCE_SPAN_INVALID:"Intervalos de bytes inválidos",
    BLOCK_RECORD_MISMATCH:"Registro de bloco divergente",
    PROJECTION_RECORD_MISMATCH:"Projeções divergentes",
    ROLE_RECORD_MISMATCH:"Papéis estruturais divergentes"
  };
  const run=btn("Verificar fontes armazenadas",async()=>{
    result.replaceChildren();
    const data=await job({op:"verify_sources",id});
    const status=data.inventory!=="OBSERVED"?"Inventário indisponível ou inválido."
      :data.all_observed_records_match?"Todos os registros da forma observada foram reproduzidos."
      :data.all_records_match?"Registros reproduzidos, mas há formas limitadas ou não suportadas."
      :"Há fontes indisponíveis ou divergências nos registros.";
    result.append(el("p",status,data.all_observed_records_match?"info":"warning"),
      el("p","Execução "+data.execution_id+" · "+(verificationOutcomes[data.outcome]||data.outcome),"muted"),
      table(["Ordem na revisão","Item SQL ID","Verificação"],data.scripts.map((r,i)=>[i+1,r[0],states[r[1]]||r[1]]),null),
      el("p","Cobertura semântica indeterminada · Geração bloqueada. Esta verificação não confirma correspondência de atributos, codec nem aprovação.","warning"));
  });
  c.append(el("p","Confere bytes retidos, registros e offsets com o parser atual. Registra a execução e seu resultado categórico, sem abrir originais, importar novamente ou alterar a revisão.","muted"),run,result);
  return c;
}
function renderReport(rows){
  title("Resultado da análise","Confira a cobertura, os candidatos estruturais e o estado do lote antes de aprofundar.");
  $("screen").append(nav());const m=el("div",undefined,"metrics"),map=new Map(rows);
  for(const name of ["Definitions processadas","Scripts analisados / indeterminados","Blocos identificados","Candidatos estruturais para revisão","Candidatos confirmados"]){const c=el("div",undefined,"metric");c.append(el("small",name),el("strong",String(map.get(name)??0)));m.append(c);}$("screen").append(m,el("div","Cobertura indeterminada. A geração permanece bloqueada até a validação das evidências e do codec.","warning"));
  const actions=el("div",undefined,"actions");
  actions.append(btn("Diagnóstico de atributos",()=>openView("attribute_diagnosis",load),"primary"));
  if(released)actions.append(btn("Reanalisar SQLs armazenados",()=>openView("reuse_options",load)));
  $("screen").append(actions);
  const c=card("Resumo da carga");c.append(pairs(rows.filter(([k])=>!["Definitions processadas","Scripts analisados / indeterminados","Blocos identificados","Candidatos estruturais para revisão","Candidatos confirmados"].includes(k))));$("screen").append(c,btn("Diagnosticar correspondências",()=>openView("review_reasons",load),"primary"),btn("Revisar lote e verificar fontes",()=>openView("batch",load)),btn("Vínculos por bloco",()=>openView("block_links",load)),btn("Relatório de expressões Skye",()=>openView("expression_alerts",load)));
}
function renderField(data){
  const r=data.identity;title("Propriedades do campo: "+r[4],"Identidade, contexto e valor direto resolvido. Propriedades desconhecidas são mantidas sem inferência.");
  $("screen").append(nav());const g=el("div",undefined,"grid"),a=card("Identificação"),b=card("Default Value · direto");
  a.append(pairs([["Definition",r[1]],["Versão ID",r[9]],["Origem",r[10]],["Nome observado",r[4]],["Brick",r[5]],["UUID",r[2]],["Identidade",stateLabels[r[3]]||r[3]]]),link("Atributos XML do campo","attributes",r[0]));
  b.append(el("p",stateLabels[r[6]]||r[6],"info"));
  const t=data.default_type;
  if(t){const names={STRING:"String",NUMERIC:"Numérico",FUNCTION:"Função (possível)",INDETERMINATE:"Indeterminado",NOT_APPLICABLE:"Não aplicável"};
    b.append(pairs([["Tipo provável",names[t.kind]],["Espaços externos",t.outer_whitespace==null?"Não avaliados":t.outer_whitespace?"Presentes (preservados)":"Não identificados"],["Prefixo Skye",t.prefix],["Sugestão decimal (não aplicada)",t.suggestion]]),el("p",t.note,t.review?"warning":"muted"));
  }
  if(r[6]==="EMPTY")b.append(el("p","Valor direto vazio.","muted"));
  else if(r[6]==="PRESENT"&&data.default_preview){b.append(el("div",data.default_preview[0]?.[1]||"","value"),el("p","Prévia do primeiro fragmento; consulte o valor integral abaixo. Espaços e quebras de linha são preservados.","muted"),link("Consultar Default Value integral","literal_piece",r[7]));}
  else b.append(el("p",r[6]==="ABSENT"?"Nenhum default direto identificado.":"Não foi possível determinar um valor direto; confira relações e propriedades abaixo.","muted"));g.append(a,b);$("screen").append(g);
  const xml=card("Atributos XML do campo");xml.append(table(["Propriedade","Valor (prévia)","Comprimento original"],data.xml_attributes,null));$("screen").append(xml);
  const p=card("Propriedades do campo (filhos diretos)");p.append(table(["ID","Propriedade","Namespace","Prévia","Filhos"],data.properties,x=>link(x[4]?"Ver filhos":"Ver texto",x[4]?"properties":"text_fragments",x[0])),link("Consultar propriedades paginadas","properties",r[0]));
  const rel=card("Relações e referências");rel.append(table(["ID","Relação","UUID","Destino","Estado"],data.relations,x=>x[3]?link("Ver destino","properties",x[3]):null,[4]),link("Consultar relações paginadas","relations",r[0]));$("screen").append(p,rel,btn("← Voltar",goBack));
}
async function historyView(after=0){
  if(mode==="CATALOG")return catalogHistory(after);
  area="module";catalogFocus=null;const data=await q("loads",null,after);load=null;loadLabel="";stack=[];current=null;title("Histórico de revisões SQL","Selecione uma análise registrada para consultar seus resultados.");
  const heads=["ID","Origem","Destino","Criação (São Paulo)","Definitions","SQLs","Cobertura"];
  $("screen").append(table(heads,data,r=>btn("Abrir resultado",async()=>{load=r[0];loadLabel="Carga "+r[0]+" | "+r[1]+" → "+r[2];await openView("report",load,0,{},false);}),[6]));if(data.length>=40)$("screen").append(btn("Próxima página",()=>historyView(data.at(-1)[0])));if(after)$("screen").append(btn("Primeira página",()=>historyView()));
}
async function catalogHistory(after=0){
  const rows=await job({op:"query",view:"catalog_history",after});
  mode="CATALOG";area="catalog";catalogFocus=null;load=null;current=null;stack=[];
  title("Histórico de importações de Definitions","Tentativas reais de ZIP em todos os módulos, inclusive falhas. A reutilização de uma versão não aparece como nova importação.");
  $("screen").append(table(["Carga","Origem","Criação (São Paulo)","Operador","ZIPs","Processados","Falhas","Cancelados","Pendentes"],rows,r=>btn("Abrir importação",()=>catalogAttempts(r[0]))),btn("← Acervo",()=>catalogBrowse(catalogFilters)));
  if(after)$("screen").append(btn("Primeira página",()=>catalogHistory()));if(rows.length>=40)$("screen").append(btn("Próxima página",()=>catalogHistory(rows.at(-1)[0])));
}
async function catalogAttempts(id,after=0){
  const rows=await job({op:"query",view:"catalog_attempts",id,after});
  const executions=await job({op:"query",view:"catalog_history_executions",id});
  mode="CATALOG";area="catalog";catalogFocus=null;load=null;current=null;stack=[];
  title("Importação "+id,"Resultado dos arquivos ZIP, sem dados específicos da análise SQL.");
  $("screen").append(table(["Item","Ordem","Arquivo","Estado","Código","Versão ID"],rows,r=>r[5]?btn("Abrir versão",async()=>catalogOpen(await job({op:"query",view:"catalog_version",id:r[5]}))):null,[3]));
  const details=card("Execuções da importação");details.append(table(["ID","Operação","Início","Término","Duração (ms)","Estado","Código"],executions,null,[5]));$("screen").append(details,btn("← Histórico de importações",()=>catalogHistory()));
  if(after)$("screen").append(btn("Primeira página",()=>catalogAttempts(id)));if(rows.length>=40)$("screen").append(btn("Próxima página",()=>catalogAttempts(id,rows.at(-1)[0])));
}
function enterModule(m){mode=m.mode;area="module";if(mode==="CATALOG")return catalogBrowse(catalogFilters).catch(fail);reviewHome();}
function home(){
  mode=null;area="home";load=null;loadLabel="";stack=[];current=null;
  title("Central de trabalho","Escolha livremente o módulo que deseja utilizar. Todos os módulos compartilham a mesma sessão local e o histórico é preservado.");
  const g=el("div",undefined,"grid");for(const m of MODULES){const c=card(m.title);c.append(el("p",m.description),btn("Abrir módulo",()=>enterModule(m),"primary"));g.append(c);}
  const v=card("Acervo e lotes");v.append(el("p","Localize versões, reutilize filtros e prepare lotes congelados para futuras revisões."),btn("Lotes de Definitions",()=>lotList()),btn("Todas as versões importadas",()=>versionView()));g.append(v);
  const a=card("Auditoria e governança");a.append(el("p","Consulte os eventos de todos os módulos, ambientes e cargas, sem iniciar uma nova operação."),btn("Consultar auditoria",()=>globalAudit()));g.append(a);$("screen").append(g);
}
async function globalAudit(scope="ALL",after=0){
  const data=await job({op:"query",view:"audit_overview",scope,after});
  mode=null;area="audit";load=null;loadLabel="";stack=[];current=null;
  title("Auditoria geral","Eventos operacionais de todos os módulos. Filtre por módulo ou abra a carga relacionada.");
  const filter=el("select");filter.setAttribute("aria-label","Filtrar auditoria por módulo");filter.append(new Option("Todos os módulos","ALL"));for(const m of MODULES)filter.append(new Option(m.title,m.mode));filter.value=scope;
  const actions=el("div",undefined,"actions");actions.append(filter,btn("Aplicar filtro",()=>globalAudit(filter.value)),btn("Eventos de filtros e lotes",()=>workspaceAudit()));$("screen").append(actions);
  const display=data.map(r=>{const a=[...r];a[1]=MODULES.find(m=>m.mode===r[1])?.title||r[1];return a;});
  $("screen").append(table(["ID","Módulo","Carga","Data (São Paulo)","Operador","Evento","Execução","Origem","Destino"],display,r=>btn("Abrir carga",async()=>{
    const original=data.find(x=>x[0]===r[0]);mode=original[1];area="module";load=original[2];loadLabel="Carga "+load+" | "+original[7]+(original[8]?" → "+original[8]:"");await openView(mode==="CATALOG"?"fields":"report",load,0,{},false);
  })));
  const pages=el("div",undefined,"actions");if(after)pages.append(btn("Primeira página",()=>globalAudit(scope)));if(data.length>=40)pages.append(btn("Próxima página",()=>globalAudit(scope,data.at(-1)[0])));$("screen").append(pages);
}
// A selection can be useful for field inspection even when it cannot form a lot.
function lotSelectionIssue(selected){
  if(!selected.length||selected.length>32)return "Selecione de 1 a 32 versões.";
  if(selected.some(r=>!r[3]))return "Selecione versões com identidade de Definition disponível.";
  if(new Set(selected.map(r=>r[5])).size!==1)return "Todas as versões devem ter a mesma origem. Remova as versões de outro ambiente.";
  if(new Set(selected.map(r=>r[3])).size!==selected.length)return "Selecione somente uma versão por UUID raiz. Remova as versões repetidas da mesma Definition.";
  return "";
}
function lotSelectionFeedback(button,notice){
  const selected=[...catalogSelection.values()],issue=lotSelectionIssue(selected);
  button.disabled=!!issue;
  notice.textContent=issue||"Seleção pronta para salvar como rascunho. Confirme e congele o lote para reutilizá-lo na Revisão SQL.";
}
async function catalogBrowse(filters={},after=0){
  const data=await job({op:"query",view:"catalog_versions",after,...filters});
  catalogFilters={...filters};catalogAfter=after;catalogFocus=null;mode="CATALOG";area="catalog";load=null;stack=[];current=null;
  title("Catálogo de Definitions","Consulte todas as versões importadas, inclusive pela Revisão SQL. Selecione versões específicas sem importar novamente.");
  const controls=card("Localizar Definitions"),bar=el("div",undefined,"actions");
  function input(label,type,value){const l=el("label",label,"field"),i=el("input");i.type=type;i.value=value??"";i.setAttribute("aria-label",label);l.append(i);bar.append(l);return i;}
  const search=input("Arquivo ou UUID raiz","search",filters.search),root=input("UUID raiz exato","search",filters.root),day=input("Dia de importação (São Paulo)","date",filters.day),version=input("Versão da série","number",filters.version);version.min="1";version.step="1";
  const [ol,origin]=envSelect("Origem");origin.options[0].textContent="Todas as origens";origin.value=filters.origin||"";bar.append(ol);
  bar.append(btn("Aplicar filtros",()=>{if(version.value&&(!Number.isSafeInteger(Number(version.value))||Number(version.value)<1))throw Error("Informe uma versão inteira positiva.");return catalogBrowse({search:search.value||null,root:root.value||null,origin:origin.value||null,day:day.value||null,version:version.value?Number(version.value):null});},"primary"),btn("Limpar filtros",()=>catalogBrowse()));controls.append(bar,btn("Salvar filtro aplicado",saveCatalogFilter),btn("Filtros salvos",()=>savedFilters()));$("screen").append(controls);
  const actions=el("div",undefined,"actions"),count=el("strong");
  const lotButton=btn(editingLot?"Salvar rascunho":"Criar lote de Definitions",createLot,"primary"),notice=el("p",undefined,"muted");
  notice.setAttribute("role","status");
  function update(){count.textContent=catalogSelection.size+" versão(ões) selecionada(s)";lotSelectionFeedback(lotButton,notice);}
  update();actions.append(count,lotButton,btn("Revisar seleção",catalogReview),btn("Consultar campos selecionados",catalogSelectedFields),btn("Limpar seleção",()=>{catalogSelection.clear();return catalogBrowse(filters,after);}),btn("Importar Definitions",prepare,"primary"),btn("Lotes de Definitions",()=>lotList()));if(editingLot)actions.append(el("span","Editando rascunho "+editingLot,"badge warning"),btn("Cancelar edição",()=>{editingLot=null;catalogSelection.clear();return catalogBrowse(filters,after);}));$("screen").append(actions,notice);
  const rows=data.map(r=>[r[0],r[1],"v"+r[2],r[3],r[5],r[6],r[12]]);
  $("screen").append(table(["Versão ID","Arquivo","Série","UUID raiz","Origem","Importação (São Paulo)","Estado"],rows,r=>{const orig=data.find(x=>x[0]===r[0]),box=el("div",undefined,"actions"),select=el("input");select.type="checkbox";select.checked=catalogSelection.has(r[0]);select.setAttribute("aria-label","Selecionar versão "+r[0]+" de "+r[1]);select.onchange=()=>{if(select.checked){if(catalogSelection.size>=32){select.checked=false;fail(Error("Limite de 32 versões por lote."));return;}catalogSelection.set(r[0],orig);}else catalogSelection.delete(r[0]);update();};const selectionLabel=el("label","Selecionar");selectionLabel.prepend(select);box.append(selectionLabel,btn("Abrir",()=>catalogOpen(orig)));return box;},[6]));
  const pages=el("div",undefined,"actions");if(after)pages.append(btn("Primeira página",()=>catalogBrowse(filters)));if(data.length>=40)pages.append(btn("Próxima página",()=>catalogBrowse(filters,data.at(-1)[0])));pages.append(el("span",data.length+" registro(s) nesta página","muted"));$("screen").append(pages);
}
async function catalogSelectedFields(){
  const ids=[...catalogSelection.keys()];
  if(!ids.length)throw Error("Selecione ao menos uma versão de Definition no catálogo.");
  area="catalog";mode="CATALOG";catalogFocus=null;load=null;current=null;stack=[];
  await openView("catalog_selection_fields",null,0,{ids},false);
}
function catalogReview(){
  area="catalog";mode="CATALOG";catalogFocus=null;load=null;current=null;stack=[];title("Seleção de Definitions","Confira as versões explícitas desta sessão. Consulte os campos sem criar lote, ou salve como rascunho para revisão SQL.");
  const rows=[...catalogSelection.values()].map(r=>[r[0],r[1],r[2]===null?"—":"v"+r[2],r[3],r[5],r[6]]);
  const lotButton=btn(editingLot?"Salvar rascunho":"Criar lote de Definitions",createLot,"primary"),notice=el("p",undefined,"muted");
  notice.setAttribute("role","status");lotSelectionFeedback(lotButton,notice);
  $("screen").append(table(["Versão ID","Arquivo","Série","UUID raiz","Origem","Importação"],rows,r=>btn("Remover",()=>{catalogSelection.delete(r[0]);catalogReview();})),notice,lotButton,btn("Limpar seleção",()=>{catalogSelection.clear();catalogReview();}),btn("← Voltar ao acervo",()=>catalogBrowse(catalogFilters,catalogAfter)),btn("Consultar campos selecionados",catalogSelectedFields));if(editingLot)$("screen").append(btn("Cancelar edição do lote",()=>{editingLot=null;catalogSelection.clear();return lotList();}));
}
function textDialog(titleText,description,includeDescription=false){
  return new Promise(resolve=>{
    const d=el("dialog"),heading=el("h2",titleText);heading.id="dialog-title";d.setAttribute("aria-labelledby",heading.id);
    const name=el("input");name.type="text";name.maxLength=120;name.required=true;
    const label=el("label","Nome","field");label.append(name);const desc=el("textarea");desc.maxLength=1000;
    const dl=el("label","Descrição (opcional)","field");dl.append(desc);
    const actions=el("div",undefined,"actions"),ok=el("button","Salvar","primary"),cancel=el("button","Cancelar");
    ok.type=cancel.type="button";ok.disabled=true;name.oninput=()=>ok.disabled=!name.value.trim();
    let result=null;ok.onclick=()=>{if(name.value.trim()){result={name:name.value.trim(),description:desc.value.trim()};d.close();}};
    cancel.onclick=()=>d.close();d.addEventListener("close",()=>{d.remove();resolve(result);},{once:true});
    actions.append(cancel,ok);d.append(heading,el("p",description,"muted"),label);if(includeDescription)d.append(dl);d.append(actions);
    document.body.append(d);d.showModal();name.focus();
  });
}
async function saveCatalogFilter(){
  const values=await textDialog("Salvar filtro","Os critérios atuais poderão ser reaplicados; nenhum item será selecionado automaticamente.");
  if(!values)return;
  await job({op:"lot",action:"filter_save",name:values.name,criteria:catalogFilters});await savedFilters();
}
async function savedFilters(after=0){
  const data=await job({op:"query",view:"saved_filters",after});
  title("Filtros salvos","Critérios dinâmicos reutilizáveis. Aplicar um filtro não modifica lotes nem seleciona versões automaticamente.");
  $("screen").append(table(["ID","Filtro","Critérios","Criação","Operador"],data.map(r=>[r[0],r[1],Object.entries(r[2]).filter(x=>x[1]!=null).map(x=>x.join(": ")).join(" · ")||"Todos",r[3],r[4]]),r=>btn("Aplicar",()=>catalogBrowse(data.find(x=>x[0]===r[0])[2]))),btn("← Acervo",()=>catalogBrowse(catalogFilters)));
  if(after)$("screen").append(btn("Primeira página",()=>savedFilters()));if(data.length>=40)$("screen").append(btn("Próxima página",()=>savedFilters(data.at(-1)[0])));
}
async function createLot(){
  const selected=[...catalogSelection.values()];
  const issue=lotSelectionIssue(selected);if(issue)throw Error(issue);
  let id;
  if(editingLot)id=await job({op:"lot",action:"edit",id:editingLot,ids:selected.map(r=>r[0])});
  else{
    const values=await textDialog("Criar lote de Definitions",selected.length+" versões · origem "+selected[0][5]+". O lote inicia como rascunho.",true);if(!values)return;
    id=await job({op:"lot",action:"create",...values,origin:selected[0][5],ids:selected.map(r=>r[0])});
  }
  editingLot=null;catalogSelection.clear();
  try{await lotDetail(id);}
  catch(e){throw Error("Rascunho salvo. Abra Lotes de Definitions e localize a revisão "+id+" antes de repetir. "+e.message);}
}
async function lotList(after=0,confirmed=false){
  const rows=await job({op:"query",view:"lot_list",after,confirmed});
  area=confirmed?"module":"catalog";mode=confirmed?"CORRELATION":"CATALOG";catalogFocus=null;load=null;current=null;stack=[];
  title(confirmed?"Escolher lote confirmado":"Lotes de Definitions",confirmed?"Selecione a revisão exata a reutilizar. Os ZIPs não serão processados novamente.":"Rascunhos editáveis e revisões confirmadas, congeladas por versão.");$("screen").dataset.view="lots";context();
  $("screen").append(table(["Revisão ID","Nome","Origem","Revisão","Estado","Versões","Criação"],rows,r=>btn(confirmed?"Usar lote":"Abrir",()=>confirmed?prepareLotReview(r[0]):lotDetail(r[0])),[4]),btn("← "+(confirmed?"Revisão SQL":"Acervo"),()=>confirmed?reviewHome():catalogBrowse(catalogFilters)));
  if(after)$("screen").append(btn("Primeira página",()=>lotList(0,confirmed)));if(rows.length>=40)$("screen").append(btn("Próxima página",()=>lotList(rows.at(-1)[0],confirmed)));
}
async function lotDetail(id){
  const detail=await job({op:"query",view:"lot_detail",id}),r=detail.revision;
  mode="CATALOG";area="catalog";catalogFocus=null;load=null;current=null;stack=[];
  title(r[2]+" · revisão "+r[5],r[6]==="CONFIRMED"?"Composição congelada. Para alterar, crie nova revisão.":"Rascunho salvo. Confira as versões e clique em Confirmar e congelar para disponibilizar o lote na Revisão SQL.");
  const c=card("Identificação");c.append(pairs([["Revisão ID",r[0]],["Origem",r[4]],["Estado",r[6]],["Descrição",r[3]],["Criação",r[7]],["Operador",r[8]],["Confirmação",r[9]],["Confirmado por",r[10]]]));$("screen").append(c,table(["Versão ID","Arquivo","UUID raiz","Snapshot","Ordem"],detail.members,null));
  const actions=el("div",undefined,"actions");
  if(r[6]==="DRAFT"){
    actions.append(btn("Editar seleção",()=>{editingLot=id;catalogSelection.clear();for(const m of detail.members)catalogSelection.set(m[0],[m[0],m[1],null,m[2],null,r[4],null]);return catalogBrowse();}),btn("Confirmar e congelar",async()=>{if(confirm("Confirmar esta composição? Alterações exigirão nova revisão.")){await job({op:"lot",action:"confirm",id});await lotDetail(id);}},"primary"));
  }else{
    actions.append(btn("Nova revisão",async()=>lotDetail(await job({op:"lot",action:"revise",id}))),btn("Revisar scripts SQL",()=>prepareLotReview(id),"primary"));
    const h=card("Utilização em revisões SQL (até 40 registros)");h.append(table(["Carga","Destino","Data","Operador"],detail.uses,u=>btn("Abrir",async()=>{mode="CORRELATION";area="module";load=u[0];loadLabel="Carga "+load;stack=[];await openView("report",load,0,{},false);})));$("screen").append(h);
  }
  actions.append(btn("← Lotes",()=>lotList()));$("screen").append(actions);
}
function reviewHome(){
  mode="CORRELATION";area="module";load=null;loadLabel="";current=null;stack=[];
  title("Revisão de scripts SQL","Reutilize um lote confirmado ou importe Definitions para preparar uma nova comparação. Nenhum SQL será executado ou gerado.");
  const g=el("div",undefined,"grid"),a=card("Reutilizar lote"),b=card("Importar ZIP e SQL"),c=card("Preparar lote no Catálogo");
  a.append(el("p","Escolha versões congeladas e anexe somente os scripts."),btn("Escolher lote confirmado",()=>lotList(0,true),"primary"));
  b.append(el("p","Importe novas Definitions no acervo compartilhado e analise os scripts na mesma carga candidata."),btn("Nova carga combinada",prepare));
  c.append(el("p","Selecione versões já existentes ou importe novas antes de confirmar o lote."),btn("Abrir Catálogo",()=>catalogBrowse(catalogFilters)));
  g.append(a,b,c);$("screen").append(g);
}
async function prepareLotReview(id){
  const detail=await job({op:"query",view:"lot_detail",id}),r=detail.revision;
  if(r[6]!=="CONFIRMED")throw Error("Confirme o lote primeiro.");
  area="module";mode="CORRELATION";load=null;current=null;stack=[];
  title("Nova revisão SQL","Lote "+r[2]+" · revisão "+r[5]+" · origem "+r[4]+". "+detail.members.length+" versões reutilizadas.");
  const c=card("Scripts de destino"),[dl,d]=envSelect("Ambiente de destino");c.append(dl);const si=fileList(c,".sql");$("screen").append(c);
  const run=btn("Analisar scripts",async()=>{if(!confirm("Analisar "+si.files.length+" script(s) usando a composição congelada?"))return;const transferStart=performance.now();const files=[...si.files],scripts=await uploadFiles(files);const transferMs=Math.round(performance.now()-transferStart);const result=await job({op:"ingest",mode:"CORRELATION",origin:r[4],destination:d.value,revision:id,zips:[],scripts},files);load=result.load;loadLabel="Carga "+load+" | "+r[4]+" → "+d.value;await openView("report",load,0,{},false);showImportTiming(result,transferMs);},"primary");
  function check(){run.disabled=!d.value||!si.files.length||si.files.length>maxFiles;}si.onchange=check;d.onchange=check;check();$("screen").append(run,btn("← Escolher outro lote",()=>lotList(0,true)));
}
async function workspaceAudit(after=0){
  const rows=await job({op:"query",view:"workspace_events",after});mode=null;area="audit";load=null;current=null;stack=[];
  title("Auditoria de filtros e lotes","Eventos de governança sem carga de importação.");
  $("screen").append(table(["ID","Evento","Filtro ID","Revisão ID","Data","Operador","Versão da aplicação"],rows,null),btn("← Auditoria de cargas",()=>globalAudit()));if(after)$("screen").append(btn("Primeira página",()=>workspaceAudit()));if(rows.length>=40)$("screen").append(btn("Próxima página",()=>workspaceAudit(rows.at(-1)[0])));
}
async function catalogOpen(r){
  mode="CATALOG";area="catalog";catalogFocus=r;load=r[4];loadLabel="";stack=[];current=null;title(r[1]+" · v"+r[2],"Versão específica do acervo de Definitions. A consulta não inicia processamento.");
  const c=card("Proveniência da importação");c.append(pairs([["Versão ID",r[0]],["UUID raiz",r[3]],["Origem",r[5]],["Data de importação",r[6]],["Operador",r[7]],["Carga",r[4]],["SHA-256",r[10]],["Tamanho",r[11]+" bytes"],["Estado",stateLabels[r[12]]||r[12]],["Proveniência",r[13]]]),nav());$("screen").append(c);
}
async function versionView(kind="ALL",after=0,name=null,root=null){
  const data=await job({op:"query",view:"versions",kind,after,name,root});
  mode=null;area="versions";load=null;loadLabel="";stack=[];current=null;
  title("Versões importadas","Cada ocorrência importada é uma versão independente. O ambiente é contexto; conteúdo idêntico não elimina uma versão.");
  const controls=card("Filtrar acervo"),bar=el("div",undefined,"actions"),type=el("select");
  type.setAttribute("aria-label","Tipo de arquivo");for(const [label,value] of [["Todos os tipos","ALL"],["Definitions ZIP","DEFINITION_ZIP"],["Scripts SQL","SQL_SCRIPT"]])type.append(new Option(label,value));type.value=kind;
  const file=el("input");file.type="search";file.placeholder="Nome exato do arquivo";file.setAttribute("aria-label","Nome exato do arquivo");file.value=name||"";
  const uuid=el("input");uuid.type="search";uuid.placeholder="UUID raiz da Definition";uuid.setAttribute("aria-label","UUID raiz");uuid.value=root||"";
  bar.append(type,file,uuid,btn("Filtrar",()=>versionView(type.value,0,file.value||null,uuid.value||null)),btn("Limpar",()=>versionView()));controls.append(bar,el("p","Número da série por tipo e nome original exato. UUID raiz permite localizar a mesma Definition mesmo quando o nome do ZIP muda. Identidade da série SQL não é inferida.","muted"));$("screen").append(controls);
  const rows=data.map(r=>[r[0],r[1]==="DEFINITION_ZIP"?"ZIP":"SQL",r[2],"v"+r[3],r[4],r[6]+(r[7]?" → "+r[7]:""),r[8],r[9],r[12]?"Já importado":"Primeira ocorrência",r[16]]);
  $("screen").append(table(["Versão ID","Tipo","Arquivo","Série do nome","Carga","Ambiente","Importação (São Paulo)","Operador","Conteúdo","Estado"],rows,r=>{
    const orig=data.find(x=>x[0]===r[0]);return btn("Ver versão",()=>versionDetail(orig,kind,after,name,root));
  },[9]));
  const pages=el("div",undefined,"actions");if(after)pages.append(btn("Primeira página",()=>versionView(kind,0,name,root)));if(data.length>=40)pages.append(btn("Próxima página",()=>versionView(kind,data.at(-1)[0],name,root)));$("screen").append(pages);
}
function versionDetail(r,kind,after,name,root){
  title("Versão "+r[0]+" · "+r[2],"Registro da ocorrência importada. A versão é independente de ambiente, hash ou módulo.");
  const c=card("Identificação da versão");c.append(pairs([["Versão ID",r[0]],["Série do nome","v"+r[3]],["Arquivo",r[2]],["Carga",r[4]],["Módulo",MODULES.find(m=>m.mode===r[5])?.title||r[5]],["Origem",r[6]],["Destino SQL",r[7]],["Data de importação",r[8]],["Operador",r[9]],["SHA-256",r[10]],["Tamanho",r[11]+" bytes"],["Conteúdo previamente importado",r[12]?"Sim":"Não"],["UUID raiz observado",r[15]],["Estado",stateLabels[r[16]]||r[16]]]));
  const actions=el("div",undefined,"actions");
  actions.append(btn("Versões deste nome",()=>versionView(r[1],0,r[2])),...(r[15]?[btn("Versões desta Definition",()=>versionView("DEFINITION_ZIP",0,null,r[15]))]:[]),btn("Abrir ocorrência na carga",async()=>{
    mode=r[5];area="module";load=r[4];loadLabel="Carga "+load+" | "+r[6]+(r[7]?" → "+r[7]:"");stack=[];current=null;
    await openView(r[1]==="DEFINITION_ZIP"?"snapshots":"blocks",r[1]==="DEFINITION_ZIP"?r[13]:r[14],0,{},false);
  },"primary"),btn("← Voltar",()=>versionView(kind,after,name,root)));
  $("screen").append(c,actions);
}
for(const m of MODULES){const button=el("button",undefined,"module");button.id=m.id;const content=el("span",undefined,"nav-copy");content.append(el("strong",m.title),el("small",m.subtitle));button.append(icon(m.id),content);button.onclick=()=>{if(!busy)enterModule(m);};$("modules").append(button);}
$("home").onclick=()=>{if(!busy)home();};
$("auditAll").onclick=()=>{if(!busy)globalAudit().catch(fail);};
$("versions").onclick=()=>{if(!busy)versionView().catch(fail);};
$("lotsNav").onclick=()=>{if(!busy)lotList().catch(fail);};
for(const id of ["home","versions","lotsNav","auditAll"]){const node=$(id),label=node.textContent;node.replaceChildren(icon(id),el("span",label));}
$("new").onclick=()=>{if(!busy&&mode){if(mode==="CORRELATION")reviewHome();else prepare();}};
$("history").onclick=()=>{if(!busy&&mode)historyView().catch(fail);};
$("exit").onclick=async()=>{if(busy||!confirm("Encerrar a sessão local?"))return;try{await api({op:"close"});closed=true;sessionStorage.removeItem("workbenchToken");lock(true);$("screen").replaceChildren(el("h1","Sessão encerrada"),el("p","Feche esta aba. Os resultados permanecem no armazenamento local."));}catch(e){fail(e);}};
(async()=>{lock(true);try{for(;;){const s=await api({op:"status"});if(s.phase==="ready"||s.phase==="done"||s.phase==="error")break;if(s.phase==="fatal")throw Error(s.message);await pause();}const f=await api({op:"fixtures"});envs=f.environments;maxFiles=f.max_files;operational=f.operational===true;released=f.released===true;if(operational){$("sessionKind").textContent=released?"Local · análise":"Local · OP1 candidato";$("sessionTitle").textContent=released?"Análise operacional":"Aceite OP1";$("sessionNotice").textContent=released?"Selecione apenas artefatos autorizados. Dados privados locais. Geração, execução SQL e conexão ao banco bloqueadas.":"Use somente as fixtures do gate. Sem geração, execução SQL ou conexão ao banco.";}home();}catch(e){fail(e);}finally{lock(false);}})();
