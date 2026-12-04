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

A abertura segura da base operacional, validação efetiva de caminhos Windows, UTC/ator, repositórios de aplicação e auditoria são lotes posteriores. Nenhum comando desta etapa cria uma base operacional; testes usam memória e arquivos temporários sintéticos. Não há política WAL, concorrência, retenção ou índices de consultas analíticas definida. Snapshots, entidades, propriedades, relações, defaults, histórico e comentários terão migrações posteriores; preservar ocorrências e resultados históricos.

## F3-02.02/03 — schema v2 (incremento de O1-L01)

O DDL efetivo de v1 permanece igual; os valores de ambiente e modo foram congelados na migração histórica. A migração verifica os objetos obrigatórios da versão de origem antes de avançar e os de cada versão criada dentro da mesma transação.

- `executions`: carga, operação, ator, versão da aplicação, início UTC, término UTC, duração em milissegundos e estado. RUNNING pode transitar uma vez para SUCCEEDED, FAILED ou INTERRUPTED. Falha exige código; interrupção recuperada não inventa duração. Histórico terminal não é alterável ou removível pelo DML normal.
- `audit_events`: eventos de auditoria vinculados à carga e, quando aplicável, a uma execução da mesma carga. Eventos append-only no DML normal, sem mensagens livres ou payloads. Não é um mecanismo criptográfico contra alteração direta da base.

Abertura operacional continua bloqueada: faltam integração dos serviços, validação de identidade, caminhos, prova do timezone no Windows, exclusividade, recuperação e prova Windows. Estes objetos não substituem logs técnicos, histórico do Editor ou snapshots.

### Serviço de aplicação

`operational.py` centraliza criação de carga, início e conclusão de execução em conexão dedicada já migrada. Cada operação e seu evento de auditoria são atômicos; falha em qualquer etapa causa rollback. UTC é registrado em ISO 8601 com milissegundos; duração usa relógio monotônico, não diferença de relógio civil. Só a sessão que iniciou a execução pode finalizá-la; não inferir duração de uma execução após reinício. Identidade e versão são fornecidas pelo adaptador de abertura ainda não implementado. Sem API de abertura operacional, sem ingestão de arquivos.

A apresentação usa `timekeeping.py` e recurso IANA local `tzdata/sao_paulo.tzif` (ver README desse recurso para fonte, versão e atualização); não depende do fuso configurado no host ou de instalação de pacote. Formato DD/MM/AAAA HH24:MI:SS; somente instantes com UTC explícito são aceitos.
