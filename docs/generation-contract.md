# Contrato candidato — relatório e arquivos .sql (O3)

## Situação e rastreabilidade

O requisito canônico de architecture.md e issue #8 exige preservar originais, modificar exclusivamente a projeção vazia autorizada de value_field, manter expressão geradora, guard NOT EXISTS e demais bytes, e emitir pacote completo com manifesto e auditoria. A implementação de O2 é somente análise. Nenhum codec, função geradora ou regra de equivalência foi comprovado. Não há geração de saída .sql nesta fase. Os .sql de gate-o2 são entradas sintéticas, não arquivos de saída.

## Matriz de revisão

| Requisito | Evidência O2 | Gate pendente |
|---|---|---|
| Resumo de carga com ambientes, resultado e histórico | Consulta/preview candidato | Aceite técnico Windows |
| Cobertura bidirecional raiz e atributo | Observações paginadas, globais indeterminadas | Papéis reais, brick/Text-ID e cobertura completa #7 |
| Diferenciar vazio, preenchido e expressão | Classificação lexical de value_field | Tipo/codec e definição operacional de vazio #7 |
| Revisão e autorização por operação | Geração explicitamente bloqueada | Revisão vinculada a carga, snapshots/hash, operador e autorização #8 |
| Não alterar original | Transporte somente leitura; offsets/hash | Verificação dos originais antes/depois #8 |
| Preservar expressão geradora e NOT EXISTS | Spans estruturais; nenhuma reescrita | Reconhecimento semântico, diff binário #7/#8 |
| Copiar scripts inalterados byte a byte | Não implementado | Teste de pacote completo e hash #8 |
| Alterar só value_field comprovadamente vazio | Não implementado | Codec, patches não sobrepostos e autorização #8 |
| Manifesto, pacote e auditoria | Histórico de análise persistido | Manifesto de saída e publicação atômica #8 |
| Distribuição portátil | Não liberada | #9/#10 |

## Desenho proposto para futura saída

Somente após #7 e autorização explícita: revisar todos os itens e alterações previstas; confirmar origem/destino, escopo completo e determinado, identidade e valor direto não vazio, ausência de conteúdo no destino, limites do tipo, codec comprovado, expressão geradora e guard originais. Vincular aprovação à versão de regra, carga, hashes e offsets; se qualquer premissa mudar, invalidar aprovação. Reabrir cada fonte somente leitura e validar hash antes de copiar. Aplicar patches estritamente delimitados por byte, sem reformatar, normalizar newline ou reserializar script; preservar BOM/encoding; recusar sobreposição ou offset fora do intervalo. Scripts sem alteração entram no pacote com identidade binária comprovada.

Proposta ainda não homologada: criar diretório novo e privado, externo ao repositório e aos originais, com um arquivo .sql por ocorrência e nomes derivados de identificadores internos, sem colisões nem sobrescrita. Manifesto privado relaciona original/saída, hash, ordem, ambiente, quantidade de mudanças e decisão; relatório de alterações separado dos scripts. Publicar pacote completo apenas após verificações, por mecanismo atômico a provar no Windows; falha deve impedir pacote final utilizável. Nenhum banco de origem é acessado nem SQL executado. Formato final de nomes/estrutura e política de exportação de relatório ainda sujeitos ao aceite de #8. Não criar arquivo executável de saída como substituto de evidência real.

## Restrição recuperada do diagnóstico v0.3

O corpo SQL observado está no interior do comentário autorizado. Preservar o envelope no modo análise. A instrução funcional posterior do proprietário delimita futura ativação: somente descomentar o bloco específico autorizado cujo value_field seja não vazio; ver regra vigente abaixo. Não remover delimitadores nesta fase. A saída operacional permanece bloqueada; revisão estrutural recuperada não confirma dialeto, capacidade, codec ou caso positivo real.


## Vinculação ao lote confirmado (#11)

A futura revisão/aprovação deve fixar revisão de lote de Definitions, IDs das versões/snapshots e respectivas identidades/hashes, ocorrências dos SQLs, ordem, escopo, ambiente, evidências e versão das regras. Alterar o filtro salvo ou importar nova Definition não muda o lote anterior. A associação automática é por bloco, admitindo relação N:N entre scripts e Definitions; um script original gera no máximo uma cópia por ocorrência no pacote, inclusive se referenciar várias Definitions. Preservar todos os scripts inalterados quando a geração for autorizada. Não criar cópias por vínculo nem transformar ausência de vínculo ou ambiguidade em autorização. Garantir disponibilidade e integridade dos bytes originais SQL antes da aprovação; a proveniência legada não implica retenção binária. Gate #7 e autorização #8 inalterados.


## Regra vigente de alteração restrita — decisão do proprietário

Esta seção prevalece sobre hipóteses anteriores de edição. Apenas no futuro #8, após #7 concluída e autorização específica por operação, poderá ser considerada a remoção dos delimitadores externos do comentário de um bloco Add attribute reconhecido e autorizado, quando value_field for não vazio. Preservar o cabeçalho de comentário de linha, os bytes internos do SQL, expressão geradora, argumentos, condição NOT EXISTS, versão de raiz, demais instruções e todos os demais comentários. Não descomentar globalmente, não reformatar, não reescrever SQL ativo, não alterar originais. Um bloco sem default comprovado (ou com default vazio) deve ser ignorado e mantido como está, sem ser contado como erro; ausência de identidade ou referência não resolvida não é ausência comprovada de default. A revisão deve evidenciar a decisão por bloco. Não descomentar por mera presença de texto quando identidade, escopo ou regra estiverem indeterminados.

O contrato anterior previa preencher exclusivamente o literal vazio com default direto não vazio. A autorização mais recente delimita edição à remoção do comentário; por prudência, não inferir autorização adicional para preencher ou alterar value_field. Antes da implementação de geração, esclarecer se o preenchimento de literal vazio por default comprovado segue autorizado como única substituição interna adicional. Até lá, bloco originalmente vazio permanece inalterado; não substituir valor preenchido em hipótese alguma. Se autorizado depois, somente ativar após valor resultante comprovadamente não vazio e codec/identidade/gates satisfeitos. Não usar autorização de regra como liberação operacional.

Prefixos de texto %{{, %{, %( ou ( são alerta funcional de possível expressão Skye, não erro, nem autorização para execução ou interpretação. Registrar arquivo, ocorrência, linhas do bloco e do valor, origem (SQL ou default), prefixo e estado de revisão humana. Manter conteúdo integral privado e preservado. Não bloquear análise pela presença de expressão, mas não automatizar decisão de ativação enquanto a revisão exigida estiver pendente. Nenhum SQL será editado, descomentado, gerado ou executado em OP1.


## Esclarecimento funcional posterior do proprietário

O proprietário reiterou que o resultado desejado inclui a aplicação do Default Value no bloco SQL correspondente e o ajuste do comentário específico. Portanto, o escopo funcional futuro admite duas edições estritamente delimitadas: substituir somente a projeção value_field originalmente comprovada como literal vazio por default direto preenchido e representável; remover somente os delimitadores externos do comentário desse bloco autorizado quando o valor resultante for comprovadamente não vazio. Não sobrescrever valores existentes. Ausência/vazio do default mantém bloco inalterado; função/ambiguidade/espaços significativos exigem revisão conforme evidência. A classificação provável não comprova tipo físico, aspas ou codec. Este esclarecimento resolve a dúvida de alcance da substituição interna, não autoriza implementação/liberação de geração antes de #7/#12 concluídas e aprovação específica em #8. Preservar originais, bytes não autorizados, guard, expressão geradora, todos os scripts e auditoria. OP2-A entrega diagnóstico e proposta conceitual somente leitura, não SQL executável nem patches.


## Fundamentos de verificação independentes — OP2-R2

Por autorização do proprietário para avançar no escopo de baixo risco sem acesso à máquina Windows, foram acrescentados componentes somente de verificação, reutilizáveis futuramente nas etapas R3/R4/R5. Não constituem início da geração operacional nem alteram as dependências de #8.

- `source_preflight.verify_review_sources`: usa inventário ordenado e bytes retidos com validação de integridade já existente; replay estático pelo parser atual, comparação de encoding, estado/código, ordem e quantidade de blocos, papéis, projeções e offsets de byte; confirma envelope e literal vazio nos limites observados. Distingue ausência, duplicidade de ocorrência, divergência e replay limitado/não suportado. Trabalha em transação de leitura sob o lock do workspace mantido pelo chamador, sem abrir originais. Resultado transitório, sem SQL ou conteúdo privado na saída. `all_records_match` significa exclusivamente concordância dos registros com o parser, inclusive quando a forma é limitada ou não suportada, não cobertura semântica. Cobertura permanece INDETERMINATE e geração BLOCKED.
- `byte_verification.verify_byte_changes`: compara bytes originais e bytes candidatos fornecidos pelo chamador com uma lista explícita de substituições/remoções. Rejeita limites inválidos, sobreposição, ordem incorreta, bytes esperados divergentes, edições sem efeito e mudanças fora das faixas. Confirma identidade de scripts inalterados e calcula recibo de hashes/tamanhos. Não cria bytes candidatos, não determina faixas autorizadas ou codec e não publica arquivos.
- `byte_verification.verify_complete_batch`: exige inventário esperado não vazio, ocorrências distintas e ordem exata, confirma tamanho/hash do original e verifica todos os pares de bytes. Detecta ausências, extras, duplicação e reordenação; permite ocorrências distintas com conteúdo original idêntico. Devolve recibos somente se o lote inteiro passar. Os recibos não são manifesto publicado, aprovação, prova de atomicidade ou autorização. Nenhuma integração com endpoint, UI ou geração neste lote.

Os testes sintéticos das invariantes isoladas passaram (12 casos) em Python 3.13.5/SQLite 3.46.1, e os blobs dos quatro arquivos correspondem aos arquivos testados. Três testes de integração do serviço com parser e catálogo reais do projeto (fixtures exclusivamente sintéticas) foram preparados em test_review_plan.py; não executados nesta etapa. Não houve mudança de schema, fluxo operacional, codec, aprovação, exportação, escrita de SQL ou execução de scripts importados. Os gates de #7/#12 continuam indispensáveis antes de implementar geração; futura autorização por operação e verificação Windows continuam obrigatórias.


## Visualização do futuro lote de saída — solicitação do proprietário

A #8 deverá apresentar código original e resultado de cada ocorrência com destaque SQL e navegação por linha/bloco, inclusive scripts inalterados. Contadores distintos por arquivo e no lote: comentados na origem, ativos na origem, efetivamente descomentados pela operação, comentados mantidos e descomentados que exigiram revisão humana, com vínculo entre linhas originais/resultantes, motivos e estado de revisão. Usar manifesto/recibos de alterações efetivamente verificadas, não inferir descomentário por contagem de marcadores ou comparação nominal. Preservar contrato de autorização, revisão humana anterior à ativação quando exigida, byte changes, ordem/completude e todos os gates #7/#12. O visualizador original OP2-R3-V não cria saída, não executa SQL e não abre #8.

## Simulação de construção — contrato revisado (07/12/2026)

Sem liberar geração operacional, permitir simulação transitória por script e resumo do inventário. Source replay, candidato estrutural registrado e reavaliado no escopo, rejeição de duplicidade, leitura integral limitada do Default Value, codec candidato, três edições estritas (dois delimitadores e literal originalmente vazio), verificação independente por bytes e replay lexical da prévia. Não escrever arquivos, criar plano aprovável, emitir pacote ou executar SQL. Não considerar cobertura determinada ou correspondência confirmada. Interface original/resultado simulado, linhas, motivos, representação e alertas cumulativos, inclusive SQL existente mantido. Possível expressão Skye permanece inalterada; revisão humana obrigatória antes de ativação. Outros alertas lexicais não implicam conversão automática.

Vazio = ausência de caracteres. Definition não tem NULL semântico; a string NULL é texto. SQL NULL é expressão, não literal vazio. Espaços isolados, início/fim com brancos Unicode, caracteres de controle/formato são preservados e sinalizados; espaços internos comuns não sinalizam alerta. Não realizar trim nem conversão decimal do conteúdo. ASCII imprimível seguro: aspas simples e duplicação de apóstrofos; conteúdo especial: representação ASCII _utf8mb4 X'...' candidata, reversível localmente, sem certificação do terceiro. NUL e Unicode inválido são recusados. Limites de 4096 caracteres por default, 128 blocos por script, 8 MiB de resultado e 32 MiB/1024 blocos por resumo são limites de interação, não capacidade de value_field. Relatar indisponibilidade ou subconjunto observado, nunca tratar ausência de prévia como sucesso. Scripts sem marcadores observados e replay limitado mas sem blocos são mostrados idênticos, sem alegar cobertura.

O produto-alvo #8 permanece pacote completo aprovado por operação, manifesto e auditoria, staging/publicação atômica e integridade da revisão; simulação não substitui gates. A geração real só poderá qualificar a construção estática, não execução/armazenamento no terceiro.

