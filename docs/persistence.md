# Modelo de persistência e migrações

## F3-02.01 — schema v1

SQLite via sqlite3, com tabelas STRICT (SQLite >= 3.37). DDL canônico em `src/bs_skye_workbench/persistence/schema.py`. O banco representa resultados e proveniência, não substitui os originais.

| Tabela | Identidade e finalidade |
|---|---|
| loads | ID da carga, modo, origem, destino SQL quando aplicável, criação UTC e ator |
| artifact_contents | SHA-256 do conteúdo e tamanho em bytes; deduplicação de identidade de conteúdo |
| load_artifacts | ID de ocorrência, carga, conteúdo, ordem, tipo e proveniência |

Uma carga pode ter múltiplas ocorrências e o mesmo hash pode aparecer em diferentes cargas ou mais de uma vez na mesma carga. A ocorrência não é o snapshot nem a identidade lógica da Definition. A origem de navegador não fornece caminho absoluto confiável; nesse caso o caminho fica NULL. A aplicação validará nomes, caminhos e hashes antes de persistir. SQL é proibido em cargas do Catálogo por restrição estrutural; na Correlação o destino é obrigatório. Não se valida completude de carga nesta migração.

## Protocolo de migração

Conexão SQLite dedicada, sem transação ativa e com fábrica de linhas padrão. `application_id` identifica o produto; `user_version` registra a versão. Recusar base estranha, versão futura ou objetos obrigatórios ausentes. Habilitar FKs e desabilitar trusted_schema. DDL exclusivamente interno, transação explícita e rollback integral em falha. Não usar executescript com commit implícito. Não editar uma migração já publicada; caso o domínio evolua, congelar a representação histórica e criar nova versão. A checagem de objetos não equivale a verificação criptográfica do esquema ou recuperação de corrupção.

A abertura segura da base operacional, validação efetiva de caminhos Windows, UTC/ator, repositórios de aplicação e auditoria são lotes posteriores. Nenhum comando desta etapa cria uma base operacional; testes usam memória e arquivos temporários sintéticos. Não há política WAL, concorrência, retenção ou índices de consultas analíticas definida. Snapshots, entidades, propriedades, relações, defaults, histórico, comentários e execuções terão migrações posteriores; preservar ocorrências e resultados históricos.
