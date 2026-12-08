/* UI-V2 R1: presentation only. app.js remains the single functional client.
 * Delegates OP17 non-authorizing memory check to the shared job client. */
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
    const compact=shell.classList.toggle("compact"),label=compact?"Expandir menu":"Recolher menu";
    collapse.setAttribute("aria-expanded",String(!compact));
    collapse.setAttribute("aria-label",label);
    collapse.setAttribute("title",label);
    collapse.querySelector(".navtext").textContent=label;
  });
  const navigation=[homeNode,document.getElementById("catalog"),document.getElementById("correlation"),
    document.getElementById("lotsNav"),document.getElementById("versions"),document.getElementById("auditAll"),...extra];
  const menuHints=[
    "Escolha a atividade que deseja iniciar.",
    "Consulte as Definitions já importadas e selecione versões.",
    "Prepare ou consulte uma revisão SQL. Geração condicionada; sem execução.",
    "Consulte rascunhos e revisões confirmadas de lotes de Definitions.",
    "Consulte cada ocorrência importada de ZIP e SQL.",
    "Consulte eventos e execuções já registrados.",
    "Adicione ZIPs autorizados ao Catálogo, sem scripts SQL.",
    "Consulte importações de ZIP, inclusive tentativas com falha.",
    "Reabra uma revisão SQL existente, sem reanálise."
  ];
  for(const [i,b] of navigation.entries()){
    const label=b.getAttribute("aria-label")||b.querySelector("strong")?.textContent||b.textContent;
    b.setAttribute("aria-label",label);
    b.setAttribute("title",label+" — "+menuHints[i]);
  }
  collapse.setAttribute("title","Recolher menu");
  document.getElementById("exit").setAttribute("title","Encerra a sessão local; os registros persistidos permanecem.");
  const contextual=[document.getElementById("new"),document.getElementById("history")];
  const heading=()=>screen.querySelector("h1");
  const lead=()=>screen.querySelector(".lead");
  const textOf=n=>n?.textContent?.trim()||"";
  // Classify presentation destinations using the already-rendered navigation
  // state, not data values or eligibility calculations.
  function page(){
    const t=textOf(heading()),d=textOf(lead());
    if(!t)return "";
    if(t==="Sessão encerrada")return "closed";
    if(area==="catalog"&&!current&&(d.startsWith("Rascunho salvo.")||d.startsWith("Composição congelada.")))return "lot_detail";
    if(area==="catalog"&&!current&&catalogFocus)return "catalog_version";
    if(area==="versions"&&!current&&d.startsWith("Registro da ocorrência importada."))return "version_detail";
    if(current?.view)return current.view;
    const names={
      "Central de trabalho":"home","Importar Definitions":"import_catalog","Analisar Definitions e scripts SQL":"import_combined",
      "Catálogo de Definitions":"catalog","Seleção de Definitions":"selection","Filtros salvos":"saved_filters",
      "Lotes de Definitions":"lots","Escolher lote confirmado":"choose_lot","Revisão de scripts SQL":"review_home",
      "Nova revisão SQL":"review_lot","Histórico de importações de Definitions":"history_catalog",
      "Histórico de revisões SQL":"history_sql","Versões importadas":"versions","Auditoria geral":"audit_overview",
      "Auditoria de filtros e lotes":"workspace_events"
    };
    if(area==="catalog"&&d.startsWith("Resultado dos arquivos ZIP,"))return "history_attempt";
    return Object.hasOwn(names,t)?names[t]:"";
  }
  function sync(){
    for(const b of extra)b.disabled=homeNode.disabled;
    const p=page(),preferred={import_catalog:extra[0],history_catalog:extra[1],history_attempt:extra[1],history_sql:extra[2],lot_detail:navigation[3],lots:navigation[3],choose_lot:navigation[2],review_lot:navigation[2],import_combined:navigation[2]}[p];
    const active=navigation.slice(0,6).filter(b=>b.classList.contains("active"));
    const selected=p==="closed"?null:(preferred||(active.includes(navigation[3])?navigation[3]:active[0]));
    for(const b of navigation){
      if(b===selected)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
    }
    for(const b of contextual)b.setAttribute("aria-label",b.textContent);
  }
  const navObserver=new MutationObserver(sync);
  for(const b of navigation.slice(0,6))navObserver.observe(b,{attributes:true,attributeFilter:["class","disabled"]});
  for(const b of contextual)navObserver.observe(b,{childList:true,subtree:true,characterData:true});

  // A visible next step plus optional context. Copy describes existing actions,
  // never substitutes for the client's live disabled states or result messages.
  const guides={
    home:["Escolha a atividade pelo seu objetivo.","Catálogo consulta versões e campos. Importar Definitions adiciona ZIPs. Revisão SQL cruza versões com scripts. Lotes e histórico permitem reutilizar o trabalho já registrado."],
    import_catalog:["Escolha a origem e adicione os ZIPs autorizados; depois revise e processe.","A seleção de arquivos ainda não importa nada. Cada importação processada registra uma nova ocorrência. Use o Catálogo se a Definition já estiver disponível."],
    import_combined:["Informe origem, destino e os dois conjuntos de arquivos; depois revise e processe.","Para Definitions já catalogadas, prefira um lote confirmado na Revisão SQL. Esta carga combina nova importação de ZIPs e análise estática de scripts; não executa SQL."],
    catalog:["Filtre o acervo, marque as versões desejadas e escolha a ação da seleção.","Abrir versão consulta uma ocorrência. Consultar campos não cria lote. Criar lote salva rascunho; confirme depois para congelar a composição. Filtro e seleção são independentes, inclusive entre páginas. A mensagem de seleção informa os requisitos do lote."],
    selection:["Confira as versões selecionadas antes de criar o lote ou consultar os campos.","Remover ou limpar seleção não exclui arquivos do acervo. Use Voltar ao acervo para incluir outras versões. A consulta de campos independe da elegibilidade para criar lote."],
    saved_filters:["Aplique um filtro salvo para voltar ao Catálogo com seus critérios.","Um filtro é uma consulta dinâmica: não seleciona versões nem congela composição. Para gravar versões específicas, utilize um lote."],
    catalog_version:["Abra Campos para consultar propriedades e defaults ou Documentos para a estrutura XML.","Você está em uma versão específica. Voltar ao acervo permite selecionar outras ocorrências sem importar novamente."],
    lots:["Abra um lote para conferir sua composição e estado.","Rascunho pode ser editado; confirmado tem versões congeladas e pode ser usado em revisão SQL. Uma mudança em lote confirmado exige criar nova revisão."],
    choose_lot:["Escolha a revisão confirmada que deve servir de origem para a análise SQL.","Confira origem e número da revisão. Na próxima tela, informe somente destino e scripts; os ZIPs não serão processados de novo."],
    lot_detail:["Confira a identificação e as versões que compõem esta revisão.","Se houver Confirmar e congelar, o rascunho pode ser disponibilizado para uso. Se houver Preparar revisão SQL, a composição já está congelada. Criar revisão do lote grava um novo rascunho, preservando o anterior."],
    review_home:["Prefira reutilizar um lote confirmado quando as Definitions já estiverem disponíveis.","Importar ZIP e SQL inicia nova carga combinada. Abrir Catálogo permite preparar um lote a partir de versões existentes. A geração estática exige qualificação e aprovação específicas; nenhuma opção executa SQL."],
    review_lot:["Informe o destino e selecione os scripts SQL; depois analise usando o lote escolhido.","A origem e as versões vêm do lote congelado. Escolher outro lote volta à lista antes de processar. Os originais não serão modificados."],
    report:["Comece pelo diagnóstico da correlação para entender os motivos registrados.","Diagnóstico de atributos detalha as identidades. Inventário SQL mostra scripts e permite verificar fontes sob demanda. As comparações nas duas direções têm escopo limitado; cobertura indeterminada não confirma ausência ou correspondência."],
    review_reasons:["Abra os blocos de um motivo ou consulte o diagnóstico por script.","Os motivos são observações registradas. Uma investigação não confirma candidato nem autoriza alteração. Preparar reanálise abre a escolha de outro lote, sem novo upload."],
    review_scripts:["Escolha um script e consulte seus blocos registrados.","Scripts sem blocos reconhecidos permanecem no inventário; isso não prova ausência de conteúdo relevante."],
    review_blocks:["Filtre os blocos por motivo ou script e abra um diagnóstico individual.","Leia as evidências e a ação sugerida no escopo original. O resultado continua somente para análise."],
    review_block_detail:["Compare as identidades observadas e os indícios apresentados.","Sugestões de catálogo servem para investigação, não são confirmação de vínculo nem substituição automática."],
    attribute_diagnosis:["Examine as causas registradas e abra os blocos afetados.","Contagens de diagnóstico não confirmam equivalência semântica; consulte os detalhes antes de concluir."],
    sql_coverage:["Leia cada vínculo observado do script para a Definition.","A cobertura é delimitada pela revisão. Ausência ou ambiguidade não equivale a autorização de correção."],
    definition_coverage:["Leia quais campos têm pares observados nos scripts.","A ausência de par no recorte não prova divergência. Consulte as evidências e os limites da revisão."],
    batch:["Abra um script para consultar o código, seus blocos ou a simulação.","Verificar fontes armazenadas executa uma conferência dos bytes e registros retidos, com histórico. Atualizar inventário apenas relê resultados. A conferência não libera geração."],
    reuse_options:["Escolha um lote confirmado do mesmo ambiente para preparar a reanálise.","Reanalisar com este lote inicia uma nova revisão com fontes retidas, sem novo upload. A revisão anterior permanece disponível."],
    comparison_options:["Escolha uma revisão existente para comparar com a atual.","A consulta não inicia reanálise nem modifica qualquer revisão."],
    compare_reviews:["Confira diferenças entre a revisão anterior e a atual.","Use os links para abrir a revisão correspondente. Diferença de diagnóstico não representa SQL gerado."],
    sql_source:["Navegue por script, página ou número de linha.","A fonte original é somente leitura. Alertas destacam trechos para revisão; simulação é uma consulta distinta."],
    construction_batch:["Abra a simulação de um script para comparar os trechos.","O resultado simulado é transitório, não um arquivo de saída. Nenhuma aprovação ou publicação está disponível."],
    construction_plan:["Consulte requisitos, bloqueios e a fila de conferência.","Abra um trecho simulado ou as evidências; a geração exige plano elegível, dossiê e aprovação específica."],
    construction_preview:["Alterne entre Original e Resultado simulado; use Ir à linha para localizar o trecho.","A simulação não altera a fonte nem cria um arquivo de saída. Os estados e alertas permanecem vinculados ao bloco."],
    qualification_observations:["Consulte as duas direções de evidência e seus limites.","Observação delimitada não comprova E07/E08. Ausência de evidência não é ausência comprovada no domínio."],
    history_catalog:["Abra uma importação para consultar arquivos processados, falhas e cancelamentos.","Histórico registra tentativas, enquanto o Catálogo apresenta versões consultáveis. Abrir uma tentativa não importa novamente."],
    history_attempt:["Abra uma versão processada ou consulte os registros de execução.","Falhas e cancelamentos permanecem no histórico; não são versões válidas para formar lote."],
    history_sql:["Abra o resultado da revisão desejada.","A consulta reutiliza dados registrados. Para reanalisar fontes, use a ação específica no resultado."],
    versions:["Filtre por tipo, nome exato ou UUID raiz e abra uma versão.","Cada ocorrência tem sua própria identidade. Consulte a carga de origem sem importar novamente."],
    version_detail:["Confira a proveniência ou abra a ocorrência na carga.","Versões deste nome seguem a série de arquivo; versões desta Definition seguem a identidade raiz observada."],
    audit_overview:["Filtre por módulo e abra a carga relacionada ao evento.","Eventos de filtros e lotes são consultados separadamente. Abrir a carga não inicia processamento."],
    workspace_events:["Consulte eventos de criação, edição e confirmação de lotes e filtros.","A auditoria é histórica e somente leitura. Volte à auditoria geral para eventos de cargas."],
    fields:["Use os filtros de default e tipo para localizar campos; abra os detalhes.","A classificação e o default original permanecem distintos. Limpar filtros não altera os campos."],
    catalog_fields:["Use os filtros para localizar campos da versão; abra os detalhes.","A consulta não cria lote nem reprocessa arquivos."],
    catalog_selection_fields:["Consulte os campos de todas as versões selecionadas.","Use Revisar seleção para conferir a composição antes de salvar um lote. A consulta não grava lote."],
    field_detail:["Confira identidade, propriedades e o valor default direto.","Os valores originais são preservados; ausência, vazio e zero não são equivalentes."],
    items:["Abra um ZIP processado para consultar documentos e campos.","O estado de falha ou cancelamento permanece registrado. Consulte o histórico para identificar a tentativa."],
    snapshots:["Abra o documento que deseja inspecionar.","Definition atual, History e Comments têm papéis distintos; a consulta não altera XML."],
    nodes:["Abra um elemento para aprofundar suas propriedades.","Use Voltar ou a navegação da revisão para retornar ao contexto disponível."],
    properties:["Consulte filhos, atributos, valores e relações do elemento.","Os valores e relações são observações do XML persistido, não inferências por nome."],
    relations:["Abra um destino quando estiver disponível.","Referências não resolvidas ou ambíguas permanecem identificadas."],
    scripts:["Abra o código SQL original do script desejado.","A fonte é somente leitura; consulte blocos e diagnóstico pelos caminhos disponíveis."],
    executions:["Consulte início, término, duração e estado das execuções.","Abrir histórico não inicia outra execução."],
    audit:["Consulte os eventos registrados para esta carga.","A auditoria preserva os registros; nenhuma operação é executada ao consultar."]
  };
  const actionCopy={
    "← Acervo":["← Voltar ao Catálogo","Retorna ao acervo de Definitions."],
    "← Voltar ao acervo":["← Voltar ao Catálogo","Retorna ao acervo, mantendo a seleção existente."],
    "← Lotes":["← Voltar aos lotes","Retorna à lista de revisões de lotes."],
    "← Revisão SQL":["← Voltar à Revisão SQL","Retorna às opções de preparação da revisão."],
    "← Voltar":["← Voltar","Retorna à consulta anterior disponível neste fluxo."],
    "Aplicar":["Aplicar filtros","Aplica os critérios desta consulta; não seleciona versões."],
    "Filtrar":["Aplicar filtros","Atualiza a lista conforme os critérios informados."],
    "Limpar":["Limpar filtros","Remove os critérios da consulta."],
    "Limpar filtros":["Limpar filtros","Mostra novamente os registros sem os filtros desta consulta."],
    "Salvar filtro aplicado":["Salvar filtro atual","Salva os critérios já aplicados, não as versões selecionadas."],
    "Filtros salvos":["Consultar filtros salvos","Abre a lista de filtros reutilizáveis."],
    "Revisar seleção":["Revisar seleção","Confere as versões marcadas, sem criar ou modificar lote."],
    "Consultar campos selecionados":["Consultar campos selecionados","Consulta campos das versões marcadas, sem salvar lote."],
    "Limpar seleção":["Limpar seleção","Desmarca todas as versões desta sessão; não exclui dados importados."],
    "Criar lote de Definitions":["Criar lote de Definitions","Abre o formulário e salva um rascunho quando confirmado pelo operador."],
    "Salvar rascunho":["Salvar rascunho","Grava a composição escolhida no rascunho em edição."],
    "Editar seleção":["Editar composição","Abre o Catálogo com as versões do rascunho para edição."],
    "Confirmar e congelar":["Confirmar e congelar lote","Após confirmação, torna a composição imutável e disponível para revisão SQL."],
    "Nova revisão":["Criar revisão do lote","Cria imediatamente um novo rascunho a partir da revisão confirmada; preserva a anterior."],
    "Revisar scripts SQL":["Preparar revisão SQL","Abre a seleção de destino e scripts para esta composição confirmada."],
    "Usar lote":["Usar nesta revisão","Seleciona esta revisão confirmada e abre a preparação dos scripts."],
    "Escolher lote confirmado":["Escolher lote confirmado","Abre os lotes confirmados para reutilizar suas Definitions."],
    "Nova carga combinada":["Importar ZIP e SQL","Abre o formulário de nova carga, com Definitions e scripts."],
    "Revisar e processar":["Revisar e processar","Confirma o conjunto de arquivos e inicia a importação/análise local."],
    "Analisar scripts":["Analisar scripts SQL","Confirma a seleção e inicia análise estática com o lote congelado."],
    "Diagnosticar correspondências":["Consultar diagnóstico da correlação","Abre os motivos registrados para investigar os blocos."],
    "Diagnóstico de atributos":["Diagnóstico de atributos","Consulta as causas de identidade registradas para os atributos."],
    "Reanalisar SQLs armazenados":["Preparar reanálise SQL","Abre a escolha do lote antes de iniciar nova análise das fontes retidas."],
    "Reanalisar":["Reanalisar com este lote","Após confirmação, inicia nova revisão usando os scripts retidos."],
    "Revisar lote .sql":["Inventário SQL","Abre a lista de scripts e as verificações disponíveis."],
    "Revisar lote e verificar fontes":["Abrir inventário SQL","Abre o inventário; a verificação de fontes tem ação própria."],
    "Verificar fontes armazenadas":["Verificar fontes armazenadas","Inicia a conferência dos bytes e registros retidos, com histórico e sem geração."],
    "Atualizar inventário e histórico":["Atualizar inventário e histórico","Relê as informações registradas, sem iniciar nova verificação."],
    "Simular construção do lote":["Consultar simulação do lote","Abre uma simulação transitória, sem exportar ou gerar arquivos."],
    "Simular construção":["Consultar simulação SQL","Abre uma simulação do script, sem alterar a fonte."],
    "Conferir plano e qualificação":["Abrir plano e requisitos","Consulta os requisitos e inicia a preparação de geração, quando elegível."],
    "Conferir plano e bytes":["Abrir plano e requisitos","Consulta os requisitos e verificações do plano candidato."],
    "Conferir plano candidato":["Abrir plano candidato","Consulta a proposta, seus limites e o fluxo de geração condicionada."],
    "Conferir trecho":["Ver trecho simulado","Abre o trecho correspondente à linha do bloco."],
    "Ver código SQL":["Ver código SQL original","Abre a fonte retida, somente leitura."],
    "Original":["Original","Exibe o código original sem alteração."],
    "Resultado simulado":["Resultado simulado","Exibe a proposta transitória; não corresponde a arquivo gerado."],
    "Ir à linha":["Ir à linha","Localiza a linha indicada no visualizador."],
    "Comparar com revisão existente":["Comparar revisões existentes","Abre a escolha de uma revisão para comparação; não reanalisa."],
    "Abrir resultado":["Abrir resultado da análise","Consulta o resultado persistido desta revisão."],
    "Ver versão":["Abrir versão","Consulta os detalhes da ocorrência importada."],
    "Abrir importação":["Abrir importação","Consulta os arquivos e execuções desta tentativa."],
    "Remover":["Remover","Remove apenas este item da seleção atual; não exclui o original."],
    "Próxima página":["Próxima página","Consulta a próxima página disponível."],
    "Primeira página":["Primeira página","Retorna ao início da lista com o contexto disponível."]
  };
  function rule(b,p){
    const name=textOf(b),cardTitle=textOf(b.closest(".card")?.querySelector("h2"));
    if(name==="Abrir módulo"&&cardTitle==="Catálogo de Definitions")return ["Abrir Catálogo","Consulta as Definitions já importadas."];
    if(name==="Abrir módulo"&&cardTitle==="Revisão de scripts SQL")return ["Preparar revisão SQL","Abre as opções para selecionar um lote ou importar ZIP e SQL."];
    if(name==="Abrir"&&p==="catalog")return ["Abrir versão","Consulta os campos e documentos desta versão."];
    if(name==="Abrir"&&p==="lots")return ["Abrir lote","Consulta a composição e as ações desta revisão."];
    if(name==="Abrir"&&p==="lot_detail")return ["Abrir revisão SQL","Consulta a carga SQL que utilizou este lote."];
    if(name==="Aplicar"&&p==="saved_filters")return ["Aplicar filtro","Volta ao Catálogo com os critérios salvos."];
    if(name==="Remover"&&b.closest(".file-row"))return ["Remover arquivo","Retira este arquivo da seleção antes do processamento."];
    if(name==="Revisar e processar"&&p==="import_catalog")return ["Revisar e importar ZIPs","Confirma a seleção e inicia a importação das Definitions."];
    if(name==="Revisar e processar"&&p==="import_combined")return ["Revisar e analisar ZIP e SQL","Confirma os arquivos e inicia a análise combinada."];
    return Object.hasOwn(actionCopy,name)?actionCopy[name]:null;
  }
  const gate=document.getElementById("generationGate");
  function gateStatus(message){if(gate.textContent!==message)gate.textContent=message;}
  function sessionCopy(){
    if(!released||closed)return;
    for(const [id,value] of [["sessionKind","Local · Workbench"],["sessionTitle","Workbench local"],["sessionNotice","Dados privados locais. Geração estática condicionada ao plano, evidências e aprovação. Execução SQL e conexão ao banco proibidas."]]){
      const node=document.getElementById(id);if(node.textContent!==value)node.textContent=value;
    }
  }
  let previousHeading=null;
  function addGuide(p,h){
    const copy=Object.hasOwn(guides,p)?guides[p]:(current?.view?["Use os controles da consulta para aprofundar os dados.","Os resultados pertencem ao contexto indicado no topo. Use Voltar quando disponível; consulte os detalhes antes de interpretar estados indeterminados."]:null);
    if(!copy||!h||p==="closed")return;
    const d=document.createElement("details");d.className="v2-guide";
    const s=document.createElement("summary");s.textContent=copy[0];
    const body=document.createElement("p");body.textContent=copy[1];
    d.append(s,body);
    (lead()||h).after(d);
  }
  function organize(p){
    // Relocate the original nodes (and their original handlers), once per screen.
    // No new commands or business state; document order matches visual order.
    if(p==="report"){
      const primary=[...screen.querySelectorAll("button")].find(b=>textOf(b)==="Diagnosticar correspondências");
      const group=[...screen.querySelectorAll(".actions")].find(a=>[...a.children].some(b=>textOf(b)==="Diagnóstico de atributos"));
      if(primary&&group){group.prepend(primary);group.classList.add("v2-main-actions");
        for(const b of group.querySelectorAll("button"))if(b!==primary)b.setAttribute("data-v2-tone","secondary");
      }
    }
    if(p==="catalog"){
      const group=[...screen.querySelectorAll(".actions")].find(a=>[...a.children].some(b=>textOf(b)==="Criar lote de Definitions"||textOf(b)==="Salvar rascunho"));
      if(group){group.classList.add("v2-selection-actions");
        for(const b of group.querySelectorAll("button"))if(textOf(b)==="Importar Definitions")b.setAttribute("data-v2-tone","secondary");
      }
    }
    if(p==="lot_detail"){
      const use=[...screen.querySelectorAll(".card")].find(c=>textOf(c.querySelector("h2")).startsWith("Utilização em revisões SQL"));
      const actions=[...screen.querySelectorAll(".actions")].find(a=>[...a.children].some(b=>textOf(b)==="Revisar scripts SQL"));
      if(use&&actions)use.before(actions);
    }
  }
  function decorate(){
    const h=heading(),p=page();
    if(h!==previousHeading){
      previousHeading=h;
      gateStatus(closed?"Sessão encerrada":released?"Geração SQL condicionada":"Geração SQL indisponível");
      if(h){organize(p);addGuide(p,h);}
    }
    sessionCopy();
    if(closed)gateStatus("Sessão encerrada");
    if(released){
      const copy={
        "Cobertura indeterminada. A geração permanece bloqueada até a validação das evidências e do codec.":"Cobertura indeterminada nesta análise. Abra o plano de geração para consultar os impedimentos técnicos e a aprovação específica.",
        "Geração BLOCKED · Cobertura INDETERMINATE. A simulação não comprova a identidade semântica nem compatibilidade com o banco ou importador de terceiro.":"Prévia estática — não constitui autorização nem certificação do fornecedor. Consulte abaixo o estado da geração para esta revisão.",
        "Cobertura semântica indeterminada · Geração bloqueada. Esta verificação não confirma correspondência de atributos, codec nem aprovação.":"A verificação de fontes não comprova cobertura, qualificação ou aprovação."
      };
      for(const n of screen.querySelectorAll(".warning"))if(Object.hasOwn(copy,textOf(n)))n.textContent=copy[textOf(n)];
    }
    for(const b of screen.querySelectorAll("button:not([data-v2-action])")){
      b.setAttribute("data-v2-action","");
      const copy=rule(b,p);
      if(copy){b.textContent=copy[0];b.setAttribute("title",copy[1]);}
      // The original status text is the authority on lot eligibility.
      if((textOf(b)==="Criar lote de Definitions"||textOf(b)==="Salvar rascunho")&&(p==="catalog"||p==="selection")){
        const notice=screen.querySelector('[role="status"]');
        if(notice){notice.id="v2-selection-feedback";b.setAttribute("aria-describedby",notice.id);}
      }
    }
    for(const wrap of screen.querySelectorAll(".tablewrap:not([data-v2-ready])")){
      if(!wrap.hasAttribute("tabindex"))wrap.setAttribute("tabindex","0");
      if(!wrap.hasAttribute("role"))wrap.setAttribute("role","region");
      if(!wrap.hasAttribute("aria-label"))wrap.setAttribute("aria-label","Tabela de resultados com rolagem");
      for(const th of wrap.querySelectorAll("thead th"))th.setAttribute("scope","col");
      wrap.setAttribute("data-v2-ready","");
    }
    sync();
  }
  // OP20: one volatile checklist bound to the exact load and plan fingerprint.
  // Never retain the final declaration, persist a choice, or grant authority.
  const originalReport=typeof renderReport==="function"?renderReport:null;
  if(originalReport)renderReport=function(rows){
    originalReport(rows);
    if(released){
      const id=new Map(rows).get("Carga");
      if(Number.isSafeInteger(id))screen.append(btn("Abrir plano de geração SQL",()=>openView("construction_plan",id),"primary"));
    }
  };
  let reviewDraft=null;
  // OP17: explicit acknowledgement of a frozen preview; never approval or export.
  function controlledCard(data,id){
    const rows=data.review_queue.rows;
    if(!reviewDraft||reviewDraft.id!==id||reviewDraft.sha!==data.plan_sha256||
       reviewDraft.scripts.length!==data.scripts.length||reviewDraft.blocks.length!==rows.length){
      reviewDraft={id,sha:data.plan_sha256,scripts:data.scripts.map(()=>false),blocks:rows.map(()=>false)};
    }
    const draft=reviewDraft;
    const c=card("Homologação controlada — conferência integral em memória");
    c.append(el("p","Confira todos os originais e resultados na fila de conferência antes de marcar. A operação recompõe e verifica o ZIP integral apenas em memória, sem gravar ou liberar SQL. A qualificação técnica é separada e necessária para a geração.","warning"));
    const makeCheck=(parent,label)=>{
      const row=el("label",undefined,"field"), input=el("input");input.type="checkbox";
      row.append(input,el("span",label));parent.append(row);return input;
    };
    const scriptList=el("details"),blockList=el("details");
    scriptList.append(el("summary","Scripts a conferir ("+data.scripts.length+")"));
    const scriptChecks=data.scripts.map(s=>makeCheck(scriptList,s.order+" · "+s.name+" — original e resultado conferidos"));
    blockList.append(el("summary","Blocos observados a conferir ("+rows.length+")"));
    const decisionLabels={K:"Confirmo manter o bloco",S:"Conferi o ajuste simulado",A:"Conferi o ajuste e reconheço o alerta"};
    const blockChecks=rows.map(b=>makeCheck(blockList,(decisionLabels[b.decision_code]||"Decisão desconhecida")+" · Script "+b.script_order+" · bloco "+b.ordinal+
      " · linha "+b.line+" · "+constructionName(b.reason)+" · "+b.review_action+
      (b.alerts.length?" · "+b.alerts.map(a=>constructionAlerts[a]||a).join("; "):"")));
    scriptChecks.forEach((input,i)=>{input.checked=draft.scripts[i];});
    blockChecks.forEach((input,i)=>{input.checked=draft.blocks[i];});
    c.append(scriptList,blockList,el("p","Marcações ficam somente nesta sessão de navegador e neste plano. Ao retornar de um trecho, confira novamente a declaração final. Mudança de plano ou falha elimina as marcações.","muted"));
    const confirm=makeCheck(c,"Declaro que conferi o inventário, os resultados e os alertas. Entendo que esta conferência não autoriza geração, publicação ou execução.");
    const receipt=el("div");receipt.setAttribute("role","status");
    const run=btn("Conferir pacote completo em memória",async()=>{
      if(!confirm.checked||!scriptChecks.every(x=>x.checked)||!blockChecks.every(x=>x.checked))return;
      receipt.replaceChildren(el("p","Conferência em andamento.","muted"));
      try{
        const result=await job({op:"controlled_memory_check",id,plan_sha256:data.plan_sha256,
          script_orders:scriptChecks.map((_,i)=>i+1),block_orders:blockChecks.map((_,i)=>i+1),
          block_decisions:rows.map(b=>b.decision_code).join(""),confirmed:true});
        receipt.replaceChildren(el("p","Bytes do pacote conferidos em memória. Nenhuma saída publicada; qualificação não comprovada.","warning"),
          pairs([["SQLs",result.scripts],["Com ajustes simulados",result.changed_scripts],["Preservados",result.preserved_scripts],
            ["Blocos conferidos declarados",result.reviewed_blocks_declared],["E07",result.E07],["E08",result.E08],["Geração",result.generation]]),
          el("details"));
        const support=receipt.children[2];
        support.append(el("summary","Resultado sanitizado da conferência"),el("pre",JSON.stringify(result,null,2)));
        resetDraft();
      }catch(e){
        resetDraft();
        receipt.replaceChildren(el("p","Conferência não concluída. Nenhuma saída publicada.","warning"));throw e;
      }
    });
    let refreshGeneration=()=>{};
    const resetDraft=()=>{
      reviewDraft=null;
      draft.scripts.fill(false);draft.blocks.fill(false);
      for(const input of [...scriptChecks,...blockChecks,confirm])input.checked=false;
      run.disabled=true;
      refreshGeneration();
    };
    const refresh=()=>{
      reviewDraft=draft;
      draft.scripts=scriptChecks.map(x=>x.checked);
      draft.blocks=blockChecks.map(x=>x.checked);
      run.disabled=!(confirm.checked&&scriptChecks.every(x=>x.checked)&&blockChecks.every(x=>x.checked));
      receipt.replaceChildren();
      refreshGeneration();
    };
    for(const input of [...scriptChecks,...blockChecks,confirm])input.addEventListener("change",refresh);
    const discard=btn("Rejeitar conferência e limpar marcações",()=>{
      resetDraft();
      receipt.replaceChildren(el("p","Conferência descartada. Nenhuma autorização ou saída criada.","warning"));
    });
    if(data.controlled_check_history){
      const h=el("details");h.append(el("summary","Histórico de conferências em memória (até 10)"),
        el("p","Registros históricos, não comprovam o plano atual e não constituem aprovação ou publicação."));
      for(const item of data.controlled_check_history.rows){
        h.append(pairs([["Execução",item.execution],["Operador",item.actor],["Versão",item.version],
          ["Início",item.started],["Fim",item.finished],["Estado",item.state],
          ["Verificação histórica",item.verification],["Falha",item.error],["Duração (ms)",item.duration_ms]]));
      }
      if(data.controlled_check_history.more)h.append(el("p","Consulte a auditoria para registros anteriores."));
      c.append(h);
    }
    run.disabled=true;c.append(run,discard,receipt);
    if(data.generation_workflow && data.local_generation_readiness?.status!=="LOCAL_BLOCKED" && data.local_generation_readiness?.status!=="PLAN_UNAVAILABLE") refreshGeneration=addGenerationPreparation(c,data,id,scriptChecks,blockChecks,confirm,rows);
    return c;
  }
  // V2-only qualification transport. Preserve the entire legacy app.js byte contract.
  const legacyApi=typeof api==="function"?api:null;
  if(legacyApi)api=async function(req){
    if(req.op!=="generation_prepare")return legacyApi(req);
    let response,data;
    try{
      response=await fetch("/qualification",{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
        body:JSON.stringify(req),cache:"no-store",redirect:"error"});
    }catch(e){throw Error("Comunicação local de qualificação indisponível. Nenhuma autorização foi presumida.");}
    try{data=await response.json();}catch(e){throw Error("Resposta local de qualificação inválida.");}
    if(!response.ok)throw Error((data.error||"Qualificação recusada.")+(data.code?" ["+data.code+"]":""));
    return data;
  };
  // OP23: independent local dossier and two explicit decisions. No qualification flags.
  function addGenerationPreparation(c,data,id,scriptChecks,blockChecks,confirm,rows){
    const area=el("section"), picker=el("input"), result=el("div");
    picker.type="file";picker.accept=".json,application/json";
    picker.setAttribute("aria-label","Dossiê autorizado E07/E08 em JSON");
    result.setAttribute("role","status");
    area.append(el("h2","Preparar geração SQL para homologação"),
      el("p","A aprovação do proprietário está registrada. Selecione o dossiê independente autorizado e confira todos os scripts e blocos acima. Não use o resumo do Workbench como evidência externa. Nenhum SQL será executado.","warning"),
      picker);
    let challenge=null;
    const ready=()=>!!picker.files?.length&&confirm.checked&&scriptChecks.every(x=>x.checked)&&blockChecks.every(x=>x.checked);
    const prepare=btn("Validar evidências e preparar aprovação",async()=>{
      if(!ready())return;
      const file=picker.files[0];
      if(file.size>512*1024)throw Error("Dossiê acima do limite de 512 KiB.");
      result.replaceChildren(el("p","Verificando evidências e plano…"));
      challenge=null;
      gateStatus("Validando evidências");
      try{
        challenge=await job({op:"generation_prepare",id,plan_sha256:data.plan_sha256,
          script_orders:scriptChecks.map((_,i)=>i+1),block_decisions:rows.map(b=>b.decision_code).join(""),
          confirmed:true,evidence:await file.text()});
        gateStatus("Aguardando aprovação");
        const ack=el("input");ack.type="checkbox";
        const label=el("label",undefined,"field");label.append(ack,el("span","Autorizo a geração deste pacote, neste escopo e revisão, com os ajustes e alertas conferidos."));
        const approve=btn("Aprovar esta operação",async()=>{
          if(!challenge||!ack.checked||!ready())return;
          const exact=challenge;challenge=null;
          try{
            const approved=await job({op:"generation_approve",operation:exact.operation,intent_sha256:exact.intent_sha256,confirmed:true});
            gateStatus("Geração SQL habilitada para a operação");
            result.replaceChildren(el("p","Aprovação registrada. A geração exige ação separada."),
              btn("Gerar SQL",()=>generationAction("generation_publish",id,approved.operation,result)),
              btn("Revogar aprovação",()=>generationAction("generation_revoke",id,approved.operation,result)));
          }catch(e){gateStatus("Aprovação não confirmada");result.replaceChildren(el("p","Aprovação não confirmada. Consulte o histórico antes de repetir.","warning"));throw e;}
        });
        approve.disabled=true;ack.addEventListener("change",()=>{approve.disabled=!ack.checked;});
        result.replaceChildren(el("p","Dossiê concordante com a revisão local. Confirme a autenticidade e a origem autorizada da evidência."),
          pairs([["Scripts",challenge.scripts],["Blocos",challenge.blocks],["Ajustes",challenge.changed_blocks]]),label,approve,
          btn("Descartar preparação",async()=>{challenge=null;await job({op:"generation_discard"});gateStatus("Aguardando qualificação");result.replaceChildren(el("p","Preparação descartada."));}));
      }catch(e){challenge=null;gateStatus("Qualificação recusada");result.replaceChildren(el("p","Qualificação recusada. Nenhum pacote publicado.","warning"));throw e;}
    });
    const refresh=()=>{challenge=null;prepare.disabled=!ready();result.replaceChildren();gateStatus("Aguardando qualificação");};
    picker.addEventListener("change",refresh);
    prepare.disabled=true;area.append(prepare,result);c.append(area);
    return refresh;
  }
  async function generationAction(op,id,operation,result){
    const labels={generation_publish:"Gerar e publicar o pacote SQL aprovado?",generation_revoke:"Revogar esta aprovação?",generation_verify:"Verificar ou recuperar esta operação?"};
    if(!window.confirm(labels[op]))return;
    gateStatus(op==="generation_publish"?"Gerando pacote SQL":"Verificando operação");
    let response;
    try{response=await job({op,id,operation,confirmed:true});}
    catch(e){gateStatus("Operação não confirmada");result.replaceChildren(el("p","Confira o histórico e verifique a operação antes de repetir.","warning"));throw e;}
    const statuses={APPROVED:"Geração SQL habilitada para a operação",COMMITTED:"Geração concluída",COMMITTED_VERIFIED:"Pacote verificado",ABORTED:"Aprovação revogada",APPROVAL_STALE:"Aprovação desatualizada"};
    gateStatus(statuses[response.status]||"Operação requer verificação");
    const facts=[["Estado",response.status]];
    if(Number.isInteger(response.scripts))facts.push(["Scripts",response.scripts],["Ajustados",response.changed_scripts],["Preservados",response.preserved_scripts]);
    result.replaceChildren(pairs(facts));
    if(response.can_publish)result.append(btn("Gerar SQL",()=>generationAction("generation_publish",id,operation,result)));
    if(response.can_revoke)result.append(btn("Revogar aprovação",()=>generationAction("generation_revoke",id,operation,result)));
    if(response.package_path)result.append(el("p","Pacote ZIP privado verificado. Abra o caminho abaixo no Explorador de Arquivos. Não execute SQL pelo Workbench."),
      el("pre",response.package_path));
    result.append(btn("Atualizar histórico",()=>openView("construction_plan",id)));
  }
  function generationHistoryCard(data,id){
    const c=card("Gerações SQL — histórico e recuperação");
    c.append(el("p","Os registros de execução não substituem a verificação do journal. A publicação usa pasta privada, sem sobrescrita. O pacote somente é indicado após confirmação de integridade."));
    for(const row of data.generation_workflow.rows){
      const item=el("section"),result=el("div");result.setAttribute("role","status");
      item.append(pairs([["Operação",row.operation],["Operador",row.actor],["Versão",row.version],["Criada",row.created],
        ["Aprovação (execução)",row.approval_execution],["Última ação",row.last_action],["Estado histórico",row.last_execution],
        ["Publicação registrada",row.recorded_commit?"Sim":"Não"]]),
        btn("Verificar / recuperar",()=>generationAction("generation_verify",id,row.operation,result)),result);
      c.append(item);
    }
    if(!data.generation_workflow.rows.length)c.append(el("p","Nenhuma aprovação operacional registrada."));
    if(data.generation_workflow.more)c.append(el("p","Mostrando as dez operações mais recentes. Consulte auditoria para registros anteriores."));
    return c;
  }
  // OP19: private navigation target, never copied to support data.
  function qualificationCaseCard(data,id){
    const prep=data.qualification_case_preparation, s=prep.sanitized, c=card("E07/E08 — preparar evidência real");
    const messages={PLAN_UNAVAILABLE:"Plano completo indisponível. Não é possível localizar caso pelo plano.",
      NO_STATIC_CASE_IN_PLAN:"Nenhum caso de ajuste estrutural localizado neste plano. Isso não comprova ausência de default.",
      CASE_AVAILABLE_FOR_INSPECTION:"Há caso estrutural para inspeção local. Ainda não é um par real qualificado."};
    c.append(el("p",messages[s.status]||"Estado não reconhecido","warning"),
      pairs([["Casos estruturais atuais",s.static_case_candidates],["E07",s.E07],["E08",s.E08]]));
    if(prep.local_case){
      const t=prep.local_case;
      c.append(el("p","Primeiro caso no inventário: script "+t.script_order+" · bloco "+t.ordinal+". Confira identidade, revisão/proveniência, default direto e literal vazio localmente."),
        btn("Abrir evidência do caso",()=>openView("review_block_detail",id,0,{block:t.block})),
        btn("Conferir SQL original do caso",()=>openView("construction_preview",id,0,{script:t.item,side:"original",line:t.line})));
    }else{
      c.append(el("p","Sem caso novo autorizado ou evidência semântica de linhagem, preserve o bloqueio. Não repita o mesmo diagnóstico para fabricar caso positivo."));
    }
    c.append(el("p","E08 exige escopo autorizado e cobertura determinada nas duas direções, independentemente dos bytes preservados. Confirme evidências com fonte autorizada; não envie dados privados."),
      btn("Consultar cobertura nas duas direções",()=>openView("qualification_observations",id)));
    return c;
  }
  // OP16: render only the server's sanitized outcome from the existing query.
  // Keep app.js and legacy DOM/behavior intact; no second request or eligibility rule.
  const originalConstructionRender=renderConstructionBatch;
  renderConstructionBatch=function(data,id){
    originalConstructionRender(data,id);
    if(data.plan_status!=="FROZEN_CANDIDATE_ONLY"||!data.review_queue||!released)reviewDraft=null;
    if(!data.construction_outcome)return;
    // Update immediately after original rendering; the mutation observer must not reset this state.
    if(released&&data.local_generation_readiness){
      previousHeading=heading();
      const local=data.local_generation_readiness, box=card("Disponibilidade de geração SQL nesta revisão");
      const blocked=local.status!=="AWAITING_EVIDENCE";
      gateStatus(blocked?"Geração SQL bloqueada nesta revisão":"Aguardando qualificação");
      box.append(el("p",blocked?"Impedimento técnico local: "+local.code+". Consulte os motivos e corrija o escopo se necessário. Não é falta de aprovação administrativa.":"Pré-condições locais atendidas. Valide o dossiê autorizado e aprove a operação para gerar o ZIP.",blocked?"warning":"info"),
        pairs([["Aprovação administrativa E07/E08","Registrada"],["Evidência técnica externa","Necessária"],["Pré-condições locais",local.code],["Atributos inventariados",local.local_attributes??"Não determinado"],["Pares mapeados",local.mapped_pairs??"Não determinado"]]),
        btn("Consultar diagnóstico da correlação",()=>openView("review_reasons",id)),btn("Diagnóstico de atributos",()=>openView("attribute_diagnosis",id)));
      const anchor=lead()||heading();if(anchor)anchor.after(box);else screen.prepend(box);
      addGuide(page(),heading());
    }
    const o=data.construction_outcome,c=card("Resultado da construção — alterações e preservação");
    const labels={PREVIEW_INCOMPLETE:"Prévia incompleta — não é possível contar todos os scripts",
      ZERO_WITH_PENDING_REVIEW:"Zero alterações simuladas, com pendências de revisão",
      ZERO_CHANGES_OBSERVED:"Zero alterações observadas — não é conclusão de cobertura",
      CHANGES_WITH_PENDING_REVIEW:"Alterações simuladas, com pendências de revisão",
      CHANGES_OBSERVED:"Alterações observadas — ainda não qualificadas"};
    c.append(el("p",labels[o.status]||"Estado não reconhecido","warning"),
      pairs([["SQLs no plano completo",o.scripts],["SQLs com ajustes simulados",o.changed_scripts],
        ["SQLs preservados na prévia",o.preserved_scripts],["Blocos com ausência/default vazio",o.legitimate_no_default_blocks],
        ["Blocos com valor existente protegido",o.protected_value_blocks],["Expressões para revisão",o.expression_review_blocks],
        ["Blocos não resolvidos/outros",o.unresolved_blocks],["Scripts com marcador indeterminado",o.unknown_marker_scripts],
        ["Scripts com replay limitado",o.limited_replay_scripts],["Blocos com divergência entre registro e replay",o.review_record_divergences]]),
      el("p","O pacote final contém todos os scripts, mesmo quando nenhum exigir alteração. Esta prévia não autoriza exportação; zero alterações não prova ausência de defaults.","muted"));
    const details=el("details");
    details.append(el("summary","Resultado sanitizado para suporte (somente estados e contagens)"),
      el("pre",JSON.stringify({construction_outcome:o,evidence:data.operational_readiness?.evidence,
        case_preparation:data.qualification_case_preparation?.sanitized},null,2)));
    c.append(details);
    const anchor=lead()||heading();
    if(anchor)anchor.after(c);else screen.prepend(c);
    if(data.qualification_case_preparation)screen.append(qualificationCaseCard(data,id));
    if(data.generation_workflow&&released)screen.append(generationHistoryCard(data,id));
    if(data.review_queue&&data.plan_status==="FROZEN_CANDIDATE_ONLY"&&released){
      screen.append(controlledCard(data,id));
    }
  };
  new MutationObserver(decorate).observe(screen,{childList:true,subtree:true});
  decorate();
})();
