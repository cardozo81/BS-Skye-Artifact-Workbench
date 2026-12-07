/* Presentation-only: shared app.js remains the single functional client.
 * Loaded after app.js on the V2 shell only. No API, storage or domain logic. */
"use strict";
(()=>{
  const shell=document.getElementById("uiShell"),collapse=document.getElementById("collapseNav");
  const homeNode=document.getElementById("home"),screen=document.getElementById("screen");
  const extra=[document.getElementById("importCatalog"),document.getElementById("historyCatalog"),document.getElementById("historySql")];
  document.getElementById("skipWorkspace").addEventListener("click",()=>document.getElementById("workspace").focus());
  const shortcuts=[
    ()=>{mode="CATALOG";catalogFocus=null;prepare();},
    ()=>catalogHistory(),
    ()=>{mode="CORRELATION";return historyView();}
  ];
  extra.forEach((b,i)=>b.addEventListener("click",()=>{
    if(busy||closed||b.disabled)return;
    Promise.resolve().then(shortcuts[i]).catch(fail);
  }));
  collapse.addEventListener("click",()=>{
    const compact=shell.classList.toggle("compact");
    collapse.setAttribute("aria-expanded",String(!compact));
    collapse.setAttribute("aria-label",compact?"Expandir menu":"Recolher menu");
    collapse.querySelector(".navtext").textContent=compact?"Expandir menu":"Recolher menu";
  });
  const navigation=[homeNode,document.getElementById("catalog"),document.getElementById("correlation"),
    document.getElementById("lotsNav"),document.getElementById("versions"),document.getElementById("auditAll")];
  for(const b of navigation){if(!b.hasAttribute("aria-label"))b.setAttribute("aria-label",b.querySelector("strong")?.textContent||b.textContent);}
  const contextual=[document.getElementById("new"),document.getElementById("history")];
  function sync(){
    for(const b of extra)b.disabled=homeNode.disabled;
    const active=navigation.filter(b=>b.classList.contains("active"));
    const current=active.includes(navigation[3])?navigation[3]:active[0];
    for(const b of navigation){if(b===current)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}
    for(const b of contextual)b.setAttribute("aria-label",b.textContent);
  }
  const navObserver=new MutationObserver(sync);
  for(const b of navigation)navObserver.observe(b,{attributes:true,attributeFilter:["class","disabled"]});
  for(const b of contextual)navObserver.observe(b,{childList:true,subtree:true,characterData:true});
  function decorate(){
    // Keep generated controls and values untouched; add table scroll affordance and semantics.
    for(const wrap of screen.querySelectorAll(".tablewrap:not([data-v2-ready])")){
      if(!wrap.hasAttribute("tabindex"))wrap.setAttribute("tabindex","0");
      if(!wrap.hasAttribute("role"))wrap.setAttribute("role","region");
      if(!wrap.hasAttribute("aria-label"))wrap.setAttribute("aria-label","Tabela de resultados com rolagem");
      for(const th of wrap.querySelectorAll("thead th"))th.setAttribute("scope","col");
      wrap.setAttribute("data-v2-ready","");
    }
    sync();
  }
  new MutationObserver(decorate).observe(screen,{childList:true,subtree:true});
  decorate();
})();
