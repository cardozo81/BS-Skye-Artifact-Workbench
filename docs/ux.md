# Experiência e parametrização

Desktop First, português do Brasil, legibilidade, teclado, contraste, foco na tarefa e aprofundamento contextual de UUIDs, hashes, XML, SQL, logs e evidências. Não impor edição manual de JSON, TOML ou caminhos técnicos ao usuário comum. Parâmetros funcionais em formulários com rótulos claros, ajuda contextual, unidades, mensagens de validação acionáveis e revisão antes da execução. Preferências podem ser lembradas, mas ambiente deve ser confirmado explicitamente a cada carga. Parâmetros técnicos avançados separados, com limites seguros e explicações; alterações auditáveis e validadas pelo núcleo, não pela UI apenas.

Fluxo proposto: escolher Catálogo ou Correlação; selecionar origem explicitamente (DEV/UAT/SIT/HF/PRD); escolher múltiplos ZIPs; na correlação, selecionar destino e múltiplos SQLs em grupo separado; revisar lista, tamanhos, duplicidades e erros; confirmar carga; acompanhar progresso e consultar resultado/histórico. Permitir adicionar/remover arquivos antes de iniciar, sem alterar originais. Ausência de SQL no Catálogo é não aplicável. Não inferir ambiente, destino ou equivalência pela extensão/nome.

Viabilidade web local: input type=file multiple, FileList e seleção/arrastar-soltar são recursos nativos (MDN). Flask documenta multipart e limites de requisição. O transporte deve ser exclusivamente navegador → servidor loopback da máquina, nunca nuvem. A escolha de arquitetura web continua condicionada à validação de WSGI portátil, segurança, limites por arquivo/lote, staging privado, memória, espaço em disco, cancelamento e tratamento de falhas em Windows. Navegadores não fornecem caminho original absoluto confiável; registrar nome informado e proveniência disponível, não inventar caminho. Fase de UI deve provar seleção e carga de múltiplos arquivos, inclusive volume representativo, sem sobrecarregar memória. Nenhum upload implementado na F3-01.

Referências técnicas: https://developer.mozilla.org/en-US/docs/Web/API/File_API/Using_files_from_web_applications e https://flask.palletsprojects.com/en/stable/patterns/fileuploads/.


## Candidato O1-L04 — interface nativa Windows

Tkinter/ttk (biblioteca padrão e Tcl/Tk do runtime) foi escolhido como candidato inicial porque o seletor nativo retorna caminhos locais, evita transporte HTTP e staging multipart, dispensa Flask/Jinja2/WSGI e elimina a superfície de Host/Origin/CSRF/CDN. Não é homologação nem pressupõe que Tcl/Tk esteja instalado; o gate #5 verifica o runtime real. A UI usa uma thread de serviço com conexão exclusiva, comunicação por filas, seleção incremental, confirmação explícita do ambiente, progresso real por item, cancelamento cooperativo, histórico, páginas e aprofundamento de nós, relações, propriedades e defaults. Textos de tabela têm prévia limitada; visualização integral/paginação de textos longos ainda precisa de refinamento. A versão candidata está limitada a workspace sintético gerado pelo gate (manifesto de fixtures, sem seleção externa). A interface não autoriza escrita em acervo real. Configuração guiada de diretório operacional real e consulta avançada deverão ser liberadas somente após aceite e revisão do candidato.

## Relatório de correlação — candidato O2

Tela principal com resumo funcional de carga: origem/destino, data São Paulo, cobertura global, totais de Definitions/SQL, falhas e não suportados, blocos e pares observados, candidatos confirmados e status de geração. Não apresentar percentual de cobertura ou igualdade quando escopo é indeterminado. Aprofundamento separado por arquivos, raízes, atributos nos dois sentidos, estado do valor, projeções e offsets, histórico, execução e auditoria. UUIDs, códigos técnicos e detalhes de proveniência ficam nas consultas de detalhe, sem poluir o resumo. O relatório atual é nativo/paginado, não um arquivo PDF/Excel/HTML exportável. Visualização no Windows ainda exige aceite. O contrato da futura saída .sql e seus controles estão em generation-contract.md; não implementar botão ativo ou gerar arquivo operacional enquanto gate externo estiver pendente.

### Correção de navegabilidade O2-UX2

Relatórios e histórico devem permanecer visíveis acima da tabela, com navegação em três colunas, carga ativa explícita e acesso persistente de qualquer visão ao resumo, raízes, coberturas, scripts, execução e auditoria. Seleção de ZIP e SQL usa botões nominados, e a geração exibe aviso persistente e controle desativado. Abrir selecionado (duplo clique ou Enter) aprofunda Scripts SQL → Blocos SQL → Evidência estrutural → Projeções. Reutilizar o workspace sintético do gate aprovado para o aceite visual, sem gerar novamente a massa. A validação visual no Windows é obrigatória; não presumir que PASS automatizado valida ergonomia.

## Complemento E06

Relatório distingue candidatos estruturais para revisão de candidatos confirmados (sempre zero nesta etapa). SQL → Definition mostra revisão complementar e estado NULL distinto de literal vazio. Evidência estrutural inclui brick/Text-ID, estado, intervalos do gerador e comentário; não expor esses detalhes no resumo. Membros History e Comments ficam navegáveis individualmente na seção correspondente; raízes ZIP excluem membros Editor. O candidato não libera dados reais.

## UX3 — navegação orientada à tarefa

Feedback do proprietário após regressão 75/75 e gate O1: fluxo e contexto dos botões difíceis de entender. Substituir painel de ações genéricas por duas etapas explícitas (Preparar carga → Consultar resultados). Preparação exibe campos e grupos por origem/destino, pendências de seleção, revisão e processamento habilitados somente quando os campos requeridos estão presentes; após carga, exigir confirmação de ambientes novamente. Resultado abre automaticamente a carga processada, inclusive Catálogo, com ID, origem/destino, título, explicação contextual e caminho de navegação. Histórico → abrir resultado → escolher consulta da carga → ação específica do registro. Seletor de consultas agrupa opções por finalidade textual; diagnóstico fica no final, separado das tarefas centrais. Botões de texto, propriedades, relações e default aparecem somente na visão pertinente; seção XML localizada, estados de tabela traduzidos sem alterar valores literais ou registros técnicos. Geração permanece desabilitada; voltar/histórico/paginação com contexto explícito. Não alterar motores, schema, elegibilidade ou política de acesso nesta revisão. Validar ambas as interfaces em Windows; os testes automatizados de navegação não comprovam a ergonomia visual.

## Central HTML local — decisão de UX vigente

A aplicação inicia na Visão geral, sem abrir ou selecionar automaticamente um módulo. Menu de módulos extensível, navegação livre entre Catálogo de Definitions (ZIP) e Revisão de scripts SQL (ZIP + SQL), Nova carga/Histórico no módulo selecionado, Auditoria geral transversal com filtro por módulo e acesso à carga. Trocar de módulo não inicia processamento; nova preparação exige seleção explícita. Cargas persistidas permanecem no histórico. Um processo e uma sessão, um único comando de lançamento e encerramento. Não iniciar outra janela ao sair. Propriedades de campo em visão dedicada com identidade, brick, default literal, atributos XML, filhos e relações; visão funcional por campo, aprofundamento de documentos e diagnóstico separado. Lote SQL lista todos os scripts, contagens e bloqueio; geração não habilitada. HTML/CSS/JS locais, sem CDN. Seleção apenas de fixtures verificadas, sem upload arbitrário. A implementação Tkinter UX1–UX3 e seus comandos foram removidos; registros anteriores neste documento são históricos, não instruções atuais. Validar navegador Windows e ergonomia antes de homologar.

## Design system corporativo — DS1

Diretriz vigente: identidade visual sólida, sem gradientes, paleta pastel fria e contraste por texto escuro. Tokens centralizados no CSS: canvas #F4F6F9, superfície #FFFFFF, navegação #E9EDF5, texto #24334B, secundário #52647D, marca #365B80, seleção azul #DFEAF8, verde sálvia #E4EFE6 (sucesso), lavanda #EBE6F7 (tipo de artefato), âmbar #FAEDCE (atenção/bloqueio), rosa #F8E3E5 (erro). Usar fundo sólido, borda discreta, raio 8/12px, escala de espaçamento de 8px como referência, Segoe UI local, hierarquia tipográfica e estados de foco visíveis. Cor nunca é única evidência de estado; badges têm texto. Ações primárias em azul escuro, secundárias claras e destrutivas/erros em rosa apenas quando pertinentes. Não usar vermelho/verde para sinalizar ambientes. Tabelas com cabeçalho fixo, linhas alternadas, scroll local e aprofundamento contextual. Desktop-first, adaptação de largura, sem dependência remota.

Acervo → Versões importadas é transversal aos módulos; filtros por tipo, nome exato e UUID raiz; detalhe da ocorrência com proveniência e acesso à carga. Exibir distintamente o ID estável, a série documental e conteúdo repetido. Nova importação: seletor nativo do navegador com múltiplos arquivos ZIP/SQL, lista e remoção antes da confirmação, transferência real com progresso por arquivo e verificação de integridade. Nesta versão somente bytes correspondentes às fixtures locais são aceitos; não disponibilizar seleção operacional arbitrária. Não anunciar drag-and-drop enquanto não implementado. Aceite visual especializado ainda depende de revisão em navegador Windows; tokens e componentes não equivalem a aprovação estética.


## DS2 — experiência centrada no acervo e em lotes (#11)

Manter central única com Catálogo de Definitions, Revisão SQL e Auditoria geral. No Catálogo, oferecer pesquisa e filtros reutilizáveis por identidade, nome, origem, versão, data e estado; seleção múltipla com contador persistente entre páginas, revisão e remoção de selecionados. Selecionar versões e criar um lote nomeado sem nova importação; salvar filtro separadamente para uso futuro. Mostrar versões distintas do mesmo arquivo e explicar conflitos sem escolher automaticamente. O lote congelado pode ser reutilizado mesmo se o filtro ou acervo mudar. Na Revisão SQL, escolher lote existente ou criar um a partir do acervo, opcionalmente importar novas Definitions pelo mesmo fluxo comum, indicar destino, selecionar scripts e revisar vínculos por Definition e por script. A navegação deve evidenciar arquivos sem correspondência, conflitos e estado de cobertura sem esconder casos indeterminados. Não apresentar histórico de geração no Catálogo.

DS2 combina a revisão funcional com o padrão premium solicitado: hierarquia visual, iconografia local consistente, componentes reutilizáveis, painel de propriedades, formulários, estados vazios e feedback acionável de upload; cores pastéis sólidas e contraste legível. Resolver o upload defeituoso com diagnóstico verificável, transporte local e gate de segurança; não confundir um seletor de arquivos ou simulação com importação homologada. Validação macro no navegador Windows. Não manter componentes órfãos ou fluxos duplicados.

### Incremento DS2-C/D — consulta e seleção de sessão (histórico)

O módulo Catálogo inicia no acervo de versões ZIP processadas, sem dados de correlação/geração; pesquisa literal por nome/raiz, raiz exata, origem, dia civil São Paulo e versão da série. Abrir versão consulta campos por ocorrência e documentos persistidos; não reimporta ZIP. A seleção explícita por ID é preservada em memória da sessão da página entre filtros, paginação e módulos; revisão, remoção e limpeza são disponíveis. Ainda não é lote persistido nem filtro salvo. Histórico de cargas próprias mantém tentativas do fluxo de entrada Catálogo; o acervo inclui importações bem-sucedidas de ambos os módulos. Os estados de falha não são versões inventadas. Aceite visual e demais fluxos DS2 pendentes.

### DS2 — interação de transferência sintética (histórico pré-staging)

Seletor e arrastar/soltar compartilham a mesma lista, validação de extensão e limite; remoção individual, contagem e tamanho total ficam visíveis. A transferência usa progresso em bytes do arquivo e do conjunto, distingue envio de verificação e oferece cancelamento antes da ingestão. A autorização temporária é reiniciada entre tentativas. Não confundir com upload operacional: manifesto sintético obrigatório, staging e proveniência BROWSER_UPLOAD ainda pendentes.

DS2-E/F candidato: filtros nomeados podem ser aplicados novamente; a seleção explícita cria rascunho, que pode ser editado e confirmado. Revisão posterior começa em nova composição derivada, sem modificar a anterior. Revisão SQL permite escolher lote confirmado ou carga combinada; destino explícito e apenas SQL no reuso. Auditoria geral oferece consulta separada dos eventos de filtros/lotes. Validação visual e aceite macro pendentes.

O transporte candidato agora processa os bytes recebidos, mantendo a exigência de manifesto sintético. A consulta de vínculos por bloco mostra versão do lote, raiz fora do lote ou estado indeterminado; nenhum vínculo autoriza geração. O layout utiliza os tokens DS1 com controles de filtro em grade e contador de seleção destacado; revisão visual Windows pendente.

Na central DS2, o histórico de importações de Definitions inclui tentativas em ambos os módulos, sem dados de execução SQL ou registros virtuais de reutilização; falhas, cancelamentos e execuções de ZIP ficam acessíveis. Navegação lateral inclui acesso direto aos lotes, ícones vetoriais locais e diálogos de nome/descrição. Revisão visual Windows obrigatória.


## OP1 — Relatório de análise funcional

Na revisão concluída, apresentar resumo por arquivo e estado, com acesso a relatório final privado de possíveis expressões Skye: nome/ocorrência do script, bloco, linhas de início/fim e do valor, prefixo, origem SQL/default e estado de revisão. Não transformar aviso de expressão em erro; separar ausência legítima de default (ignorado), default vazio (ignorado), estado indeterminado e falha técnica. Aprofundamento paginado com contexto da versão e do lote, sem repetir dados na tela principal. Não mostrar valores privados em logs. Manter design DS2 e central única; identificar modo operacional de análise, ambiente e bloqueio de geração de modo inequívoco. Nenhuma ação de alteração de SQL nesta entrega.


## Análise operacional OP1

Cabeçalho Local · análise e aviso de uso autorizado distinguem a sessão de validação sintética. Launcher INICIAR.cmd abre a mesma central DS2, com catálogo, revisão SQL e auditoria. Sem alterações de fluxo ou nova interface. Geração permanece bloqueada; confirmar experiência local no aceite da #12.


## Correção de resultado de importação

Após carga Catálogo abrir Arquivos e documentos, incluindo falhas e cancelamentos com código, em vez de abrir diretamente Campos (que contém apenas processados). Acesso explícito aos campos e histórico. Indicar arquivo em processamento e tempo decorrido, sem estimativa artificial nem percentual interno de XML não medido. Tentativa rejeitada permanece no histórico, mas não cria versão catalogada.


## OP1-PERF — consulta e falhas acionáveis

Campos da carga ou versão: situação de Default Value, filtro por estado, prévia literal de até 1.000 caracteres e consulta exata paginada em trechos de até 4.096 caracteres. Sem registro de resolução é indeterminado, não ausência comprovada; vazio não equivale a zero, false ou espaços. A estrutura XML oferece acesso direto às propriedades de atributos e ao Default Value. O preflight de legibilidade e mensagens de conexão distinguem falha local de arquivo e comunicação; sem afirmação de MOTW quando não observável. Transferência exibe bytes, tempo e taxa média. Perda de resposta não autoriza repetir automaticamente a carga; conferir histórico. A transferência ainda antecede o processamento: pipeline concorrente e recuperação de transferência parcial não implementados neste incremento.


## OP1 — tipo provável e desempenho observado

Campos por carga e versão exibem Tipo provável ao lado do Default Value original, com indicação de revisão e possível decimal com ponto. Situação do default e Tipo provável são filtros independentes e combináveis (String, Numérico, Função possível, Indeterminado, Não aplicável); aplicar ao escopo integral com paginação, não apenas à página atual. A classificação é derivada dos fragmentos persistidos, sem reimportação/migração. Detalhe informa espaços externos, prefixo, sugestão não aplicada e motivo da revisão. Após nova importação, exibir tempo de preparação/transferência e processamento; detalhes de arquivo recolhidos mostram total, leitura/análise XML, flush, resolução e nós. São métricas da sessão, não histórico persistido; próxima navegação pode descartá-las. Retorno do proprietário de aproximadamente 200 s ainda insatisfatório, sem decomposição de estágios; nenhum ganho adicional de ingestão é alegado neste incremento. Filtro de tipo pode percorrer muitas linhas para encontrar correspondências raras; buffers limitados, sem índice persistido novo.


## OP1 — consulta consolidada de campos

No Catálogo, selecionar de 1 a 32 versões (mesma seleção de sessão existente, inclusive entre páginas), acionar Consultar campos selecionados diretamente ou na revisão da seleção. Não exige criar/salvar lote, importar novamente ou escolher ambiente único. A consulta lista campos de ocorrências explícitas com Definition e Versão ID; versões homônimas são distintas. Filtros Definition / versão (todas ou uma selecionada), Situação do default e Tipo provável são combináveis em todo o escopo, com paginação por ID de nó. Retorno ao acervo e às propriedades preserva contexto da consulta. Seleção transitória não equivale a lote confirmado para SQL.


## OP2-A — diagnóstico da revisão SQL

A partir do Resumo de uma revisão já registrada, Diagnóstico apresenta contagem integral por primeiro motivo estrutural persistido, descrição e próxima ação; detalhar por motivo ou por script (incluindo scripts sem blocos), com paginação e filtro por motivo/script no serviço. O plano de revisão por bloco contém linhas, forma do valor SQL, default registrado e ação conceitual. O detalhe explicita raiz, atributo, brick, pai/contexto e Text-ID, com comparações exatas sobre valores completos no SQLite, não sobre prévias. Quando um atributo único é observável no escopo, apresentar seu default e tipo provável, sem confundir propriedade observada com correspondência completa. Funções, espaços e ambiguidades requerem revisão humana. Mostrar até dez versões do mesmo ambiente com UUID raiz igual e até dez indícios nominais (nome-base igual ou convenção MigrationScript_<nome-base>_..., comparação ASCII case-insensitive), incluindo marca de participação no escopo e ocorrência do UUID atributo. Indícios não confirmam identidade nem alteram lote. Manter dados, nomes e UUIDs privados; retornar apenas contagens/códigos sanitizados. Não exportar SQL, descomentar, preencher ou executar nesta etapa.


## OP2-R2-II — revisão consolidada do lote SQL

O resumo da carga oferece Revisar lote e verificar fontes, que concentra inventário integral por ocorrência na ordem original, disponibilidade apenas cadastral da fonte, contagens de candidatos/ignorados/demais motivos e alertas/classificação, sem inferir elegibilidade. Aprofundamento por script usa o diagnóstico já existente, sem segunda regra de correlação. O cartão de integridade sob demanda foi movido para essa revisão; mantém progresso e cancelamento. Histórico das dez últimas verificações distingue conclusão, divergência, forma limitada, cancelamento, falha e interrupção; links para execuções/auditoria completas. Atualizar inventário e histórico relê dados, não dispara verificação. Sem botão de geração inerte: aviso explícito de bloqueio. Data/hora São Paulo; detalhe de resultado transitório e registros privados. Aceite visual Windows pendente.


## OP2-R2-III — comparação reutilizável

Na revisão do lote, exibir Definitions efetivamente selecionadas, com ordem, ocorrência, carga de importação e snapshot do lote quando confirmado. A ação Comparar com revisão existente lista cargas do mesmo contexto, paginadas, sem upload ou reanálise. Mostrar contagens gerais, escopos comparados, ocorrências ZIP mantidas/removidas/adicionadas e comparação por ocorrência SQL apenas quando conjunto ordenado completo e proveniência forem observados. Não atribuir causalidade a alterações de contagens quando os insumos diferem; não tratar comparação como cadeia de parentesco ou aprovação. Dados somente na sessão privada. Aceite visual local posterior.


## OP2-R3-V — código SQL e pontos de revisão

Na revisão do lote e na lista de scripts, Ver código SQL abre visualizador somente leitura com seletor por ocorrência (mesmos nomes continuam distintos), anterior/próximo arquivo, destaque sintático, numeração física, navegação paginada e salto para linha com destaque. Indicadores por arquivo: blocos Add attribute comentados na origem, ativos na origem, ativos com alerta de revisão humana e marcadores indeterminados. Tabela paginada com número do bloco de visualização, linha inicial/final/do valor, motivos, filtro dos ativos sinalizados e ação Ir à linha; linhas em âmbar identificam alerta. Ausência de alerta não aprova execução. Sem fonte/encoding/lexical suportados, informar indisponibilidade e não inventar contagens. Não duplicar painel de diagnóstico funcional já existente.

Na futura geração (#8), a mesma experiência deverá oferecer original e resultado por ocorrência, resumo total do lote e por script: originalmente comentados, originalmente ativos, blocos efetivamente descomentados nesta operação, originalmente comentados mantidos, e entre os efetivamente descomentados aqueles sujeitos a revisão humana, com motivos, linhas originais e de saída e bloco correspondente. Distinguir explicitamente alerta de revisão e revisão/aprovação efetivamente registrada. Exibir todos os scripts do lote, inclusive os inalterados; nenhuma classificação atual constitui saída gerada. Não implementar comparação de saída antes dos gates.

## OP3-PERFORMANCE

A central mostra ordem, nome local do arquivo selecionado, etapa, arquivos concluídos, segundos decorridos e, quando disponíveis, nós observados no ZIP atual. O nome vem da seleção no navegador e entra por textContent. A sessão envia somente etapa e contagens adicionais. O progresso XML é amostrado nos flushes a intervalos de pelo menos 250 ms dentro de cada membro, além das transições. Cancelamento solicitado permanece visível nas consultas de estado até o resultado. A tentativa corrente pode sofrer rollback. A barra continua baseada em arquivos e os detalhes expandíveis identificam o tempo inclusivo do ZIP.

### Prévia de construção não qualificada

Na revisão do lote, ação explícita "Simular construção do lote"; no visualizador SQL, "Simular construção". Resumo distingue quantidade de scripts com prévia da quantidade total, sem inferir cobertura. Alternar original/resultado simulado na mesma linha, sem exportação ou aprovação. Relatório por bloco/linha, situação, motivo, forma do literal, alertas cumulativos (exclusivamente brancos, início, fim, controle/formato) e origem (default ou SQL mantido). Aviso inequívoco de não qualificação, BLOCKED e INDETERMINATE. Conteúdo privado apresentado como texto, nunca markup. Limites excedidos explícitos, sem classificação a partir de texto truncado.

### OP6 — conferir plano candidato

Na simulação do lote, "Conferir plano candidato" mostra regra e SHA-256 do recorte congelado, contagens por ocorrência de comentados/ativos originais, desconhecidos, simulados, comentados mantidos e simulados com alerta. Se houver fonte ou escopo indisponível, não emitir fingerprint de plano completo. O operador continua navegando às prévias por script. Não chamar alerta de revisão efetuada; nenhum botão de aprovação/exportação operacional. Laboratório sintético é artefato separado da aplicação.

### OP7 — prontidão do plano

Em Conferir plano candidato, painel Condições para geração operacional distingue PASS do inventário de bytes, identidade não confirmada, cobertura indeterminada, aprovação indisponível e publicação bloqueada. Motivos agregados e contagens de default ausente/vazio, valores protegidos, expressões e não resolvidos referem-se aos blocos comentados observados; não inferir cobertura a partir de total de scripts com prévia. Sem botão de aprovação ou publicação antes de qualificação.

### OP8 — requisitos de revisão no plano

Em Conferir plano candidato, card Revisão necessária separa alterações simuladas sem/com alerta, blocos observados mantidos e revisões humanas concluídas (zero). A classificação não é uma decisão de operador. Nenhum botão de aprovação ou geração real é habilitado. No bundle de laboratório, review.json identifica as decisões sintéticas por ocorrência/bloco e o relatório vincula linhas e motivo.

## OP9 — fluxo e evidências

Em Conferir plano candidato, apresentar fluxo de carga a histórico, inclusive quando plano completo estiver indisponível. Separar verificação estática de qualificação; aprovação indisponível e publicação bloqueada. Detalhes E07/E08 e retorno sanitizado ficam recolhidos; acesso a execuções e auditoria reutiliza consultas existentes. O relatório de motivos da simulação não duplica os estados do fluxo. Nenhuma ação autoriza SQL ou grava decisão real.

OP9 refinamento: acesso direto a Conferir plano e qualificação a partir do inventário SQL, sem exigir simulação integral anterior. Mesmo em plano inválido ou falha de integridade esperada, manter evidência observacional acessível e não exibir digest ou PASS. Detalhes sanitizados quebram linhas na largura disponível.

## OP10 — preparação de conferência e qualificação

Evidências de qualificação no inventário SQL e no fluxo mostra recortes bidirecionais, contagens e limites explícitos, com links às consultas existentes. O retorno sanitizado fica recolhido. No plano completo, fila de conferência filtrável por alterações com/sem alerta e mantidos, com salto à linha do valor na prévia. A lista não equivale a decisões ou aprovação; abrir trecho é nova consulta. Sem redesenho global (#14), exportação de SQL ou persistência de decisão.

## OP15 — criação de lote no Catálogo

Caixa Selecionar com rótulo, ação Criar lote de Definitions diretamente no acervo e na revisão da seleção. Orientação indica composição ainda incompatível (quantidade, origem, identidade ou UUID raiz repetido) ou pronta para rascunho. Consulta de campos continua independente. Serviço de lotes mantém validação autoritativa, confirmação explícita e imutabilidade. Após criação confirmada pelo serviço e falha ao consultar detalhe, orientar abertura da revisão já salva em Lotes de Definitions, sem repetir gravação. Não é geração SQL nem UI-V2.

## UI-V2-R1 — ações e orientação contextual

A nomenclatura deve distinguir consulta (Abrir/Consultar), preparação (Escolher/Preparar), execução local (Importar/Analisar/Verificar) e gravação de composição (Criar/Salvar/Confirmar). Não apresentar uma consulta de inventário como verificação executada, uma prévia como geração ou uma revisão como aprovação. Um destaque principal por objetivo da tela, ações secundárias próximas, retorno explícito, rótulos de linha com objeto. Guias contextuais curtos e expansíveis explicam próximo passo, pré-condições e efeito; títulos auxiliares complementam, mas não substituem a orientação visível, mensagens de estado ou rótulos acessíveis. O shell V2 usa exclusivamente ações e estados já implementados, sem reproduzir regras de negócio; preservar origem/destino, seleção, revisão congelada, estados, original e bloqueios. Ver docs/design/ui-v2/README.md.
