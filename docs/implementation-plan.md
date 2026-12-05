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
