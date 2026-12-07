# OP10 — entrega para homologação parcial de análise

**Status atualizado em 07/12/2026:** aceite funcional parcial de análise declarado pelo proprietário (OP10, complementado por OP15). Não é liberação de geração, distribuição integral ou aceite final (#7/#8/#9/#10). O roteiro abaixo permanece como registro histórico e referência para futura verificação específica; não repetir a homologação já aceita.

## Identidade da entrega

- Aplicação: `48f975fb31e6d4cef17a5490e169912cc69ff4e1`.
- Registro: [op10-analysis-candidate.json](../releases/op10-analysis-candidate.json).
- [Artefato OP10](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47816664547/artifacts/16058016704), ZIP interno `OP10-HOMOLOGATION-PREP-candidate.zip`, SHA-256 interno `f0dd2bdc2c6fbaec2b25c7a77d67cdb20fc9fb5315c387187ea4ffc6213b26d0`.
- [CI aplicação](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47816664547) e [CI consumo](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47817190101): SUCCESS, 143/143 testes focais, cadeia de consultas no runtime instalado PASS. Não repetir regressão, build, MOTW, benchmark ou DACL OP7-R3.
- OP3 preservada. Schema v7, nenhuma migração. E07 NOT_PROVEN, E08 INDETERMINATE.

## Única sessão local agrupada

Usar Windows PowerShell 5.1 não elevado, Python 3.13, repositório confiável atualizado e ZIP baixado do artefato fixado. Selecionar pais locais existentes e privados para código e dados, externos ao repositório e aos workspaces/instalações existentes. Não colocar arquivos corporativos na pasta de código. O novo procedimento não baixa, reconstrói, ajusta ACL, apaga ou sobrescreve nada.

```powershell
$ErrorActionPreference = 'Stop'
$Package = Read-Host 'Caminho absoluto do ZIP OP10 baixado'
$CodeParent = Read-Host 'Diretorio pai local existente para codigo'
$DataParent = Read-Host 'Diretorio pai local existente e privado para novo workspace'
py -3.13 -B -I scripts/handoff-op10.py --package $Package --install-parent $CodeParent --workspace-parent $DataParent --launch
if ($LASTEXITCODE -ne 0) { throw 'Handoff recusado ou sessao falhou. Preserve os objetos locais; nao contorne controles.' }
```

Sem `--launch` e sem `--workspace-parent`, o comando apenas prepara a instalação. Com lançamento explícito, o procedimento usa o staging existente, cria um workspace novo exclusivo e delega os controles do workspace ao runtime. Não reabre a base OP3 ou adota uma base existente. Recusa instalação já existente; não apague para repetir. Para instalação OP10 previamente verificada e preservada, utilizar a entrada `runtime/python.exe -B -m bs_skye_workbench workbench-analysis --workspace "novo caminho dedicado"` diretamente, conforme [manual operacional](operational-analysis.md). A abertura de acervo existente é procedimento separado, com encerramento, backup privado e autorização local expressa, não parte da automação. Não repetir importações para fabricar evidência. Se não houver caso positivo novo/autorizado, usar somente revisão já autorizada se disponível localmente; não presumir E07/E08.

### Matriz de aceite parcial

Verificar somente o escopo relevante e autorizado. PASS significa observação efetivamente realizada; N/A quando o cenário não está presente; UNKNOWN quando não verificado; FAIL quando há defeito.

| ID | Conferência | Critério |
|---|---|---|
| H01 | Sessão Windows e navegação | Entrada, central, encerramento pela interface; sem uso de administrador |
| H02 | Catálogo/revisão persistida | Ambiente e ocorrências coerentes; detalhes de Definition e default acessíveis |
| H03 | Inventário SQL e origem | Todas as ocorrências do recorte acessíveis, fonte retida conferida ou indisponibilidade explícita |
| H04 | Evidências bidirecionais | Contagens, limites e divergências explícitos; não promover recorte observado a cobertura |
| H05 | Plano e fila | Quando disponível, digest/ordem/blocos/linhas e filtros coerentes; quando indisponível, não apresentar PASS fictício |
| H06 | Original e resultado simulado | Conferir valores preenchidos protegidos, ativos mantidos, alteração simulada somente quando aplicável, alertas e linhas |
| H07 | Histórico | Execuções/auditoria acessíveis, data São Paulo; consultas não representam execução de geração |
| H08 | Segurança funcional | Geração BLOCKED; nenhuma aprovação/exportação real, execução SQL ou modificação dos originais |

A homologação parcial pode avaliar corretamente um caso negativo/indeterminado. Não declarar funcionalidades não exercitadas como PASS. O responsável deve declarar expressamente aceite parcial, aceite com ressalvas ou rejeição e registrar apenas observações sanitizadas. Encerramento normal do processo não é aceite.

### E07/E08 — evidência crítica na mesma sessão, se disponível

Esta parte é independente da matriz H01–H08. A evidência pode vir de novo par real autorizado ou do acervo existente com prova semântica adicional. O responsável autorizado deve validar localmente os originais, identidade e revisão, escopo, casos não suportados/ambíguos e cobertura; conservar comprovantes privados. Não repetir investigação equivalente do atributo anteriormente ausente. Os totais do dossiê OP10 são observacionais, não uma certificação de cobertura. Sem novo insumo, registrar UNKNOWN e preservar o bloqueio. Nenhum checklist autoriza geração ou dispensa prova.

### Retorno único sanitizado

Copiar somente os estados abaixo, preenchidos após a verificação; nenhum identificador, nome, caminho, hash de dado real, valor, arquivo, screenshot ou log bruto. Não copiar as linhas LOCAL_ONLY do console. Os estados E07/E08 não são promovidos automaticamente pelo procedimento.

```text
H01 sessão:
H02 catálogo:
H03 inventário:
H04 evidências:
H05 plano/fila:
H06 prévia:
H07 histórico:
H08 segurança:
Aceite parcial: ACCEPTED / ACCEPTED_WITH_LIMITATIONS / REJECTED / NOT_REVIEWED
Definitions no escopo:
Scripts no escopo:
Blocos observados:
Candidatos estruturais:
Alterações simuladas:
E07 caso real autorizado:
  contexto/revisão/proveniência coerentes:
  raiz exata/única:
  atributo exato/único:
  brick coerente:
  Text-ID coerente:
  default direto não vazio:
  literal originalmente vazio e bloco autorizado:
E08 escopo aprovado:
  SQL → Definition determinada/completa:
  Definition → SQL determinada/completa:
  falhas/ambiguidades/itens desconhecidos resolvidos:
Geração: BLOCKED
```

Para cada item E07/E08: PASS/FAIL/UNKNOWN com evidência autorizada local. Números desconhecidos permanecem UNKNOWN; não preencher zeros fictícios. Após retorno, avaliar a evidência efetiva e a decisão do proprietário antes de integrar autoridade operacional. Não publicar dados reais, não executar SQL, não fechar #7/#8/#9/#10 pela simples entrega deste roteiro.

## Evidência da entrega do handoff

[CI 47819741689](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47819741689) SUCCESS: 6/6 testes focais de orquestração com mocks, sem sessão real, no commit `c168c934829627c2c227e3c64548f5b048068554`. O roteiro e pacote estão disponíveis para homologação parcial, não aceitos. A validação humana agrupada permanece necessária; E07/E08 não foram promovidos. Não repetir testes sintéticos já aprovados.

## Consolidação do aceite OP10 + OP15 (07/12/2026)

O proprietário aprovou os demais itens OP10 e posteriormente confirmou que Criar lote de Definitions está disponível e funcionando no OP15. O candidato OP15 está fixado em [registro OP15](../releases/op15-analysis-candidate.json), aplicação `9ef33339fd6fb22f32cecde0799ac225a74b0ce1`, [artefato 16070358122](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47844226087/artifacts/16070358122). CI de aplicação e consumo (47844226087 e 47844810698) success, reconsultados. Instalação local reportada PASS, 97 arquivos, extração/no-overwrite PASS, transporte OUTER, geração BLOCKED. Aceite focal suficiente para #15. Não há retorno granular H01–H08, nem comprovação individual das etapas do lote, nem causa raiz confirmada; não inventar esses resultados. A declaração global cobre o escopo funcional de análise informado, não prova nova de desempenho/segurança nem E07/E08. Ver [manual operacional](operational-analysis.md) para uso versionado. Não repetir instalação ou importações já concluídas. #10 permanece aberta para aceite integral.
