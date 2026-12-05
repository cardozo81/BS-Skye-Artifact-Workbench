# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Dois módulos sobre um núcleo compartilhado.

## Estado

Onda 1: Catálogo sintético aprovado em Windows. Onda 2: análise estática limitada e interface de correlação candidatas aprovadas (#6); regressão de 66 testes e gate de volume no SHA 18a8c4a4bda3fcd8492d3143caf87a4aeeb25478, ajuste visual aprovado no SHA aa893e3c4d7c24b436e0b892aa8ff07490351511. #7 é gate externo de evidência semântica e codec; não há candidatos reais confirmados. Não utilizar dados reais pela aplicação candidata, não executar SQL importado e não gerar scripts operacionais. Consulte docs/decisions.md e docs/sql-evidence-gate.md.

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
