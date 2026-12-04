# Onda 1 — Entrega vertical do Catálogo de Definitions

Estado: planejada; não constitui implementação nem homologação.
Base técnica: F3-02.01, commit d71b108c6b0b21766eff1fa1ec2565c8ab6f8474. F3-01 validada em Windows conforme decisions.md.
Alvo exclusivo: Windows 11 / Python 3.13, execução offline e portátil. As decisões permanentes continuam nos documentos canônicos. ChatGPT orquestra e implementa via GitHub, salvo designação explícita de outro executor; main e commits sequenciais.

## Resultado esperado

Uma primeira versão funcional do Catálogo: inicializar diretório privado, parametrizar a carga, selecionar múltiplas Definitions, processar com limites e segurança, persistir conteúdo e proveniência, consultar estruturas, defaults, histórico e comentários, acompanhar resultado da carga e aprofundar erros. SQL ausente é não aplicável. Não executar SQL nem conectar a bancos de origem. Correlation Engine, codec operacional e geração não integram esta entrega.

## Macroblocos

| Macrobloco | Lotes | Escopo | Gate |
|---|---|---|---|
| A — Núcleo operacional | F3-02.02/03 | Abertura SQLite controlada; migrações; configuração, ator efetivo, UTC e apresentação São Paulo; registro de cargas, execuções e auditoria | Base estranha recusada, rollback e proveniência; identidade e caminhos Windows verificados antes de liberar escrita operacional |
| B — Ingestão e leitura | F3-03.01/02 | Seleção em lote, validação por conteúdo, SHA-256 incremental, staging quando aplicável, ZIP seguro e XML com limites; extração de estruturas e propriedades desconhecidas | Arquivos não confiáveis não escapam da área autorizada; DTD/entidades, limites, falhas e originais protegidos |
| C — Semântica e persistência | F3-03.03/04/05/06 | Resolução local de UUID, relações explícitas, defaults diretos, histórico incremental e comentários; snapshots, persistência em lotes e estado por item | Fixtures com referências positivas, vazias, ausentes e ambíguas; falhas sem resultados falsamente completos; histórico independente do estado atual |
| D — Consulta e experiência | F3-05.01/02 | Consultas paginadas, histórico, detalhes, configuração e carga multi-ZIP; interface local desktop-first; prova de viabilidade do servidor e transporte antes da escolha definitiva | Operação local sem internet, sem edição manual de configuração; seleção múltipla segura, falhas explicáveis, progresso real e consulta a resultados persistidos |
| E — Validação da onda | Gate O1 | Revisão integrada, regressão sintética, volume representativo e prova Windows do commit final; instruções de execução local | Critérios abaixo atendidos; limitações explícitas e nenhuma liberação SQL |

Cada macrobloco pode reunir lotes adjacentes em um commit coerente, desde que dependências e critérios sejam preservados. Não acumular mudanças sem revisão nem iniciar executor concorrente.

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
