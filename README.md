# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Central HTML local única, com módulos independentes e auditoria transversal sobre um núcleo compartilhado.

## Estado

Onda 1: Catálogo sintético aprovado em Windows. Onda 2: análise estática limitada e interface de correlação candidatas aprovadas (#6); regressão de 66 testes e gate de volume no SHA 18a8c4a4bda3fcd8492d3143caf87a4aeeb25478, ajuste visual aprovado no SHA aa893e3c4d7c24b436e0b892aa8ff07490351511. DS2 (#11) aprovado em Windows: 99 testes, gate macro DS2 e aceite funcional/visual no SHA 71a8a5caf26de02ce5384cbdce4c27488c71ece3. #7 é gate externo de evidência semântica e codec; não há candidatos reais confirmados. Não utilizar dados reais pela aplicação candidata, não executar SQL importado e não gerar scripts operacionais. Consulte docs/decisions.md e docs/sql-evidence-gate.md.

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

Cada importação bem-sucedida de um artefato gera uma versão por ocorrência, independentemente do ambiente e do conteúdo repetido. Consulte Versões importadas na central. O upload candidato processa bytes transferidos em staging privado, exclusivamente de fixtures autorizadas pelo manifesto; a importação arbitrária de dados reais continua bloqueada.

O Catálogo passa a abrir no acervo compartilhado de ZIPs bem-sucedidos, com consulta por versão e seleção de sessão. Filtros salvos, lotes versionados e revisão a partir de lote confirmado integram DS2 (#11), homologada no escopo sintético. Upload operacional de arquivos arbitrários permanece bloqueado.

Para o aceite consolidado DS2, usar `gate-ds2 --workspace <novo-workspace-sintetico>` após regressão acumulada; depois abrir a central uma única vez no mesmo workspace. Ver docs/development.md e scripts/accept-ds2.ps1. Nenhuma geração operacional está disponível.


## Próxima entrega OP1

#12 foi antecipada para operacionalizar Catálogo e Revisão SQL somente leitura, relatório de ausência legítima de default e alertas de possíveis expressões Skye, e distribuição parcial Windows. É escopo planejado, não disponível até o gate próprio de segurança e aceite. #7 permanece aberta por evidências externas indisponíveis; #8 continua bloqueada. Nenhum script real será modificado ou gerado em OP1.

Candidato OP1: comando `gate-op1 --workspace <novo-workspace-sintetico> --manual-ui` e build de aceite Windows amd64 com runtime embutido em `scripts/build-op1.py`; procedimento consolidado `scripts/accept-op1.ps1`. Classificação funcional v7 e relatório de expressões Skye por bloco/linhas são candidatos. Somente fixtures sintéticas até aprovação explícita. Não há comando operacional real, geração ou alteração de scripts.


## OP1 — entrada operacional candidata após aceite sintético

O gate OP1 e visual foram aprovados em 27c8588ed3b55eab810438eff416271bc7626c5a. A nova entrada workbench-analysis e o pacote --analysis com INICIAR.cmd dependem do procedimento focado scripts/accept-op1-release.ps1 antes de uso real. Dados permanentes separados do código; sem geração, alteração ou execução SQL. Consulte [Manual de análise local](docs/operational-analysis.md), que prevalece sobre instruções históricas de preview. #12 permanece aberta até aceite operacional; #7/#8 continuam bloqueando geração.
