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

A abertura segura da base, validação efetiva de caminhos Windows, UTC/ator e serviços de aplicação pertencem a F3-02.02/03, descritos abaixo. A política de índices analíticos permanece para os lotes de Catálogo. Snapshots, entidades, propriedades, relações, defaults, histórico e comentários terão migrações posteriores; preservar ocorrências e resultados históricos.

## F3-02.02/03 — schema v2 (incremento de O1-L01)

O DDL efetivo de v1 permanece igual; os valores de ambiente e modo foram congelados na migração histórica. A migração verifica os objetos obrigatórios da versão de origem antes de avançar e os de cada versão criada dentro da mesma transação.

- `executions`: carga, operação, ator, versão da aplicação, início UTC, término UTC, duração em milissegundos e estado. RUNNING pode transitar uma vez para SUCCEEDED, FAILED ou INTERRUPTED. Falha exige código; interrupção recuperada não inventa duração. Histórico terminal não é alterável ou removível pelo DML normal.
- `audit_events`: eventos de auditoria vinculados à carga e, quando aplicável, a uma execução da mesma carga. Eventos append-only no DML normal, sem mensagens livres ou payloads. Não é um mecanismo criptográfico contra alteração direta da base.

O núcleo O1-L01 passou no gate Windows; a abertura de dados reais permanece bloqueada até o aceite macro do Catálogo. Estes objetos não substituem logs técnicos, histórico do Editor ou snapshots.

### Serviço de aplicação

`operational.py` centraliza criação de carga, início e conclusão de execução em conexão dedicada já migrada. Cada operação e seu evento de auditoria são atômicos; falha em qualquer etapa causa rollback. UTC é registrado em ISO 8601 com milissegundos; duração usa relógio monotônico, não diferença de relógio civil. Só a sessão que iniciou a execução pode finalizá-la; não inferir duração de uma execução após reinício. Identidade e versão são fornecidas pelo adaptador de abertura candidato. Sem ponto de entrada para dados operacionais reais, sem ingestão de arquivos.

A apresentação usa `timekeeping.py` e recurso IANA local `tzdata/sao_paulo.tzif` (ver README desse recurso para fonte, versão e atualização); não depende do fuso configurado no host ou de instalação de pacote. Formato DD/MM/AAAA HH24:MI:SS; somente instantes com UTC explícito são aceitos.

### Abertura Windows candidata

`persistence/storage.py` abre somente pelo adaptador Windows após validações de security.md. `Settings` centraliza nomes de arquivos, timeout SQLite de cinco segundos e tamanho máximo dos logs. Uma sessão exclusiva por diretório, uma conexão SQLite dedicada, sem compartilhamento da conexão entre threads. O arquivo de lock pode permanecer no disco: a exclusividade depende do handle aberto, não da existência do arquivo. Não há WAL; usar rollback journal DELETE, synchronous FULL, FKs, trusted_schema OFF, recursive_triggers ON e armazenamento temporário SQLite em memória. Antes de abrir com escrita, conferir cabeçalho, application_id, versão e tipo de journal; recusar base estranha, WAL/SHM e journal órfão. Base vazia em diretório privado sem journal pode ser inicializada. Executar quick_check e foreign_key_check antes da migração. Não apagar ou reparar automaticamente banco ou journal incompatível; em falha, preservar para diagnóstico. A recuperação de journal de base já identificada é feita pelo SQLite; uma inicialização interrompida sem identidade confirmável permanece bloqueada.

Ao reabrir sob exclusividade, execuções RUNNING abandonadas passam atomicamente a INTERRUPTED, com auditoria do operador recuperador, código SESSION_INTERRUPTED e timestamp de detecção; não inventar duração ou horário real de interrupção. O histórico funcional de cargas, execução e auditoria permanece no SQLite. Logs técnicos separados em technical.log (JSONL de códigos internos e UTC), com rotação a 1 MiB e um backup; não constituem histórico funcional nem repetem métricas de execução. Falha de armazenamento pode impedir o registro; preservar a falha principal. A validação integral de quick_check e FKs pode exigir revisão de desempenho nos lotes de maior volume.

O núcleo foi validado em Windows na issue #1. A integração com ingestão e Catálogo é candidata até o gate macro; somente fluxos sintéticos antes desse aceite.


## Schema v3 — Catálogo candidato

Cada item registra ocorrência, execução, origem local, estado e erro sanitizado. Item aprovado vincula load_artifacts e preserva deduplicação por SHA-256 sem deduplicar snapshots. XML é persistido por eventos em nodes/attributes/text/namespaces, com sequência, hierarquia, namespace e seção CURRENT/HISTORY/COMMENTS. A transação por artefato inclui snapshots, resolução e resultado; falha descarta dados parciais e registra estado do item separadamente. Uma identidade raiz PRESENT por ZIP é exigida no candidato; outros documentos XML ficam como evidência estrutural, sem inventar classificação Product/Generic. Relações tipadas resolvem UUID textual exato no mesmo snapshot e namespace; defaults diretos não usam fallback. Propriedades desconhecidas permanecem na estrutura. Histórico e comentários não participam do índice semântico corrente. Texto XML preserva o valor lógico do parser (normalização XML padrão, não serialização binária). Páginas limitadas para consultas; métricas e consumo de disco em histórico superior a 200 MiB ainda precisam de prova. Identificação de bricks e regras adicionais dependem de evidência estrutural, não de nomes presumidos.

## Schema v4 — análise SQL candidata

Migração aditiva mantém DDL de v1–v3. sql_items representa o estado de análise por ocorrência, sql_blocks preserva offsets em bytes, observações de UUID e estado lexical da projeção value_field, sql_projections mapeia colunas para spans. A carga CORRELATION compartilha contexto, snapshots, artefatos e auditoria; execução de Definitions e de SQL são distintas. PENDING interrompido é recuperado como FAILED. A consulta histórica é derivada da carga e nunca interpreta observação como candidato confirmado. Ver sql-static.md para limites e generation-contract.md para gates.

## Schema v5 — evidência recuperada

Adição de definition_uuid_occurrences (UUID normalizado por nó atual; permite detectar duplicidade entre tipos) e sql_observed_evidence (papéis observados, forma do valor, offsets do comentário/gerador e estado de revisão). Mantém DDL v1–v4, sem backfill de evidência semântica: cargas antigas não são reclassificadas, novo processamento necessário para a forma recuperada. History/Comments são snapshots separados, não contam como raiz Definition; arquivos .log XML passam pelo mesmo controle de segurança/limites. Dados e valores de evidência ficam privados no SQLite local.

## Versão de importação

O requisito de versão independente de ambiente utiliza a ocorrência existente em load_artifacts, sem migração destrutiva ou cópia redundante por hash. A consulta transversal apresenta ID da ocorrência, sequência por tipo/nome exato, carga, ambientes, data, operador, estado, tamanho, SHA-256 e indicação de conteúdo previamente importado; a série não identifica semanticamente um script. Filtro pelo UUID raiz PRESENT permite recuperar Definitions renomeadas. A sequência da série é derivada da ordem de IDs persistidos; não há sobrescrita ou exclusão de versões pela interface. Falhas sem ocorrência válida continuam registradas em catalog_items/sql_items e auditoria. Dados importados não são armazenados como arquivos binários no banco; a versão conserva proveniência e resultado, não promete recuperação integral do ZIP/SQL original.


## Modelo-alvo DS2 — referências a versões, não cópias (#11)

Reutilizar IDs existentes de load_artifacts e snapshots válidos no acervo compartilhado, inclusive importações legadas feitas na Correlação. Separar filtro salvo (critérios), lote de Definitions (identidade e nome), revisão de lote (seleção congelada, autor, data, contexto) e vínculo de cada versão/snapshot selecionado. Uma operação de revisão SQL referencia a revisão de lote e suas próprias ocorrências de scripts. Persistir evidência por bloco e vínculos observados às versões selecionadas; manter estados de ausência, ambiguidade e indeterminação. O modelo físico definitivo e as constraints serão definidos na revisão prévia da migração aditiva de #11, não nesta decisão documental. Preservar v1–v5 e toda a proveniência histórica. Não inventar lotes confirmados para cargas antigas nem reprocessar ZIP para criar referências. Importações repetidas mantêm IDs distintos; reutilizações não criam load_artifacts adicionais. Sem busca automática pela última versão.

Escopo inicial: origem homogênea e uma versão com identidade raiz válida por UUID no lote confirmado. A UI explica conflitos antes da confirmação; validação obrigatória no núcleo. Histórico do Catálogo projeta apenas execução/importação de Definitions, sem dados específicos de SQL; histórico da Revisão SQL e auditoria geral conservam a rastreabilidade real.

## Schema v6 — filtros, lotes e revisão SQL reutilizável

Migração aditiva sem backfill de lotes históricos: saved_catalog_filters (critérios dinâmicos nomeados), definition_lots (identidade/origem), definition_lot_revisions (rascunho ou confirmação imutável, sequência), definition_lot_members (ocorrência/snapshot/raiz e ordem), sql_review_lots (carga SQL vinculada a revisão confirmada) e workspace_events (auditoria sem carga). Restrições e triggers bloqueiam origem heterogênea, duplicidade de raiz, alteração após confirmação e reuso de rascunho. Limite inicial 32 membros. Filtros salvos são registros imutáveis; salvar novamente cria outro registro. effective_catalog_items projeta o escopo da carga legada ou reutilizada sem copiar snapshots/ocorrências. Não alterar DDL v1–v5. Revisão SQL nova registra carga e vínculo atomicamente; análise posterior tem sua execução e estados próprios. Sem reingestão do ZIP. O acervo continua consultando as ocorrências reais, não o escopo virtual. Não há geração operacional.

O mesmo schema v6 registra `sql_review_block_links` por bloco e membro do lote (ou estado sem vínculo); o arquivo SQL permanece uma ocorrência única. `retained_sql_sources` guarda bytes originais SQL, limitados a 8 MiB por conteúdo, deduplicados por hash e comparados byte a byte quando reutilizados. SQL legado sem retenção permanece sem fonte recuperável. Caminhos de tentativa `catalog_items/sql_items.original_path` legados NOT NULL usam string vazia para browser; proveniência canônica em load_artifacts (BROWSER_UPLOAD, caminho NULL). Não persistir ZIP binário adicional; preservar original do usuário e limpar staging. Retenção SQL é local e sem exclusão pela UI nesta fase; política de expurgo e backup permanece pendente de decisão/aceite, não prometer descarte automático.

As projeções de histórico de importação consultam catalog_items reais, inclusive cargas de correlação, sem contar effective_catalog_items como novas importações. Índices aditivos aceleram série documental, vínculos por ocorrência/snapshot e reutilização de revisão. Ocorrências e snapshots referenciados não podem ser atualizados via operações normais de banco.


## OP1 — schema v7 candidato

Migração aditiva sem alterar DDL v1–v6: sql_functional_review por bloco novo, linhas físicas de início/fim/valor (LF, CRLF e CR; offsets originais do lexer), estado de default direto e dois prefixos independentes (SQL e default). Não armazenar payload adicional, não interpretar expressões; linhas/prefixos imutáveis. Carga legada sem classificação fica explicitamente não avaliada, sem backfill ou reanálise automática. Contagem de alertas por bloco, sem duplicar quando ambos os valores têm prefixos. Não é prova de elegibilidade nem substitui cobertura. Gate Windows pendente.


## Liberação de análise OP1

Schema permanece v7. Workspace operacional identificado por analysis-workspace.v1 e separado do código e fixtures; não é migração nem conversão automática de bases sintéticas. A prova focada cria dados v7 com fontes da baseline homologada, reabre pela nova entrada e compara conteúdo lógico integral no caso sintético. Política de backup offline, capacidade e retenção em security.md e operational-analysis.md. Não expurgar ou sobrescrever dados.


## OP1-PERF — persistência incremental em lotes

O schema v7 e a transação por ZIP permanecem. SnapshotWriter reserva IDs em ordem de leitura sob a conexão escritora exclusiva, limita buffers a 2.048 registros ou 2 Mi caracteres (com possível excesso limitado ao evento validado em curso), grava pais antes de filhos e atributos/textos após os nós. Nós encerrados no mesmo buffer são inseridos com end_seq; nós que atravessam buffers recebem atualização posterior. Resolver somente após descarregar todos os eventos; falhas e cancelamento mantêm rollback por arquivo. Nenhuma redução de FKs, synchronous ou integridade. A equivalência estrutural e ganho de desempenho dependem do aceite macro.


## OP2-R2-II — rastreabilidade da verificação de fontes (v7)

Reutilizar executions e audit_events sem migração. Operação VERIFY_RETAINED_SQL vinculada à carga CORRELATION existente; identidade do operador Windows e versão vêm do serviço de sessão. Estado SUCCEEDED significa execução concluída, não integridade positiva: evento categórico atômico SOURCE_VERIFY_OBSERVED, SOURCE_VERIFY_LIMITED, SOURCE_VERIFY_DIVERGENT ou SOURCE_VERIFY_INVENTORY_INVALID. Cancelamento e falha usam FAILED com códigos SOURCE_VERIFY_CANCELLED / SOURCE_VERIFY_FAILED; interrupção de sessão usa recuperação existente. Não persistir resultado parcial, texto, hash ou identidade de negócio adicional. O resultado detalhado por ocorrência é transitório. A nova consulta do inventário agrega dados existentes e mostra as dez últimas verificações, não uma prova atual de integridade. Não alterar registros históricos nem confirmar candidatos.


## OP2-R2-III — proveniência e comparação de revisões (v7)

A disponibilidade da fonte retida exige também vínculo à ocorrência original em sql_items, ordinal/nome da importação e contexto de origem/destino iguais. Não confundir hash igual com ocorrência igual. Inventários vazios, excedentes, duplicados ou incompletos não comprovam equivalência ordenada. Comparar contagens por ocorrência somente quando a equivalência cadastral integral for observada; isso não substitui verificação de bytes nem prova equivalência dos blocos. Escopo de Definitions vem de effective_catalog_items e, quando existente, do membro de lote confirmado com snapshot explícito; cargas combinadas preservam tentativas sem versão e não recebem lote retroativo. Diferenças de conjunto por ocorrência ZIP bem-sucedida, não por UUID/nome. Sem nova migração, cópia de bytes, decisão aprovável ou alteração de SQL.

## OP3-PERFORMANCE no schema v7

Mantêm-se os limites de 2.048 registros e 2 Mi caracteres, o eventual excesso do evento validado, os índices e a transação por ZIP. No lote contíguo de IDs, o deslocamento em relação ao próximo ID localiza o nó aberto. Ao terminar fora do lote, o nó recebe a atualização de end_seq. A gravação usa grupos de 64 linhas com até 512 parâmetros e uma instrução simples para o resto. Não há mudança de DDL, cache ou pragmas.

Depois do último flush de cada membro, o índice por snapshot, seção, namespace e nome fornece UUIDs diretos de CURRENT. Cada grupo Python tem até 512 linhas com nome de tipo conhecido ou nulo e UUID limitado a 37 caracteres para detectar excesso. Só um filho é elegível. Um segundo torna a identidade ambígua antes da leitura do valor. Texto fragmentado é lido por seq até provar excesso. A expressão regular ASCII estrita permite normalizar apenas a caixa. Toda ocorrência válida, inclusive de tipo desconhecido, participa da detecção de colisões antes dos vínculos tipados. A ordem de inserção das relações continua por tipo e ID. O default é calculado em conjunto por atributo, com verificação independente de cardinalidade da relação e de Value. EMPTY só aponta para um nó quando existe Value vazio resolvido.

Uma importação repetida conserva nova ocorrência e novo snapshot. Compartilhar a árvore exigiria separar IDs e vínculos por ocorrência, alterar as referências históricas, avaliar retenção e migrar dados. A economia potencial se restringe à parcela estrutural repetida, sem eliminar a verificação integral da fonte. Para evitar reingestão, reutilizar versões existentes, lotes confirmados e fontes SQL retidas conforme os contratos vigentes.

## OP7 — journal experimental isolado

O schema operacional continua v7; não há migração. `publication.sqlite3` separado, application_id 0x42535037/user_version 1, por operação sintética: registro único com hash do plano, operador, hash/tamanho do pacote quando preparado, estado APPROVED/PREPARED/COMMITTED/ABORTED; eventos append-only com UTC, restrições de transição e recuperação no open exclusivo. Estado terminal não é reaproveitável. Não armazenar segundo payload no banco; arquivo verificado fica em área privada. O timestamp de aprovação é o evento APPROVED. Não expor arquivo pelo estado do filesystem isoladamente. A integração definitiva com a carga/auditoria do workspace permanece condicionada a qualificação operacional.

## OP8 — reconciliação sintética do histórico v7

Sem DDL novo, ensaio com banco v7 em disco descartável e journal de operação separado. Os eventos existentes da execução sintética fornecem o recorte pré-publicação; o digest de review.json no journal vincula decisões ao plano. Reconstituição integral do pacote e auditoria vinculada a carga/execução precedem evento LAB_PUBLICATION_RECONCILED. O recibo é idempotente; não reescreve INTERRUPTED nem trata journal ABORTED como sucesso. O histórico operacional real não é modificado por este ensaio. Integração definitiva de autorização real continua condicionada a E07/E08.
