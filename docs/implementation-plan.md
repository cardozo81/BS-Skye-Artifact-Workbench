# Plano de implementação — ondas e fila de entregas

A fila executável está nas issues do repositório. Este documento define o roadmap e gates; o estado, escopo detalhado e evidências de cada lote ficam na respectiva issue, sem duplicação de status.
Base técnica: F3-02.01, commit d71b108c6b0b21766eff1fa1ec2565c8ab6f8474. F3-01 validada em Windows conforme decisions.md.
Alvo exclusivo: Windows 11 / Python 3.13, execução offline e portátil. As decisões permanentes continuam nos documentos canônicos. ChatGPT orquestra e implementa via GitHub, salvo designação explícita de outro executor; main e commits sequenciais.

## Fila sequencial de implementação

| Onda | Issue | Entrega | Dependência |
|---|---|---|---|
| O1 | [#1](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/1) | F3-02.02/03 — Núcleo operacional, persistência e observabilidade | F3-01 validada; F3-02.01 publicada |
| O1 | [#2](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/2) | F3-03.01/02 — Ingestão segura e extração ZIP/XML | #1 concluída |
| O1 | [#3](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/3) | F3-03.03/04/05/06 — Semântica, snapshots e Catálogo persistido | #2 candidata revisada |
| O1 | [#4](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/4) | F3-05.01/02 — Interface local, configuração e carga múltipla | #3 candidata revisada |
| O1 | [#5](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/5) | Gate O1 — Validação integrada e candidato Catálogo | #4 candidata revisada |
| O2 | [#6](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/6) | F3-04 — SQL Engine e correlação estática limitada | #5 concluída |
| O2 | [#11](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/11) | DS2 — Catálogo unificado, filtros e lotes reutilizáveis, upload e UX premium | #6 concluída; independente da evidência externa |
| O2 | [#12](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/12) | OP1 — Operacionalização local, relatório de análise e distribuição parcial Windows | #6 e #11 concluídas; independente de #7 |
| O2 | [#7](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/7) | F2-P02.02B/03 — Evidências de dialeto, codec e correlação positiva | #6 concluída; #11 antes do fechamento |
| O3 | [#8](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/8) | F3-06 — Revisão, aprovação e Generation Engine controlado | #7 e #12 concluídas |
| O4 | [#9](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/9) | F3-07 — Distribuição portátil Windows | #8 concluída |
| O4 | [#10](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/10) | F4-01 — Validação integrada, segurança e aceite final | #9 concluída |

O1: Catálogo de Definitions, entrega vertical independente. O2: análise estática limitada e gate de evidência SQL. O3: geração controlada, condicionada à resolução de O2-G01 e autorização operacional específica. O4: distribuição portátil e validação integrada. O escopo futuro é condicional, não compromisso de implementação sem evidência.

Uma issue é a unidade de execução, revisão e aceite, não necessariamente um único commit. Selecionar a primeira issue ainda não concluída, confirmar dependências e designar um executor; para #2–#4, iniciar a seguinte somente após publicar e revisar o candidato anterior, mantendo as issues abertas até aceite macro #5, conforme decisions.md. Nas demais dependências, exigir conclusão ou decisão explícita. Não usar palavras de fechamento automático em commits; fechar explicitamente depois dos testes/gates. Se houver bloqueio externo, registrar motivo e manter aberta. Replanejar explicitamente dependências em decisions.md caso uma distribuição parcial independente se torne necessária; não fechar uma issue bloqueada para avançar a fila. Não criar issues duplicadas para subatividades que já façam parte do lote. Documentos técnicos continuam canônicos por assunto.

## Onda 1 — Resultado esperado

Uma primeira versão funcional do Catálogo: inicializar diretório privado, parametrizar a carga, selecionar múltiplas Definitions, processar com limites e segurança, persistir conteúdo e proveniência, consultar estruturas, defaults, histórico e comentários, acompanhar resultado da carga e aprofundar erros. SQL ausente é não aplicável. Não executar SQL nem conectar a bancos de origem. Correlation Engine, codec operacional e geração não integram esta entrega.

## Macroblocos

| Macrobloco | Lotes | Escopo | Gate |
|---|---|---|---|
| A — Núcleo operacional | F3-02.02/03 | Abertura SQLite controlada; migrações; configuração, ator efetivo, UTC e apresentação São Paulo; registro de cargas, execuções e auditoria | Base estranha recusada, rollback e proveniência; identidade e caminhos Windows verificados antes de liberar escrita operacional |
| B — Ingestão e leitura | F3-03.01/02 | Seleção em lote, validação por conteúdo, SHA-256 incremental, staging quando aplicável, ZIP seguro e XML com limites; extração de estruturas e propriedades desconhecidas | Arquivos não confiáveis não escapam da área autorizada; DTD/entidades, limites, falhas e originais protegidos |
| C — Semântica e persistência | F3-03.03/04/05/06 | Resolução local de UUID, relações explícitas, defaults diretos, histórico incremental e comentários; snapshots, persistência em lotes e estado por item | Fixtures com referências positivas, vazias, ausentes e ambíguas; falhas sem resultados falsamente completos; histórico independente do estado atual |
| D — Consulta e experiência | F3-05.01/02 | Consultas paginadas, histórico, detalhes, configuração e carga multi-ZIP; interface local desktop-first; prova de viabilidade do servidor e transporte antes da escolha definitiva | Operação local sem internet, sem edição manual de configuração; seleção múltipla segura, falhas explicáveis, progresso real e consulta a resultados persistidos |
| E — Validação da onda | Gate O1 | Revisão integrada, regressão sintética, volume representativo e prova Windows do commit final; instruções de execução local | Critérios abaixo atendidos; limitações explícitas e nenhuma liberação SQL |

Cada macrobloco da Onda 1 corresponde a uma issue. Pode conter commits sequenciais coerentes, revisados e testados conforme risco; seguir o aceite macro e as dependências da tabela, sem fechar antes de evidência. Não iniciar executor concorrente.

## Decisões e pontos de risco a resolver durante a execução

- A: fixar valores históricos da migração v1 antes de modificar enums (sem alterar seu DDL efetivo); validar SQLite mínimo, conexões dedicadas e configuração de banco. Provar comportamento com junctions/reparse points, caminhos UNC e permissões; não assumir que Path.resolve é defesa completa. Definir estratégia de exclusividade local e de falha fechada. Resolver timezone IANA em Windows offline e identidade efetiva do token, sem depender de USERNAME isoladamente.
- B: separar transporte de ingestão (CLI/local ou navegador); nunca usar nomes recebidos como caminhos de escrita. Validar limites por arquivo, membro, lote, profundidade, nós e expansão real; parâmetros seguros centralizados. Evitar extração ZIP em disco quando desnecessária. Verificar parser contra XML inseguro em encodings suportados. Sem teste com conteúdo corporativo fora da máquina.
- C: esquema incremental conforme persistence.md; delimitar unidade de atomicidade e estados de falha/retomada. Evitar carregar histórico inteiro em memória. Preservar ocorrências, resultados, relações desconhecidas e valores literais; não adivinhar semântica não comprovada. Separar histórico de Editor de auditoria da aplicação.
- D: avaliar Flask/Jinja2/WSGI portátil e browser local (incluindo multipart multi-arquivo, loopback, CSRF, Host, armazenamento temporário, limites e limpeza); só aprovar dependências após prova de viabilidade, licença, segurança e distribuição offline. Alternativa nativa Windows se a abordagem web não cumprir critérios. Não declarar upload homologado pela simples existência de input multiple. Reutilizar validação de domínio e serviços de aplicação; sem lógica de correlação na interface.
- E: manter pacotes/fixtures sintéticos, medir tempo, memória e disco sem inventar metas de desempenho. A amostra real privada pode ser validada exclusivamente pelo proprietário no Windows após gate sintético; não repetir as provas diagnósticas já concluídas.

## Critérios de conclusão

1. Em Windows, inicialização controlada e operação offline, sem administrador, instalação automática ou alteração de PATH; nenhuma escrita fora do local autorizado.
2. Criar carga com origem explícita; selecionar vários ZIPs, revisar, iniciar, acompanhar e consultar por carga. Preservar originais e ocorrências duplicadas, inclusive em ambientes diferentes.
3. Consultar Definitions, atributos e demais estruturas comprovadas, relações, defaults diretos, histórico e comentários. Estados de ausência, ambiguidade, erro e não aplicável distintos. Não tratar dados incompletos como sucesso.
4. Registrar operador, UTC, tempos e resultados, apresentar DD/MM/AAAA HH24:MI:SS em America/Sao_Paulo. Auditoria e detalhes técnicos sob demanda.
5. Reabrir base e consultar resultados persistidos; testar falha de ingestão e integridade de migração; mostrar erro acionável sem expor conteúdo privado.
6. Demonstrar carga múltipla no caminho escolhido, com volume sintético representativo, incluindo membro histórico superior a 200 MiB gerado localmente; registrar métricas e limitações, sem exigir material real para testes de desenvolvimento.
7. Verificar commit, diff, integridade, testes aplicáveis e ausência de dados privados. A versão é candidata à validação funcional do proprietário; não confundir com distribuição final F3-07 ou aceite F4.

## Testes e intervenções

Aplicar development.md: testes focados na alteração e no risco, negativos críticos e regressão integrada única na validação Windows da onda. Prova Windows intermediária somente se necessária para resolver caminho/reparse point, identidade, timezone, runtime/SQLite ou interface local antes da decisão dependente. Não solicitar execução a cada commit; agrupar verificações. Não exigir Linux, não instalar dependências automaticamente e não usar Codex por padrão.

## Passagem O1 → O2

Aceite do candidato sintético registrado em decisions.md. #6 pode avançar em análise estática sem dependência de evidência positiva real, com estados indeterminados explícitos. Bricks/Text-ID sem mapeamento comprovado não validam candidato; #7 mantém gate de evidência. Configuração operacional final, aderência ao acervo autorizado, restrições de volume e revisão de segurança permanecem obrigatórias em #9/#10; aprovação O1 não libera uso de dados reais, geração ou distribuição. Testes O2 consolidados no candidato macro de #6, antes de fechamento; #7 exige evidência externa, não pode ser substituída por testes sintéticos.

## Refinamento transversal de experiência (#7)

Central HTML local única e extensível, acesso independente aos módulos e auditoria geral. Substituir a UI nativa, retirar código e comandos órfãos; manter motores, esquema e gates. Validar regressão, gate-o2 e experiência no navegador em uma entrega macro. Não antecipar #8, #9 ou #10; ausência de evidência externa permanece bloqueio para geração.


## Replanejamento DS2

#11 é a próxima unidade executável, antes do encerramento de #7. A correção de upload e o refinamento estrutural do Catálogo/lotes são independentes do gate semântico externo. #7 permanece aberta para evidências e validação E06; não antecipar #8 nem fechar #7 por aceite de UX ou lote sintético. Entregar #11 em macro integrada, com plano físico revisto, testes de risco, migração e aceite Windows/browser; atualizar documentos e eliminar código substituído. Depois concluir o gate #7 quando houver evidência suficiente. #8 depende de #7 concluída e #11 aceita. Não há execução concorrente.


## Replanejamento OP1 — decisão aprovada pelo proprietário

#7 bloqueada por evidência externa indisponível; hipótese MySQL 8.4 não confirmada. O próximo lote executável é #12, entrega macro independente e sem geração. A fila acima prevalece sobre os registros históricos de ordem. #12 reúne segurança operacional, importação local, relatório funcional e distribuição parcial; os sublotes A–E e critérios detalhados estão na issue. #9 continua responsável pela distribuição do escopo integral e deve reutilizar a entrega parcial, não duplicar infraestrutura. #10 é homologação final, não substituída por OP1. Após #12, retomar #7 quando houver insumos autorizados, sem repetir provas antigas. Não fechar #7/#8 para contornar dependências. A liberação de dados reais para análise requer gate próprio de segurança e aceite explícito; a geração continua proibida. A decisão de escopo de geração segue generation-contract.md e não é parte de OP1.


### OP1 — estratégia de aceite e distribuição

Candidato único de análise em #12, com migração v7 aditiva e transporte operacional interno exercitado pelo gate sintético. Distribuição candidata via runtime embeddable amd64 oficial, pacote reprodutível e validação integrada. O resultado macro não libera automaticamente uso real: após aprovação Windows e visual, habilitar entrada operacional explicitamente e confirmar prova real local autorizada e preservação em atualização de código; somente então fechar #12 no escopo parcial. #7/#8 permanecem abertas.


## Fechamento de OP1

Aceite macro sintético aprovado. Implementar entrada operacional, distribuição parcial versionada e verificação focada de preservação de v7; prova real exclusivamente local após PASS. Não fechar #12 sem aceite específico. #7/#8 continuam abertas, #9/#10 mantêm gates integrais.


## Onda OP2 — correlação acionável e revisão de valor

Base aceita 8f43e91d86ce5136015f3fe77f8b2dfc51ffe90c (27/27 testes focados, consulta multi-Definition aprovada). A prioridade passa a ser a utilidade da revisão SQL. O proprietário reiterou preenchimento do default no bloco correspondente e ajuste exclusivo do comentário. Planejamento em unidades existentes, sem duplicar issues:

| Unidade | Entregável | Gate |
|---|---|---|
| #12 / OP2-A | Diagnóstico acionável da revisão persistida: motivos por bloco/script, escopo, verificação de identidade/brick/Text-ID, sugestões de catálogo, default e tipo provável, proposta conceitual | Aceite Windows focal e consulta real local; não gerar SQL |
| #7 / OP2-B | Resolver causas concretas de não correspondência, validar papéis e codec/dialeto com insumos autorizados, comprovar par positivo real e cobertura no escopo | E01–E09 efetivamente comprovadas; não substituir UUID por nome |
| #8 / OP2-C | Revisão explícita e pacote completo de SQLs revisados, preenchimento exclusivo de literal vazio e remoção de delimitadores autorizados, manifesto e diff binário | #7/#12 concluídas; autorização específica, segurança, atomicidade e testes de representabilidade |
| #9/#10 | Distribuição integral Windows e homologação final | Reutilizar pacote e dados da análise já aceitos |

OP2-A é consulta independente e pode ser entregue enquanto #7 permanece aberta; não equivale a iniciar geração. Investigar a carga já gravada, sem repetir importação de ZIP/SQL. Se versões alternativas forem necessárias, preparar nova revisão com seleção explícita, nunca mudar lote congelado. Reuso de fontes SQL retidas em nova revisão e automação de patches permanecem atividades futuras sujeitas a contrato e testes próprios. Performance: preservar medições e resolver gargalos comprovados, sem repetir volume só por mudança de relatório. Uma entrega Windows focal por unidade, sem testes manuais intermediários por commit.


## OP2-R — próximo lote macro orientado à entrega dos SQLs revisados

Planejamento solicitado pelo proprietário em 05/12/2026. Base de execução: 9d41055a68a077e7c3d21138cc5765baef6b3b41 (OP2-analysis-1). Validação técnica Windows: 35/35 testes focados, integridade, pacote reproduzível, manifesto, isolamento e preservação binária v7 PASS. Aceite funcional específico do diagnóstico ainda pendente. Revisão operacional observada: três Definitions, quatro scripts, 16 blocos com forma recuperada e zero candidatos estruturais; os motivos concretos ainda não foram recebidos. Não confundir reconhecimento estrutural com identidade confirmada. O produto-alvo do macro é um pacote privado completo de SQLs revisados e qualificados para uso no contexto aprovado, sem execução pelo Workbench. A próxima unidade executável começa pela conclusão da análise e reutilização de insumos; a geração só começa após os gates existentes. Não há nova issue duplicada nem mudança de dependências.

### Sequência executável e entregáveis

| Ordem / issue | Lote interno | Entrega e critério de passagem |
|---|---|---|
| 1 / #12 | R1 — Diagnóstico e nova revisão sem upload | Aproveitar a revisão persistida; obter contagem sanitizada dos motivos e checagens por bloco; buscar versões autorizadas do mesmo ambiente, por raiz/atributo e indício nominal separado. Permitir seleção explícita de nova revisão de lote e reaproveitamento dos SQLs binários retidos, com hash/tamanho, ordem, proveniência da ocorrência, contexto e auditoria. Reanalisar somente SQL/correlação; não duplicar ingestão XML, mudar o lote congelado ou reescrever resultados históricos. Fonte legada não retida deve ser identificada e solicitar upload apenas dessa fonte. Relatório comparativo da revisão anterior/nova e aceite da funcionalidade; registrar pendências OP1-PERF e requisitos de #12 sem fechar artificialmente. |
| 2 / #7 | R2 — Correlação efetiva e contrato de destino | Resolver o motivo observado com evidência real autorizada; comparar UUID raiz/atributo únicos, papéis, brick, Text-ID, contexto/revisão, envelope, guard, gerador e estado do valor. Nenhum fallback autorizador por nome, versão mais recente ou similaridade. Distinguir sem default/vazio comprovados (ignorar), não observado/ambíguo (revisar) e candidato. Demonstrar ao menos um par real positivo; comprovar cobertura determinada do escopo aprovado, sem presumir que todo campo catalogado deva ter bloco SQL. Obter E01–E05 e completar E06–E09 conforme sql-evidence-gate.md, incluindo codec e representabilidade. Nenhuma conexão ou execução pelo Workbench. |
| 3 / #8 | R3 — Proposta e aprovação | Depois de #7 e #12 concluídas, apresentar plano de revisão por ocorrência/bloco, linhas, Definition/versão/campo, valor SQL original, default integral, tipo provável, representação comprovada, motivo/estado e alterações previstas. Filtros por script, Definition, decisão e tipo; revisão humana das funções, espaços significativos, formatos ambíguos e exceções. Permitir aprovar ou manter inalterado conforme contrato; registrar justificativa, operador, horário, versão de regra/codec, contexto, hashes, offsets e escopo congelado. Não usar aprovação para suprir identidade ou codec ausentes. Invalidar plano se insumos ou regras mudarem. |
| 4 / #8 | R4 — Geração restrita e verificação | Implementar cópia por ocorrência, patches de bytes estritamente autorizados e não sobrepostos, com validação prévia e posterior. Preencher exclusivamente literal originalmente vazio com default direto não vazio representável; ajustar somente delimitadores externos do comentário autorizado após comprovar valor não vazio. Se já preenchido, não substituir o valor; eventual ativação somente se satisfizer a regra de comentário vigente e aprovação específica. Sem default/vazio comprovados: manter bloco. Preservar guard, gerador, cabeçalho de linha, BOM/encoding, newline e todos os outros bytes; não modificar originais nem SQL ativo. Revalidar identidade/escopo/aprovações/hash e gramática dos trechos alterados, comparar diff binário ao plano. |
| 5 / #8 | R5 — Pacote completo e trilha de auditoria | Um arquivo .sql por ocorrência, inclusive scripts integralmente inalterados, ordem rastreável e nomes sem colisão; manifesto privado original→saída com hashes, contexto, decisões e contagens; relatório separado. Escrita em staging privado com destino novo, sem sobrescrita, publicação somente após verificação do conjunto; falha não disponibiliza pacote final utilizável. Registrar criação, ator Windows, início/fim, duração, estado e código sanitizado; apresentar data/hora São Paulo. Sem autorização/gate ou revisão inconclusiva, não declarar pacote apto ao uso. |
| 6 / #9 | R6 — Distribuição Windows | Reutilizar launcher/runtime embutido, instalação versionada e dados separados; distribuição reproduzível, isolamento, offline, permissões e upgrade/backup conforme risco; pacote expõe apenas capacidades liberadas. |
| 7 / #10 | R7 — Aceite de valor ponta a ponta | Em uma entrega macro, provar caso sintético e caso real autorizado local, revisão, aprovação, saída completa, ao menos uma alteração legítima verificada, inalterados idênticos, diff restrito, origem preservada, auditoria e reabertura. Homologação explícita do proprietário; não executar scripts ou declarar sucesso no SGBD. Validação de desempenho representativa conforme alteração e pendências existentes, sem reimportação/benchmark redundantes. |

### Regras de execução e aceite

- Executor padrão ChatGPT via GitHub, diretamente na main, sequencial, sem branches ou concorrência; declarar SHA base e escopo por issue. Codex excepcional somente com designação explícita. Windows 5.1/3.13.14/SQLite e arquitetura offline já aprovadas.
- Reutilizar parser, catálogo, staging, retenção SQL, lotes e componentes de UI; não criar segundo motor de correlação. Migrações somente aditivas se necessárias para proveniência, plano, aprovações e auditoria, com teste de upgrade/rollback e histórico preservado. Separar duração de reanálise da geração; não repetir ingestão XML para revisar SQL.
- Tipo provável é informação lexical, não tipo físico. Preservar literal e espaços, zero, false e zeros à esquerda; decimal com vírgula só vira ponto após decisão validada; função Skye nunca avaliada/executada, exige revisão humana. NULL não equivale a literal vazio. Codec comprovado deve recusar valores sem representação segura (incluindo risco de rompimento do envelope/literal).
- Gate concentrado na entrega de valor de cada unidade: testes focados de correspondência e proveniência, negativos de escopo/ambiguidade, codec/escaping/charset/limites, funções e whitespace, bytes/offsets/comentário, adulteração e aprovação vencida, atomicidade/recuperação, pacote e atualização. Uma regressão integrada no candidato final, não pedir testes a cada commit. Não repetir volume só por alteração de UI; mensurar pendência OP1-PERF em gate próprio pertinente.
- O usuário já autorizou o planejamento do objetivo funcional, não a geração de um lote específico nem dispensa de gates. #7 depende de evidência técnica efetiva e caso real positivo; #8 depende de #7/#12 fechadas. Se faltarem evidências, concluir o máximo independente de R1/R2, registrar motivo e parar antes de geração operacional. Sem simular sucesso, liberar SQL por flag, entregar meras cópias como scripts corrigidos, ou mudar escopo sem decisão explícita.
- Próximo insumo de menor custo: abrir Diagnóstico na revisão existente e retornar somente contagens por código; se necessário, checagens agregadas. Para E01–E05, obter uma única confirmação técnica autorizada do destino (sem acesso ao banco pelo Workbench), conforme protocolo canônico. Não exigir novo upload do mesmo acervo para coleta, não divulgar nomes, UUIDs, hashes ou conteúdo reais.


### OP2-R2 — avanço independente sem máquina Windows (06/12/2026)

Evidência operacional: 15/15 atributos não observados no índice; 15/15 bricks de tipo esperado e nome encontrado independentemente, também observados em histórico e outras versões da mesma raiz/origem. Nenhuma nova evidência alternativa do atributo ou Text-ID. O proprietário autorizou continuidade de baixo risco e informou indisponibilidade da máquina local. Não iniciar nova rodada diagnóstica equivalente. Antecipar apenas fundamentos de verificação sem efeito operacional: replay de fontes retidas, verificador de mudanças de byte e de completude/ordem de lote. Esses componentes não constroem saída, não modificam SQL, não aprovam mudanças e não abrem #8 operacionalmente. Nenhuma dependência alterada.

Lote de código/testes publicado; validação focal isolada 12/12 PASS fora do Windows, três testes de integração preparados e pendentes. Acumular teste indispensável Windows no próximo candidato funcional; não exigir novo upload ou benchmark de volume por esse incremento. E01–E05/E07–E09 e aceite restante #12 continuam bloqueios; em particular o caso real positivo não pode ser substituído por recibos de integridade ou fixtures. R3–R5 operacionais continuam bloqueados, R6–R7 não iniciados.


### OP2-R2-I — integração funcional de integridade

Incremento independente de #12: integrar replay de fontes retidas na central existente como ação sob demanda, com progresso, cancelamento e resultado por ocorrência, sem nova busca por identidade de atributo ou alteração de schema. Não promover replay a autorização ou cobertura; #7 e #8 continuam com os gates anteriores. Consolidar o teste Windows em entrega macro de análise, evitando nova ingestão/benchmark. Não iniciar geração ou alterar contrato de identidade sem evidência nova.


### OP2-R2-II — revisão integral e rastreabilidade de fontes

Lote macro independente de #12: consolidar inventário integral por ocorrência, acesso ao diagnóstico existente, verificação de fontes e histórico operacional (execuções/auditoria v7). Não persistir resultados detalhados ou criar plano aprovável; não mudar contrato de identidade, codec, schema ou autorização. Reaproveitar procedimento Windows e CI sintética; não exigir teste local até entrega macro indispensável. #7/#8 permanecem bloqueadas, sem novas buscas equivalentes. Gate remoto de host elevado não equivale ao Windows de referência.


### OP2-R2-III — proveniência e comparação reutilizável

Incremento final independente de #12 nesta frente: reforçar metadados de proveniência de SQL retido, explicitar escopo real das Definitions, comparar revisões existentes por ocorrência sem reanálise, distinguir contagens gerais de comparação controlada. Sem avançar para aprovação/geração, sem schema novo ou buscas de UUID adicionais. Incluir correlação/lotes nos testes focados. Gate externo #7 e aceite local #12 continuam indispensáveis; não expandir escopo periférico indefinidamente.


### OP2-R3-V — visualização SQL por ocorrência

Solicitação explícita após gate técnico Windows 92/92 PASS: visualizador de SQL original com highlight, contagens de blocos comentados e ativos, alertas de revisão dos ativos e linhas. Entregar em #12 sobre fonte retida e lexer compartilhado, sem persistência adicional ou mudança da correlação. A futura apresentação original/saída e contagens de blocos efetivamente descomentados e revisões humanas vinculadas à operação integram #8, dependente dos gates já registrados. Aceite visual focal, sem duplicar diagnósticos de identidade ou volume.


### OP2-FINAL — encerramento da entrega parcial

Aceite declarado do visualizador no candidato 4e0544d6ae4b9e826e5856a641a27e413cc556f9. Não abrir novas ondas periféricas. A pendência efetiva de #12 é o gate OP1-PERF: comparação com baseline histórica, escala 43 ocorrências e prova MOTW de navegador, conforme procedimento restante em development.md. Sem nova ingestão real, regressão já aprovada, atualização de runtime ou pacote. Avaliar medições e resultado manual, fechar #12 somente se aceitos. #7 pode receber insumos externos em paralelo à prova sintética, mas continua gate independente. Não iniciar #8 até ambas concluídas. Planejar a entrega de #8 como macro única de codec comprovado, plano congelado, revisão/autorização, transformação restrita, verificação byte a byte, publicação atômica, manifesto/auditoria e visualização original/resultado; implementação permanece bloqueada.

### OP3-FINAL — aceite e fila remanescente

#12 aceita em 06/12/2026 após desempenho e MOTW, conforme decisions.md e development.md. Baseline operacional de código `d3465328b9af9ea409a22d1c60220401692b645c`. Próxima dependência funcional obrigatória: #7, com insumos externos ainda indisponíveis; não iniciar #8, #9 ou #10 enquanto suas dependências não forem satisfeitas. Manutenção independente da distribuição parcial pode ser explicitamente delimitada sem reabrir o escopo homologado ou considerar a distribuição integral concluída.

### OP4-PARTIAL — manutenção independente da distribuição de análise (#13)

Após #12 concluída, lote de baixo risco explicitamente delimitado: recuperar e verificar os bytes homologados do pacote de análise e os procedimentos Git fixados, sem alterar o runtime, schema ou a versão de aplicação aceita. Registro, utilitário independente, testes focados e manual de recuperação. #13 requer revisão dos blobs, teste sintético e validação focal Windows/ZIP real aceito; não é #9 antecipada nem liberação da #8. Sem nova onda periférica após este lote sem benefício e decisão explícitos. #7 continua dependente de evidência externa e não pode ser fechada por trabalho sintético.

### ONDA CONSTRUCTION-PREVIEW — replanejamento autorizado em 07/12/2026

Após #12/#13 homologadas, desenvolver em lote #7 e fundamentos estáticos de #8 sem aguardar metadados indisponíveis do fornecedor: codec candidato MySQL 8.x, espaços significativos, prévia original/resultante por script, resumo do inventário, replay, verificação de bytes e CI focal. Separar prova estática e qualificação operacional; #7 permanece aberta para E07/E08 e validação da forma/codec aplicável. Não iniciar exportação SQL operacional, aprovação persistida ou distribuição integral até os respectivos gates. Concentrar validação humana crítica em novo par real autorizado e cobertura; não exigir acesso ao SGBD nem repetir provas OP3/OP4-PARTIAL. #8 completa motor/autorizações/pacote em macro coerente, #9 distribui integralmente, #10 homologa.

### OP6 — implementação sintética de #8 (07/12/2026)

OP5: proprietário reportou hash e extração PASS, baseline preservada; sem homologação funcional. Executar lote macro independente de novos arquivos reais: congelar plano candidato de revisão, relatório de alterações e prova de aprovação/geração/manifesto/auditoria/publicação sintéticos, testes de adulteração e falha, distribuição portátil parcial. Não repetir OP3/OP4 ou exigir teste humano intermediário. #7 E07/E08 permanecem pendentes; #8 pode avançar sinteticamente mas não fechar; publicação e autorização operacionais ficam indisponíveis até prova real e integração segura. #9/#10 permanecem gates finais, não confundir candidato de análise com entrega integral.

### OP7 — continuidade de #8 sem intervenções intermediárias

Implementar journal de publicação privada, persistência de decisão e revalidação/recovery, painel de prontidão, teste integrado de estado no Windows e candidato de análise. Prova de DACL/lock/owner no Windows não elevado permanece gate focal crítico se a CI elevada recusar o host; registrar separadamente. A aprovação e publicação são provadas com dados artificiais, nunca expostas operacionalmente. Manter schema v7 e baseline OP3. E07/E08 são o limite de autorização real: não encerrar #7/#8 nem chamar distribuição parcial de #9 concluída. Não pedir reexecução manual de pacote já verificado para provar incremento sintético.

### OP8 — consolidação de revisão, bundle e histórico

Aceite OP7-R3 recebido. Implementar lote de alto valor independente de evidência real: núcleo de bundle reutilizável, revisão sintética completa e digest específico, manifesto e relatório por bloco, reconciliação entre journal e histórico v7 com reabertura e recibo idempotente, painel de requisitos de revisão e candidato portátil de análise. Nenhuma validação humana intermediária ou alteração do mecanismo de publicação Windows aceito. E07/E08 permanecem gate da geração real, não da implementação sintética. #7/#8 abertas e #9/#10 pendentes. Não inventar aprovação humana a partir de fixtures nem declarar distribuição integral.

OP8 — complemento de distribuição parcial autorizado: fixar registro e preparar versão de código a partir do candidato CI já publicado. Validar consumo de ZIP interno/externo, manifesto, inventário, hashes extraídos e no-overwrite; verificar runtime no caminho novo. Não reabrir #13 nem fechar #9; não modificar versão aceita ou acervo. Nenhum aceite manual intermediário. Após consolidar este lote, a dependência material para qualificar a geração permanece E07/E08, não a instalação ou repetição de testes sintéticos.

## OP9 — integração operacional somente leitura

Base revalidada d8138d2f484205f138c7b11e7202785c99eff152. Executor único ChatGPT, main. Matriz de lacunas e passagem:

| Frente | Existente na base | Entrega OP9 inicial / limite |
|---|---|---|
| A/B | Carga, correlação, revisão e plano em runtime; aprovação, bundle, publicação e reconciliação apenas em laboratório | Projeção única de etapas no plano, inclusive indisponibilidade; nenhum caminho de aprovação/exportação real |
| C | Prévia paginada original/resultado e relatório por ocorrência | Fluxo com estados separados, evidências sob demanda, acesso ao histórico existente |
| D | SQLite v7, execuções/auditoria; journal separado aceito em OP7-R3 | Consultar contagens no mesmo snapshot e reutilizar telas; sem DDL ou gravação de aprovação/geração |
| E | Diagnósticos de identidade prévios, gate E07/E08 | Retorno sanitizado de observações persistidas e replay, critérios ainda não provados; sem reingestão |
| F/G | OP8 parcial reproduzível e staging versionado | Novo candidato de análise, testes focados e integridade; não é distribuição integral ou aceite final |

#7: falta caso real autorizado coerente e cobertura determinada/completa. #8: falta qualificação e integração/autorização específica de geração real; núcleo sintético não basta. #9: falta pacote do escopo integral e verificação de atualização no escopo liberado. #10: falta aceite integrado do escopo final. Não fechar por CI. Preservar OP3 e publicação OP7-R3; não repetir teste humano enquanto mecanismos homologados estiverem inalterados.

## OP10 — preparação da homologação (#7/#8/#9/#10)

Base 39be89384eb501c7db2b959eb6ba27ca6a614631. Sequência: (1) dossiê delimitado de observações SQL→Definition e Definition→SQL independente do replay; (2) fila local de conferência por bloco derivada do plano candidato, com acesso direto à prévia; (3) candidato de análise reproduzível, consumo versionado e procedimento de aceite parcial agrupado. Testes focais de limites, reconciliação de contagens, escopo, ausência de escrita e não promoção. Sem novos diagnósticos de acervo, sem alteração da publicação ou do schema. A validação real E07/E08 permanece dependência crítica para integrar autoridade de aprovação, geração real e distribuição integral; nenhuma issue encerrada por CI. A interface futura #14 não é antecipada.

## OP11-H — entrega formal para homologação parcial

Base 6aed881f7a09acc6a6acc87d8a38e6892e502830. Após OP11 BLOCKED_EXTERNAL_EVIDENCE, entregar o candidato OP10 existente sem reconstrução: `docs/homologation-op10.md` é o roteiro único, `scripts/handoff-op10.py` apenas encadeia o staging fixado e, por opção explícita, entrada de análise em workspace novo. Testar exclusivamente a nova orquestração, sem regressão/build redundantes. Uma sessão local pode concentrar aceite parcial e coleta E07/E08 quando houver evidência autorizada; jamais inferir qualificação por checklist, saída de processo ou recorte observacional. Após E07/E08 efetivamente resolvidos, integrar aprovação específica e geração real (#8), distribuição integral (#9), homologação final (#10). Sem antecipar #14.

## OP15 — pendência focal de homologação (#15)

Base af7f4b69dacb722ce8cd89160f452ac0d557bd73. Executor único ChatGPT. Ação direta Criar lote de Definitions no Catálogo, estado explícito da seleção e recuperação orientada de rascunho persistido quando detalhe falha. Validar JS e serviço de lotes, build candidato versionado; preservar pins anteriores. Aceite focal no mesmo acervo autorizado, sem reimportar. Não declarar causa raiz do relato sem evidência; #15 permanece aberta até verificação. #14 somente após gate de maturidade.

## Passagem pós-OP15 — análise funcional aceita (07/12/2026)

Base de consolidação `225cdd6faa42d78ea65a00fd3461c665d0302916`, executor único ChatGPT. Proprietário confirmou criação de lote e demais itens OP10; CI de aplicação e consumo success, instalação reportada PASS. Consolidar entrega existente sem novo runtime, testes ou mudança de dados. #15 pode encerrar pelo aceite focal, sem atribuir causa raiz não observada. A sequência integral permanece #7 (E07/E08) → #8 (integração/autorização real) → #9 (distribuição integral) → #10 (aceite final). #14 é alternativa de evolução independente somente mediante decisão explícita do proprietário de ativar em escopo de análise, replanejamento e gate de maturidade conforme a própria issue. Não iniciar diagnóstico executável, protótipo ou mudança de código enquanto bloqueada. Preservar OP3 e OP15, schema v7, contratos e geração BLOCKED. Evidência de maturidade favorável: aceite funcional parcial, pacote versionado, provas técnicas anteriores e publicação isolada sintética; ainda não comprova estabilidade de todos os contratos UI, equivalência/performance de UI-V2 nem disponibilidade da referência TFI. Não criar ondas de diagnóstico repetitivo para substituir decisões ou evidências externas.

## UI-V2 — onda independente ativada (#14)

Autorização explícita 07/12/2026, exclusivamente análise aceita OP15, base documental `d4846743ee21eeb59654e3a5fd7242560ffc8990`, executor único ChatGPT. [UX-01/02: arquitetura de experiência, matriz e protótipo](design/ui-v2/README.md), com referência TFI efetivamente consultada. Entrega conceitual separada do runtime, sem novas operações, backend ou dados. Agrupar UX-03/04 em candidato funcional opt-in após avaliação consolidada e passagem de maturidade: inventário granular, ativos próprios, reaproveitamento de serviços/contratos, eventual registro aditivo mínimo, equivalência, segurança, performance e distribuição verificadas. UX-05: homologação consolidada Windows, não substituir legado nem pins anteriores. Sem alteração de schema, geração ou fechamento de #7–#10. #14 permanece aberta até aceite final; não confundir protótipo com runtime. Ver decisões e critérios da issue.

### UX-03/04 — candidato funcional após aceite conceitual

Proprietário aprovou protótipo em 07/12/2026. Base e22b27372f9a3979c8544b16691fab35943658ae. Reutilizar cliente OP15 intacto e contratos oficiais; shell e ativos independentes, seleção aditiva de assets e --ui v2, launcher opcional separado. Build Windows reproduzível e staging versionado, CI focal, sem novos motores, mudanças de domínio, schema ou gates. Manter OP15 e legado como padrão, nenhuma geração. Após CI, fixar candidato e executar aceite consolidado de UI-V2 (UX-05), incluindo visual, equivalência e performance de apresentação. #14 aberta até homologação.

### UI-V2 — passagem técnica para avaliação final

CI 47874046353 SUCCESS, artefato 16083793774, aplicação `38ad13caaf597ad63f10e81a139182fd31003225`, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `5df57028e5506cd17d31bd68f90b2978e591949ae6415c4fb98aaaf185d5b978`, 104 arquivos verificados. Python 3 testes PASS e JS 4 testes PASS. Runtime oficial isolado, build reproduzível, staging sem sobrescrita, workspace não aberto. Comparação exata com o pacote OP15 historicamente aceito: index.html, style.css e app.js PASS byte a byte. A primeira execução dedicada falhou na comparação com blob Git textual; a nova verificação preserva bytes distribuídos e não altera runtime. O pacote fixado é candidato para homologação de interface, não aceite final. Artefato CI não expirado em 07/12/2026, expiração prevista 06/01/2027. A convocação final limita-se à interface, coexistência, equivalência visual/funcional e desempenho de apresentação, segundo [roteiro único](design/ui-v2/homologation.md). Não instalar sobre OP15; não tratar sucesso de CI como homologação. #14 aberta até aceite explícito.

### UX-V2-R1 — refinamento focal após aceite declarado

Proprietário aceitou candidato UI-V2 instalado e solicitou revisão de botões, fluidez e hints/helpers. Base 2910652dde4e130f03e07e9cc617e7261c772e53. Melhorias exclusivamente na camada V2: destinação e hierarquia, rótulos de ações, agrupamento por objetivo, guia contextual expansível e associação com feedback original. Não reabrir o aceite dos motores OP15, schema, segurança ou gates; manter pacote anterior fixado. CI de apresentação e distribuição; avaliação focal do delta em Windows. #14 aberta até consolidar a entrega solicitada.

CI 47877469062 SUCCESS; aplicação `3cf97b2aa32f0661d4ef659bc53a0751b6fab367`, artefato 16084918514, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `6f8166642d4ce2632e69265db8cec6b78014509a40800efc767a34d9229287fa`, 104 arquivos. 3 testes Python + 7 JS PASS (4 de shell V2 incluindo os novos casos, 3 de lote OP15); build reproduzível, isolamento, staging, no-overwrite e igualdade exata dos 3 ativos legados com o OP15 PASS. Workspace não aberto. Sem teste de renderização real ou medição comparativa de apresentação nesta onda. Pin R1 separado, seletor `uiv2r1`; próxima ação é avaliação focal dos rótulos, disposição e guias, sem reabrir o aceite declarado da aplicação anterior. #14 aberta até consolidar o refinamento.

### UI-V2-R1 — aceite focal recebido

Instalação R1 íntegra e aceite focal declarado em 07/12/2026. [Evidência e limitações](design/ui-v2/homologation.md#7-consolidação-do-aceite-focal-r1--07122026). Não repetir instalação, ingestão ou regressão de motor. Restam apenas evidências específicas de encerramento #14, sem presumir métricas, resoluções ou acessibilidade. A sequência integral permanece #7 → #8 → #9 → #10, condicionada a E07/E08; não iniciar nova onda periférica para substituir evidência externa.

### OP16 — teste humano corporativo (07/12/2026)

Base `4fad4b7c8da1fbb58cee3e8dae5db81294a6b57c`, executor ChatGPT, main. Relato do proprietário: R1 abriu aparentemente sem erros na estação corporativa, zero alterações observadas sem confirmação de default. Distinguir prévia incompleta e zero/alterações observadas com/sem pendências. Entregar candidato portátil de análise com diagnóstico sanitizado e laboratório separado, fixtures fixas, original/resultado, aprovação explícita da revisão sintética, publicação Windows e ZIP completo, inclusive caso zero alterações. Nenhum dado operacional no laboratório; nenhum fechamento de #7–#10; exportação real exige E07/E08 e integração da autoridade. Preservar R1 e acervo.

OP16 candidato fixado: aplicação `0fc8c47cb9a0066033b419141c2f220d7e291ab4`, CI 47917124717 SUCCESS, artefato 16104341256, ZIP `OP16-HUMAN-TEST-candidate.zip`, SHA-256 `26c12dcf5a50dca95282005e0415f7cbdfb1dbf0df9fa0007a4b4bfc3213c0ab`, 107 arquivos mais manifesto. Roteiro humano único no README; usar seletor op16, não reimportar revisão corporativa existente. Teste sintético misto e zero, mais retorno sanitizado do plano real. Não confundir a prova do laboratório com entrega integral. #7/#8 continuam abertas por evidência semântica/cobertura e integração de autoridade real; #9/#10 condicionadas.

## OP17 — conferência integral controlada em memória (07/12/2026)

O proprietário autorizou a integração independente até o teste humano com dados reais, mantendo E07/E08. O fluxo principal de análise local UI-V2 passa a permitir declaração explícita de conferência de todos os scripts e blocos observados de um plano candidato completo, sem entrada manual de hash. O worker exclusivo reconstitui o plano e rejeita digest obsoleto, seleção incompleta ou divergência de bytes. Reutiliza a composição e verificação do bundle em protocolo distinto `BS_SKYE_CONTROLLED_MEMORY_CHECK_ONLY`: ZIP integral transitório em memória, incluindo scripts preservados; a função devolve somente estados e contagens. Nenhum arquivo de saída, URL, caminho, aprovação operacional ou publicação; a autoridade sintética não é aceita. Auditoria v7 registra execução, operador, horário, duração, erro e resultado da conferência; não persiste digest, decisões ou aprovação. A declaração humana não prova que a inspeção ocorreu nem qualifica E07/E08. Zero alterações verificadas por bytes não prova cobertura. Sem migração, conexão ou execução de SQL. O modo não cria uma nova via de exportação. Em revisão inconclusiva, manter as pendências; resultado de integridade não equivale a autorização. O gate externo para saída SQL real, publicação privada e autorização por operação permanece obrigatório.

OP17 candidato fixado (07/12/2026): aplicação `7b336ea0cfc170321e346a9068252747dcc1bf30`, CI 47924371525 SUCCESS, artefato 16107825612, ZIP interno `OP17-CONTROLLED-REVIEW-candidate.zip`, SHA-256 `5135e8f76ea0246379499ef1bbec78898e2e56627a0e030c957ccdfff397d2aa`, 105 arquivos mais manifesto. 35 testes Python e 6 JS PASS; build reproduzível, integridade e importação isolada PASS; UI-V2 CI 47924371558 SUCCESS. Seletor op17 separado, preservar OP16/R1. A homologação real se limita à conferência na aplicação e retorno sanitizado; CI não prova revisão humana, E07/E08 nem autorização de geração. Sem fechamento de #7–#10. Ver README. Verificação complementar de consumo em workflow próprio.

### Passagem pós-OP17 — instalação e apresentação aceitas

Base e868687511c6b26939f781f58c93966e1341ad5e, executor único ChatGPT. Instalação local e inicialização declaradas; avaliação visual positiva, CI complementar SUCCESS. Consolidar sem código ou novo pacote. Usar OP17 fixado como candidato para a sessão focal de dados reais. Próximo gate #7: selecionar novo par autorizado de mesma revisão/contexto com evidência positiva E07, ou obter evidência semântica autorizada de linhagem que viabilize esse par; demonstrar E08 no escopo aprovado. Na mesma sessão, abrir Conferir plano e qualificação e retornar Resultado sanitizado para suporte e, se disponível e efetivamente executada após inspeção, Resultado sanitizado da conferência. O retorno de bytes é independente da qualificação semântica. Não forçar plano incompleto, não repetir o acervo anterior sem hipótese nova, não enviar dados privados. Não há resultado real reportado nesta passagem; ausência de resultado não equivale a falha. Após evidência suficiente, revisar #7 e integrar autorização específica e publicação real (#8), então distribuição integral (#9) e aceite integrado (#10). Não fechar issues por instalação ou aceite visual. Nenhum novo teste humano de laboratório.

## OP18 — distribuição parcial e reutilização verificadas (07/12/2026)

Autorização de continuidade das recomendações de baixo/moderado risco; base 067b9645d2991554cf773b258917704f80b2633a, executor ChatGPT, main. Antecipar somente a preparação/transporte de código de análise (#9), motivada por erros de seleção do ZIP OP17 e procedimento manual de conferência de cópia. Reusar o pin e o candidato OP17 inalterados; não reconstruir runtime. Entregar descoberta delimitada por nome e digest, instalação nova sem overwrite ou conferência exata de existente contra bytes fixados, recibo com digest do manifesto e verificador PowerShell 5.1 independente de Python/Git para cópia. A confiança do fingerprint deve vir da origem validada por canal independente; não é assinatura. Sem acesso a workspace, lançamento, reparo, ACL/MOTW ou geração. Testes focais de integridade e CI Windows com OP17 fixado. #9 integral continua dependente de #7/#8; nenhuma issue encerra por este lote. Não substitui E07/E08; geração BLOCKED. Ver README OP18.

## OP19 — preparação focal da qualificação real (07/12/2026)

Base 06a970bcddae0b253b36b393bf593595ee782961, executor ChatGPT, main; continuidade autorizada. OP18 CI 47947790133 SUCCESS, instalação existente reportada PASS. Corrigir lacuna concreta: cada motivo histórico é confrontado com o correlator atual, incluindo duplicidade estrutural como no serviço de ingestão. Divergência REVIEW_RECORD_DIVERGENCE preserva o bloco, impede promoção de histórico e classificação falsa de ausência legítima. Não reescrever histórico. Replay limitado sem blocos reconhecidos preserva bytes e é contado separadamente, não equivale a ausência funcional. Regra OP19_STATIC_V3; não reutilizar digest anterior. UI-V2 indica o primeiro candidato estrutural efetivamente simulado, com navegação para detalhe e original; alvo local separado de resumo sanitizado, sem novos reads na projeção, promoção ou armazenamento de evidência. Se nenhum candidato, não repetir diagnóstico equivalente nem concluir ausência. E07/E08 exigem evidência externa autorizada e cobertura independente. Nenhuma mudança de correlator persistido, schema, aprovação, publicação ou segurança de workspace; geração BLOCKED. Testes seletivos de replay, plano/bundle, conferência controlada e apresentação. Novo pacote somente após CI e pin. #7–#10 continuam abertas.

### OP19 — candidato fixado (08/12/2026)

Aplicação 09c42c8e7e755e2c3738bdd587b29a94f0f688f2, CI 47967543689 SUCCESS, 33 testes Python e 7 JS, build reproduzível, integridade e importação isolada PASS; CIs complementares 47967543677, 47967543724 e 47967543812 SUCCESS. Artefato 16126072306, ZIP interno OP19-QUALIFICATION-PREP-candidate.zip, SHA-256 6c1f0e0667cdacc16505af30ff0bab3e93717ecaad0d58848e4ddc52c7b2a1fc, 105 arquivos mais manifesto; retenção até 07/01/2027. Pin releases/op19-qualification-preparation-candidate.json e seletor op19, preservando OP17. CI de consumo separada. Não constitui aceite real ou liberação de geração. Sem necessidade de reinstalação intermediária, preserve OP17 até novo candidato consolidado.

## OP20 — integridade do pacote e conferência transitória (08/12/2026)

Base ea21b1c27c81f6b082ed9f3b08bcf7d8ffe18a23, executor ChatGPT, main. Antecipar escopo independente da #8. O verificador recompõe inventário, manifesto, relatório, avisos e metadados canônicos a partir do plano congelado e decisões exatas, além da verificação binária existente; recusa adulteração mesmo quando hashes de metadados são recalculados. A conferência controlada vincula ator, instante e bytes canônicos de auditoria fornecidos pelo servidor, não pelo cliente; o protocolo sintético mantém compatibilidade e, sem contexto independente, só prova autoconsistência desse envelope. Recomposição usa o mesmo kernel, não é implementação independente da semântica. Erros de formato são recusados com código fixo. A UI-V2 conserva somente marcações transitórias do mesmo plano/carga durante navegação, nunca a declaração final; troca de plano, falha ou conclusão limpa as marcações. Sem persistir aprovação, migrar schema, acessar workspace de terceiros ou criar via de publicação. A conferência continua em memória; E07/E08 externos, aprovação operacional e geração permanecem bloqueados. Testes focais de adulteração, contexto, revisão, reconciliação sintética e UI. Novo candidato somente após CI/pin; não repetir ensaios humanos sintéticos. #7–#10 abertas.


## OP21-RC1 — execução acumulada

Conforme decisão OP21-RC1, #7 permanece gate externo e #8/#9/#10/#14 podem avançar em componentes independentes sem fechamento. Um único pacote de análise/revisão acumulado, condicionado a CI, pin e instalação verificada. A sequência de aceite integral não mudou: #7 → #8 → #9 → #10; #14 critérios próprios. Matriz e roteiro de aceite em [homologation-op21-rc1.md](homologation-op21-rc1.md). Não exigir novos ensaios humanos sintéticos nem instalar OP20 intermediariamente.


## OP22 — núcleo condicional de #8

Reutilizar journal OP7, plano OP21-RC1 e verificação canônica de bundle; separar intenção de aprovação de conferência. Implementar e testar caminho interno condicional sem habilitar geração real. Próximo gate: comprovar E07/E08 e definir/verificar adaptador de autoridade independente; integrar resolução de journal e auditoria na sessão operacional, aprovação e geração por operação, recuperação e controles Windows não elevados. Só então fixar candidato integral para homologação humana. Não emitir candidato de análise novo apenas para este núcleo.


## OP23 — decisão de continuidade

E07/E08 aprovados expressamente pelo proprietário em 08/12/2026, conforme decisions.md. Não repetir solicitação de aprovação administrativa. Avançar integração operacional #8 (autoridade local, aprovação por operação, journal, auditoria, UI, recuperação) e preparar distribuição/aceite #9/#10. A verificação técnica das evidências permanece independente; não marcar PASS sem comprovação nem habilitar exportação por flag. Esta passagem é documental, não modifica o runtime nem exige nova instalação.


## OP23-RC — macro-onda final

Integrar autoridade local por dossiê independente, pré-condições, aprovação e geração separadas, journal privado e recuperação, auditoria v7, UI-V2 e distribuição verificada. Roteiro único em homologation-op23-final.md. Aprovado administrativamente E07/E08; o runtime exige evidência positiva e cobertura concretas por operação, sem repetição de aprovação administrativa. Candidato integral condicionado a CI/pin e prova humana final, não afirmar homologação de produção antes disso.

### OP23-FINAL — candidato fixado

CI 48057730797 SUCCESS, aplicação ae4ccfede94660754b72abd03d582bd91901d399, artefato 16166680983; ZIP interno SHA-256 4d4f5af20d867679ecb9cdf73a64e92d2084fba197afab766dd726e694571202. 140 testes Python PASS, 14 skips por host elevado, 9 JS PASS; 111 arquivos mais manifesto. Pin op23final e consumo separado. A falha inicial de regressão de bytes legados foi corrigida preservando app.js e isolando transporte na UI-V2. Roteiro humano único em homologation-op23-final.md: comprovar evidências técnicas, aprovação específica, publicação, integridade e recuperação Windows não elevada. Nenhum novo aceite administrativo E07/E08. Issues #7–#10/#14 abertas até seus critérios reais.

### OP23-FINAL-R1 — candidato fixado

CI 48060206145 SUCCESS, aplicação f2f3462396b9949a3af666619777587d6f3a4d72, artefato 16167251900, 143 Python PASS, 14 skips, 11 JS PASS, build reproduzível e integridade PASS. Pin op23finalr1, consumo separado. Preservar versão anterior e dados privados; homologar na estação corporativa com novos insumos autorizados coerentes, sem execução SQL. #7/#8/#9/#10/#14 seguem abertas.

### OP23-FINAL-R2 — compatibilidade de History

Base e8eab85c6a4840e1bfc9cf5aa9ffd7a1fb952ffc. Incidente de homologação corporativa XML_TOKEN_LIMIT: evento start de documento History acima do orçamento anterior, sem dados reais recebidos. Ajuste estritamente limitado ao orçamento histórico 4 Mi caracteres; manter segurança, acervo, schema e regras SQL. Regressão focal de ingestão/persistência, geração e distribuição. Após aceite do pacote, retomar no mesmo workspace com nova tentativa somente do ZIP que falhou; se a revisão SQL depende dele, criar nova revisão completa com insumos coerentes. Preservar histórico e instalações anteriores.

### OP23-FINAL-R2 — candidato fixado para teste final

Proprietário autorizou teste final em ambiente corporativo. CI 48065562510 SUCCESS, aplicação 1783e8f6e5a5d95b3aa4a833a984d53e16333476, artefato 16170456130, 167 Python PASS, 14 skips, 11 JS PASS, build reproduzível e integridade PASS; CIs complementares 48065562540, 48065562527 e 48065562359 SUCCESS. Primeira CI falhou em fixture de catálogo incompleta, corrigida sem relaxar runtime. Pin op23finalr2, consumo separado. Preservar dados/instalações e confirmar importação real, geração condicionada e recuperação em host não elevado. #7/#8/#9/#10/#14 seguem abertas até aceite efetivo.
