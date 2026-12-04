# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Dois módulos sobre um núcleo compartilhado.

## Estado

F3-01 validada em Windows. Onda 1: O1-L01 implementa schema SQLite v2, serviços de cargas/execuções/auditoria, timezone offline e abertura Windows candidata para prova sintética. O gate Windows deve ser concluído antes da escrita operacional; não há ingestão de artefatos nem geração SQL. A issue #1 foi validada em Windows (43/43). #2–#4 contêm candidatos para ingestão, Catálogo e interface nativa; aceite macro #5 pendente. Não utilizar dados reais ou geração SQL. Consulte docs/implementation-plan.md.

## Documentação

- [Arquitetura e regras canônicas](docs/architecture.md)
- [Persistência e migrações](docs/persistence.md)
- [Segurança](docs/security.md)
- [Desenvolvimento e testes](docs/development.md)
- [Decisões e controles de passagem](docs/decisions.md)
- [Experiência e parametrização](docs/ux.md)
- [Plano de implementação](docs/implementation-plan.md)
- [Orientação a agentes de IA](AGENTS.md)

Este repositório público contém exclusivamente código, documentação sanitizada e material sintético. Os dados operacionais e privados ficam fora dele.
