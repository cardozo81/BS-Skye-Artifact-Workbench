"use strict";
// Execute the actual browser functions in a minimal DOM harness, without network or real data.
const test=require("node:test"),assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../src/bs_skye_workbench/web_assets/app.js"),"utf8");
const marker='for(const m of MODULES){const button=el("button",undefined,"module");';
assert.ok(source.includes(marker),"Expected startup boundary");
class Element{
  constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.dataset={};this.disabled=false;this.textContent="";this.classList={toggle(){}};}
  append(...nodes){this.children.push(...nodes);}
  prepend(...nodes){this.children.unshift(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,fn){this[k]=fn;}
  get options(){return this.children;}
}
const row=(id,root,origin)=>[id,"synthetic-"+id+".zip",1,root,1,origin,"date","synthetic",1,1,"",1,"SUCCEEDED","fixture"];
function setup(rows){
  const elements=new Map(),requests=[],opened=[],dialogs=[];
  const ctx=vm.createContext({document:{createElement:t=>new Element(t),getElementById:id=>{if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);}},
    location:{hash:""},sessionStorage:{getItem:()=>""},Option:class extends Element{constructor(text,value){super("option");this.textContent=text;this.value=value;}},
    rows,requests,opened,dialogs});
  vm.runInContext(source.slice(0,source.indexOf(marker)),ctx);
  vm.runInContext('envs=["DEV","UAT"];job=async req=>{requests.push(req);return req.op==="query"?rows:71;};textDialog=async (...args)=>{dialogs.push(args);return {name:"Synthetic lot",description:""};};lotDetail=async id=>opened.push(id);',ctx);
  const run=code=>vm.runInContext(code,ctx);
  function all(n){return [n,...n.children.flatMap(all)];}
  const screen=()=>all(elements.get("screen")), button=t=>screen().find(n=>n.tag==="button"&&n.textContent===t);
  const status=()=>screen().find(n=>n.attrs.role==="status").textContent;
  const select=i=>{const boxes=screen().filter(n=>n.tag==="input"&&n.type==="checkbox");boxes[i].checked=!boxes[i].checked;boxes[i].onchange();};
  return {run,requests,opened,dialogs,button,status,select};
}
test("catalog exposes the create action and immediately explains eligibility",async()=>{
  const h=setup([row(1,"root-a","DEV"),row(2,"root-b","DEV")]);
  await h.run("catalogBrowse()");
  assert.equal(h.button("Criar lote de Definitions").disabled,true);
  assert.match(h.status(),/Selecione de 1 a 32/);
  h.select(0);assert.equal(h.button("Criar lote de Definitions").disabled,false);
  assert.match(h.status(),/rascunho.*Confirme e congele/);
  h.select(1);assert.equal(h.button("Criar lote de Definitions").disabled,false);
  await h.run("createLot()");
  assert.deepEqual(JSON.parse(JSON.stringify(h.requests.at(-1))),{op:"lot",action:"create",name:"Synthetic lot",description:"",origin:"DEV",ids:[1,2]});
  assert.deepEqual(h.opened,[71]);assert.equal(h.run("catalogSelection.size"),0);
});
test("mixed origin and duplicate roots are explained; field inspection remains available",async()=>{
  const h=setup([row(1,"root-a","DEV"),row(2,"root-a","DEV"),row(3,"root-b","UAT")]);
  await h.run("catalogBrowse()");h.select(0);h.select(1);
  assert.equal(h.button("Criar lote de Definitions").disabled,true);assert.match(h.status(),/UUID raiz/);
  assert.equal(h.button("Consultar campos selecionados").disabled,false);
  h.select(1);h.select(2);assert.match(h.status(),/mesma origem/);
  await assert.rejects(h.run("createLot()"),/mesma origem/);assert.equal(h.dialogs.length,0);
  h.run("catalogReview()");assert.equal(h.button("Criar lote de Definitions").disabled,true);assert.match(h.status(),/mesma origem/);
  assert.equal(h.requests.filter(r=>r.op==="lot").length,0);
});
test("cancellation and refusal preserve the selection; persisted draft is not silently lost on detail failure",async()=>{
  const h=setup([row(1,"root-a","DEV")]);await h.run("catalogBrowse()");h.select(0);
  h.run("textDialog=async()=>null");await h.run("createLot()");assert.equal(h.run("catalogSelection.size"),1);
  h.run('textDialog=async()=>({name:"Synthetic",description:""});job=async()=>{throw Error("refused");}');
  await assert.rejects(h.run("createLot()"),/refused/);assert.equal(h.run("catalogSelection.size"),1);
  h.run('job=async()=>71;lotDetail=async()=>{throw Error("unavailable");}');
  await assert.rejects(h.run("createLot()"),/Rascunho salvo.*71/);assert.equal(h.run("catalogSelection.size"),0);
});
