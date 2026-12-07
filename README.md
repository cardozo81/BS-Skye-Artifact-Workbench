# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Central HTML local única, com módulos independentes e auditoria transversal sobre um núcleo compartilhado.

## Estado atual

**OP15 — versão de análise funcional aceita pelo proprietário em 07/12/2026:** `OP15-CATALOG-LOT-candidate`, aplicação `9ef33339fd6fb22f32cecde0799ac225a74b0ce1`. Criação de lote de Definitions confirmada; demais itens OP10 previamente aprovados. Instalação Windows reportada PASS, 97 arquivos, no-overwrite PASS; geração BLOCKED. [Pacote fixado OP15](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47844226087/artifacts/16070358122), [registro de integridade](releases/op15-analysis-candidate.json), [manual de utilização](docs/operational-analysis.md#op15--utilização-da-versão-de-análise-aceita-07122026) e [aceite parcial](docs/homologation-op10.md). Não reinstalar se já instalado; preservar OP3. Não equivale a aceite integral ou liberação de geração.

**OP3-PERFORMANCE-candidate** (`d3465328b9af9ea409a22d1c60220401692b645c`) é a baseline aceita de análise local Windows: schema v7, desempenho e MOTW aprovados em 06/12/2026. O nome interno do pacote é preservado para não modificar os bytes homologados. Consulte o [manual operacional](docs/operational-analysis.md) para atualização não destrutiva. Geração bloqueada.

**Candidato OP10 para preparação de homologação parcial de análise:** `OP10-HOMOLOGATION-PREP-candidate` (`48f975fb31e6d4cef17a5490e169912cc69ff4e1`), CI 47816664547 SUCCESS; dossiê bidirecional delimitado e fila de conferência. Registro `releases/op10-analysis-candidate.json`. Nenhuma aprovação ou publicação operacional; E07/E08 continuam pendentes. OP3 segue homologada.

**Candidato OP9 de análise:** `OP9-OPERATIONAL-READINESS-candidate` (`2f520c1c8300142cd31bdbd2ed2aec07a2b442dc`), CI 47814091486 SUCCESS. Integra a consulta de fluxo operacional, evidências E07/E08 sanitizadas e acesso ao histórico da revisão; não concede autorização ou publica SQL. Registro de distribuição parcial em `releases/op9-analysis-candidate.json`. OP3 permanece a baseline homologada.

**Baseline funcional anterior:** candidato funcional `OP2-analysis-6-candidate` (`4e0544d6ae4b9e826e5856a641a27e413cc556f9`) com aceite declarado pelo proprietário. Catálogo de Definitions, importação autorizada, lotes, revisão SQL estática, diagnóstico, verificação de fontes retidas, comparação de revisões e visualizador de código com alertas estão disponíveis no modo explícito `workbench-analysis`. O preview sintético continua restrito a fixtures. Distribuição parcial, sem geração e sem acesso a bancos de origem/destino.

| Unidade | Estado |
|---|---|
| #6 e #11 | Concluídas, escopo sintético aprovado |
| #12 | Aceite parcial concluído: funcional, capacidade, desempenho e MOTW |
| #7 | Construção estática MySQL 8.x candidata; par real coerente, cobertura e qualificação operacional pendentes |
| #8 | Fundamentos de simulação permitidos; geração operacional bloqueada por #7 |
| #9 e #10 | Abertas: distribuição e aceite integrais; escopo de análise OP10+OP15 aceito funcionalmente |
| #14 | Ativa no escopo de análise OP15: UI-V2 funcional candidata fixada; homologação final de interface pendente |
| #15 | Aceite focal declarado; criação de lote de Definitions disponível e funcionando |

Use o [manual operacional](docs/operational-analysis.md) para análise local, e [desenvolvimento e testes](docs/development.md) para os gates. Nenhum SQL é executado, alterado ou gerado; não há confirmação de candidatos reais. Dados privados permanecem exclusivamente locais.

## Documentação

- [Arquitetura e regras canônicas](docs/architecture.md)
- [Persistência e migrações](docs/persistence.md)
- [Segurança](docs/security.md)
- [Desenvolvimento e testes](docs/development.md)
- [Decisões e controles de passagem](docs/decisions.md)
- [Experiência e parametrização](docs/ux.md)
- [Plano de implementação](docs/implementation-plan.md)
- [Gate de evidência SQL](docs/sql-evidence-gate.md)
- [Contrato de geração](docs/generation-contract.md)
- [Orientação a agentes de IA](AGENTS.md)

Este repositório público contém exclusivamente código, documentação sanitizada e material sintético. Os dados operacionais e privados ficam fora dele.

## Interface candidata atual

Use `python -m bs_skye_workbench workbench-preview --workspace <workspace-sintetico>` após o gate-o2. Uma sessão permite escolher livremente Catálogo, Revisão de scripts SQL ou Auditoria geral. Os antigos comandos catalog-preview e correlation-preview foram removidos, assim como a implementação Tkinter substituída. A revisão do lote não gera arquivos: #7/#8 seguem como gates obrigatórios. Consulte docs/development.md.

### Acervo e importação

Cada importação bem-sucedida de um artefato gera uma versão por ocorrência, independentemente do ambiente e do conteúdo repetido. Consulte Versões importadas na central. No preview sintético, o upload exige fixtures autorizadas pelo manifesto. No modo explícito de análise local, o operador pode selecionar arquivos autorizados sob os controles de staging, integridade e capacidade.

O Catálogo passa a abrir no acervo compartilhado de ZIPs bem-sucedidos, com consulta por versão e seleção de sessão. Filtros salvos, lotes versionados e revisão a partir de lote confirmado integram DS2 (#11), homologada no escopo sintético. Estas regras de preview não restringem a seleção autorizada no modo de análise local.

Para o aceite consolidado DS2, usar `gate-ds2 --workspace <novo-workspace-sintetico>` após regressão acumulada; depois abrir a central uma única vez no mesmo workspace. Ver docs/development.md e scripts/accept-ds2.ps1. Nenhuma geração operacional está disponível.


## Histórico — entrega OP1

#12 foi antecipada para operacionalizar Catálogo e Revisão SQL somente leitura, relatório de ausência legítima de default e alertas de possíveis expressões Skye, e distribuição parcial Windows. É escopo planejado, não disponível até o gate próprio de segurança e aceite. #7 permanece aberta por evidências externas indisponíveis; #8 continua bloqueada. Nenhum script real será modificado ou gerado em OP1.

Candidato OP1: comando `gate-op1 --workspace <novo-workspace-sintetico> --manual-ui` e build de aceite Windows amd64 com runtime embutido em `scripts/build-op1.py`; procedimento consolidado `scripts/accept-op1.ps1`. Classificação funcional v7 e relatório de expressões Skye por bloco/linhas são candidatos. Somente fixtures sintéticas até aprovação explícita. Não há comando operacional real, geração ou alteração de scripts.


## Histórico — entrada operacional OP1

O gate OP1 e visual foram aprovados em 27c8588ed3b55eab810438eff416271bc7626c5a. A nova entrada workbench-analysis e o pacote --analysis com INICIAR.cmd dependem do procedimento focado scripts/accept-op1-release.ps1 antes de uso real. Dados permanentes separados do código; sem geração, alteração ou execução SQL. Consulte [Manual de análise local](docs/operational-analysis.md), que prevalece sobre instruções históricas de preview. #12 permanece aberta até aceite operacional; #7/#8 continuam bloqueando geração.

## Fechamento OP2-FINAL

O procedimento `scripts/accept-op1-perf-remaining.ps1` executa exclusivamente a pendência sintética de desempenho/capacidade e a prova de seleção MOTW no navegador. Compara a baseline histórica à versão funcional aceita e usa workspaces temporários dedicados. Não reinstala, não reabre dados reais e não repete a regressão já aceita. Não confundir PASS automático do benchmark com aceite manual de desempenho ou liberação de geração. Ver docs/development.md e docs/decisions.md.

## Candidato de análise OP8

A OP8 consolida núcleo de bundle revisado e reconciliação sintética com histórico v7; geração operacional continua bloqueada. O candidato de análise foi construído no SHA `9338e4b6962e0bb06680d48a911ec34303fa5a48`, CI 47809684319. Consulte `releases/op8-analysis-candidate.json` e o [manual operacional](docs/operational-analysis.md) para consumo offline e versionado. O registro OP3 aceito permanece independente; nenhum upgrade obrigatório, nenhuma qualificação operacional por CI.

## Entrega para homologação parcial OP10

O pacote OP10 fixado e validado em CI pode ser entregue para homologação parcial de análise, sem reconstrução. Consulte o [roteiro único de homologação](docs/homologation-op10.md) e o procedimento opcional `scripts/handoff-op10.py`. Sem geração operacional, sem aceite integral; E07/E08 dependem de evidência real autorizada. OP3 continua homologada no escopo anterior.

## UI-V2 — protótipo de análise

A evolução independente da interface foi ativada pelo proprietário para o escopo OP15. [Protótipo navegável offline](docs/design/ui-v2/prototype.html) e [parecer/matriz](docs/design/ui-v2/README.md). Baixe o HTML e abra localmente; dados exclusivamente artificiais, sem instalação, conexão ou workspace. Não substitui a interface existente e não habilita geração. Protótipo aprovado pelo proprietário em 07/12/2026. O código candidato funcional mantém a interface anterior como padrão. Use o pacote separado após o gate de CI: INICIAR-UI-V2.cmd (ou workbench-analysis --ui v2); INICIAR.cmd permanece legado. Consulte [instruções e limites](docs/design/ui-v2/README.md).

### Candidato UI-V2 funcional para homologação

CI 47874046353 SUCCESS, artefato 16083793774, aplicação `38ad13caaf597ad63f10e81a139182fd31003225`, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `5df57028e5506cd17d31bd68f90b2978e591949ae6415c4fb98aaaf185d5b978`, 104 arquivos verificados. Python 3 testes PASS e JS 4 testes PASS. Runtime oficial isolado, build reproduzível, staging sem sobrescrita, workspace não aberto. Comparação exata com o pacote OP15 historicamente aceito: index.html, style.css e app.js PASS byte a byte. A primeira execução dedicada falhou na comparação com blob Git textual; a nova verificação preserva bytes distribuídos e não altera runtime. O pacote fixado é candidato para homologação de interface, não aceite final. Artefato CI não expirado em 07/12/2026, expiração prevista 06/01/2027.

[Baixar candidato UI-V2](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47874046353/artifacts/16083793774) · [Pin confiável](releases/ui-v2-analysis-candidate.json) · [Roteiro único](docs/design/ui-v2/homologation.md). Usar staging com `--candidate uiv2`, preservando instalações anteriores. `INICIAR-UI-V2.cmd` inicia a nova apresentação; `INICIAR.cmd` permanece legado. Não confundir aceite de interface com liberação de geração.

O proprietário declarou aceite OK do candidato UI-V2 instalado. O refinamento solicitado de ações e orientação contextual (UX-V2-R1) foi implementado, com candidato separado fixado; não altera a versão aceita nem exige reimportação. Ver [UX-V2-R1](docs/design/ui-v2/README.md#9-ux-v2-r1--fluidez-e-ajuda-contextual).

CI 47877469062 SUCCESS; aplicação `3cf97b2aa32f0661d4ef659bc53a0751b6fab367`, artefato 16084918514, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `6f8166642d4ce2632e69265db8cec6b78014509a40800efc767a34d9229287fa`, 104 arquivos. 3 testes Python + 7 JS PASS (4 de shell V2 incluindo os novos casos, 3 de lote OP15); build reproduzível, isolamento, staging, no-overwrite e igualdade exata dos 3 ativos legados com o OP15 PASS. Workspace não aberto. Sem teste de renderização real ou medição comparativa de apresentação nesta onda.

[Baixar UI-V2-R1](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47877469062/artifacts/16084918514) · [Pin R1](releases/ui-v2-r1-analysis-candidate.json). Embora o nome interno do ZIP seja igual ao da versão anterior, o SHA e o seletor `uiv2r1` distinguem a entrega. Não sobrescrever instalações; roteiro focal em [homologação UI-V2](docs/design/ui-v2/homologation.md#6-aceite-declarado-e-refinamento-r1).
