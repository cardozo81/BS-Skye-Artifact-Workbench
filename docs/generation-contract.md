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

O corpo SQL observado está no interior do comentário autorizado. Preservar o envelope e seus bytes, inclusive delimitadores, até que o contrato de geração prove explicitamente o tratamento esperado. Não interpretar o comentário como autorização para descomentar a instrução; não remover delimitadores nem inserir texto fora da projeção. A saída operacional permanece bloqueada; revisão estrutural recuperada não confirma dialeto, capacidade, codec ou caso positivo real.


## Vinculação ao lote confirmado (#11)

A futura revisão/aprovação deve fixar revisão de lote de Definitions, IDs das versões/snapshots e respectivas identidades/hashes, ocorrências dos SQLs, ordem, escopo, ambiente, evidências e versão das regras. Alterar o filtro salvo ou importar nova Definition não muda o lote anterior. A associação automática é por bloco, admitindo relação N:N entre scripts e Definitions; um script original gera no máximo uma cópia por ocorrência no pacote, inclusive se referenciar várias Definitions. Preservar todos os scripts inalterados quando a geração for autorizada. Não criar cópias por vínculo nem transformar ausência de vínculo ou ambiguidade em autorização. Garantir disponibilidade e integridade dos bytes originais SQL antes da aprovação; a proveniência legada não implica retenção binária. Gate #7 e autorização #8 inalterados.
