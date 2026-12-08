# O2-G01 — Protocolo consolidado de evidências (#7)

## Base e limite

A #6 é uma entrega de análise estática sintética; não confirma dialeto, papéis, equivalência funcional ou codec. A investigação anterior F2-P02.02A foi encerrada sem candidato positivo real (quatro scripts, 16 blocos autorizados, cobertura observada de raízes 100%, 16 atributos ausentes, conforme registro anterior do proprietário). Não repetir esse acervo sem nova evidência. Não inferir SGBD a partir de UUID_TO_BIN. Não enviar Definition, SQL, UUID, nome interno, hash de artefato real, caminho privado, credencial, identificação de servidor ou log bruto ao repositório/serviços externos. Não conectar o Workbench a bancos. Nenhuma geração ou execução SQL.

## Pacote único de evidência

Obter de fonte autorizada, local, com contexto e revisão coerentes. Manter os originais e comprovantes privados. A resposta sanitizada pode ser preparada a partir de documentação oficial interna ou confirmação autorizada do responsável técnico, sem consulta executada pelo Workbench. Não exigir acesso novo a banco nem expor metadados confidenciais; se uma informação não puder ser compartilhada, registrar PENDENTE ou confirmar localmente em vez de presumir.

| ID | Evidência exigida | Critério |
|---|---|---|
| E01 | SGBD e versão efetivos no destino | Identificação autorizada, não inferência lexical |
| E02 | SQL Mode efetivo e NO_BACKSLASH_ESCAPES | Semântica efetiva do contexto de destino; indicar ativo/inativo e outros modos relevantes |
| E03 | Charset de cliente/conexão e coluna, encoding/BOM dos arquivos | Contrato de bytes e conversão conhecido; distinguir encoding de arquivo e charset SQL |
| E04 | Tipo/capacidade de value_field e semântica de vazio | Limites em bytes/caracteres, NULL versus literal vazio, regras de conversão e preservação |
| E05 | Função/expressão geradora e guard | Papéis comprovados, argumentos/retorno, preservação literal e condição de existência; não executar expressão importada |
| E06 | Gramática real e mapeamento de papéis | Recuperar fonte dos probes já validados e exemplos abstratos sem conteúdo corporativo; revisão do fonte antes de incorporar |
| E07 | Par real autorizado Definition × SQL | Mesma revisão/contexto: UUID raiz exato e único, UUID atributo exato e único na mesma Definition; brick e Text-ID coerentes; default direto não vazio; value_field originalmente vazio; bloco autorizado |
| E08 | Cobertura de carga e revisão | Completa/determinada nos dois sentidos no escopo de geração; nenhum item falho, desconhecido ou ambíguo tratado como sucesso |
| E09 | Literal Codec | Após E01–E05, contrato documentado e testes de representabilidade: apóstrofo, barra invertida, CRLF, espaços, zero, false, caracteres multibyte, limite e rejeição sem perda |

## Recuperação de evidência anterior

O proprietário já recuperou f2_p01_probe_v0_3.py e f2_p02_sql_probe_v0_3.py com integridade validada localmente. Os dois fontes foram recuperados e inspecionados neste contexto. O SHA-256 do helper XML coincide com o pin interno do probe SQL. Não publicar os fontes integrais (contêm baseline de acervo); incorporar apenas regras estruturais e fixtures novas, abstratas/sintéticas. Não reexecutar o acervo anterior. Hash do código diagnóstico sanitizado pode ser verificado localmente; não é hash de dados reais.

## Retorno sanitizado para revisão

Preencher apenas o permitido, sem colar SQL/XML real. Para E07, informar cada verificação como PASS/FAIL/UNKNOWN, sem os valores das identidades. Um único caso positivo não prova cobertura global; E08 é independente. Declaração de PASS sem evidência autorizada não substitui validação. Anexar apenas código diagnóstico revisado e sanitizado (não artefatos ou logs reais). E09 será derivado do contrato efetivo, não de uma escolha arbitrária de encoding ou dialeto.

```text
E01 SGBD/versão:
E02 modos relevantes / NO_BACKSLASH_ESCAPES:
E03 charsets e encoding/BOM:
E04 tipo/capacidade/unidade/semântica de vazio:
E05 contrato da expressão geradora/guard:
E06 fonte do probe recuperado: SIM/NÃO
E07 caso novo autorizado: SIM/NÃO
    contexto/revisão coerentes:
    UUID raiz exato/único:
    UUID atributo local exato/único:
    brick coerente:
    Text-ID coerente:
    default direto não vazio:
    value_field originalmente vazio:
    marcador e bloco autorizados:
E08 cobertura bidirecional determinada e completa:
E09 codec: PENDENTE DE REVISÃO
```

## Saída do gate

Enquanto qualquer premissa necessária estiver indeterminada, #7 permanece aberta, #8 bloqueada, geração operacional proibida. Documentar evidências efetivamente obtidas e lacunas; quando suficiente, atualizar parser/mapeamento e validar a integração local com dados autorizados e codec comprovado. Não habilitar geração por flag, aprovação visual, fixture sintética ou simples preenchimento de checklist. A autorização específica de geração continua necessária na #8. Testes de implementação agrupados por entrega macro, sem repetir volume O1/O2 sem mudança que o justifique.

## Recuperação E06 — alinhamento do candidato

Os diagnósticos recuperados demonstram uma forma distinta da primeira hipótese de O2: o INSERT/SELECT completo está **dentro** do comentário autorizado, com cabeçalho Text-ID/brick, projeção de atributo em definition_uuid, predicado de raiz e brick em aliases distintos, e NOT EXISTS com repetição de papéis. A expressão uuid_to_bin(uuid()) é um indício estrutural, não comprovação do SGBD/codec. O caso positivo do autoteste original é sintético. A ordem fixa do probe era limitação diagnóstica; o candidato reconstrói a associação por lista explícita e projeções antes de validar a forma observada. A estrutura exige Product e membros XML de History/Comments, inclusive .log; entidades ProductBrick e dependências são preservadas e UUIDs de todos os elementos atuais são indexados para detectar colisões entre tipos. A comparação usa UUID normalizado, Text-ID e nome do brick literais, pai direto e default resolvido localmente. NULL não equivale a literal vazio. Não há geração, remoção de comentário ou autorização. E06 recuperada para o subconjunto observado, com aceite macro sintético DS2 confirmado e aderência integral real ainda pendente; E01–E05, E07–E09 permanecem externos/pendentes. O gate automatizado usa a forma recuperada com dados exclusivamente sintéticos e mantém zero candidatos confirmados; não substitui E07.

## Retomada após o aceite DS2 — 05/12/2026

Baseline funcional homologada: `71a8a5caf26de02ce5384cbdce4c27488c71ece3`, Windows, Python 3.13.14, SQLite 3.50.4, regressão 99/99, gate O2 e DS2 PASS, aceite visual declarado pelo proprietário. E06 tem aceite do subconjunto recuperado em fixtures sintéticas; não é validação integral da gramática real. Não repetir a regressão ou o volume DS2 para esta coleta de evidência.

### Coleta única de insumos externos

1. **Contrato do destino (E01–E05)**: obter confirmação do responsável autorizado ou documentação efetiva do ambiente, com revisão e data verificáveis localmente. Identificar SGBD/versão, modo SQL efetivo incluindo NO_BACKSLASH_ESCAPES, charset/collation quando relevante para comparações, encoding/BOM de entrada e requisitos de saída, tipo/capacidade/unidade e semântica de NULL/vazio, expressão geradora e guard, inclusive formato de UUID e efeitos esperados. Não confundir configuração padrão do fabricante com configuração efetiva do destino. Não acessar banco pelo Workbench. Se informação não estiver disponível, registrar UNKNOWN.
2. **Novo caso real autorizado (E07–E08)**: selecionar localmente ZIP e SQL de mesma revisão/contexto que comprovadamente referenciem o mesmo UUID raiz e atributo. O caso deve conter pelo menos um default direto não vazio e literal SQL vazio. Confirmar a extensão do escopo a revisar, quantidade de entradas e blocos, identidade única, brick/Text-ID, marcador e envelope comentado, e cobertura nos dois sentidos conforme o escopo. Não reenviar o acervo anterior sem evidência nova, nem alterar o original para fabricar um par positivo. Manter arquivos, UUIDs, nomes, caminhos, hashes e relatório detalhado em ambiente privado. A inspeção é somente leitura, por responsável autorizado ou diagnóstico local previamente revisado, não pelo preview sintético. Uma declaração de disponibilidade de amostra não é PASS.
3. **Retorno único**: compartilhar somente o contrato técnico autorizado, estados PASS/FAIL/UNKNOWN e contagens sanitizadas. Preservar evidência original localmente. Não compartilhar identificadores de infraestrutura, exemplos corporativos, DDL integral ou payloads. Se algum metadado não puder sair do ambiente, registrar UNKNOWN e manter gate pendente. E09 só pode ser desenhada após confirmação dos insumos E01–E05.

Não há mudança de código, migração, geração, conexão ao banco ou novo teste nesta retomada documental. A #7 não é uma onda de geração e permanece aberta enquanto o contrato efetivo e a prova real estiverem incompletos. A #8 continua bloqueada. Se a evidência externa for indisponível, registrar a indisponibilidade; qualquer reordenamento das entregas independentes exige decisão explícita, sem dispensar o gate.


## Insumos indisponíveis e sequência aprovada

MySQL informado pelo proprietário, versão 8.4 provável e não confirmada. Demais informações técnicas do destino indisponíveis; não há novo par real correspondente. Texto/número em value_field descrevem conteúdo funcional, não comprovam tipo, capacidade, regras de conversão ou charset. Forma lexical de função geradora não prova comportamento efetivo; não fixar uma função hipotética nem substituir a expressão observada. E01–E05, E07–E09 pendentes; E06 integrada no subconjunto sintético. Instruções funcionais confirmadas sobre ausência legítima de default, possível expressão Skye e comentário específico constam em architecture.md e generation-contract.md. Elas não substituem o gate técnico. Não usar nova análise do mesmo acervo para fabricar evidência positiva.

#12 (OP1) antecipada por decisão do proprietário para entregar análise local independente, com gate próprio de segurança e aceite parcial. #7 permanece aberta; #8 permanece bloqueada. Não é necessário obter dados do SGBD para catalogar e relatar estados não conclusivos; não inferir equivalência, elegibilidade ou codec. Retomar o gate externo quando houver evidência nova autorizada.


## OP2-R2 — papéis e linhagem (06/12/2026)

Na carga 11 o probe inicial retornou 15/15 blocos sem UUID literal exato do atributo no recorte CURRENT de até 128 caracteres; nenhuma correspondência alternativa foi reportada nesse recorte. Não comprova ausência no ZIP inteiro. O parser recuperado associa o literal da projeção definition_uuid ao mesmo literal no NOT EXISTS, e separadamente os predicados de definition_uuid de raiz e brick. A posição sintática é consistente; a identidade semântica de ProductPolicyAttribute ainda não foi comprovada. O correlator interrompe no atributo antes de verificar brick e Text-ID. History e Comments podem ser snapshots irmãos do Product, não consultados pelo probe anterior.

O script independente `scripts/probe-op2-r2-roles.py` consulta o acervo v7 somente leitura, sem alteração de motor, schema, lote ou fontes. Compara os dois papéis independentemente (tipo esperado, oposto, colisão ou ausência), procura tokens UUID compactos/compostos em CURRENT e tokens em HISTORY/COMMENTS de todos os membros XML persistidos do item selecionado; conta ocorrências em outros snapshots indexados por raiz e ambiente, sem promover resultados fora do lote. Compara Text-ID exato em atributos XML diferentes de name e em filho direto escalar de evento único; verifica name do campo e brick separadamente. As marcas são não exclusivas por bloco. Um match histórico, nominal, token ou tipo oposto é indício, nunca autorização. Limite de 1.048.576 caracteres por escalar, com contagem explícita de excluídos; não é inspeção binária integral do ZIP ou prova de ausência absoluta. Não retorna valores ou identificadores privados.

Autoteste sintético em SQLite em memória passou antes de publicar; verifica membro histórico separado, token fragmentado, representação compacta, papel oposto, localização em outra raiz/origem, Text-ID alternativo e saída sanitizada. O blob publicado é idêntico ao testado. Execução no runtime Windows e resultado operacional pendentes. Nenhum SQL real foi executado ou gerado, não houve alteração da versão operacional. Caso o resultado não localize evidência útil, requer novo par coerente ou contrato semântico autorizado; não repetir busca equivalente. E01–E05 e E07–E09 continuam pendentes; #7/#12 abertas, #8 bloqueada.


### Resultado operacional do diagnóstico de papéis

Em 06/12/2026, o proprietário reportou PROBE_INTEGRITY PASS, SELF_TEST PASS e procedimento concluído para a carga 11: 15/15 blocos no escopo, três itens, zero escalares acima do limite. ATTRIBUTE_INDEX_ABSENT=15; BRICK_INDEX_EXPECTED_KIND=15, BRICK_NAME_INDEPENDENT=15, BRICK_HISTORY_UUID_TOKEN=15 e BRICK_ELSEWHERE_SAME_ROOT_SAME_ORIGIN=15. Nenhuma marca alternativa do atributo ou Text-ID foi reportada. A evidência confirma a observação independente do brick esperado e delimita a divergência aos atributos; não comprova causa, ausência absoluta no ZIP, nem mapeamento relacional alternativo. Não repetir busca equivalente ou reanálise sem novo insumo. A próxima evidência E07 deverá ser um novo par real autorizado coerente, ou uma evidência semântica autorizada sobre a identidade/linhagem do atributo que permita localizar e validar o par. E01–E05, E07–E09 permanecem pendentes. O proprietário informou indisponibilidade temporária da máquina Windows e aprovou automaticamente avanços de baixo risco; não solicitar execução intermediária, não transformar essa autorização em prova real. Geração BLOCKED.

## Estado após OP3-FINAL

#12 concluiu seu gate de análise local em 06/12/2026. Isso não confirma identidade semântica, contrato do destino, cobertura ou codec. E01–E05, E07–E09 permanecem pendentes; #7 aberta e #8 bloqueada. A nova carga operacional de OP3 manteve 16 blocos observados, zero candidatos estruturais ou confirmados e cobertura indeterminada. Não repetir a carga para fabricar prova positiva; aguardar novo par coerente ou evidência autorizada.

## Replanejamento autorizado — 07/12/2026 (prevalece sobre pré-condições de desenvolvimento anteriores)

O proprietário informou MySQL 8.x e indisponibilidade dos detalhes internos do produto de terceiro. Separar evidência de construção estática de compatibilidade com armazenamento/execução. Não exigir os detalhes indisponíveis para desenvolver e testar a prévia; não inferi-los. #7 permanece aberta; não autorizar geração real por declaração ou prova sintética.

| ID | Critério revisado |
|---|---|
| E01 | MySQL 8.x declarado pelo proprietário; versão exata não verificada |
| E02 | SQL Mode desconhecido; representação candidata sem escape por barra invertida; não alegar validação de sessão real |
| E03 | Identificar encoding/BOM da fonte pelos controles existentes; preservar bytes e provar representação reversível; charset efetivo da sessão/coluna desconhecido |
| E04 | Tipo/capacidade física indisponíveis: limitação externa documentada, não garantia de conversão ou armazenamento; vazio funcional = comprimento zero |
| E05 | Preservar expressão geradora e guard integralmente; sem garantia de semântica interna do terceiro |
| E06 | Gramática restrita observada; rejeitar formas não suportadas, sem adivinhar papéis |
| E07 | Caso real autorizado e coerente com identidade exata, única, contexto, revisão e proveniência; obrigatório para qualificação operacional |
| E08 | Cobertura determinada/completa no escopo aprovado; obrigatório para qualificação operacional |
| E09 | Prova estática de representação reversível e diffs restritos; compatibilidade com importador/coluna não certificada |

MySQL 8.0 Reference Manual §§11.1.1, 11.1.4 e 12.3.6, documentação oficial: https://dev.mysql.com/doc/refman/8.0/en/string-literals.html ; https://dev.mysql.com/doc/refman/8.0/en/hexadecimal-literals.html ; https://dev.mysql.com/doc/refman/8.0/en/charset-literal.html . Aspas simples duplicadas e representação ASCII hexadecimal com introducer utf8mb4 são candidatos à construção textual sem escape por barra invertida; teste de ida/volta local, sem executar SQL ou certificar o importador.

A prévia usa replay das fontes retidas, os mesmos papéis e correlator, e verifica bytes. Candidato estrutural não é confirmação. Geração e cobertura permanecem BLOCKED e INDETERMINATE. Sem novo caso real, não repetir diagnósticos anteriores. E07/E08 permanecem gate humano crítico; incompatibilidade comprovada do fornecedor deve bloquear representação afetada.


## OP9 — evidência observacional no runtime

Na revisão persistida, abrir Simular construção do lote > Conferir plano candidato > E07/E08 — evidências e requisitos faltantes. O JSON sanitizado distingue estados registrados, pares observados, candidatos estruturais registrados e alterações simuladas no plano completo (null se indisponível). Os estados do checklist E07 são NOT_PROVEN no runtime atual; E08 permanece INDETERMINATE independentemente da completude do replay. As contagens não representam prova autorizada, não fazem nova busca no acervo e não substituem os comprovantes locais. A saída não inclui identificadores, valores, hashes, nomes ou caminhos; categorias desconhecidas são agregadas. Não qualificar por envio desse JSON.

## OP10 — consulta bidirecional delimitada

Na revisão SQL, Evidências de qualificação abre uma consulta independente do replay. Reutiliza SQL→Definition e Definition→SQL, em transação somente leitura, até 2.000 registros por direção, paginação por chave. QUERY_EXHAUSTED significa fim da consulta e cardinalidade conciliada no recorte registrado; LIMIT_REACHED, ROW_COUNT_MISMATCH e QUERY_INCONSISTENT são explícitos. Não são cobertura semântica. Contagens se referem a registros observados, não identidades únicas ou total do domínio aprovado. Disponibilidade de retenção é metadado, não prova de bytes; nenhuma fonte é relida. O retorno agregado não contém valores, nomes, IDs, hashes ou caminhos e mantém E07 NOT_PROVEN, E08 INDETERMINATE. Não repetir diagnóstico sem nova hipótese nem promover observações. O plano continua disponível separadamente para verificar bytes.


## Aprovação do proprietário — 08/12/2026

E07 e E08: APPROVED_BY_OWNER, por declaração expressa registrada em decisions.md (OP23). Aprovação administrativa não é evidência técnica: E07 NOT_PROVEN e E08 INDETERMINATE até verificação efetiva do caso e escopo; não fabricar comprovação ou promoção de registros. Não solicitar nova aprovação administrativa dos mesmos gates. Preservar a validação específica de cada operação e a distinção entre construção estática e compatibilidade do terceiro.
