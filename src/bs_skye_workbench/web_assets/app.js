"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("workbenchToken")||"";
if(location.hash){sessionStorage.setItem("workbenchToken",token);history.replaceState(null,"",location.pathname);}
let mode=null, area="home", load=null, loadLabel="", fixtures=[], envs=[], busy=false, ingesting=false, closed=false, stack=[], current=null;
const MODULES = [
  {id:"catalog",mode:"CATALOG",title:"Catálogo de Definitions",subtitle:"ZIP · extração e propriedades",description:"Importe Definitions e consulte campos, defaults, relações, histórico e comentários."},
  {id:"correlation",mode:"CORRELATION",title:"Revisão de scripts SQL",subtitle:"ZIP + SQL · cruzamento e lote",description:"Compare Definitions e scripts, revise divergências e consulte o lote de saída. Geração operacional ainda bloqueada."}
];
const stateLabels={SUCCEEDED:"Processado",FAILED:"Falhou",CANCELLED:"Cancelado",PENDING:"Pendente",INDETERMINATE:"Indeterminado",UNSUPPORTED:"Não suportado",PRESENT:"Presente",ABSENT:"Ausente",EMPTY:"Vazio",AMBIGUOUS:"Ambíguo",UNRESOLVED:"Não resolvido",EMPTY_LITERAL:"Literal vazio",NONEMPTY_LITERAL:"Literal preenchido",EXPRESSION:"Expressão",UNKNOWN:"Desconhecido",BLOCKED:"Bloqueado",STRUCTURAL_CANDIDATE_REVIEW_REQUIRED:"Candidato estrutural — revisar",PAIR_OBSERVED_UNCONFIRMED:"Par observado — não confirmado",ATTRIBUTE_NOT_OBSERVED:"Atributo não observado",ROOT_NOT_OBSERVED:"Raiz não observada",NO_PAIR_OBSERVED_INCOMPLETE_SCOPE:"Sem par observado — escopo incompleto",AMBIGUOUS_ROOT_OBSERVED:"Raiz ambígua",AMBIGUOUS_ATTRIBUTE_OBSERVED:"Atributo ambíguo",AMBIGUOUS_SQL_PAIR_OBSERVED:"Par SQL ambíguo",BRICK_CONTEXT_MISMATCH:"Brick divergente",TEXT_ID_MISMATCH:"Text-ID divergente",ATTRIBUTE_MISSING_OR_AMBIGUOUS:"Atributo ausente ou ambíguo",BRICK_MISSING_OR_AMBIGUOUS:"Brick ausente ou ambíguo",DEFINITION_NOT_OBSERVED:"Definition não observada",DEFINITION_AMBIGUOUS:"Definition ambígua",DEFINITION_IDENTITY_UNCONFIRMED:"Identidade não confirmada",DEFAULT_NOT_RESOLVED_NONEMPTY:"Default direto não resolvido ou vazio",SQL_VALUE_NOT_EMPTY_LITERAL:"Valor SQL não é literal vazio",GENERATOR_UNCONFIRMED:"Gerador não confirmado",LEGACY_OR_UNSUPPORTED:"Formato anterior ou não suportado"};
const labels={field_detail:["Propriedades do campo","Identidade e propriedades"],items:["Arquivos Definition (ZIP)","Resultado da extração por arquivo. Abra um ZIP processado para consultar os documentos anexos."],snapshots:["Documentos do ZIP","Product/Definition contém a estrutura atual. History e Comments são documentos separados."],fields:["Campos e propriedades","Selecione um campo para ver identidade, brick, valor default, propriedades e referências."],nodes:["Estrutura do documento","Consulte elementos XML e aprofunde propriedades de qualquer nó."],properties:["Propriedades do elemento","Elementos filhos diretos. Abra os elementos complexos para aprofundar."],attributes:["Atributos XML","Propriedades XML e comprimento original dos valores."],text_fragments:["Texto / valor literal","Prévia paginada dos fragmentos. Espaços, quebras de linha, zero e false são preservados."],relations:["Relações e referências","Estado das referências locais; não há inferência por nome."],scripts:["Scripts SQL","Resultado de análise por arquivo. Abra um script para ver os blocos identificados."],blocks:["Blocos SQL","Selecione um bloco para investigar suas identidades e evidências."],block_detail:["Evidência estrutural do bloco","Dados técnicos, incluindo papéis observados e offsets em bytes."],projections:["Projeções e colunas","Posição original de cada projeção; o SQL original não foi alterado."],sql_coverage:["Comparação: SQL → Definition","Verifique o atributo referenciado por cada bloco SQL e a revisão estrutural."],definition_coverage:["Comparação: Definition → SQL","Verifique quais campos têm pares observados nos scripts. Ausência não prova divergência com escopo indeterminado."],root_coverage:["Raízes das Definitions","Identidades das Definitions e quantidade de blocos observados."],sql_roots:["Raízes nos scripts","Identidades raiz observadas em cada bloco."],batch:["Revisão do lote SQL","Inventário completo de scripts desta carga. Nenhum arquivo de saída foi criado."],executions:["Execuções","Tempos e estados de processamento desta carga."],audit:["Auditoria","Eventos operacionais registrados localmente."]};
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function btn(text,fn,cls=""){const n=el("button",text,cls);n.type="button";n.addEventListener("click",()=>{if(!busy&&!closed)Promise.resolve().then(fn).catch(fail);});return n;}
function fail(e){$("status").replaceChildren(el("div",e.message||"Operação não concluída.","error"));}
function card(title){const n=el("section",undefined,"card");n.append(el("h2",title));return n;}
function title(t,desc){$("screen").replaceChildren(el("h1",t),el("p",desc,"lead"));context();}
function context(){
  const selected=MODULES.find(m=>m.mode===mode);
  $("context").textContent=area==="audit"?"Governança  ›  Auditoria geral":(selected?.title||"Visão geral")+(load===null?"":("  ›  "+loadLabel))+(current&&current.view&&load!==null?"  ›  "+(labels[current.view]?.[0]||"Resultado"):"");
  for(const m of MODULES)$(m.id).classList.toggle("active",area==="module"&&mode===m.mode);
  $("home").classList.toggle("active",area==="home");$("auditAll").classList.toggle("active",area==="audit");
  for(const id of ["new","history"])$(id).hidden=area!=="module";
}
async function api(req){const response=await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},body:JSON.stringify(req),cache:"no-store",redirect:"error"});const data=await response.json();if(!response.ok)throw Error(data.error||"Falha de comunicação local.");return data;}
const pause=()=>new Promise(resolve=>setTimeout(resolve,200));
function lock(value){busy=value;for(const id of ["home",...MODULES.map(m=>m.id),"auditAll","new","history","exit"])$(id).disabled=value;}
async function job(req){
  if(busy)throw Error("Já existe uma operação em andamento.");
  lock(true);ingesting=req.op==="ingest";
  const progress=el("progress");const box=el("div",undefined,"info");const label=el("div",ingesting?"Preparando e processando arquivos…":"Consultando resultados…");
  box.append(label,progress);
  if(ingesting){const cancel=el("button","Cancelar processamento");cancel.onclick=async()=>{cancel.disabled=true;try{await api({op:"cancel"});label.textContent="Cancelamento solicitado.";}catch(e){fail(e);}};box.append(cancel);}
  $("status").replaceChildren(box);
  try{const start=await api(req);for(;;){const s=await api({op:"status"});if(s.job!==start.job)throw Error("Contexto da operação alterado.");
    if(s.phase==="done"){$("status").replaceChildren();return s.result;}
    if(s.phase==="error"||s.phase==="fatal")throw Error(s.message);
    if(s.total){progress.max=s.total;progress.value=s.done;label.textContent="Arquivos concluídos: "+s.done+" de "+s.total;}
    await pause();
  }}finally{ingesting=false;lock(false);}
}
function q(view,id=null,after=0,extra={}){return job({op:"query",mode,view,id,after,...extra});}
function size(n){return new Intl.NumberFormat("pt-BR",{maximumFractionDigits:1}).format(n/1024/1024)+" MiB";}
function envSelect(title){const l=el("label",title,"field"),s=el("select");s.append(new Option("Selecione explicitamente…",""));for(const e of envs)s.append(new Option(e,e));l.append(s);return [l,s];}
function fileList(c,kind){const inputs=[];for(const f of fixtures.filter(f=>f.kind===kind)){const label=el("label",undefined,"option"),i=el("input");i.type="checkbox";i.value=f.name;inputs.push(i);label.append(i,el("span",f.name),el("small",size(f.bytes)));c.append(label);}if(!inputs.length)c.append(el("p","Nenhuma fixture deste tipo disponível. Gere o workspace do gate O2.","warning"));return inputs;}
function prepare(){
  if(!mode)return home();
  area="module";load=null;loadLabel="";stack=[];current=null;
  title(mode==="CATALOG"?"Importar Definitions":"Analisar Definitions e scripts SQL",mode==="CATALOG"?"Importe os ZIPs para consultar campos, valores, relações, histórico e comentários.":"Informe os ambientes e os arquivos. A análise cruza as identidades e prepara a revisão do lote de scripts.");
  const steps=el("div",undefined,"steps");for(const [i,t] of ["1 · Preparar arquivos","2 · Analisar","3 · Consultar resultados",...(mode==="CORRELATION"?["4 · Revisar lote SQL"]:[])].entries())steps.append(el("span",t,"step"+(i===0?" current":"")));$("screen").append(steps);
  const grid=el("div",undefined,"grid"),z=card("Definitions de origem"),[ol,o]=envSelect("Ambiente de origem");z.append(ol,el("p","Selecione os ZIPs sintéticos disponíveis:","muted"));const zi=fileList(z,".zip");grid.append(z);let d=null,si=[];
  if(mode==="CORRELATION"){const s=card("Scripts SQL de destino"),[dl,ds]=envSelect("Ambiente de destino");d=ds;s.append(dl,el("p","Selecione os scripts a cruzar com as Definitions:","muted"));si=fileList(s,".sql");grid.append(s);}
  $("screen").append(grid);
  const review=card("Revisão da carga"),msg=el("p"),run=btn("Revisar e processar",async()=>{
    const zips=zi.filter(i=>i.checked).map(i=>i.value),scripts=si.filter(i=>i.checked).map(i=>i.value);
    const origin=o.value,destination=d?.value||null;
    if(!confirm("Processar "+zips.length+" ZIP(s), origem "+origin+(d?" e "+scripts.length+" SQL(s), destino "+destination:"")+"? Os originais não serão modificados."))return;
    const result=await job({op:"ingest",mode,origin,destination,zips,scripts});
    load=result.load;loadLabel="Carga "+load+" | "+origin+(d?" → "+destination:"");stack=[];await openView(mode==="CORRELATION"?"report":"fields",load,0,{},false);
    $("status").replaceChildren(el("div","Carga concluída: "+result.succeeded+" processado(s), "+result.failed+" falha(s), "+result.cancelled+" cancelado(s).","info"));
  },"primary");
  review.append(msg,run,el("p","Esta versão permite selecionar somente as fixtures do manifesto local. Nenhum upload externo está liberado.","muted"));$("screen").append(review);
  function check(){const nz=zi.filter(i=>i.checked).length,ns=si.filter(i=>i.checked).length;msg.textContent=nz+" ZIP(s)"+(d?" · "+ns+" SQL(s)":"")+" selecionado(s). "+(!o.value||!nz||(d&&(!d.value||!ns))?"Preencha os ambientes e selecione os arquivos obrigatórios.":"Pronto para revisar e processar.");run.disabled=!o.value||!nz||(d&&(!d.value||!ns))||nz+ns>32;}
  for(const input of [o,...zi,...si,...(d?[d]:[])])input.addEventListener("change",check);check();
}
function table(headers,rows,action,stateCols=[]){
  const w=el("div",undefined,"tablewrap"),t=el("table"),thead=el("thead"),hr=el("tr");for(const h of headers)hr.append(el("th",h));if(action)hr.append(el("th","Ação"));thead.append(hr);t.append(thead);const body=el("tbody");
  for(const row of rows){const tr=el("tr");row.forEach((v,i)=>tr.append(el("td",v==null?"—":String(stateCols.includes(i)?(stateLabels[v]||v):v))));if(action){const td=el("td"),a=action(row);if(a)td.append(a);tr.append(td);}body.append(tr);}
  if(!rows.length){const tr=el("tr"),td=el("td","Nenhum registro nesta consulta.");td.colSpan=headers.length+(action?1:0);tr.append(td);body.append(tr);}t.append(body);w.append(t);return w;
}
function pairs(values){const dl=el("dl",undefined,"pairs");for(const [k,v] of values){dl.append(el("dt",k),el("dd",v==null?"—":String(v)));}return dl;}
function nav(){const n=el("div",undefined,"subnav");const choices=mode==="CATALOG"?[["Campos","fields"],["Arquivos e documentos","items"],["Execuções","executions"],["Auditoria","audit"]]:[["Resumo","report"],["Campos","fields"],["ZIPs e documentos","items"],["SQL → Definition","sql_coverage"],["Definition → SQL","definition_coverage"],["Revisar lote .sql","batch"]];for(const [name,view] of choices)n.append(btn(name,()=>{stack=[];return openView(view,load,0,{},false);},current?.view===view?"active":""));if(mode==="CORRELATION"){const extra=el("select");extra.setAttribute("aria-label","Consultas complementares");extra.append(new Option("Consultas complementares…",""));for(const v of ["scripts","root_coverage","sql_roots","executions","audit"])extra.append(new Option(labels[v][0],v));extra.onchange=()=>{if(extra.value&&!busy){stack=[];openView(extra.value,load,0,{},false).catch(fail);}};n.append(extra);}return n;}
function paging(rows,view,id,after,extra){const n=el("div",undefined,"actions");if(stack.length)n.append(btn("← Voltar",goBack));if(rows.length>=40&&view!=="attributes")n.append(btn("Próxima página",()=>openView(view,id,rows.at(-1)[0],extra)));n.append(el("span",rows.length+" registro(s) nesta página","muted"));return n;}
async function goBack(){const last=stack.pop();if(last)await openView(last.view,last.id,last.after,last.extra,false);}
function link(label,view,id,extra={}){return btn(label,()=>openView(view,id,0,extra));}
async function openView(view,id,after=0,extra={},push=true){
  const data=await q(view,id,after,extra);
  if(push&&current)stack.push(current);
  current={view,id,after,extra};
  if(view==="report"){renderReport(data);return;}
  if(view==="field_detail"){renderField(data);return;}
  title(...labels[view]);$("screen").append(nav());
  const specs={
    items:[["ID","Ordem","Arquivo","Estado","Código"],r=>r[3]==="SUCCEEDED"?link("Ver documentos","snapshots",r[0]):null,[3]],
    snapshots:[["ID","Membro","UUID raiz","Identidade","Documento"],r=>link("Ver estrutura","nodes",r[0],{section:({History:"HISTORY",Comments:"COMMENTS"})[r[4]]||"CURRENT"}),[3]],
    fields:[["ID","Definition","Brick","Campo / nome observado","UUID","Identidade","Default","Prévia do valor"],r=>link("Ver propriedades","field_detail",r[0]),[5,6]],
    nodes:[["ID","Pai","Elemento","Namespace","UUID","Identidade","Default","Nó de valor"],r=>link("Detalhar elemento","properties",r[0]),[5,6]],
    properties:[["ID","Propriedade","Namespace","Prévia textual","Filhos"],r=>link(r[4]?"Ver filhos":"Ver texto",r[4]?"properties":"text_fragments",r[0]),[]],
    attributes:[["Nome","Valor (prévia)","Comprimento"],null,[]],
    text_fragments:[["Sequência","Prévia textual (até 1.000 caracteres)","Comprimento original"],null,[]],
    relations:[["ID","Relação","UUID de referência","Destino","Estado"],r=>r[3]?link("Ver destino","properties",r[3]):null,[4]],
    scripts:[["ID","Arquivo","Estado","Código","Encoding"],r=>link("Ver blocos","blocks",r[0]),[2]],
    blocks:[["ID","Bloco","Estado","Código","Valor SQL"],r=>link("Ver evidência","block_detail",r[0]),[2,4]],
    projections:[["Ordem","Coluna","Byte inicial","Byte final"],null,[]],
    sql_coverage:[["ID","Arquivo","Bloco","Valor SQL","Correspondência observada","Revisão estrutural"],r=>link("Ver evidência","block_detail",r[0]),[3,4,5]],
    definition_coverage:[["Nó","Definition","Identidade","Default","Observação"],r=>link("Ver propriedades","field_detail",r[0]),[2,3,4]],
    root_coverage:[["Snapshot","Definition","UUID raiz","Identidade","Blocos observados"],r=>link("Ver estrutura","nodes",r[0],{section:"CURRENT"}),[3]],
    sql_roots:[["ID","Script","Bloco","Raiz observada","Snapshots observados"],r=>link("Ver evidência","block_detail",r[0]),[]],
    batch:[["ID","Script","Análise","Código","Blocos","Candidatos estruturais","Valores preenchidos","Saída"],r=>link("Ver blocos","blocks",r[0]),[2,7]],
    executions:[["ID","Operação","Início","Término","Duração (ms)","Estado","Código"],null,[5]],
    audit:[["ID","Data","Operador","Evento","Execução"],null,[]]
  };
  if(view==="batch"){const notice=el("div",undefined,"warning");notice.append(el("strong","Geração do lote .sql bloqueada"),el("p","O lote final deverá conter todos os scripts, inclusive os inalterados. Alterações serão limitadas a valores originalmente vazios e comprovadamente elegíveis. Codec, evidência real e aprovação ainda pendentes."));const disabled=btn("Gerar e salvar lote .sql",()=>{},"primary");disabled.disabled=true;notice.append(disabled);$("screen").append(notice);}
  if(view==="block_detail"){
    const c=card("Evidência técnica — somente leitura");const r=data[0];if(r){c.append(pairs(["ID","UUID raiz","UUID atributo","Marcador início","Marcador fim","SQL início","SQL fim","Valor início","Valor fim","Guard início","Guard fim","UUID brick","Text-ID cabeçalho","Brick cabeçalho","Text-ID SQL","Forma do valor","Revisão","Gerador início","Gerador fim","Comentário início","Comentário fim"].map((name,i)=>[name,r[i]])),link("Ver projeções","projections",r[0]));}else c.append(el("p","Nenhuma evidência disponível."));$("screen").append(c,paging([],view,id,after,extra));return;
  }
  if(view==="properties"){const a=el("div",undefined,"actions");a.append(link("Atributos XML do elemento","attributes",id),link("Texto do elemento","text_fragments",id),link("Relações do elemento","relations",id));$("screen").append(a);}
  const [heads,action,states]=specs[view];$("screen").append(table(heads,data,action,states),paging(data,view,id,after,extra));
}
function renderReport(rows){
  title("Resultado da análise","Confira a cobertura, os candidatos estruturais e o estado do lote antes de aprofundar.");
  $("screen").append(nav());const m=el("div",undefined,"metrics"),map=new Map(rows);
  for(const name of ["Definitions processadas","Scripts analisados / indeterminados","Blocos identificados","Candidatos estruturais para revisão","Candidatos confirmados"]){const c=el("div",undefined,"metric");c.append(el("small",name),el("strong",String(map.get(name)??0)));m.append(c);}$("screen").append(m,el("div","Cobertura indeterminada. A geração permanece bloqueada até a validação das evidências e do codec.","warning"));
  const c=card("Resumo da carga");c.append(pairs(rows.filter(([k])=>!["Definitions processadas","Scripts analisados / indeterminados","Blocos identificados","Candidatos estruturais para revisão","Candidatos confirmados"].includes(k))));$("screen").append(c,btn("Revisar lote completo de scripts SQL",()=>openView("batch",load),"primary"));
}
function renderField(data){
  const r=data.identity;title("Propriedades do campo: "+r[4],"Identidade, contexto e valor direto resolvido. Propriedades desconhecidas são mantidas sem inferência.");
  $("screen").append(nav());const g=el("div",undefined,"grid"),a=card("Identificação"),b=card("Default direto");
  a.append(pairs([["Definition",r[1]],["Nome observado",r[4]],["Brick",r[5]],["UUID",r[2]],["Identidade",stateLabels[r[3]]||r[3]]]),link("Atributos XML do campo","attributes",r[0]));
  b.append(el("p",stateLabels[r[6]]||r[6],"info"));
  if(data.default_preview){b.append(el("div",data.default_preview.map(x=>x[1]).join(""),"value"),el("p","Prévia limitada por fragmento; consulte os comprimentos e fragmentos na visão de texto.","muted"),link("Ver fragmentos do default","text_fragments",r[7]));}else b.append(el("p","Não há valor direto resolvido para apresentar.","muted"));g.append(a,b);$("screen").append(g);
  const xml=card("Atributos XML do campo");xml.append(table(["Propriedade","Valor (prévia)","Comprimento original"],data.xml_attributes,null));$("screen").append(xml);
  const p=card("Propriedades do campo (filhos diretos)");p.append(table(["ID","Propriedade","Namespace","Prévia","Filhos"],data.properties,x=>link(x[4]?"Ver filhos":"Ver texto",x[4]?"properties":"text_fragments",x[0])),link("Consultar propriedades paginadas","properties",r[0]));
  const rel=card("Relações e referências");rel.append(table(["ID","Relação","UUID","Destino","Estado"],data.relations,x=>x[3]?link("Ver destino","properties",x[3]):null,[4]),link("Consultar relações paginadas","relations",r[0]));$("screen").append(p,rel,btn("← Voltar",goBack));
}
async function historyView(after=0){
  const data=await q("loads",null,after);load=null;loadLabel="";stack=[];current=null;title("Histórico de cargas","Selecione uma carga já processada para consultar novamente seus resultados.");
  const heads=mode==="CATALOG"?["ID","Origem","Criação (São Paulo)","Operador","ZIPs","Processados"]:["ID","Origem","Destino","Criação (São Paulo)","ZIPs","SQLs","Cobertura"];
  $("screen").append(table(heads,data,r=>btn("Abrir resultado",async()=>{load=r[0];loadLabel="Carga "+r[0]+" | "+r[1]+(mode==="CORRELATION"?" → "+r[2]:"");await openView(mode==="CATALOG"?"fields":"report",load,0,{},false);}),mode==="CORRELATION"?[6]:[]));if(data.length>=40)$("screen").append(btn("Próxima página",()=>historyView(data.at(-1)[0])));if(after)$("screen").append(btn("Primeira página",()=>historyView()));
}
function enterModule(m){mode=m.mode;area="module";prepare();}
function home(){
  mode=null;area="home";load=null;loadLabel="";stack=[];current=null;
  title("Central de trabalho","Escolha livremente o módulo que deseja utilizar. Todos os módulos compartilham a mesma sessão local e o histórico é preservado.");
  const g=el("div",undefined,"grid");for(const m of MODULES){const c=card(m.title);c.append(el("p",m.description),btn("Abrir módulo",()=>enterModule(m),"primary"));g.append(c);}
  const a=card("Auditoria e governança");a.append(el("p","Consulte os eventos de todos os módulos, ambientes e cargas, sem iniciar uma nova operação."),btn("Consultar auditoria",()=>globalAudit()));g.append(a);$("screen").append(g);
}
async function globalAudit(scope="ALL",after=0){
  const data=await job({op:"query",view:"audit_overview",scope,after});
  mode=null;area="audit";load=null;loadLabel="";stack=[];current=null;
  title("Auditoria geral","Eventos operacionais de todos os módulos. Filtre por módulo ou abra a carga relacionada.");
  const filter=el("select");filter.setAttribute("aria-label","Filtrar auditoria por módulo");filter.append(new Option("Todos os módulos","ALL"));for(const m of MODULES)filter.append(new Option(m.title,m.mode));filter.value=scope;
  const actions=el("div",undefined,"actions");actions.append(filter,btn("Aplicar filtro",()=>globalAudit(filter.value)));$("screen").append(actions);
  const display=data.map(r=>{const a=[...r];a[1]=MODULES.find(m=>m.mode===r[1])?.title||r[1];return a;});
  $("screen").append(table(["ID","Módulo","Carga","Data (São Paulo)","Operador","Evento","Execução","Origem","Destino"],display,r=>btn("Abrir carga",async()=>{
    const original=data.find(x=>x[0]===r[0]);mode=original[1];area="module";load=original[2];loadLabel="Carga "+load+" | "+original[7]+(original[8]?" → "+original[8]:"");await openView(mode==="CATALOG"?"fields":"report",load,0,{},false);
  })));
  const pages=el("div",undefined,"actions");if(after)pages.append(btn("Primeira página",()=>globalAudit(scope)));if(data.length>=40)pages.append(btn("Próxima página",()=>globalAudit(scope,data.at(-1)[0])));$("screen").append(pages);
}
for(const m of MODULES){const button=el("button",undefined,"module");button.id=m.id;button.append(el("strong",m.title),el("small",m.subtitle));button.onclick=()=>{if(!busy)enterModule(m);};$("modules").append(button);}
$("home").onclick=()=>{if(!busy)home();};
$("auditAll").onclick=()=>{if(!busy)globalAudit().catch(fail);};
$("new").onclick=()=>{if(!busy&&mode)prepare();};
$("history").onclick=()=>{if(!busy&&mode)historyView().catch(fail);};
$("exit").onclick=async()=>{if(busy||!confirm("Encerrar a sessão local?"))return;try{await api({op:"close"});closed=true;sessionStorage.removeItem("workbenchToken");lock(true);$("screen").replaceChildren(el("h1","Sessão encerrada"),el("p","Feche esta aba. Os resultados permanecem no armazenamento local."));}catch(e){fail(e);}};
(async()=>{lock(true);try{for(;;){const s=await api({op:"status"});if(s.phase==="ready"||s.phase==="done"||s.phase==="error")break;if(s.phase==="fatal")throw Error(s.message);await pause();}const f=await api({op:"fixtures"});fixtures=f.files;envs=f.environments;home();}catch(e){fail(e);}finally{lock(false);}})();
