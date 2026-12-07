# Workbench OP1 — análise local Windows

Distribuição parcial somente análise, sem geração SQL. O gate sintético e o aceite visual da baseline 27c8588ed3b55eab810438eff416271bc7626c5a foram aprovados. A nova entrada operacional e a distribuição final desta onda são candidatas até o aceite específico.

## Iniciar

Após o procedimento scripts/accept-op1-release.ps1 passar, abra INICIAR.cmd na pasta de aplicação indicada pelo console. Não é necessário Python global, instalação ou administrador. O ZIP inclui runtime oficial amd64 3.13.14 e licença; uso offline. Por padrão, o diretório permanente é %LOCALAPPDATA%/BS-Skye-Workbench-Data, separado do código, criado com proteção Windows. Para escolher outro diretório dedicado, existente vazio ou novo com pai existente, use runtime/python.exe -B -m bs_skye_workbench workbench-analysis --workspace "caminho absoluto". O caminho não pode ser dentro do código nem ancestral dele, UNC, reparse point ou diretório com objetos estranhos. A identidade analysis-workspace.v1 impede adoção silenciosa de workspace sintético. Não mova nem edite o marcador.

O navegador abre na central de análise. Catálogo, revisão SQL e auditoria compartilham o banco. Selecione apenas artefatos autorizados; não há conexão a banco, execução SQL, interpretação Skye ou geração. Encerrar pela interface ou Ctrl+C no console. Fechar somente a aba não encerra o servidor.

## Atualização e backup

Encerrar a sessão. Preservar cópia íntegra do workspace dedicado em destino local privado, com ACL apropriada e espaço suficiente. Nunca copiar banco em sessão ativa, sobrescrever originais ou misturar dados com o ZIP da aplicação. Extrair versão nova em diretório de código novo e usar o mesmo workspace; manter versão anterior até validar. A opção --verify-only inicializa/abre de forma exclusiva, valida integridade, aplica recuperação normal se necessária e retorna apenas schema/contagens; não é backup, não é abertura estritamente somente leitura e não importa arquivos. Não editar banco manualmente. Não há expurgo automático. Migrações futuras exigem avaliação e backup específicos; OP1 não altera schema v7.

## Aceite operacional parcial

Primeiro executar o procedimento focado (entrada/HTTP, build reproduzível, manifesto, runtime isolado, prova sintética de dados v7 produzidos pela baseline aprovada e reabertos pela nova entrada). Somente depois abrir a sessão real, selecionar um conjunto pequeno autorizado, conferir catálogo, propriedades/defaults, lote reutilizado, revisão estática, relatório de expressões, auditoria e reabertura posterior. Não é necessário obter correlação positiva real para aceitar análise; ausência de par permanece indeterminada. Não publicar arquivos, caminhos, UUIDs, valores ou logs brutos. Informar somente quantidade de arquivos processados/falhos, alertas, confirmação de preservação dos originais e aceite ou problemas sanitizados. Se não houver autorização real, manter #12 aberta. #7/#8 continuam abertas e geração proibida. A prova em Windows de referência não demonstra ausência de todas as dependências do sistema anfitrião.


## Estado OP2-FINAL

Versão funcional aceita por declaração do proprietário: `OP2-analysis-6-candidate`, commit 4e0544d6ae4b9e826e5856a641a27e413cc556f9. Continuar usando o launcher da instalação versionada já aceita; nenhuma atualização de código necessária para a prova de desempenho restante. O visualizador Ver código SQL lê exclusivamente fontes retidas conferidas; os indicadores contam seções Add attribute originais, não alterações geradas. A verificação de fontes, comparação de revisões e alertas são independentes da geração. #12 segue pendente de evidência de desempenho/capacidade e seleção MOTW no navegador; o procedimento restante trabalha somente com fixtures e workspaces sintéticos. Não utilizar a base operacional como benchmark. Geração continua BLOCKED.

## Estado OP3 — baseline de análise aceita (06/12/2026)

Substitui as instruções históricas de aceite OP2. Commit de código e pacote aceito: `d3465328b9af9ea409a22d1c60220401692b645c`; nome interno `OP3-PERFORMANCE-candidate`, SHA-256 do ZIP `a1f9cffbff89adad242f250f65bf3b85a1163140a27194a438c2f64df5e33685`. Manter o pacote original e o código anterior em diretórios distintos. Não reconstruir o pacote a partir de HEAD documental posterior. Antes de atualizar, encerrar a sessão, fazer backup privado íntegro do workspace, conferir o hash e extrair o pacote em nova pasta de código; nunca sobrescrever o acervo. Usar o mesmo workspace explicitamente autorizado ou o padrão existente, conforme as regras acima. A validação de upgrade foi sintética, não uma prova de migração de cada acervo privado; não há mudança de schema. Não é necessário repetir importação, benchmark ou regressão para usar este pacote aceito. #12 concluída no escopo parcial de análise; #7 pendente, #8 bloqueada. Distribuição/homologação integral (#9/#10) não realizada.

## Recuperação e conferência independente do pacote OP3 (#13)

O registro `releases/op3-analysis.json` fixa a distribuição de análise já aceita em #12. O utilitário `scripts/release-tools.py` está fora do runtime e não instala, extrai, executa ou modifica o ZIP. Use código do repositório conferido, Python 3.13 e o ZIP de aplicação já construído (não um ZIP de Definition). Exemplo no PowerShell, a partir da raiz do repositório:

```powershell
py -3.13 -I scripts/release-tools.py verify-package "C:\pasta-privada\OP3-PERFORMANCE-candidate.zip"
if ($LASTEXITCODE -ne 0) { throw 'Pacote recusado; nao extrair nem executar.' }
```

O exemplo usa um caminho ilustrativo. Um PASS refere-se somente aos bytes verificados: hash externo fixado, identidade do manifesto, inventário e hashes internos. Não é autenticação por assinatura digital, teste de execução ou validação do workspace. Não usar registro local modificado como fonte de confiança. Se o ZIP aceito tiver sido perdido, recuperar uma cópia íntegra ou reconstruir **no SHA de código aceito**, com o runtime oficial fixado, e exigir o mesmo hash externo; não empacotar HEAD documental posterior como se fosse a versão homologada. Conferir novamente antes de extrair em pasta de código nova, não compartilhada e sem sobrescrever dados. O pacote e os backups continuam privados/localmente controlados. A prova do novo utilitário com o ZIP físico aceito em Windows permanece pendente; não repetir testes macro da aplicação para validar este componente auxiliar.

## OP5 — candidato de prévia de construção (não homologado)

O candidato OP5-CONSTRUCTION-PREVIEW-candidate é separado da baseline OP3. CI focal compila/testa o código e constrói o ZIP duas vezes, compara hashes, verifica manifesto/inventário com release-tools, confirma isolamento e publica apenas o ZIP de aplicação e SHA256.txt como artefato da execução. A hash deve ser conferida contra a evidência da issue #7 antes da extração. O nome do registro de auditoria identifica OP5, sem alterar o pacote OP3 aceito.

Para a validação humana crítica, extrair o candidato em nova pasta de código e iniciar com --workspace apontando para um novo diretório dedicado privado (pai local existente). Não reutilizar automaticamente o workspace OP3 nem sobrescrever o pacote homologado. Selecionar novo par autorizado Definition × SQL do mesmo contexto/revisão. Abrir Revisar lote .sql > Simular construção do lote > Abrir script, alternar Original/Resultado simulado, conferir contagens, estados, linhas e alertas de espaços. Retornar somente estados, contagens e observações sanitizadas. Geração BLOCKED, cobertura INDETERMINATE: não executar nem copiar a prévia para uso no destino. A simulação não substitui prova de identidade semântica e cobertura. Não repetir benchmarks, MOTW ou recuperação homologados.

## OP6 — candidato de análise com plano congelado e prova sintética

OP5 teve integridade e extração confirmadas pelo proprietário, não aceite funcional. O candidato OP6-GENERATION-LAB-candidate mantém schema v7, workspace separado e geração operacional BLOCKED. Na revisão do lote, Simular construção do lote > Conferir plano candidato; o digest vincula o recorte observado, não prova E07/E08 nem autoriza geração. A demonstração OP6-SYNTHETIC-GENERATION.zip é um artefato separado, gerado apenas de fixtures artificiais em CI, não deve ser executado nem usado no produto de terceiro. Nenhuma atualização da baseline OP3 é obrigatória nesta etapa. Antes de abrir candidato, verificar SHA-256 do ZIP interno e extrair em nova pasta; não sobrescrever instalação ou dados aceitos. Sem exigência de novo arquivo real para desenvolver ou demonstrar.

## OP7 — prontidão e recuperação candidata

Candidato OP7-RECOVERABLE-GENERATION-candidate mantém análise v7 e acrescenta painel de prontidão no plano. O journal privado e recuperação foram projetados para geração futura e exercitados no laboratório de fixtures; a prova de DACL/lock/owner exige Windows não elevado e não pode ser substituída por teste de estado em CI; não há rota de aprovação/exportação operacional. Evidência de CI OP7-RECOVERY-EVIDENCE.json é sanitizada; não contém banco, SID, paths ou dados de negócio. Sem obrigação de atualizar OP3 para desenvolvimento.

## OP8 — candidato de análise e bundle revisado

OP7-R3: publicação privada isolada homologada localmente. OP8-REVIEWED-BUNDLE-candidate acrescenta classificação dos requisitos de revisão e núcleo interno de bundle; permanece schema v7 e geração BLOCKED. A demonstração separada OP8-SYNTHETIC-REVIEWED-BUNDLE contém somente fixtures artificiais, review.json vinculado ao digest do plano, relatório, manifesto e auditoria; não executar seus SQL nem usar como arquivo de negócio. Nenhuma instalação ou reimportação obrigatória. A versão homologada OP3 é preservada.

### Consumo seguro opcional do candidato OP8

O registro fixo `releases/op8-analysis-candidate.json` identifica exclusivamente o ZIP de análise candidato OP8, SHA de construção `9338e4b6962e0bb06680d48a911ec34303fa5a48`, artefato 16053749672/CI 47809684319, hash interno `c8540ca47cb35a155e557cdda43038d5ca9f8199f676d0b89a7e3f26e1dbe119`. Não é a baseline OP3. A partir do repositório confiável atualizado, em Windows PowerShell não elevado/Python 3.13:

```powershell
py -3.13 -B -I scripts/stage-analysis-candidate.py --package "C:\pasta-privada\arquivo-baixado.zip" --install-parent "C:\pasta-de-codigo-existente"
```

Caminhos apenas ilustrativos. O destino deve ser pai local existente, separado do repositório e do workspace. A ferramenta aceita ZIP interno pelo hash fixado ou exatamente um membro de nome esperado em ZIP de transporte (metadados externos não autorizam nada), verifica manifesto, inventário e todos os hashes, extrai em staging e publica por rename Windows sem substituição em `BS-Skye-9338e4b6962e`. Não executa aplicativo, abre banco, importa dados, copia backup ou atualiza workspace. Repetir no mesmo destino é recusado; preservar a instalação anterior. Se for necessário abrir a nova versão no acervo real, aplicar o procedimento de backup/encerramento já documentado; o PASS da ferramenta não é aceite funcional. Não há necessidade de executar esta ferramenta agora para continuar o desenvolvimento.

## OP9 — prontidão operacional candidata

A versão OP9-OPERATIONAL-READINESS-candidate apresenta fluxo e observações E07/E08 no plano, inclusive quando indisponível. A consulta não cria execução, grava decisão ou publica SQL; os links de histórico abrem dados existentes. Candidato de análise separado, geração BLOCKED, cobertura INDETERMINATE. Não substituir baseline OP3 nem instalar antes de verificar o pacote e registrar a evidência CI. Nenhuma reimportação necessária para desenvolver.

### OP9 — registro e consumo versionado

CI 47814091486 SUCCESS, commit de aplicação `2f520c1c8300142cd31bdbd2ed2aec07a2b442dc`, artefato 16055763644, ZIP interno `OP9-OPERATIONAL-READINESS-candidate.zip`, SHA-256 `d3877fff273e7be320c7811323a02c1d04090b1e99d117005869c19dcf5deab1`; 95 arquivos verificados, reprodução e isolamento PASS. Registro confiável `releases/op9-analysis-candidate.json`. Para staging opcional em PowerShell não elevado, a partir do repositório confiável atualizado:

```powershell
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate op9 --package "C:\pasta-privada\arquivo-baixado.zip" --install-parent "C:\pasta-de-codigo-existente"
```

Caminhos ilustrativos. O destino novo é BS-Skye-2f520c1c8300; o seletor aceita somente versões explicitamente fixadas no repositório. Sem --candidate, mantém OP8 por compatibilidade. Nenhum ZIP, nota SHA externa ou parâmetro do navegador concede confiança. CI 47814480680 SUCCESS: consumo do artefato fixado direto e transportado, isolamento e recusa de sobrescrita PASS, workspace não aberto; não é atualização ou aceite final. Não executar agora para desenvolvimento. OP3 preservada; geração BLOCKED.

## OP10 — roteiro de homologação parcial preparada

Candidato OP10-HOMOLOGATION-PREP-candidate, somente análise. Após verificação de integridade e staging em diretório novo, a eventual homologação agrupada deverá usar workspace dedicado/autorizado, sem substituir OP3. Conferir: catálogo e revisão persistida, inventário e fonte retida, Evidências de qualificação nas duas direções (limites explícitos), plano candidato e fila de conferência, original/resultado simulado, valores protegidos, alertas e histórico. Retornar apenas estados e contagens sanitizadas. Não exigir reimportação para consulta a revisão persistida; backup e encerramento são obrigatórios antes de usar versão candidata com acervo autorizado. Não executar ou exportar SQL. E07/E08 continuam pendentes; não tratar aceite parcial de análise como aceite integral. Nenhuma instalação necessária para desenvolvimento.

### OP10 — pacote fixado e preparação de homologação

CI 47816664547 SUCCESS, aplicação `48f975fb31e6d4cef17a5490e169912cc69ff4e1`, artefato 16058016704, ZIP `OP10-HOMOLOGATION-PREP-candidate.zip`, SHA-256 `f0dd2bdc2c6fbaec2b25c7a77d67cdb20fc9fb5315c387187ea4ffc6213b26d0`. 96 arquivos verificados. Registro `releases/op10-analysis-candidate.json`. O seletor de staging aceita `op10` explicitamente, preserva os pins OP3/OP8/OP9 e não abre workspace.

```powershell
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate op10 --package "C:\pasta-privada\arquivo-baixado.zip" --install-parent "C:\pasta-de-codigo-existente"
```

Caminhos ilustrativos; destino novo BS-Skye-48f975fb31e6. A preparação não exige executar agora, não abre banco nem substitui OP3. A prova de consumo usa ZIP direto e de transporte, e smoke das consultas no Python embarcado com fixture existente em SQLite exclusivamente em memória. A homologação parcial, quando convocada, segue o roteiro acima e não libera geração; a homologação integral depende dos gates críticos #7/#8/#9/#10.

CI de consumo 47817190101 SUCCESS: staging de ambos os formatos, 96 arquivos, isolamento e não sobrescrita; OP10_INSTALLED_QUERY_CHAIN PASS, sem abertura de workspace real. Candidato tecnicamente preparado para homologação parcial de análise, não para homologação de geração integral. A convocação da validação humana deve concentrar-se em evidência autorizada de E07/E08 e critérios reais, não em repetição dos testes de pacote. Não substituir OP3 nem iniciar versão no acervo real sem procedimento de preservação e autorização local.

## OP11-H — entrega para homologação parcial

Usar o [roteiro único de homologação OP10](homologation-op10.md), que substitui orientações dispersas de teste desta versão, sem substituir as regras de backup/segurança. O pacote é o mesmo OP10 fixado; `scripts/handoff-op10.py` usa o staging existente e só lança por opção explícita em workspace novo. Não reabre base existente, não altera ACL ou instala dependências. As linhas LOCAL_ONLY são privadas; compartilhar apenas a matriz sanitizada. E07/E08 permanecem independentes do aceite parcial.

## OP15 — ajuste focal de Catálogo (#15)

Candidato de análise separado, sem alteração de schema, serviço de lotes, segurança ou geração. Build 9ef33339fd6fb22f32cecde0799ac225a74b0ce1, CI 47844226087 SUCCESS, ZIP interno `OP15-CATALOG-LOT-candidate.zip`, artefato 16070358122, SHA-256 `8ba3ca15eefea8eb309e907b123fcd1df3bcfc740325d351cfe49e33a30f6e8a`, 97 arquivos verificados. Usar o pin `releases/op15-analysis-candidate.json` e `scripts/stage-analysis-candidate.py --candidate op15` para instalar em diretório novo. Preservar OP10 e a baseline OP3. Para reusar o workspace de homologação, encerrar a sessão anterior, preservar backup íntegro privado conforme Atualização e backup, informar explicitamente o mesmo workspace e iniciar pelo Python embarcado com `workbench-analysis --workspace`. Não usar INICIAR.cmd sem verificar o workspace padrão. Não importar novamente; testar somente selecionar uma Definition processada, Criar lote de Definitions, nome, Salvar, Confirmar e congelar, e disponibilidade em Revisão SQL > Escolher lote confirmado. Se a seleção for incompatível, a orientação aparece antes da gravação; consulta de campos permanece disponível. Se já houver rascunho/confirmado, conferir a lista antes de criar outro. Devolver apenas PASS/FAIL e etapa/mensagem sanitizada. A causa do relato original permanece não comprovada, até aceite focal. Sem nova prova E07/E08.

### OP15 — utilização da versão de análise aceita (07/12/2026)

O proprietário confirmou o funcionamento da criação de lote de Definitions e a aprovação anterior dos demais itens OP10. OP15 é a versão funcional de análise mais recente aceita; OP3 permanece preservada como baseline histórica de desempenho/MOTW. A [consolidação do aceite](homologation-op10.md#consolidação-do-aceite-op10--op15-07122026) não libera geração. Se já instalado e verificado, continue usando a instalação OP15 existente; não reinstale, não reimporte nem reconstrua o ZIP. Para nova instalação autorizada, baixar o [artefato fixado OP15](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47844226087/artifacts/16070358122), preservar uma cópia local íntegra do ZIP interno (artefatos CI têm retenção limitada), usar o seletor de staging `--candidate op15` e os controles de backup e sessão acima. A consulta GitHub em 07/12/2026 indicou expiração prevista em 06/01/2027; não depender da disponibilidade indefinida do download. O pin é a autoridade de integridade; não alterar seu status técnico para representar aceite humano. Não substituir instalações ou dados existentes. Sem E07/E08 comprovados, a análise e a simulação permanecem disponíveis, a aprovação/exportação operacional não.

## UI-V2 — candidato funcional de apresentação (#14)

CI 47874046353 SUCCESS, artefato 16083793774, aplicação `38ad13caaf597ad63f10e81a139182fd31003225`, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `5df57028e5506cd17d31bd68f90b2978e591949ae6415c4fb98aaaf185d5b978`, 104 arquivos verificados. Python 3 testes PASS e JS 4 testes PASS. Runtime oficial isolado, build reproduzível, staging sem sobrescrita, workspace não aberto. Comparação exata com o pacote OP15 historicamente aceito: index.html, style.css e app.js PASS byte a byte. A primeira execução dedicada falhou na comparação com blob Git textual; a nova verificação preserva bytes distribuídos e não altera runtime. O pacote fixado é candidato para homologação de interface, não aceite final. Artefato CI não expirado em 07/12/2026, expiração prevista 06/01/2027.

[Download](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47874046353/artifacts/16083793774) e `releases/ui-v2-analysis-candidate.json`. Staging `--candidate uiv2` cria instalação separada, sem abrir workspace. Para homologação final de interface, seguir exclusivamente [roteiro consolidado](design/ui-v2/homologation.md). O mesmo acervo autorizado é reutilizável após encerramento e backup, sem reimportação ou migração. Não confundir candidato com OP15 aceito, não substituir instalações. E07/E08 e geração BLOCKED inalterados.
