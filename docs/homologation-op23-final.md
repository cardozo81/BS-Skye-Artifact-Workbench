# OP23 — homologação integral de geração estática (Windows)

Candidato de código para homologação, não certificado para produção ou execução
no fornecedor. E07/E08 aprovados administrativamente pelo proprietário em
08/12/2026. O gate de evidência técnica continua por revisão e é verificado
localmente. Não enviar dossiê, hash de insumo, SQL, Definition, caminho ou log
privado ao GitHub/ChatGPT. Nenhuma conexão/execução SQL.

## Preparação local única

Encerrar a sessão anterior. Fazer backup consistente privado de todo o workspace
com aplicação fechada. Instalar somente o candidato pinado em diretório de código
novo e usar INICIAR-UI-V2.cmd. Schema v7 preservado; a raiz dedicada ganha
generation-data somente quando há aprovação. Versões antigas recusam esse novo
subdiretório: para rollback, usar exclusivamente a cópia íntegra anterior, sem
apagar/mesclar journal, sem restaurar sobre a base ativa. O caminho de saída
é privado e local; nenhuma saída é colocada nos Downloads automaticamente.

## Dossiê de evidência independente

O responsável técnico autorizado deve confirmar a origem e autenticidade do
dossiê a partir dos insumos e documentação de migração da fonte autorizada.
O Workbench não autentica o fornecedor, assinatura ou cadeia externa;
confere a concordância exata com o acervo e o plano estático fresco. Não
preencher o dossiê copiando resultados do próprio Workbench como se fossem
inventário independente. Os campos reference identificam os comprovantes locais
de contexto/revisão/proveniência e cobertura, que devem permanecer sob custódia
do responsável. A aprovação geral não é um dossiê. Não há flag de bypass.

Formato UTF-8 JSON, máximo 512 KiB, sem chaves duplicadas. Exemplo estrutural
abaixo, com placeholders que precisam ser substituídos pelos dados autorizados.
O SHA-256 de cada ZIP/SQL é calculado sobre bytes integrais dos originais
autorizados (PowerShell Get-FileHash -LiteralPath ... -Algorithm SHA256,
hex minúsculo); não sobre nomes, visualizações ou arquivos gerados.
O hash do default E07 é SHA-256 dos bytes UTF-8 do texto direto integral
resolvido do XML, sem trim, sem BOM e sem normalização. UUIDs em forma
canônica minúscula. A carga E07 pode ser a atual ou outra revisão real positiva
do mesmo contexto, permitindo lotes posteriores sem mudanças.

```json
{
  "kind": "BS_SKYE_AUTHORIZED_EVIDENCE_V1",
  "e07": {
    "reference": "referência privada autorizada do caso e revisão",
    "load": 1,
    "definition_sha256": "<64 hex>",
    "script_sha256": "<64 hex>",
    "root": "<uuid>",
    "attribute": "<uuid>",
    "brick": "<uuid>",
    "text_id": "<identificador literal>",
    "default_sha256": "<64 hex>"
  },
  "e08": {
    "reference": "referência privada autorizada do inventário bidirecional",
    "context": ["DEV", "UAT"],
    "definitions": ["<64 hex>"],
    "scripts": [["<64 hex>", 1, 0, "REVIEW"]],
    "attributes": [["<root uuid>", "<attribute uuid>", "MAPPED"]]
  }
}
```

- definitions: todos os ZIPs selecionados em ordem exata.
- scripts: todos os SQLs selecionados em ordem exata; [hash, número de blocos
  Add attribute comentados, número de ativos, REVIEW ou PRESERVE_ONLY].
  PRESERVE_ONLY é exclusivamente replay limitado sem bloco comentado, nenhum
  marcador desconhecido, nenhum edit e identidade binária. Ativos na origem
  sempre preservados. Não confundir com cobertura do universo de SQL arbitrário.
- attributes: todos os ProductPolicyAttribute atuais dos Products selecionados,
  pares únicos raiz/atributo; MAPPED quando há bloco comentado no escopo,
  OUTSIDE_MIGRATION quando a fonte autorizada documenta exclusão. Ausência
  observada não é exclusão. Limite 2.000 atributos; não fracionar um escopo
  inseparável para contornar o limite.
- E07: conferir par exato único, brick, Text-ID, default direto não vazio,
  literal original vazio, comentário autorizado e provenance/revisão.
  A simulação deve produzir ajuste real no caso positivo.
- E08: nenhuma Definition/script falho, atributo desconhecido, par repetido,
  motivo não resolvido ou divergência aceita. A revisão deve ter o escopo
  integral esperado na fonte autorizada. A compatibilidade com tipo de coluna,
  charset, SQL mode ou importador do fornecedor não é certificada.

## Sessão focal final

1. Abrir a revisão SQL existente na UI-V2. Conferir plano e qualificação.
   Se não existir caso E07 positivo local, importar somente novo par coerente
   autorizado, sem repetir o conjunto negativo anterior.
2. Conferir todas as ocorrências, originais/resultados e alertas; marcar
   cada script e bloco, depois declarar conferência integral. Selecione o
   dossiê autorizado e use Validar evidências e preparar aprovação.
3. Conferir o resumo. A aprovação explícita persiste uma intenção específica;
   ainda não publica. Gerar SQL exige confirmação separada. Alteração do
   plano/evidência/ator/versão invalida a autorização. Revogar antes do preparo.
4. Gerar SQL. O ZIP completo é publicado na pasta privada indicada pelo
   resultado, contendo todos os SQL, manifesto, plano, revisão, relatório,
   auditoria e referências de qualificação por hash. Conferir localmente
   original e resultado, contagens, nenhuma alteração fora dos três
   intervalos autorizados, guard/gerador preservados e scripts mantidos
   byte a byte. Não executar SQL.
5. Encerrar/reabrir a aplicação e usar Verificar / recuperar no histórico.
   Conferir integridade, estados e auditoria. Não forçar publicação se
   armazenamento falhar; nenhum overwrite. Um segundo publish é recusado.
   Operações interrompidas podem ser verificadas; estado histórico de
   execução não é reescrito. Versões diferentes não validam intenção antiga
   automaticamente; preservar pacote e instalação correspondente.
6. Se houver revisão conclusiva sem ajustes, verificar pacote integral
   preservado; não exigir caso positivo nessa mesma revisão.
7. Retornar apenas estados e contagens sanitizados (sem caminhos/hashes/IDs).
   Não alterar ACL, não elevar privilégios, não ignorar bloqueios. Se dossiê
   incompleto, divergência ou ausência de caso positivo, relatar código fixo
   e manter a geração bloqueada.

CI sintética usa adaptador de armazenamento descartável e não comprova a
autenticidade de dados reais ou DACL da integração na estação. O mecanismo
privado OP7-R3 já foi aceito isoladamente; a sessão final deve validar a
integração não elevada. A publicação por operação é autoridade do journal;
auditoria da base é reconciliada e não constitui transação física NTFS/SQLite.

## R1 — diagnóstico antes de qualificar

Na tela Resultado da análise, os motivos registrados aparecem com contagem, e Abrir plano de geração SQL acessa o plano fresco sem reimportar. A disponibilidade é específica da revisão: pré-condições locais recusadas ou atendidas, nunca E07/E08 técnico aprovado por contagem. Se houver bloqueio, consultar diagnóstico por bloco/atributo; confirmar UUID, versão, brick, Text-ID e default; não substituir por similaridade. No histórico, Verificar / recuperar valida novamente aprovação e evidência antes de oferecer Gerar SQL. Aprovações antigas de outra versão podem ser revogadas mas não reutilizadas; pacotes já publicados devem ser verificados com a versão original. Não há alteração do acervo ou novo requisito administrativo.
