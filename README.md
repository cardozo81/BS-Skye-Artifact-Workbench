# BS Skye Artifact Workbench

Bancada local de engenharia para catalogar Definitions e correlacioná-las estaticamente com SQL. Windows, offline, Python 3.13 e SQLite. Central HTML local única, com módulos independentes e auditoria transversal sobre um núcleo compartilhado.


## Comece aqui — uso em outra máquina Windows (UI-V2-R1)

Versão recomendada para novas Definitions: **UI-V2-R1**, aceita pelo proprietário em 07/12/2026, aplicação 3cf97b2aa32f0661d4ef659bc53a0751b6fab367, núcleo OP15. [Aceite e limites](docs/design/ui-v2/homologation.md#7-consolidação-do-aceite-focal-r1--07122026).

### 1. Requisitos

Windows x64 (amd64), navegador local Edge/Chrome compatível, usuário comum (não executar como administrador), disco fixo local NTFS e espaço suficiente. Código e workspace devem ficar em diretórios separados, sem UNC, rede, junctions ou reparse points. O aplicativo é portátil e inclui Python 3.13.14 e SQLite: **não precisa instalar Python, Git, SQLite ou servidor web para executar uma pasta de aplicação já preparada**. A operação é local e offline. Respeite as políticas de TI da estação.

### 2. Transferir a aplicação já verificada (recomendado)

1. Encerre a sessão na origem e localize a pasta versionada BS-Skye-3cf97b2aa32f, com manifesto, inicializadores, runtime e src. Utilize somente a instalação cuja integridade foi comprovada pelo staging oficial ou pela verificação local R1. Se houver dúvida, verifique novamente na origem.
2. Na origem, calcule o SHA-256 do manifesto da instalação verificada. Ajuste o caminho de exemplo e guarde o resultado por meio confiável, independente da cópia:

```powershell
$Origem = 'C:\BS-Skye-Code\BS-Skye-3cf97b2aa32f'
(Get-FileHash -LiteralPath (Join-Path $Origem 'manifest.json') -Algorithm SHA256).Hash
```

3. Na nova máquina, crie a pasta %LOCALAPPDATA%\BS-Skye-Code (ou outra pasta privada local adequada). Copie a pasta BS-Skye-3cf97b2aa32f inteira para ela por meio autorizado, sem mesclar ou sobrescrever pasta existente. Copie **somente o código**; não copie banco, workspace, logs, configurações privadas, dados ou ACLs de outro usuário.
4. Antes de iniciar, confirme a integridade da cópia. Execute em PowerShell não elevado, ajustando o caminho caso tenha escolhido outro destino. Informe o hash confiável do manifesto obtido na origem (não o hash do ZIP):

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $App = Join-Path $env:LOCALAPPDATA 'BS-Skye-Code\BS-Skye-3cf97b2aa32f'
    $Expected = (Read-Host 'SHA-256 do manifesto na origem').Trim()
    if ($Expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'HASH_FORMAT' }
    $Root = Get-Item -LiteralPath $App -Force
    if (-not $Root.PSIsContainer) { throw 'INSTALL_DIRECTORY' }
    for ($Dir = $Root; $null -ne $Dir; $Dir = $Dir.Parent) {
        if ($Dir.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'INSTALL_REPARSE'
        }
    }
    $Pending = New-Object 'System.Collections.Generic.Stack[System.IO.DirectoryInfo]'
    $Pending.Push($Root)
    $Files = @()
    while ($Pending.Count -gt 0) {
        $Folder = $Pending.Pop()
        foreach ($Item in (Get-ChildItem -LiteralPath $Folder.FullName -Force)) {
            if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw 'INSTALL_REPARSE'
            }
            if ($Item.PSIsContainer) { $Pending.Push($Item) }
            else { $Files += $Item.FullName.Substring($Root.FullName.Length + 1).Replace('\','/') }
        }
    }
    $ManifestPath = Join-Path $App 'manifest.json'
    if ((Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256).Hash -ne $Expected) {
        throw 'INSTALL_MANIFEST'
    }
    $Manifest = Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $Entries = @($Manifest.files.PSObject.Properties)
    if ($Manifest.commit -ne '3cf97b2aa32f0661d4ef659bc53a0751b6fab367' -or $Entries.Count -ne 104) {
        throw 'MANIFEST_IDENTITY'
    }
    $Names = @('manifest.json') + @($Entries | ForEach-Object { $_.Name })
    if ($Files.Count -ne $Names.Count -or (Compare-Object -ReferenceObject $Names -DifferenceObject $Files -CaseSensitive)) {
        throw 'INSTALL_INVENTORY'
    }
    foreach ($Entry in $Entries) {
        $Path = Join-Path $App ($Entry.Name.Replace('/','\'))
        if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Entry.Value) {
            throw 'INSTALL_FILE_HASH'
        }
    }
    'PORTABLE_COPY_BYTES PASS'
}
```

Esta conferência verifica identidade, inventário e bytes dos 104 arquivos mais manifesto; não equivale ao staging formal (por exemplo, não verifica hardlinks ou diretórios vazios). Em caso de divergência, preserve a pasta, não execute e obtenha cópia íntegra. O código de conferência está documentado, mas ainda não foi executado na nova estação. Para nova instalação com verificação formal, use a opção abaixo.

### 3. Alternativa — preparar uma instalação nova pelo staging oficial

[Baixar pacote R1](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47877469062/artifacts/16084918514) (artefato 16084918514, login no GitHub pode ser necessário). [Pin oficial](releases/ui-v2-r1-analysis-candidate.json). SHA-256 do ZIP interno UI-V2-OP15-candidate.zip: 6f8166642d4ce2632e69265db8cec6b78014509a40800efc767a34d9229287fa. Não confundir com a UI-V2 anterior de mesmo nome. Retenção do artefato prevista até 06/01/2027; preserve uma cópia íntegra.

Na máquina de preparação Windows, com Python 3.13 disponível e clone confiável atualizado, execute a partir da raiz do repositório:

```powershell
$CodeParent = Join-Path $env:LOCALAPPDATA 'BS-Skye-Code'
New-Item -ItemType Directory -Path $CodeParent -Force | Out-Null
$Package = Read-Host 'Caminho absoluto do ZIP oficial R1'
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate uiv2r1 --package $Package --install-parent $CodeParent
if ($LASTEXITCODE -ne 0) { throw 'Staging recusado; nao inicie a aplicacao.' }
```

O staging aceita o ZIP externo ou interno, verifica o pin e extrai sem sobrescrita. Exigir status PASS, extraction PASS, no_overwrite PASS, workspace NOT_OPENED e commit R1. O destino é BS-Skye-3cf97b2aa32f. Se INSTALL_EXISTS, não apagar nem sobrescrever: verificar antes de reutilizar. A preparação pode ocorrer na própria nova máquina se tiver os pré-requisitos, ou na origem seguida da transferência da seção 2. Git e Python global são necessários apenas conforme o procedimento de preparação, não para a execução do aplicativo portátil.

### 4. Iniciar a aplicação

Na nova máquina, execute INICIAR-UI-V2.cmd com duplo clique, ou:

```powershell
$App = Join-Path $env:LOCALAPPDATA 'BS-Skye-Code\BS-Skye-3cf97b2aa32f'
& (Join-Path $App 'INICIAR-UI-V2.cmd')
```

O navegador abre a Central local. O launcher utiliza %LOCALAPPDATA%\BS-Skye-Workbench-Data. Para separar as novas Definitions de qualquer acervo anterior, pode-se iniciar explicitamente um workspace novo:

```powershell
$App = Join-Path $env:LOCALAPPDATA 'BS-Skye-Code\BS-Skye-3cf97b2aa32f'
$Workspace = Join-Path $env:LOCALAPPDATA 'BS-Skye-Definitions-Novo'
& (Join-Path $App 'runtime\python.exe') -B -m bs_skye_workbench workbench-analysis --ui v2 --workspace $Workspace
```

Na primeira abertura, o workspace deve ser novo ou vazio e ter pai existente, sujeito aos controles de segurança; nas próximas sessões, reutilize o mesmo workspace autorizado para preservar o histórico. Não transfira banco de outro usuário nem altere marcadores ou ACLs. Não force permissões em caso de recusa. INICIAR.cmd abre o legado; nunca abra duas sessões simultâneas no mesmo workspace.

### 5. Importar novas Definitions

1. Central → Catálogo de Definitions → importação/nova carga.
2. Selecione os ZIPs autorizados de Definitions (não o ZIP da aplicação), sem descompactá-los manualmente. Informe a origem DEV/UAT/SIT/HF/PRD e processe.
3. Consulte o Catálogo, versões, campos, propriedades, defaults, relacionamentos e histórico. Nova importação cria nova ocorrência; reutilizar uma versão existente não exige reimportação.
4. Opcional: selecione versões no Catálogo, crie e confirme lote de Definitions; em Revisão SQL, selecione o lote confirmado, informe os ambientes pertinentes e anexe os SQLs correspondentes. Consulte diagnóstico geral, Evidências de qualificação e simulação/plano candidato quando disponíveis. Também existe o fluxo ZIP + SQL. **SQL não é necessário para catalogar Definitions.**

Para E07/E08, use par real autorizado da mesma revisão/contexto e siga o [protocolo de qualificação](docs/sql-evidence-gate.md). Não executar, gerar ou exportar SQL operacional nem conectar ao banco do fornecedor. E07 NOT_PROVEN, E08 INDETERMINATE, geração BLOCKED.

### 6. Encerramento e dados

Use Encerrar sessão na interface ou Ctrl+C no console; fechar somente a aba não encerra o servidor. Histórico permanece no workspace local. Faça backup privado após encerrar a sessão conforme [manual operacional](docs/operational-analysis.md#atualização-e-backup). Não publique arquivos, bancos, dados, UUIDs, caminhos ou logs reais no GitHub. A nova estação ainda requer confirmação de abertura e importação autorizada, não repetição de toda a homologação. Distribuição integral (#9) permanece pendente.


## Estado atual

**OP15 — versão de análise funcional aceita pelo proprietário em 07/12/2026:** `OP15-CATALOG-LOT-candidate`, aplicação `9ef33339fd6fb22f32cecde0799ac225a74b0ce1`. Criação de lote de Definitions confirmada; demais itens OP10 previamente aprovados. Instalação Windows reportada PASS, 97 arquivos, no-overwrite PASS; geração BLOCKED. [Pacote fixado OP15](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47844226087/artifacts/16070358122), [registro de integridade](releases/op15-analysis-candidate.json), [manual de utilização](docs/operational-analysis.md#op15--utilização-da-versão-de-análise-aceita-07122026) e [aceite parcial](docs/homologation-op10.md). Não reinstalar se já instalado; preservar OP3. Não equivale a aceite integral ou liberação de geração.

**OP3-PERFORMANCE-candidate** (`d3465328b9af9ea409a22d1c60220401692b645c`) é a baseline aceita de análise local Windows: schema v7, desempenho e MOTW aprovados em 06/12/2026. O nome interno do pacote é preservado para não modificar os bytes homologados. Consulte o [manual operacional](docs/operational-analysis.md) para atualização não destrutiva. Geração bloqueada.

**Candidato OP10 para preparação de homologação parcial de análise:** `OP10-HOMOLOGATION-PREP-candidate` (`48f975fb31e6d4cef17a5490e169912cc69ff4e1`), CI 47816664547 SUCCESS; dossiê bidirecional delimitado e fila de conferência. Registro `releases/op10-analysis-candidate.json`. Nenhuma aprovação ou publicação operacional; E07/E08 continuam pendentes. OP3 segue homologada.

**Candidato OP9 de análise:** `OP9-OPERATIONAL-READINESS-candidate` (`2f520c1c8300142cd31bdbd2ed2aec07a2b442dc`), CI 47814091486 SUCCESS. Integra a consulta de fluxo operacional, evidências E07/E08 sanitizadas e acesso ao histórico da revisão; não concede autorização ou publica SQL. Registro de distribuição parcial em `releases/op9-analysis-candidate.json`. OP3 permanece a baseline homologada.

**Baseline funcional anterior:** candidato funcional `OP2-analysis-6-candidate` (`4e0544d6ae4b9e826e5856a641a27e413cc556f9`) com aceite declarado pelo proprietário. Catálogo de Definitions, importação autorizada, lotes, revisão SQL estática, diagnóstico, verificação de fontes retidas, comparação de revisões e visualizador de código com alertas estão disponíveis no modo explícito `workbench-analysis`. O preview sintético continua restrito a fixtures. Distribuição parcial, sem geração e sem acesso a bancos de origem/destino.

| Unidade | Estado |
|---|---|
| #6 e #11 | Concluídas, escopo sintético aprovado |
| #12 | Aceite parcial concluído: funcional, capacidade, desempenho e MOTW |
| #7 | Construção estática MySQL 8.x candidata; par real coerente, cobertura e qualificação operacional pendentes |
| #8 | Fundamentos de simulação permitidos; geração operacional bloqueada por #7 |
| #9 e #10 | Abertas: distribuição e aceite integrais; escopo de análise OP10+OP15 aceito funcionalmente |
| #14 | UI-V2 e R1 aceitas por declaração no escopo de análise; critérios objetivos de encerramento pendentes |
| #15 | Aceite focal declarado; criação de lote de Definitions disponível e funcionando |

Use o [manual operacional](docs/operational-analysis.md) para análise local, e [desenvolvimento e testes](docs/development.md) para os gates. Nenhum SQL é executado, alterado ou gerado; não há confirmação de candidatos reais. Dados privados permanecem exclusivamente locais.

## Documentação

- [Arquitetura e regras canônicas](docs/architecture.md)
- [Persistência e migrações](docs/persistence.md)
- [Segurança](docs/security.md)
- [Desenvolvimento e testes](docs/development.md)
- [Decisões e controles de passagem](docs/decisions.md)
- [Experiência e parametrização](docs/ux.md)
- [Plano de implementação](docs/implementation-plan.md)
- [Gate de evidência SQL](docs/sql-evidence-gate.md)
- [Contrato de geração](docs/generation-contract.md)
- [Orientação a agentes de IA](AGENTS.md)

Este repositório público contém exclusivamente código, documentação sanitizada e material sintético. Os dados operacionais e privados ficam fora dele.

## Interface candidata atual

Use `python -m bs_skye_workbench workbench-preview --workspace <workspace-sintetico>` após o gate-o2. Uma sessão permite escolher livremente Catálogo, Revisão de scripts SQL ou Auditoria geral. Os antigos comandos catalog-preview e correlation-preview foram removidos, assim como a implementação Tkinter substituída. A revisão do lote não gera arquivos: #7/#8 seguem como gates obrigatórios. Consulte docs/development.md.

### Acervo e importação

Cada importação bem-sucedida de um artefato gera uma versão por ocorrência, independentemente do ambiente e do conteúdo repetido. Consulte Versões importadas na central. No preview sintético, o upload exige fixtures autorizadas pelo manifesto. No modo explícito de análise local, o operador pode selecionar arquivos autorizados sob os controles de staging, integridade e capacidade.

O Catálogo passa a abrir no acervo compartilhado de ZIPs bem-sucedidos, com consulta por versão e seleção de sessão. Filtros salvos, lotes versionados e revisão a partir de lote confirmado integram DS2 (#11), homologada no escopo sintético. Estas regras de preview não restringem a seleção autorizada no modo de análise local.

Para o aceite consolidado DS2, usar `gate-ds2 --workspace <novo-workspace-sintetico>` após regressão acumulada; depois abrir a central uma única vez no mesmo workspace. Ver docs/development.md e scripts/accept-ds2.ps1. Nenhuma geração operacional está disponível.


## Histórico — entrega OP1

#12 foi antecipada para operacionalizar Catálogo e Revisão SQL somente leitura, relatório de ausência legítima de default e alertas de possíveis expressões Skye, e distribuição parcial Windows. É escopo planejado, não disponível até o gate próprio de segurança e aceite. #7 permanece aberta por evidências externas indisponíveis; #8 continua bloqueada. Nenhum script real será modificado ou gerado em OP1.

Candidato OP1: comando `gate-op1 --workspace <novo-workspace-sintetico> --manual-ui` e build de aceite Windows amd64 com runtime embutido em `scripts/build-op1.py`; procedimento consolidado `scripts/accept-op1.ps1`. Classificação funcional v7 e relatório de expressões Skye por bloco/linhas são candidatos. Somente fixtures sintéticas até aprovação explícita. Não há comando operacional real, geração ou alteração de scripts.


## Histórico — entrada operacional OP1

O gate OP1 e visual foram aprovados em 27c8588ed3b55eab810438eff416271bc7626c5a. A nova entrada workbench-analysis e o pacote --analysis com INICIAR.cmd dependem do procedimento focado scripts/accept-op1-release.ps1 antes de uso real. Dados permanentes separados do código; sem geração, alteração ou execução SQL. Consulte [Manual de análise local](docs/operational-analysis.md), que prevalece sobre instruções históricas de preview. #12 permanece aberta até aceite operacional; #7/#8 continuam bloqueando geração.

## Fechamento OP2-FINAL

O procedimento `scripts/accept-op1-perf-remaining.ps1` executa exclusivamente a pendência sintética de desempenho/capacidade e a prova de seleção MOTW no navegador. Compara a baseline histórica à versão funcional aceita e usa workspaces temporários dedicados. Não reinstala, não reabre dados reais e não repete a regressão já aceita. Não confundir PASS automático do benchmark com aceite manual de desempenho ou liberação de geração. Ver docs/development.md e docs/decisions.md.

## Candidato de análise OP8

A OP8 consolida núcleo de bundle revisado e reconciliação sintética com histórico v7; geração operacional continua bloqueada. O candidato de análise foi construído no SHA `9338e4b6962e0bb06680d48a911ec34303fa5a48`, CI 47809684319. Consulte `releases/op8-analysis-candidate.json` e o [manual operacional](docs/operational-analysis.md) para consumo offline e versionado. O registro OP3 aceito permanece independente; nenhum upgrade obrigatório, nenhuma qualificação operacional por CI.

## Entrega para homologação parcial OP10

O pacote OP10 fixado e validado em CI pode ser entregue para homologação parcial de análise, sem reconstrução. Consulte o [roteiro único de homologação](docs/homologation-op10.md) e o procedimento opcional `scripts/handoff-op10.py`. Sem geração operacional, sem aceite integral; E07/E08 dependem de evidência real autorizada. OP3 continua homologada no escopo anterior.

## UI-V2 — protótipo de análise

A evolução independente da interface foi ativada pelo proprietário para o escopo OP15. [Protótipo navegável offline](docs/design/ui-v2/prototype.html) e [parecer/matriz](docs/design/ui-v2/README.md). Baixe o HTML e abra localmente; dados exclusivamente artificiais, sem instalação, conexão ou workspace. Não substitui a interface existente e não habilita geração. Protótipo aprovado pelo proprietário em 07/12/2026. O código candidato funcional mantém a interface anterior como padrão. Use o pacote separado após o gate de CI: INICIAR-UI-V2.cmd (ou workbench-analysis --ui v2); INICIAR.cmd permanece legado. Consulte [instruções e limites](docs/design/ui-v2/README.md).

### Candidato UI-V2 funcional para homologação

CI 47874046353 SUCCESS, artefato 16083793774, aplicação `38ad13caaf597ad63f10e81a139182fd31003225`, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `5df57028e5506cd17d31bd68f90b2978e591949ae6415c4fb98aaaf185d5b978`, 104 arquivos verificados. Python 3 testes PASS e JS 4 testes PASS. Runtime oficial isolado, build reproduzível, staging sem sobrescrita, workspace não aberto. Comparação exata com o pacote OP15 historicamente aceito: index.html, style.css e app.js PASS byte a byte. A primeira execução dedicada falhou na comparação com blob Git textual; a nova verificação preserva bytes distribuídos e não altera runtime. O pacote fixado é candidato para homologação de interface, não aceite final. Artefato CI não expirado em 07/12/2026, expiração prevista 06/01/2027.

[Baixar candidato UI-V2](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47874046353/artifacts/16083793774) · [Pin confiável](releases/ui-v2-analysis-candidate.json) · [Roteiro único](docs/design/ui-v2/homologation.md). Usar staging com `--candidate uiv2`, preservando instalações anteriores. `INICIAR-UI-V2.cmd` inicia a nova apresentação; `INICIAR.cmd` permanece legado. Não confundir aceite de interface com liberação de geração.

O proprietário declarou aceite OK do candidato UI-V2 instalado. O refinamento solicitado de ações e orientação contextual (UX-V2-R1) foi implementado, com candidato separado fixado; não altera a versão aceita nem exige reimportação. Ver [UX-V2-R1](docs/design/ui-v2/README.md#9-ux-v2-r1--fluidez-e-ajuda-contextual).

CI 47877469062 SUCCESS; aplicação `3cf97b2aa32f0661d4ef659bc53a0751b6fab367`, artefato 16084918514, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `6f8166642d4ce2632e69265db8cec6b78014509a40800efc767a34d9229287fa`, 104 arquivos. 3 testes Python + 7 JS PASS (4 de shell V2 incluindo os novos casos, 3 de lote OP15); build reproduzível, isolamento, staging, no-overwrite e igualdade exata dos 3 ativos legados com o OP15 PASS. Workspace não aberto. Sem teste de renderização real ou medição comparativa de apresentação nesta onda.

[Baixar UI-V2-R1](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47877469062/artifacts/16084918514) · [Pin R1](releases/ui-v2-r1-analysis-candidate.json). Embora o nome interno do ZIP seja igual ao da versão anterior, o SHA e o seletor `uiv2r1` distinguem a entrega. Não sobrescrever instalações; roteiro focal em [homologação UI-V2](docs/design/ui-v2/homologation.md#6-aceite-declarado-e-refinamento-r1).

## OP16 — candidato para testes humanos de construção

**Disponível para teste humano em Windows, sem substituir R1.** [Baixar pacote OP16](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47917124717/artifacts/16104341256) · [Pin oficial](releases/op16-human-test-candidate.json) · [CI](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47917124717).

Aplicação 0fc8c47cb9a0066033b419141c2f220d7e291ab4, ZIP interno OP16-HUMAN-TEST-candidate.zip, SHA-256 26c12dcf5a50dca95282005e0415f7cbdfb1dbf0df9fa0007a4b4bfc3213c0ab, 107 arquivos mais manifesto. 48 testes Python e 5 JS PASS; build reproduzível, verificação de bytes e importação do laboratório com runtime embarcado PASS. O teste de publicação interativa simulou a decisão e usou adaptador de teste Windows, não comprovou DACL da segunda estação. UI-V2 CI complementar SUCCESS e três assets legados idênticos ao OP15.

### Preparar na máquina com Python 3.13

Baixe o artefato indicado (ZIP externo ou interno). A partir do clone confiável e atualizado, execute:

```powershell
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw 'Falha na atualizacao.' }
$Package = Read-Host 'Caminho absoluto do ZIP OP16 baixado'
$CodeParent = Read-Host 'Pasta pai existente, local e privada para codigo'
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate op16 --package $Package --install-parent $CodeParent
if ($LASTEXITCODE -ne 0) { throw 'Staging recusado. Preserve a instalacao existente.' }
```

O destino é BS-Skye-0fc8c47cb9a0 sob o pai indicado. Exigir PASS, no_overwrite PASS e workspace NOT_OPENED. Não sobrescrever R1. Se transferir a pasta verificada para a estação corporativa, seguir o procedimento de cópia e conferência de manifesto da seção inicial, ajustando **nome da pasta, commit e contagem de arquivos** para OP16 (107, não 104). Não copiar workspace ou dados de outra máquina. Runtime embarcado; sem necessidade de Python global ou Git para executar a pasta preparada. Respeitar regras de TI.

### Sessão única de teste humano

1. Encerrar a sessão R1; preservar backup privado da base local. Na nova pasta verificada, abrir INICIAR-UI-V2.cmd (usuário comum, sem administrador). Se utilizar workspace personalizado, usar runtime/python.exe -B -m bs_skye_workbench workbench-analysis --ui v2 --workspace com o mesmo caminho autorizado. Não reimportar o acervo já existente.
2. Na revisão SQL existente, abrir **Conferir plano e qualificação**. O novo quadro Resultado da construção separa prévia incompleta, zero alterações com/sem pendências e mudanças com/sem pendências. Copiar somente Resultado sanitizado para suporte (estados e contagens); não enviar SQL/ZIP, IDs, caminhos, valores ou logs.
3. Encerrar a sessão e executar TESTAR-GERACAO-SINTETICA.cmd na pasta OP16. O laboratório não abre o workspace nem aceita arquivos do operador. Cria diretório privado novo sob LOCALAPPDATA. Abre dois relatórios HTML locais com comparação original/resultado, motivos e alertas; somente após conferência cole o SHA-256 da revisão exibido no relatório no console. Enter rejeita o caso, sem publicar. A aprovação é apenas sintética.
4. Conferir os dois ZIPs package.zip publicados nas respectivas subpastas mixed-publication e unchanged-publication: misto (8 SQL, 3 ajustados, 5 preservados) e sem alterações (5 SQL, todos preservados, incluindo default ausente/vazio e valor existente protegido). Manifesto, relatório, auditoria sintética e inventário completo acompanham os scripts. Todos os scripts são artificiais; **não executar SQL**.
5. Retornar somente JSONs sanitizados dos dois casos e o resultado sanitizado da revisão real. A abertura em estação corporativa, decisão humana e publicação privada nessa estação ainda são gate focal.

OP16 não libera exportação real. O núcleo do pacote foi testado nos dois cenários, mas E07/E08 e a integração de autoridade de geração real continuam pendentes. Nenhum caso sintético prova a semântica do fornecedor. Preservar R1 e pins anteriores; #7–#10 permanecem abertas.

## OP17 — conferência controlada na aplicação principal

Candidato fixado para homologação humana controlada; não substitui OP16/R1. Em UI-V2, abra a revisão SQL já existente → **Conferir plano e qualificação** → **Homologação controlada — conferência integral em memória**. Confira primeiro todos os originais e resultados e os alertas; marque os scripts e blocos efetivamente conferidos e a declaração de escopo. O aplicativo vincula internamente a conferência ao plano, recompõe e verifica o ZIP completo em RAM, sem gravação, acesso ou download de SQL, inclusive com zero ajustes. Se a revisão mudar, reabra o plano. A conclusão BYTES_VERIFIED_NOT_QUALIFIED registra apenas a conferência no histórico; E07 NOT_PROVEN, E08 INDETERMINATE, geração BLOCKED. Não executar SQL. Para suporte, compartilhar apenas o resultado sanitizado, jamais dados/identidades/hashes privados. A autorização real e publicação exigem o gate de evidências. Não repetir o laboratório OP16 já aceito.

**Pacote Windows:** [Baixar OP17](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47924371525/artifacts/16107825612) · [Pin oficial](releases/op17-controlled-review-candidate.json) · [CI](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47924371525). CI SUCCESS, 35 testes Python e 6 JS PASS, build reproduzível, 105 arquivos mais manifesto, runtime isolado PASS. Aplicação `7b336ea0cfc170321e346a9068252747dcc1bf30`, SHA-256 interno `5135e8f76ea0246379499ef1bbec78898e2e56627a0e030c957ccdfff397d2aa`. Artefato expira em 06/01/2027. A verificação complementar de consumo é independente da construção.

Na máquina de preparação, a partir do clone confiável:

```powershell
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw 'Falha na atualizacao.' }
$Package = Read-Host 'Caminho absoluto do ZIP OP17 baixado'
$CodeParent = Read-Host 'Pasta pai existente, local e privada para codigo'
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate op17 --package $Package --install-parent $CodeParent
if ($LASTEXITCODE -ne 0) { throw 'Staging recusado. Preserve a instalacao existente.' }
```

Destino BS-Skye-7b336ea0cfc1. Exigir PASS, no_overwrite PASS, workspace NOT_OPENED e 105 arquivos mais manifesto. Para transferência autorizada de código, usar procedimento de conferência de manifesto da seção inicial com o commit e contagem OP17. Encerrar sessão anterior, preservar backup privado e abrir INICIAR-UI-V2.cmd no novo diretório. Não copiar dados de outra estação nem reimportar revisão existente. Teste focal: usar somente o workspace autorizado, conferir a revisão existente, declarar apenas o efetivamente inspecionado e executar a conferência em memória. Se plano incompleto, não forçar; retornar apenas estados/contagens sanitizados. Se houver evidência externa autorizada de E07/E08, registrar conclusão sanitizada segundo docs/sql-evidence-gate.md. Não executar SQL, não exportar bytes reais; aprovação e publicação continuam bloqueadas. Sem obrigação de repetir ensaio sintético OP16.

## OP18 — preparação e transporte verificáveis (escopo de análise)

O candidato OP17 não mudou. Na máquina de preparação Windows com clone confiável e Python 3.13, com a sessão encerrada e o ZIP oficial baixado em Downloads:

```powershell
py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op17 --download-dir "$env:USERPROFILE\Downloads" --install-parent 'C:\IA-PROJETOS\work'
if ($LASTEXITCODE -ne 0) { throw 'Preparacao recusada; preserve o codigo existente.' }
```

O pai de código deve existir, ser local e separado do workspace/repositório. A busca é não recursiva, aceita o nome fixado e sufixo de duplicação do navegador (até 16 candidatos), e seleciona somente bytes correspondentes ao pin, não a data ou o nome isolado. Alternativamente, use `--package` com o caminho absoluto do ZIP. O resultado NEW_STAGED cria a pasta versionada sem sobrescrever; EXISTING_VERIFIED verifica a instalação existente contra o ZIP fixado, sem reextrair ou modificar. Exigir PASS, installed_bytes PASS, workspace NOT_OPENED. Divergência recusa a reutilização e não repara, remove ou substitui arquivos. O recibo inclui commit, files e manifest_sha256 para conferência de transporte; application contém caminho local, não publique o recibo bruto.

Na transferência autorizada, copie somente a pasta de código versionada para pai local privado, sem mesclar, com a sessão encerrada. Copie também o script confiável `scripts/verify-portable-copy.ps1` **fora** da pasta versionada. Por canal independente e confiável, preserve commit, files e manifest_sha256 do recibo de origem; não calcule o hash esperado a partir da cópia que está sendo verificada. No PowerShell 5.1 da estação de destino, sem Python/Git global, invoque o script confiável informando os quatro parâmetros: Application (pasta copiada), ExpectedCommit, ExpectedManifestSha256 (hash do manifesto, não do ZIP) e ExpectedFiles. Exigir copy_bytes PASS. Não contornar política de execução, não alterar ACL/MOTW, não executar código se recusado. A conferência é de bytes do fluxo principal dos arquivos, inventário e caminhos sem reparse; o verificador PowerShell não certifica hardlinks, ADS, ACL, condições de corrida ou origem por assinatura digital. Usar diretório privado, sem escritores concorrentes. A preparação Python rejeita hardlinks. Nenhum verificador inicia aplicação ou toca o workspace. O procedimento anterior permanece disponível.

OP18 não é pacote de geração ou homologação integral. A execução real de transferência na estação corporativa permanece não comprovada; E07/E08 e geração operacional continuam bloqueados. Não repetir laboratório OP16 nem reconstruir OP17.

### OP19 — candidato fixado (08/12/2026)

Aplicação 09c42c8e7e755e2c3738bdd587b29a94f0f688f2, CI 47967543689 SUCCESS, 33 testes Python e 7 JS, build reproduzível, integridade e importação isolada PASS; CIs complementares 47967543677, 47967543724 e 47967543812 SUCCESS. Artefato 16126072306, ZIP interno OP19-QUALIFICATION-PREP-candidate.zip, SHA-256 6c1f0e0667cdacc16505af30ff0bab3e93717ecaad0d58848e4ddc52c7b2a1fc, 105 arquivos mais manifesto; retenção até 07/01/2027. Pin releases/op19-qualification-preparation-candidate.json e seletor op19, preservando OP17. CI de consumo separada. Não constitui aceite real ou liberação de geração. Sem necessidade de reinstalação intermediária, preserve OP17 até novo candidato consolidado.

[Baixar OP19](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47967543689/artifacts/16126072306). Na máquina de preparação Windows, clone atualizado, sessão encerrada e ZIP em Downloads:

```powershell
py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op19 --download-dir "$env:USERPROFILE\Downloads" --install-parent 'C:\IA-PROJETOS\work'
if ($LASTEXITCODE -ne 0) { throw 'Preparacao recusada.' }
```

Destino BS-Skye-09c42c8e7e75; usar INICIAR-UI-V2.cmd somente após PASS e encerramento da sessão anterior. Não reimportar por atualização. E07/E08 pendentes; geração BLOCKED. Não repetir testes humanos anteriores.

### OP21-RC1 — candidato acumulado de análise e revisão

[Candidato fixado (CI 48052044609)](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48052044609/artifacts/16163832958). Consulte [roteiro e limites](docs/homologation-op21-rc1.md). Em máquina Windows de preparação, com o repositório atualizado, pacote em Downloads e pasta de instalações dedicada já criada:

```powershell
py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op21rc1 --download-dir "$env:USERPROFILE\Downloads" --install-parent "$env:LOCALAPPDATA\BS-Skye\instalacoes"
```

O pin verifica automaticamente o ZIP interno, inclusive quando transportado pelo ZIP externo de Actions. Não reutilize uma pasta com bytes divergentes. Preserve a instalação anterior. Somente após verificação, encerramento da sessão anterior e backup do workspace, inicie `INICIAR-UI-V2.cmd` da instalação indicada. A preparação não abre o workspace. Para uma estação sem Python/Git global, use a transferência verificada documentada em OP18. Geração operacional permanece bloqueada; não equivale à homologação operacional integral.

### OP23-FINAL — candidato de geração para homologação final (08/12/2026)

[Baixar o candidato](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48057730797/artifacts/16166680983) · [Roteiro de homologação](docs/homologation-op23-final.md) · [Pin](releases/op23-final-candidate.json).

Aplicação `ae4ccfede94660754b72abd03d582bd91901d399`, CI 48057730797 SUCCESS: 154 testes Python registrados (140 PASS, 14 skips de controles privados em runner elevado), 9 JS PASS, build reproduzível, 111 arquivos mais manifesto, SHA-256 do ZIP interno `4d4f5af20d867679ecb9cdf73a64e92d2084fba197afab766dd726e694571202`. Retenção até 07/01/2027. A CI de consumo é separada.

Em Windows, com o clone atualizado, ZIP baixado e pasta pai existente:

```powershell
py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op23final --download-dir "$env:USERPROFILE\Downloads" --install-parent 'C:\IA-PROJETOS\work'
if ($LASTEXITCODE -ne 0) { throw 'Preparacao recusada.' }
```

Exigir PASS, installed_bytes PASS, no_overwrite PASS, workspace NOT_OPENED, session NOT_STARTED e generation NOT_STARTED. Pasta BS-Skye-ae4ccfede946. Encerrar a sessão anterior e efetuar backup consistente do workspace antes de iniciar INICIAR-UI-V2.cmd. Não excluir/mesclar generation-data para voltar a uma versão anterior. O candidato permite aprovação específica, geração estática condicionada ao dossiê autorizado independente, publicação privada e recuperação. E07/E08 já aprovados administrativamente; a concordância técnica com dados reais e a integração Windows não elevada serão verificadas na homologação final. Não executar SQL, não enviar dados reais ao GitHub/ChatGPT, não declarar aceite de produção.

### OP23-FINAL-R1 — candidato corretivo (08/12/2026)

[Download](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48060206145/artifacts/16167251900) · [Pin](releases/op23-final-r1-candidate.json). CI 48060206145 SUCCESS: 143 Python PASS, 14 skips de host elevado, 11 JS PASS; 111 arquivos mais manifesto. Aplicação f2f3462396b9949a3af666619777587d6f3a4d72; SHA-256 ZIP interno 788d542d1fc68da43a7e7c1b7ddda9af703fd3c80471a06bf75240fc8d8b7bf6; SHA-256 transporte original eca716e0b65821d72b441b4d0543fd2b2cbf0ea151d201b7cae7538e9530d8ef. Consumo separado. Preparação com clone e Python 3.13: `py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op23finalr1 --download-dir "$env:USERPROFILE\Downloads" --install-parent 'C:\IA-PROJETOS\work'`. Usar apenas instalação verificada BS-Skye-f2f3462396b9, sessão anterior encerrada e backup consistente se workspace existente. Roteiro docs/homologation-op23-final.md. A R1 não comprova o motivo dos blocos reais nem substitui evidência/aceite local.

### OP23-FINAL-R2 — candidato para homologação corporativa (08/12/2026)

[Download](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48065562510/artifacts/16170456130) · [Pin](releases/op23-final-r2-candidate.json). CI 48065562510 SUCCESS: 167 Python PASS, 14 skips de host elevado, 11 JS PASS; 111 arquivos mais manifesto. Aplicação 1783e8f6e5a5d95b3aa4a833a984d53e16333476; SHA-256 ZIP interno 24ef75afc32147b14d479d9bd66a92e34a50c7a2481a4bfeee60a108b0db1c23; SHA-256 transporte original 82d48b136caa4d6f8f2975147dc43a35ecad481ffbcfff04de5ba21276038377. Consumo separado. Preparação com clone e Python 3.13: `py -3.13 -B -I scripts/prepare-analysis-candidate.py --candidate op23finalr2 --download-dir "$env:USERPROFILE\Downloads" --install-parent 'C:\IA-PROJETOS\work'`. Usar instalação verificada BS-Skye-1783e8f6e5a5, sessão anterior encerrada, backup consistente conforme política corporativa e workspace anterior. R2 eleva apenas o orçamento History a 4 Mi caracteres. Proprietário aprovou avançar ao teste final, sem equivaler a aceite real. Não repetir cargas bem-sucedidas desnecessariamente; repetir Definition recusada e reconstruir revisão SQL completa quando necessário. Nenhum SQL executado.
