# Registro de decisões e gates

- R1 — Aceita em 04/12/2026 como referência reconstituída da fundação e Catálogo de Definitions, sem aceite retroativo da v1.1 indisponível. Reconciliação documental se a versão original for recuperada.
- F3-01 — Fundação sem dependências externas; CLI de verificação, contratos mínimos e separação de dados. SQLite é requisito desde a arquitetura; migrações e banco operacional pertencem a F3-02. Validação Windows PASS reportada pelo proprietário: Python 3.13.14, commit d4ab21781dc92ee4579e3cf7cab0d5c1d16f1f0e, 8 testes e 4 verificações git check-ignore aprovados.
- F3-02.01 — Schema SQLite v1 (identidade de conteúdo, cargas e ocorrências), migração transacional, SQLite >= 3.37. Testes sintéticos; abertura operacional não liberada. Ver persistence.md.
- Onda 1 — F3-02 (persistência, contexto e observabilidade), F3-03 (Definitions Engine e ingestão) e fatia de consulta do Catálogo, com gates sequenciais. Não antecipar implementação SQL operacional nem declarar produto homologado.
- F2-P02.02B — Dialeto, SQL Mode, charsets, encoding, tipo/capacidade de value_field, função geradora e codec pendentes.
- F2-P02.03 — Prova positiva real pendente. Não repetir diagnóstico da mesma amostra sem ganho informacional demonstrável; não substituir UUID por nome ou Text-ID.
- Generation Engine — Geração operacional bloqueada até resolução dos gates e autorização explícita.
- Parametrização — Interface amigável e explícita, com seleção de múltiplos arquivos locais prevista; critérios e limites em ux.md. Não confundir viabilidade técnica com homologação.
