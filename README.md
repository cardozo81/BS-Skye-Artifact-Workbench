# BS Skye Artifact Workbench

Bancada local para catalogação de Definitions e correlação estática com scripts SQL.

## Estado

Fundação em implementação (F3-01). A referência arquitetural reconstituída R1 foi aceita para os componentes independentes. Isso não constitui aceite retroativo de documentos anteriores indisponíveis.

## Diretrizes

- Monólito modular, Python 3.13 e SQLite; distribuição portátil para Windows, operação offline.
- Catálogo de Definitions e correlação Definition × SQL compartilham o núcleo.
- Nenhuma execução de SQL importado, conexão a bancos de origem, alteração de originais ou telemetria.
- Geração operacional de SQL permanece bloqueada.
- Este repositório público aceita somente código, documentação sanitizada e fixtures integralmente sintéticas. Dados privados e operacionais ficam fora do repositório.
- Implementação direta na main, um executor por lote, sem alterações destrutivas.

Este commit inicial estabelece apenas a referência pública de fundação; não entrega funcionalidades de produto.
