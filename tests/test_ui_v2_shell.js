"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const script=fs.readFileSync(path.join(__dirname,"../src/bs_skye_workbench/web_assets/ui-v2/shell.js"),"utf8");
test("V2 shell delegates shortcuts, respects busy/closed, and only decorates presentation",async()=>{
  const elements=new Map(),observers=[],calls=[];
  function element(id){
    if(elements.has(id))return elements.get(id);
    const attrs=new Map(),classes=new Set(),handlers={};
    const e={textContent:id,disabled:false,attrs,classes,handlers,
      classList:{toggle(k){if(classes.has(k)){classes.delete(k);return false;}classes.add(k);return true;},contains:k=>classes.has(k)},
      setAttribute:(k,v)=>attrs.set(k,v),hasAttribute:k=>attrs.has(k),removeAttribute:k=>attrs.delete(k),
      querySelector:s=>s===".navtext"?element("navtext"):null,querySelectorAll:()=>[],
      addEventListener:(k,f)=>handlers[k]=f,focus:()=>calls.push("focus:"+id)};
    elements.set(id,e);return e;
  }
  class Observer{constructor(fn){this.fn=fn;observers.push(this);}observe(){}}
  const ctx=vm.createContext({document:{getElementById:element},MutationObserver:Observer,
    busy:false,closed:false,mode:null,catalogFocus:1,
    prepare:()=>calls.push("prepare"),catalogHistory:()=>calls.push("catalogHistory"),
    historyView:()=>calls.push("historyView"),fail:e=>{throw e;}});
  vm.runInContext(script,ctx);
  const fire=async(id)=>{element(id).handlers.click();await Promise.resolve();await Promise.resolve();};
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
