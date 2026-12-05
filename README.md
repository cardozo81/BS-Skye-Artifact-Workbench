# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Dois módulos sobre um núcleo compartilhado.

## Estado

Onda 1: Catálogo sintético aprovado pelo proprietário em Windows, SHA `a724e16cbffb7a2275b221487eedaa59afe06858`, 55 testes, gate integrado com XML >200 MiB e interface Tkinter/ttk. Candidato, não distribuição operacional. Onda 2: análise estática limitada; dialeto, codec e evidência positiva real pendentes. Não utilizar dados reais pela aplicação candidata, não executar SQL importado e não gerar scripts operacionais. Consulte docs/implementation-plan.md e docs/decisions.md.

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
