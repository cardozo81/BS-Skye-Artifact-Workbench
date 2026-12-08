"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const script=fs.readFileSync(path.join(__dirname,"../src/bs_skye_workbench/web_assets/ui-v2/shell.js"),"utf8");
function harness(){
  const elements=new Map(),observers=[],calls=[];
  const children=(n,selector)=>n.nodes.flatMap(x=>[x,...children(x)]).filter(x=>!selector||match(x,selector));
  function match(n,selector){
    if(selector==="h1"||selector==="h2"||selector==="button")return n.tag===selector;
    if(selector==="button:not([data-v2-action])")return n.tag==="button"&&!n.hasAttribute("data-v2-action");
    if(selector==='[role="status"]')return n.attrs.get("role")==="status";
    if(selector.startsWith("."))return n.classes.has(selector.slice(1).split(":")[0])&&(!selector.includes("data-v2-ready")||!n.hasAttribute("data-v2-ready"));
    return false;
  }
  function element(id,tag="div",label=id){
    if(id&&elements.has(id))return elements.get(id);
    const attrs=new Map(),classes=new Set(),handlers={};
    const e={id,tag,textContent:label,disabled:false,attrs,classes,handlers,nodes:[],parent:null,
      get children(){return this.nodes;},
      classList:{add:k=>classes.add(k),toggle(k){if(classes.has(k)){classes.delete(k);return false;}classes.add(k);return true;},contains:k=>classes.has(k)},
      setAttribute:(k,v)=>attrs.set(k,v),getAttribute:k=>attrs.get(k)||null,hasAttribute:k=>attrs.has(k),removeAttribute:k=>attrs.delete(k),
      querySelector:s=>s===".navtext"&&id==="collapseNav"?element("navtext"):children(e,s)[0]||null,
      querySelectorAll:s=>children(e,s),
      closest(s){for(let n=this;n;n=n.parent)if(match(n,s))return n;return null;},
      addEventListener:(k,f)=>handlers[k]=f,focus:()=>calls.push("focus:"+id),
      append(...ns){for(const n of ns){n.detach();n.parent=this;this.nodes.push(n);}},
      replaceChildren(...ns){for(const n of [...this.nodes])n.detach();this.append(...ns);},
      prepend(...ns){for(const n of ns.reverse()){n.detach();n.parent=this;this.nodes.unshift(n);}},
      detach(){if(this.parent){this.parent.nodes.splice(this.parent.nodes.indexOf(this),1);this.parent=null;}},
      after(n){n.detach();n.parent=this.parent;this.parent.nodes.splice(this.parent.nodes.indexOf(this)+1,0,n);},
      before(n){n.detach();n.parent=this.parent;this.parent.nodes.splice(this.parent.nodes.indexOf(this),0,n);}
    };
    if(id)elements.set(id,e);
    return e;
  }
  class Observer{constructor(fn){this.fn=fn;observers.push(this);}observe(){}}
  const ctx=vm.createContext({document:{getElementById:element,createElement:t=>element(null,t,"")},MutationObserver:Observer,
    busy:false,closed:false,released:false,mode:null,area:"home",current:null,catalogFocus:1,
    constructionName:x=>x,constructionAlerts:{},
    btn:(label,fn)=>{const b=element(null,"button",label);b.addEventListener("click",fn);return b;},
    prepare:()=>calls.push("prepare"),catalogHistory:()=>calls.push("catalogHistory"),
    historyView:()=>calls.push("historyView"),fail:e=>{throw e;},
    renderConstructionBatch:()=>calls.push("construction-render"),
    card:title=>{const c=element(null,"section","");c.append(element(null,"h2",title));return c;},
    el:(tag,value)=>element(null,tag,value),
    pairs:rows=>element(null,"div",JSON.stringify(rows))});
  vm.runInContext(script,ctx);
  const fire=async(id)=>{element(id).handlers.click();await Promise.resolve();await Promise.resolve();};
  const screen=element("screen"),refresh=()=>observers[1].fn();
  function render(title,description,area,view=null){
    for(const n of [...screen.nodes])n.detach();
    ctx.area=area;ctx.current=view?{view}:null;ctx.catalogFocus=null;
    const h=element(null,"h1",title),l=element(null,"p",description);l.classes.add("lead");screen.append(h,l);
  }
  function button(label,parent=screen){const b=element(null,"button",label);parent.append(b);return b;}
  return {element,ctx,calls,observers,fire,screen,refresh,render,button};
}
test("V2 delegates shortcuts and respects busy/closed",async()=>{
  const {element,ctx,calls,observers,fire}=harness();
  element("home").classes.add("active");observers[0].fn();
  assert.equal(element("home").attrs.get("aria-current"),"page");
  await fire("skipWorkspace");assert.equal(calls.pop(),"focus:workspace");
  await fire("collapseNav");assert.equal(element("collapseNav").attrs.get("aria-expanded"),"false");
  await fire("importCatalog");assert.equal(ctx.mode,"CATALOG");assert.equal(ctx.catalogFocus,null);
  await fire("historyCatalog");await fire("historySql");assert.equal(ctx.mode,"CORRELATION");
  assert.deepEqual(calls,["prepare","catalogHistory","historyView"]);
  ctx.busy=true;element("home").disabled=true;observers[0].fn();
  assert.equal(element("historyCatalog").disabled,true);
  await fire("importCatalog");assert.equal(calls.length,3);
  ctx.busy=false;ctx.closed=true;element("home").disabled=false;observers[0].fn();
  await fire("historySql");assert.equal(calls.length,3);
});
test("catalog guidance, exact labels and eligibility state remain separate",()=>{
  const {element,screen,render,button,refresh}=harness();
  render("Catálogo de Definitions","Consulte versões.","catalog");
  const actions=element(null,"div");actions.classes.add("actions");screen.append(actions);
  const lot=button("Criar lote de Definitions",actions);lot.disabled=true;
  const importBtn=button("Importar Definitions",actions),open=button("Abrir"),clear=button("Limpar seleção");
  const status=element(null,"p","Selecione de 1 a 32 versões.");status.setAttribute("role","status");screen.append(status);
  refresh();refresh();
  assert.equal(lot.disabled,true);assert.equal(lot.getAttribute("aria-describedby"),"v2-selection-feedback");
  assert.equal(status.textContent,"Selecione de 1 a 32 versões.");
  assert.equal(importBtn.getAttribute("data-v2-tone"),"secondary");
  assert.equal(open.textContent,"Abrir versão");assert.match(clear.getAttribute("title"),/não exclui/);
  assert.equal(screen.nodes.filter(x=>x.tag==="details").length,1);
  assert.match(screen.nodes.find(x=>x.tag==="details").nodes[0].textContent,/Filtre o acervo/);
  lot.disabled=false;refresh();assert.equal(lot.disabled,false);
});
test("report action nodes retain handlers and put general diagnosis first",()=>{
  const {element,screen,render,button,refresh,calls}=harness();
  render("Resultado da análise","Confira a cobertura.","module","report");
  const actions=element(null,"div");actions.classes.add("actions");screen.append(actions);
  const attr=button("Diagnóstico de atributos",actions),reuse=button("Reanalisar SQLs armazenados",actions);
  const summary=element(null,"section");screen.append(summary);
  const diagnosis=button("Diagnosticar correspondências");
  diagnosis.addEventListener("click",()=>calls.push("original-handler"));
  const inventory=button("Revisar lote e verificar fontes");
  refresh();refresh();
  assert.deepEqual(actions.nodes,[diagnosis,attr,reuse]);
  assert.equal(attr.getAttribute("data-v2-tone"),"secondary");
  assert.equal(diagnosis.textContent,"Consultar diagnóstico da correlação");
  diagnosis.handlers.click();assert.deepEqual(calls,["original-handler"]);
  assert.equal(inventory.textContent,"Abrir inventário SQL");
  assert.match(inventory.getAttribute("title"),/ação própria/);
});
test("destination highlights, lot semantics, and new screen helper",()=>{
  const {element,screen,render,button,refresh,ctx}=harness();
  element("catalog").classes.add("active");
  render("Importar Definitions","Importe os ZIPs.","module");
  const importBtn=button("Revisar e processar");refresh();
  assert.equal(element("importCatalog").getAttribute("aria-current"),"page");
  assert.equal(element("catalog").getAttribute("aria-current"),null);
  assert.equal(importBtn.textContent,"Revisar e importar ZIPs");
  render("Histórico de importações de Definitions","Tentativas.","catalog");refresh();
  assert.equal(element("historyCatalog").getAttribute("aria-current"),"page");
  render("Lote sintético · revisão 1","Composição congelada. Para alterar, crie nova revisão.","catalog");
  const use=element(null,"section");use.classes.add("card");use.append(element(null,"h2","Utilização em revisões SQL (até 40 registros)"));screen.append(use);
  const actions=element(null,"div");actions.classes.add("actions");screen.append(actions);
  const revise=button("Nova revisão",actions),review=button("Revisar scripts SQL",actions);refresh();
  assert.equal(element("lotsNav").getAttribute("aria-current"),"page");
  assert.ok(screen.nodes.indexOf(actions)<screen.nodes.indexOf(use));
  assert.equal(revise.textContent,"Criar revisão do lote");assert.match(revise.getAttribute("title"),/imediatamente/);
  assert.equal(review.textContent,"Preparar revisão SQL");
  render("Prévia de construção SQL","Simulação transitória.","module","construction_preview");
  const original=button("Original"),result=button("Resultado simulado");refresh();
  assert.match(result.getAttribute("title"),/não corresponde a arquivo gerado/);
  assert.equal(original.textContent,"Original");assert.equal(screen.nodes.filter(x=>x.tag==="details").length,1);
  render("Sessão encerrada","Feche esta aba.","module");ctx.closed=true;refresh();
  assert.equal(screen.nodes.filter(x=>x.tag==="details").length,0);
});

test("OP16 renders sanitized outcome without replacing legacy renderer or promoting zero",()=>{
  const {screen,render,ctx,calls}=harness();
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  const outcome={status:"ZERO_WITH_PENDING_REVIEW",scripts:4,changed_scripts:0,preserved_scripts:4,
    legitimate_no_default_blocks:0,protected_value_blocks:0,expression_review_blocks:0,
    unresolved_blocks:3,unknown_marker_scripts:0,generation:"BLOCKED"};
  ctx.renderConstructionBatch({construction_outcome:outcome,private:"not-for-support",
    operational_readiness:{evidence:{E07:{status:"NOT_PROVEN"},E08:{status:"INDETERMINATE"}}}},1);
  assert.deepEqual(calls,["construction-render"]);
  const c=screen.nodes.find(x=>x.tag==="section");
  assert.match(c.nodes[1].textContent,/Zero alterações simuladas, com pendências/);
  const data=JSON.parse(c.nodes.find(x=>x.tag==="details").nodes[1].textContent);
  assert.equal(data.construction_outcome.changed_scripts,0);
  assert.equal(data.construction_outcome.generation,"BLOCKED");
  assert.equal(data.evidence.E08.status,"INDETERMINATE");
  assert.equal(data.private,undefined);
});


test("OP17 requires every explicit acknowledgement, sends bound digest, no generation command",async()=>{
  const {screen,render,ctx}=harness();
  ctx.released=true;
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  const requests=[];
  ctx.job=async req=>{
    requests.push(req);
    return {scope:"BS_SKYE_CONTROLLED_MEMORY_CHECK_ONLY",status:"BYTES_VERIFIED_NOT_QUALIFIED",
      scripts:1,changed_scripts:0,preserved_scripts:1,reviewed_blocks_declared:1,byte_verification:"PASS",
      E07:"NOT_PROVEN",E08:"INDETERMINATE",approval:"NOT_AVAILABLE",publication:"NOT_ATTEMPTED",generation:"BLOCKED"};
  };
  ctx.renderConstructionBatch({construction_outcome:{status:"ZERO_CHANGES_OBSERVED"},plan_status:"FROZEN_CANDIDATE_ONLY",
    plan_sha256:"a".repeat(64),scripts:[{order:1,name:"fixture.sql"}],
    review_queue:{rows:[{script_order:1,ordinal:1,line:1,reason:"DEFAULT_EMPTY_IGNORED",review_action:"REVIEW_KEEP",decision_code:"K",alerts:[]}]}},1);
  const c=screen.nodes.at(-1);
  const inputs=c.nodes.flatMap(n=>n.tag==="details"?n.nodes.filter(x=>x.tag==="label").map(x=>x.nodes[0]):n.tag==="label"?[n.nodes[0]]:[]);
  const button=c.nodes.find(n=>n.tag==="button");
  assert.equal(inputs.length,3);assert.equal(button.disabled,true);
  for(const input of inputs.slice(0,2)){input.checked=true;input.handlers.change();}
  assert.equal(button.disabled,true);
  await button.handlers.click();assert.equal(requests.length,0);
  inputs[2].checked=true;inputs[2].handlers.change();assert.equal(button.disabled,false);
  await button.handlers.click();
  assert.deepEqual(JSON.parse(JSON.stringify(requests[0])),{op:"controlled_memory_check",id:1,plan_sha256:"a".repeat(64),script_orders:[1],block_orders:[1],block_decisions:"K",confirmed:true});
  const support=c.nodes.at(-1).nodes[2].nodes[1];
  assert.equal(JSON.parse(support.textContent).generation,"BLOCKED");
});


test("OP19 exposes local case navigation without disclosing target in support data",async()=>{
  const {screen,render,ctx}=harness(), calls=[];
  ctx.openView=(...args)=>calls.push(args);
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  const prep={sanitized:{scope:"LOCAL_CASE_PREPARATION_ONLY",status:"CASE_AVAILABLE_FOR_INSPECTION",
    static_case_candidates:1,E07:"NOT_PROVEN",E08:"INDETERMINATE",generation:"BLOCKED"},
    local_case:{script_order:1,ordinal:2,block:987654321,item:123456789,line:45}};
  ctx.renderConstructionBatch({construction_outcome:{status:"CHANGES_WITH_PENDING_REVIEW"},
    qualification_case_preparation:prep},7);
  const support=screen.nodes.find(x=>x.tag==="section").nodes.find(x=>x.tag==="details").nodes[1].textContent;
  assert.equal(JSON.parse(support).case_preparation.static_case_candidates,1);
  assert.ok(!support.includes("987654321")&&!support.includes("123456789"));
  const card=screen.nodes.at(-1),buttons=card.nodes.filter(x=>x.tag==="button");
  for(const b of buttons)await b.handlers.click();
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[
    ["review_block_detail",7,0,{block:987654321}],
    ["construction_preview",7,0,{script:123456789,side:"original",line:45}],
    ["qualification_observations",7]]);
});


test("OP20 retains only item checks for the exact plan, not final declaration or failed checks",async()=>{
  const {screen,render,ctx}=harness();
  ctx.released=true;
  const data={construction_outcome:{status:"CHANGES_WITH_PENDING_REVIEW"},
    plan_status:"FROZEN_CANDIDATE_ONLY",plan_sha256:"a".repeat(64),scripts:[{order:1,name:"fixture.sql"}],
    review_queue:{rows:[{script_order:1,ordinal:1,line:1,reason:"STRUCTURAL_ONLY",review_action:"REVIEW_SIMULATION",decision_code:"S",alerts:[]}]}};
  function show(d=data,id=7){
    render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
    ctx.renderConstructionBatch(d,id);
    const c=screen.nodes.at(-1);
    return {inputs:c.nodes.flatMap(n=>n.tag==="details"?n.nodes.filter(x=>x.tag==="label").map(x=>x.nodes[0]):n.tag==="label"?[n.nodes[0]]:[]),
      button:c.nodes.find(n=>n.tag==="button")};
  }
  let v=show();
  for(const input of v.inputs){input.checked=true;input.handlers.change();}
  assert.equal(v.button.disabled,false);
  v=show();
  assert.equal(v.inputs[0].checked,true);assert.equal(v.inputs[1].checked,true);
  assert.notEqual(v.inputs[2].checked,true);assert.equal(v.button.disabled,true);
  v=show({...data,plan_sha256:"b".repeat(64)});
  assert.ok(v.inputs.every(x=>!x.checked));
  v=show(data,8);
  assert.ok(v.inputs.every(x=>!x.checked));
  for(const input of v.inputs){input.checked=true;input.handlers.change();}
  ctx.job=async()=>{throw new Error("stale");};
  await assert.rejects(v.button.handlers.click(),/stale/);
  assert.ok(v.inputs.every(x=>!x.checked));assert.equal(v.button.disabled,true);
  v=show(data,8);assert.ok(v.inputs.every(x=>!x.checked));
});


test("OP23 requires local dossier and separate approval before publishing",async()=>{
  const {screen,render,ctx}=harness();
  ctx.released=true;ctx.window={confirm:()=>true};
  const calls=[];
  ctx.job=async req=>{
    calls.push(req);
    if(req.op==="generation_prepare")return {status:"EVIDENCE_MATCHED_APPROVAL_REQUIRED",operation:"d".repeat(32),intent_sha256:"e".repeat(64),scripts:1,blocks:1,changed_blocks:1};
    if(req.op==="generation_approve")return {status:"APPROVED",operation:"d".repeat(32)};
    return {status:"COMMITTED",scripts:1,changed_scripts:1,preserved_scripts:0,package_path:"private-fixture.zip"};
  };
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  ctx.renderConstructionBatch({construction_outcome:{status:"CHANGES_OBSERVED"},
    plan_status:"FROZEN_CANDIDATE_ONLY",plan_sha256:"a".repeat(64),scripts:[{order:1,name:"fixture.sql"}],
    generation_workflow:{rows:[],more:false},
    review_queue:{rows:[{script_order:1,ordinal:1,line:1,reason:"STRUCTURAL_ONLY",review_action:"REVIEW_SIMULATION",decision_code:"S",alerts:[]}]}},1);
  const c=screen.nodes.at(-1),area=c.nodes.at(-1),picker=area.nodes.find(n=>n.tag==="input"),
    prepare=area.nodes.find(n=>n.tag==="button"),result=area.nodes.at(-1);
  assert.equal(prepare.disabled,true);
  const checks=c.nodes.flatMap(n=>n.tag==="details"?n.nodes.filter(x=>x.tag==="label").map(x=>x.nodes[0]):n.tag==="label"?[n.nodes[0]]:[]);
  for(const input of checks){input.checked=true;input.handlers.change();}
  assert.equal(prepare.disabled,true);
  picker.files=[{size:2,text:async()=>"{}"}];picker.handlers.change();
  assert.equal(prepare.disabled,false);
  await prepare.handlers.click();assert.equal(calls.length,1);
  assert.equal(calls[0].op,"generation_prepare");
  const ack=result.nodes.find(n=>n.tag==="label").nodes[0],approve=result.nodes.find(n=>n.tag==="button");
  assert.equal(approve.disabled,true);await approve.handlers.click();assert.equal(calls.length,1);
  ack.checked=true;ack.handlers.change();await approve.handlers.click();
  assert.equal(calls.length,2);assert.equal(calls[1].op,"generation_approve");
  assert.equal(result.nodes.find(n=>n.tag==="button").textContent,"Gerar SQL");
  await result.nodes.find(n=>n.tag==="button").handlers.click();
  assert.equal(calls.length,3);assert.equal(calls[2].op,"generation_publish");
  assert.equal(result.nodes.find(n=>n.tag==="pre").textContent,"private-fixture.zip");
});


test("R1 local blocker is explicit and prevents dossier submission",()=>{
  const {screen,render,ctx,element}=harness();
  ctx.released=true;
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  ctx.renderConstructionBatch({construction_outcome:{status:"ZERO_WITH_PENDING_REVIEW"},
    plan_status:"FROZEN_CANDIDATE_ONLY",plan_sha256:"a".repeat(64),scripts:[{order:1,name:"fixture.sql"}],
    generation_workflow:{rows:[],more:false},
    local_generation_readiness:{status:"LOCAL_BLOCKED",code:"GEN_UNRESOLVED_BLOCK"},
    review_queue:{rows:[{script_order:1,ordinal:1,line:1,reason:"ATTRIBUTE_MISSING_OR_AMBIGUOUS",review_action:"REVIEW_KEEP",decision_code:"K",alerts:[]}]}},1);
  assert.equal(element("generationGate").textContent,"Geração SQL bloqueada nesta revisão");
  assert.ok(screen.nodes.some(x=>x.nodes?.some(y=>y.textContent?.includes("GEN_UNRESOLVED_BLOCK"))));
  assert.ok(!screen.nodes.at(-1).nodes.some(x=>x.nodes?.some(y=>y.textContent==="Preparar geração SQL para homologação")));
});

test("R1 reset clears qualification readiness and history requires fresh verification",async()=>{
  const {screen,render,ctx,element}=harness();
  ctx.released=true;ctx.window={confirm:()=>true};
  const calls=[];
  ctx.job=async req=>{calls.push(req);return {status:"APPROVAL_STALE",can_revoke:true};};
  render("Simulação de construção do lote","Consulta transitória.","module","construction_plan");
  ctx.renderConstructionBatch({construction_outcome:{status:"CHANGES_OBSERVED"},
    plan_status:"FROZEN_CANDIDATE_ONLY",plan_sha256:"a".repeat(64),scripts:[{order:1,name:"fixture.sql"}],
    generation_workflow:{rows:[{operation:"d".repeat(32),approval_execution:"SUCCEEDED"}],more:false},
    local_generation_readiness:{status:"AWAITING_EVIDENCE",code:"LOCAL_PREFLIGHT_PASS"},
    review_queue:{rows:[{script_order:1,ordinal:1,line:1,reason:"STRUCTURAL_ONLY",review_action:"REVIEW_SIMULATION",decision_code:"S",alerts:[]}]}},1);
  const c=screen.nodes.at(-1),area=c.nodes.at(-1),picker=area.nodes.find(n=>n.tag==="input"),prepare=area.nodes.find(n=>n.tag==="button");
  const checks=c.nodes.flatMap(n=>n.tag==="details"?n.nodes.filter(x=>x.tag==="label").map(x=>x.nodes[0]):n.tag==="label"?[n.nodes[0]]:[]);
  for(const input of checks){input.checked=true;input.handlers.change();}
  picker.files=[{size:2,text:async()=>"{}"}];picker.handlers.change();
  assert.equal(prepare.disabled,false);
  const discard=c.nodes.find(n=>n.tag==="button"&&n.textContent.startsWith("Rejeitar"));
  await discard.handlers.click();
  assert.equal(prepare.disabled,true);
  assert.ok(checks.every(n=>!n.checked));
  const history=screen.nodes.find(n=>n.nodes?.[0]?.textContent==="Gerações SQL — histórico e recuperação");
  const row=history.nodes.find(n=>n.tag==="section");
  assert.equal(row.nodes.filter(n=>n.tag==="button").length,1);
  await row.nodes.find(n=>n.tag==="button").handlers.click();
  assert.equal(calls[0].op,"generation_verify");
  const result=row.nodes.at(-1);
  assert.ok(result.nodes.some(n=>n.textContent==="Revogar aprovação"));
  assert.ok(!result.nodes.some(n=>n.textContent==="Gerar SQL"));
  assert.equal(element("generationGate").textContent,"Aprovação desatualizada");
});
