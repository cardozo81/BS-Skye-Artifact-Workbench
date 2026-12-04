# Registro de decisões e gates

- R1 — Aceita em 04/12/2026 como referência reconstituída da fundação e Catálogo de Definitions, sem aceite retroativo da v1.1 indisponível. Reconciliação documental se a versão original for recuperada.
- F3-01 — Fundação sem dependências externas; CLI de verificação, contratos mínimos e separação de dados. SQLite é requisito desde a arquitetura; migrações e banco operacional pertencem a F3-02. Validação Windows PASS reportada pelo proprietário: Python 3.13.14, commit d4ab21781dc92ee4579e3cf7cab0d5c1d16f1f0e, 8 testes e 4 verificações git check-ignore aprovados.
- F3-02.01 — Schema SQLite v1 (identidade de conteúdo, cargas e ocorrências), migração transacional, SQLite >= 3.37. Testes sintéticos; abertura operacional não liberada. Ver persistence.md.
- Plataforma — Windows é o único alvo de execução e homologação nesta etapa. Linux não integra a matriz de suporte; eventual ambiente de desenvolvimento não Windows não constitui aceite operacional.
- Onda 1 — Plano ampliado para entrega vertical do Catálogo de Definitions, com gates por risco, em implementation-plan.md. Implementação direta na main, um executor, sem liberar geração SQL. Testes proporcionais às mudanças e riscos conforme development.md; intervenção Windows consolidada, salvo gate crítico que não possa ser validado de outra forma.
- F2-P02.02B — Dialeto, SQL Mode, charsets, encoding, tipo/capacidade de value_field, função geradora e codec pendentes.
- F2-P02.03 — Prova positiva real pendente. Não repetir diagnóstico da mesma amostra sem ganho informacional demonstrável; não substituir UUID por nome ou Text-ID.
- Generation Engine — Geração operacional bloqueada até resolução dos gates e autorização explícita.
- Parametrização — Interface amigável e explícita, com seleção de múltiplos arquivos locais prevista; critérios e limites em ux.md. Não confundir viabilidade técnica com homologação.

- Governança de execução — Fila de 10 issues sequenciais, quatro ondas, em implementation-plan.md. Issue é unidade de entrega e aceite; pode conter commits coerentes na main. Estado e evidências na issue, fechamento explícito após gate e início da seguinte somente após fechamento. Gates externos permanecem abertos quando não satisfeitos. Nenhum fechamento automático por commit.

- O1-L01 — Gate Windows PASS reportado pelo proprietário: SHA f981d908adac40f4541b3521439692adc9e530ad, Python 3.13.14, SQLite 3.50.4, 43/43 testes, sem skips. Issue #1 concluída.
- Aceite macro — Por determinação do proprietário após O1-L01, implementar #2, #3 e #4 sequencialmente, com um executor e revisão de cada candidato; concentrar execução de testes na entrega integrada #5. O candidato publicado/revisado da etapa anterior libera apenas implementação sintética da seguinte. Não fechar #2–#4 antes das evidências do gate #5; não liberar dados reais nem ignorar bloqueios de segurança. #6 depende do aceite de toda O1. Gates externos SQL e autorização de geração permanecem inalterados.
