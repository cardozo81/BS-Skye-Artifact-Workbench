# Desenvolvimento e testes

Executar na raiz do repositório, Python 3.13. Não é necessário instalar dependências para F3-01. PowerShell:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'src')
python -m unittest discover -s tests -v
python -m bs_skye_workbench --help
```

Usar o runtime 3.13 previamente validado; conferir código de saída. Para verificar configuração, fornecer `check --data-dir` com caminho absoluto externo ao repositório. Não cria diretórios nem bancos. O caminho informado deve ser distinto também de ancestrais do repositório. Proteções específicas Windows (junctions/reparse points e permissões) requerem validação antes de qualquer escrita operacional; o comando check permanece sem escrita.

Governança: um executor, escopo e SHA base definidos, revisão antes do commit direto na main e testes conforme a janela de aceite definida. Publicar somente caminhos revisados. Verificar head e árvore depois. Testes Windows exigem sincronização com SHA exato, sem sobrescrever trabalho local. Windows é o único ambiente-alvo. Testes em ambiente de desenvolvimento diferente, quando disponíveis, são evidência parcial e não exigem compatibilidade Linux. Sem dependências não justificadas, sem custos adicionais.

## Política de verificação orientada a mudanças e risco

Mudanças exclusivamente documentais: revisar conteúdo, links internos afetados e diff; não executar suíte de código sem motivo. Mudanças de código: executar testes dos contratos/comportamentos modificados e integrações diretamente afetadas; acrescentar regressão para defeito identificado. Controles críticos (arquivos, XML/ZIP, persistência, identidade Windows, tempo, upload) exigem casos negativos pertinentes, sem criar testes repetitivos por arquivo. Mudança transversal justifica regressão mais ampla. Não repetir manualmente toda a suíte após cada microcommit. Consolidar uma execução Windows da onda, incluindo os testes acumulados e o fluxo vertical sintético; antecipar apenas prova Windows indispensável a decisão de segurança ou viabilidade. Não abrir dados reais nem declarar homologação se os gates críticos estiverem pendentes. Registrar o que efetivamente foi executado, plataforma e resultado; testes não executados permanecem pendentes.

## Registro por issue

Antes de implementar, consultar a fila do plano, dependência conforme o plano, escopo, SHA base e executor designado. Registrar início na issue; commits devem referenciar seu número sem comandos de fechamento automático. Ao terminar, revisar conteúdo e hashes remotos, registrar testes efetivamente executados, plataforma, resultados, riscos e limitações. Fechar como concluída somente após todos os critérios obrigatórios e testes/gates críticos aplicáveis. Se houver falha ou bloqueio, manter aberta. O gate integrado de onda consolida os testes transversais e os controles críticos dos candidatos da mesma onda; não fechar lotes sem evidência. Após O1-L01, execução de testes de #2–#4 é agrupada em #5; preparar testes por risco durante cada implementação. Antes do gate, apenas candidatos sintéticos, não dados reais. Não repetir testes sem alteração ou risco.

## Prova sintética O1-L01

Executar no Windows de referência, PowerShell não elevado, Python 3.13.14, clone limpo e SHA exato da main candidato, com PYTHONPATH apontando para src. Regressão transversal única justificada por migrações, serviços, configuração e CLI compartilhados: `python -m unittest discover -s tests -v` (sem skips no Windows). O teste de CLI cobre `python -m bs_skye_workbench probe-windows`; o comando não aceita caminho de dados, cria somente área temporária sintética e não equivale sozinho ao gate. Os testes específicos verificam token sem influência de USERNAME, NTFS/DACL privada, concorrência, recuperação, separação do repositório, UNC, junction em raiz e ancestral, base estranha e hard links. Junction e ACL de teste são criadas somente em área temporária com utilitários locais do Windows. Não executar em console elevado; não ajustar permissões reais. Se falhar, manter issue aberta, conservar evidências localmente e compartilhar somente resumo sanitizado, sem caminhos, SID, usuários, logs ou dados reais.


## Gate macro O1 (#5)

Usar clone limpo do SHA candidato, Python 3.13.14 no Windows sem elevação. Executar a suíte acumulada com PYTHONPATH=src, depois `python -m bs_skye_workbench gate-o1 --workspace <novo-diretorio-temporario-absoluto>`. Requer pelo menos 2 GiB livres (estimativa de pré-requisito, não garantia de espaço), gera quatro ZIPs sintéticos, incluindo XML History >200 MiB, falha deliberada, reabertura, dedup entre ambientes, integridade SQLite, hashes originais, tempo, pico de working set e disco. Não usa acervo real. O resultado do gate automatizado não comprova interação UI: executar `workbench-preview --workspace <mesmo-workspace>` e escolher Catálogo, selecionar múltiplas fixtures, confirmar ambiente, conferir progresso, resultado, histórico, propriedades, defaults, execuções/auditoria e reabrir. Compartilhar somente resumo sanitizado; sem logs, caminhos, atores ou UUIDs reais. Manter #2–#5 abertas até aprovação dos critérios e riscos restantes.

## Gate macro O2 (#6)

Mesmo procedimento Windows de O1: clone limpo do SHA candidato, Python 3.13.14, sem elevação, regressão acumulada, depois `python -m bs_skye_workbench gate-o2 --workspace <novo-diretorio-temporario-absoluto>`. Gera localmente fixtures O1 (>200 MiB) e três scripts sintéticos; testa cobertura observada, divergência, falha de ZIP, SQL não suportado, valor preenchido, offsets, persistência, reabertura e bloqueio de geração. Nenhum SQL importado é executado. Abrir `workbench-preview --workspace <mesmo-workspace>` e escolher Revisão de scripts SQL e verificar origem/destino, grupos de arquivos, progresso, resumo, relatórios nos dois sentidos e detalhamento. Compartilhar somente resumo sanitizado; aprovação não equivale a confirmação de dialeto, mapeamento real ou geração. Não executar testes isolados intermediários; gate #7 continua externo.

## Gate macro de alinhamento E06

Usar o mesmo comando gate-o2 em workspace novo: agora gera Product, Editor/History.log de >200 MiB e Comments em membros distintos, SQL com cabeçalho e corpo no comentário autorizado. Espera 3 blocos estruturais, 3 pares observados, 1 candidato estrutural para revisão (não confirmado), atributo ausente/ambíguo, raiz não observada, 1 script não suportado, 1 ZIP inválido; cobertura indeterminada, geração bloqueada. Testar regressão acumulada e UI uma vez no aceite macro; não reexecutar os probes privados nem publicar baseline.

## Aceite macro da central HTML

No SHA candidato, regressão acumulada e gate-o2 em workspace novo; abrir uma única vez `python -m bs_skye_workbench workbench-preview --workspace <mesmo-workspace>`. Verificar abertura na Visão geral, livre escolha e troca de módulos sem processamento automático, importação por seleção das fixtures, campo/propriedades/default, histórico por módulo, auditoria geral e filtro, lote completo bloqueado, e encerramento único. Usar navegador local Edge/Chrome compatível com HTML/JS atual. Sem instalação de dependências, sem dados reais. Os gates não instanciam Tk/Tcl; não são prova visual. Os testes HTTP cobrem Host/Origin/token, rotas e operações recusadas. Comandos antigos e testes exclusivos da UI nativa removidos, mantendo testes dos serviços e gates. Não publicar logs privados.

## Aceite DS1, versões e upload

Na central HTML, selecionar os arquivos do workspace sintético pelo seletor do navegador (sample-a.zip; sample-a.sql e sample-b.sql na Revisão SQL), revisar, enviar e processar. Repetir a mesma seleção com outro ambiente e consultar Acervo → Versões importadas: IDs distintos, mesmo hash, sequência independente de ambiente, indicação de conteúdo repetido e acesso à ocorrência correta. Conferir filtros e propriedades. Testes HTTP de upload recusam origem/token/nome/tamanho/hash incompatíveis, ingestão sem transferência; testes de versões usam dados sintéticos iguais em ambientes/módulos diferentes e Definition renomeada. Validar visualmente contraste, foco, densidade e legibilidade no navegador Windows; nenhum teste automatizado demonstra qualidade visual por si só. Manter os gates operacionais.

### Regressão de transporte DS1/DS2

O erro Windows 10053 ocorreu no teste negativo de tamanho incorreto, antes de iniciar gate O2 e UI. Manter a expectativa HTTP 400 para o corpo pequeno divergente; validar código UPLOAD_SIZE, invalidar autorização anterior, verificar preflight sem transferência e recuperação posterior. Não transformar exceção de socket em teste aprovado. Regressão acumulada esperada: 86 testes após a correção. Aceite macro Windows continua necessário; usar somente fixtures do workspace recém-gerado na prova atual. Não repetir provas privadas.

### Contratos da projeção DS2-C/D

No aceite macro #11, incluir os testes de acervo compartilhado, pesquisa literal e filtros, paginação por ID, escopo de campos por versão e nenhuma nova ocorrência na consulta. Verificar no navegador: entrar no Catálogo, localizar ZIP importado pela Revisão SQL, abrir campos/documentos sem navegação SQL, selecionar versões em filtros/páginas distintas, revisar/remover/limpar. Seleção é apenas da sessão da página nesta etapa; filtros salvos e lotes persistidos são critérios posteriores. Não interpretar testes preparados como PASS.

Na prova browser DS2, testar também arrastar e soltar, tamanho consolidado, cancelar durante transferência, tentar novamente e verificar que o conjunto anterior não autoriza ingestão. O teste HTTP adicional cobre reset autenticado e recusa de ingestão após revogação. A prova de staging operacional continua pendente.

No aceite DS2 incluir migração v5→v6 e rollback, filtros dinâmicos, conflito de raízes/origens, edição do rascunho, confirmação imutável, revisão posterior, reuso sem novas ocorrências ZIP, escopo N:N e auditoria. Não executar dados reais.

Verificar staging Windows: exclusividade, recuperação de temporários, ACL e recusa de objetos estranhos, transferência íntegra e alteração posterior, cancelamento, limites e espaço. Confirmar BROWSER_UPLOAD sem caminho de origem, bytes SQL retidos e nenhuma saída gerada. Testes de StageStore em diretório sintético não substituem validação de DACL Windows.

## Aceite macro DS2 (#11)

Uma execução no Windows de referência, sem elevação, clone limpo e SHA exato, Python 3.13.14. Executar regressão acumulada (unittest discover), depois `python -m bs_skye_workbench gate-ds2 --workspace <novo-workspace-absoluto>`. O gate chama a prova de volume O2 (>200 MiB) e acrescenta HTTP real com staging privado, rejeição de tamanho/hash, reset, acervo compartilhado, filtros salvos, nova versão, lote congelado, reuso N:N, nova revisão, recuperação de temporários, lock, objeto estranho e hard link, verificação do banco e bytes originais SQL. Sem dados reais, sem SQL executado ou gerado. Em falha interromper antes de UI; relatar apenas códigos e contagens sanitizados. Em PASS abrir `workbench-preview` uma única vez no mesmo workspace. Verificar visualmente navegação, contraste, teclado, filtro salvo, seleção entre páginas, criação/edição/confirmação do lote, revisão SQL por lote, drag/drop, cancelamento, propriedades, auditoria e encerramento. Gate automatizado não comprova qualidade visual ou segurança operacional definitiva. Não liberar dados reais após mero PASS de fixture; manter #7/#8 bloqueadas e registrar aceite específico da #11.

O procedimento PowerShell único está em `scripts/accept-ds2.ps1`; exige o SHA do candidato informado no registro da issue, clona main em área temporária nova, verifica SHA, runtime, executa regressão e gate e só então abre a central. Não executa nem altera o repositório de trabalho do operador.


## Aceite macro OP1 (#12)

Uma rodada integrada Windows no SHA final, incluindo regressão acumulada, gate sintético de segurança e análise (arquivo arbitrário válido/inválido, Unicode e nomes repetidos, identidade de ocorrência, DACL/reparse/hardlink, limites/expansão, encerramento/recuperação, integridade e originais, persistência, classificação funcional e linhas de relatório), aceitação da interface única e distribuição parcial offline, instalação/atualização preservando dados. Incluir LF/CRLF e BOM/encodings suportados, ausência comprovada de default versus referência ausente/ambígua, literal vazio versus zero/false/espaços, prefixos Skye e origem SQL/default, desconhecidos sem falso sucesso. Nenhuma saída SQL, nenhuma conexão ou execução; gates #7/#8 bloqueados. Testes focados durante implementação só quando alteração crítica exige decisão; não repetir DS2 sem risco. Após prova de segurança e aceite explícito, prova real autorizada exclusivamente local pelo proprietário, retorno sanitizado, sem exigir caso positivo para aceitar escopo somente análise. Não afirmar homologação de geração ou distribuição integral.


### Gate OP1 candidato

`gate-op1 --workspace <novo-diretorio-temporario> [--manual-ui]` gera baseline DS2, inputs privados sintéticos separados do workspace de análise, usa HTTP real no modo interno com reservas e nomes Unicode repetidos, ZIP inválido e SQL não suportado, verifica alertas/linhas, ausência de default, reabertura, capacidade e preservação de originais. --manual-ui abre uma única sessão após PASS; não usar dados reais. O comando não aceita diretório existente. Nenhuma CLI de uso real publicada. Distribuição candidata ainda requer build e validação do runtime isolado.


### Distribuição candidata e aceite único

Build local `scripts/build-op1.py` a partir de SHA completo de clone limpo, usando `git archive` apenas de fontes/documentos versionados, runtime oficial Windows amd64 Python 3.13.14 embeddable (https://www.python.org/downloads/release/python-31314/, SHA-256 pinado), licença original incluída, `_pth` isolado sem import site. ZIP determinístico, manifesto por arquivo, saída nova fora do repo, sem sobrescrita. `scripts/accept-op1.ps1` agrupa regressão, aquisição explícita do ZIP oficial se não fornecido localmente, verificação de hash, dois builds idênticos, extração nova com espaços, verificação do manifesto e gate-op1 no runtime embutido com PATH de processo restrito e PYTHONPATH externo inválido; uma única abertura visual. A aquisição de runtime e clone exigem rede na construção, não na execução. Pacote é exclusivamente de aceite sintético, não liberação de operação real. Atualizações por novo diretório de código e workspace externo preservado, nunca sobrepor dados. Ainda necessária prova em Windows sem runtime global/dependências pré-instaladas conforme alvo; isolamento de sys.path e PATH não prova independência de todas as DLLs do sistema. Aceite de segurança, prova real local autorizada e launcher operacional final permanecem condicionados à evidência Windows e declaração do proprietário.


## Fechamento operacional OP1 (candidato)

scripts/accept-op1-release.ps1 usa baseline aprovada 27c8588ed3b55eab810438eff416271bc7626c5a, clone limpo e SHA esperado. Reexecuta somente test_cli/test_web pelas mudanças de entrada e sessão; build --analysis em ZIP determinístico duas vezes, runtime oficial por hash e manifesto, instalação em pasta de versão nova sem sobrescrita. probe-op1-upgrade.py usa fontes da baseline por git archive e runtime embutido para gravar caso sintético v7 (carga combinada, filtro, lote confirmado, revisão reutilizada, SQL retido). Nova entrada --verify-only confirma reabertura, contagens e identidade lógica integral via iterdump, repetição e recusa de workspace não marcado/estranho. Não é teste de migração de schema nem de restauração de dados reais. Após PASS abre análise real uma única vez no diretório padrão, sem importação automática. Consulte operational-analysis.md. Não repetir volume DS2/OP1 sem risco novo; #12 permanece aberta até evidência operacional e aceite.


## Correção focal após primeira prova real OP1

Prova privada isolada reproduziu o falso positivo do guard de token pendente nos quatro ZIPs autorizados, com raízes reconhecidas e um atributo histórico maior que 1 MiB. Não registrar nomes, valores, hashes ou estrutura de negócio. Alteração limitada à medição de progresso do parser, orçamento histórico, apresentação inicial de resultados por arquivo e tempo de processamento; nenhuma migração ou regra SQL. Testes focados de ingestão, catálogo e HTTP e reimportação local autorizada no mesmo workspace após backup e atualização de código em nova pasta; preservar tentativas falhas. Não repetir gates de distribuição/volume sem necessidade. Build/manifesto da nova versão devem ser verificados. Aceite real só após consulta de dados persistidos e reabertura, não apenas upload HTTP.

Prova isolada do parser corrigido, Python 3.13.5 em ambiente de diagnóstico, sem SQLite/HTTP: 7 casos sintéticos (um positivo e seis negativos), 12 membros XML/log dos quatro ZIPs autorizados PASS. A regressão integrada Windows e persistência real continuam pendentes. O procedimento scripts/accept-op1-import-fix.ps1 instala nova versão, preserva o diretório de dados existente, reexecuta apenas ingestão/catálogo/HTTP, confere pacote reproduzível e manifesto e compara hash do banco fechado antes/depois da abertura de verificação na versão nova. Não repetir prova de upgrade v7 ou volume sem necessidade.


## OP1-PERF — aceite consolidado

Base comparativa bd20701f8ce63cce74a227bd925b9b030d9a118e. Executar apenas o procedimento scripts/accept-op1-perf.ps1 com SHA final e Python 3.13.14, sem elevação e com sessões anteriores fechadas. Regresso acumulado único; scripts/bench-op1-perf.py gera 40 ZIPs sintéticos comprimidos (>300 MiB) com History de alta cardinalidade, ZIP inválido e duas sondas binariamente idênticas com e sem ADS Zone.Identifier. Comparar quatro entradas idênticas na base e candidata, depois 43 ocorrências em uma carga candidata. As medições incluem transferência, processamento, flush SQLite, resolução, consulta, reabertura, volume e pico de working set; métricas de arquivo sanitizadas ficam no estado transitório do job (não persistidas no schema); archive_ms inclui parsing, leitura, hash, flush e resolução, portanto não somar com seus componentes. Não presumir ganho nem confundir cliente Python HTTP com File API do navegador. O script exige 8 GiB livres como pré-requisito conservador e preserva diagnósticos em diretórios temporários. Provar manualmente a seleção das duas sondas no navegador em workspace exclusivamente sintético, depois consultar a carga real existente sem nova importação automática. Build determinístico, isolamento e preservação binária do banco operacional antes de abrir a aplicação. Verify-only informa contagens de defaults por estado, sem valores/identidades; não corrige/reclassifica dados antigos. Sem alterações de schema, geração ou execução SQL. A homologação depende dos resultados Windows e do proprietário. O cenário de pipeline concorrente, cancelamento durante upload em escala, retomada e otimização set-based não foi concluído; reavaliar com medições.


## OP1 — entrega de classificação e filtros

Base 05095b18a1a0f4f017f64d4160e387fed4dbf689. Procedimento scripts/accept-op1-default-types.ps1: testes focados test_functional_review.py e test_web.py, distribuição versionada com runtime e manifesto verificados, banco v7 preservado e consulta do acervo existente. Cobrir espaços, literal fragmentado, formatos ambíguos, prefixos, filtros combinados e paginação além da primeira página. Não repetir benchmark de escala somente por esta alteração de consulta; resultados do gate OP1-PERF e tempos detalhados ainda necessários para homologar performance. Não exigir nova importação real apenas para classificação. Caso nova carga autorizada seja feita, retornar somente métricas agregadas sanitizadas. Não modificar originais, executar SQL ou gerar saída.


## OP1 — consulta multi-Definition e aceite anterior

Proprietário aprovou versão 4ae7254a44d191b9391169ab680243bb934283b5: Windows Python 3.13.14/SQLite 3.50.4, testes focados 26/26, runtime, pacote reproduzível, manifesto, isolamento e preservação binária da base v7 PASS. Não implica aceite da correlação/geração ou de desempenho em escala. Incremento seguinte reutiliza o procedimento accept-op1-default-types.ps1 atualizado; test_web cobre seleção por ocorrência, filtros combinados, IDs inválidos/fora da seleção, paginação e ausência de escrita. Provar visualmente seleção de várias versões e filtro por uma delas; sem reimportação ou novo benchmark de volume por esta alteração.


## OP2-A — aceite focal de diagnóstico

Base aceita 8f43e91d86ce5136015f3fe77f8b2dfc51ffe90c: Windows Python 3.13.14/SQLite 3.50.4, 27/27 testes focados, pacote reproduzível, manifesto, isolamento e preservação v7 PASS, consulta multi-Definition aprovada. O procedimento scripts/accept-op2-review.ps1 agrupa test_review_plan.py, test_recovered_shape.py e test_web.py, distribuição versionada e abertura do acervo preservado. Verificar caso positivo sintético (apenas candidato), raiz fora do escopo, atributo ausente, versão alternativa, nome divergente de UUID, Text-ID, revisão humana do default e ausência de escrita. Consultar revisão operacional já registrada, sem reimportação; informar somente contagens por motivo, sem payloads ou identidades. Não repetir benchmark de volume por consulta. Geração e confirmação semântica real permanecem bloqueadas.


## Verificação independente de integridade OP2-R2

Testes isolados: `python -m unittest discover -s tests -p test_byte_verification.py` e `python -m unittest discover -s tests -p test_source_preflight.py`, com src no PYTHONPATH conforme ambiente de desenvolvimento. Foram executados 12 casos no ambiente Python 3.13.5/SQLite 3.46.1, PASS, sem dados privados e sem código de geração. O teste de replay usa estruturas sintéticas e SQLite em memória; não substitui integração com o parser do projeto.

No próximo aceite macro Windows de candidato funcional, incluir ambos os arquivos e `test_review_plan.py` (três novos casos de replay: ordem de ocorrências de mesmo conteúdo, fonte ausente/corrompida, UTF-16 BOM/CRLF). Não exigir execução isolada na máquina do proprietário agora. Sem mudança de ingestão ou schema, não repetir volume nesta etapa. Integração Windows e validação real do escopo continuam pendentes.


## OP2-R2-I — integração da verificação de fontes

Candidato de análise, sem alteração de schema. Na revisão SQL, usar o cartão Integridade das fontes SQL, sob demanda. A operação usa a fila serial e o parser existente, com progresso por ocorrência e cancelamento cooperativo; não cria nova revisão, não abre arquivos originais, não persiste resultado nem escreve SQL. Resultado apenas transitório na sessão. Registros reproduzidos não significam forma suportada nem identidade semântica; distinguir reproduzidos com forma observada, forma limitada e não suportada. Cobertura continua indeterminada e geração bloqueada.

Teste focal macro: test_byte_verification.py, test_source_preflight.py, test_review_plan.py, test_recovered_shape.py, test_web.py e test_cli.py; conferir cancelamento, ausência de escrita, registro divergente, fontes faltantes, scripts com forma não suportada, autenticação e validação de identificador. No Windows local, verificar uma única sessão da nova versão após o procedimento de distribuição e preservação de v7; não exigir nova importação nem volume. A validação CI, se disponível, é exclusivamente sintética e não substitui aceite no ambiente operacional.


### Validação sintética Windows via GitHub e aceite local consolidado

Workflow público de desenvolvimento `.github/workflows/synthetic-windows.yml`: somente runner Windows hospedado padrão, código e fixtures sintéticas, sem secrets, credenciais persistidas, dados privados ou publicação de pacote. Disparo apenas por alteração do próprio workflow na main ou manual, para concentrar a regressão por entrega. A primeira execução (run 47670488330, SHA ed6a77c07e81d250a56253b271c6610562d0f949) confirmou Python 3.13.14/SQLite 3.50.4, 58/58 testes de integridade/revisão/forma/HTTP e 5/6 testes CLI; test_probe_platform falhou com código 2 em vez de 0 no host. Causa ainda não comprovada. Não flexibilizar DACL/NTFS/identidade e não retirar o teste. A próxima execução usa temp local do perfil do runner para a CLI, diagnóstico sanitizado da recusa e etapas independentes de sintaxe JavaScript e build reproduzível/manifesto/runtime. Falha do host não é PASS nem prova de regressão operacional sem evidência. CI não homologa dados reais ou o ambiente desktop.

Procedimento Windows único quando indispensável: `scripts/accept-op2-integrity.ps1 -ExpectedCommit <SHA-completo> -PythonExe <Python-3.13.14>`. Clona main em diretório novo, verifica ancestralidade e checkout do SHA solicitado, executa testes focados, dois builds, manifesto e isolamento, valida preservação do banco fechado e abre uma única sessão operacional existente. Sem reimportação, reanálise redundante ou benchmark de volume. Não executar enquanto o proprietário estiver sem máquina; agrupar com o próximo aceite funcional indispensável. Não publicar logs operacionais ou hashes dos artefatos reais.


## OP2-R2-II — aceite consolidado

Run anterior 47670895491 confirmou 58/58 focados, sintaxe JavaScript, runtime, build reproduzível, manifesto e isolamento PASS. CLI 5/6: host elevado (HOST_ELEVATED True), recusa explícita de propriedade/DACL; não comprova qual condição de proprietário/DACL falhou individualmente. Não modificar segurança nem ocultar teste. A nova onda acrescenta test_operational.py e casos de inventário/auditoria: registro atômico, escopo inválido, ordem de ocorrências, fonte faltante, forma limitada, cancelamento/falha e histórico limitado. CI sintético testa sem dados privados; gate de host Windows não elevado, validação visual e acervo real continuam indispensáveis ao aceite definitivo. Procedimento accept-op2-integrity.ps1 atualizado, mantém instalação versionada e verificação do banco fechado antes de abrir uma única sessão; a verificação sob demanda acrescenta somente execução/auditoria. Não repetir volume nem pedir execução local intermediária.


## OP2-R2-III — validação de proveniência

CI anterior 47679906285 (121c19749950c1634b490e797b6fd2e4a01828b2): 71/71 funcionais focados PASS, CLI 5/6 (recusa propriedade/DACL em host elevado), sintaxe JS, runtime, pacote reproduzível, manifesto e isolamento PASS. Novo incremento testa correlação e lotes além dos grupos anteriores; quatro casos de comparação, contexto cruzado, duplicidade/reordenação e carga combinada com falha, mais extensão do caso de reanálise existente. Não alterar controles Windows nem interpretar host elevado como aceite. Procedimento consolidado inclui comparação sem reanálise e preservação do acervo.


## OP2-R3-V — aceite técnico anterior e teste focal

Em 06/12/2026, proprietário reportou 92/92 testes Windows PASS (incluindo CLI 6/6), Python 3.13.14/SQLite 3.50.4, runtime, pacote reproduzível, manifesto, isolamento e reabertura do banco v7 com bytes preservados no SHA 26e7de25839212b2e0dc2ddf4ee4ac64a86185e6; sessão operacional iniciada, geração BLOCKED. A recusa do runner elevado não se reproduziu no Windows de referência. Não foi reportado aceite detalhado das telas nem prova de volume pendente. Novo requisito de visualizador: incluir test_sql_viewer.py e test_sql_static.py na CI focada, validar contagens de marcadores mistos, texto/linhas/BOM, escapes incertos, paginação, escopo/proveniência, integridade, ausência de fonte e nomes repetidos. Reusar procedimento de instalação preservada, sem reimportação. Revisão visual local focal após CI; não exigir nova prova de volume por esta mudança.


## OP2-FINAL — prova restante de desempenho, sem repetir entregas

A CI 47704114593 de 4e0544d6ae4b9e826e5856a641a27e413cc556f9: 101/101 testes focados PASS (incluindo 9 de visualização e 6 do SQL estático); CLI 5/6 por recusa de propriedade/DACL em runner elevado; sintaxe JS, runtime, build reproduzível, manifesto e isolamento PASS. O proprietário validou a integridade do procedimento e declarou aceite da versão. Não foi fornecido log completo da execução local deste SHA; não atribuir contagem local adicional por inferência.

Executar somente `scripts/accept-op1-perf-remaining.ps1 -PythonExe <Python-3.13.14>` com PowerShell 5.1 não elevado e sessões anteriores fechadas para reduzir interferência nas medições. Script fixa baseline bd20701f8ce63cce74a227bd925b9b030d9a118e e candidato funcional 4e0544d6ae4b9e826e5856a641a27e413cc556f9; usa bench-op1-perf.py já existente e três workspaces sintéticos exclusivos. Exige 8 GiB livres no volume temporário (pré-requisito do gerador, não garantia de espaço suficiente). Gera 40 ZIPs comprimidos >300 MiB, compara quatro ZIPs idênticos por bytes/contagem de nós, verifica 43 ocorrências em escala (42 sucessos, 1 inválida), métricas, reabertura e originais; registra razão de tempos sem impor meta arbitrária. Não usar comparação se qualquer etapa falhar. A seguir abre uma sessão exclusivamente sintética separada, com as duas sondas MOTW de bytes iguais. Confirmar resultado observado no navegador sem remover marca, conferir default e encerrar. Verificação de bytes/ADS e reabertura sintética ao final. A prova HTTP Python não é prova do navegador; política de segurança pode impedir acesso e deve ser registrada sem bypass.

Não reinstala aplicação, não refaz pacote/regressão, não reimporta nem consulta workspace real. Os diagnósticos ficam em diretórios temporários novos, sem expurgo automático. Retornar somente JSONs agregados, códigos PASS/FAIL e resultado manual; não publicar caminhos, nomes ou arquivos reais. PASS dos invariantes técnicos não comprova adequação do tempo percebido; avaliar medições com o proprietário antes de encerrar #12. Nenhuma mudança no runtime; procedimento novo revisado estaticamente, execução Windows ainda pendente.

## OP3-PERFORMANCE

Usar PowerShell 5.1 Windows amd64 sem elevação e Python 3.13.14 com SQLite 3.50.4. Antes de executar, conferir o blob de scripts/accept-op3.ps1 com o publicado pelo orquestrador e fornecer o SHA completo revisado da main. Executar na raiz com os valores locais de $sha, $python e $runtime definidos.

```powershell
.\scripts\accept-op3.ps1 -ExpectedCommit $sha -PythonExe $python -RuntimeZip $runtime
```

O procedimento clona a main em diretório temporário novo, exige SHA, ancestralidade, blob e árvore limpa, roda testes focados, compara dois builds, confere manifesto e isolamento, reabre uma base sintética v7 da baseline e compara bases novas. Se omitido o ZIP do runtime, baixa o oficial com SHA-256 fixado. Rede apenas na preparação. Reservar espaço para os dois pares de bases, runtime, originais e temporários. Os diretórios sintéticos ficam preservados. Qualquer falha invalida a comparação. O procedimento não abre o acervo do operador, não instala nem substitui a versão aceita.

Só após revisão, incluir -IncludeScaleAndMotw na mesma chamada para acrescentar ao candidato a escala histórica de 43 ocorrências e a seleção manual das duas sondas no navegador. Registrar eventual recusa sem remover ADS. A opção reaproveita o procedimento anterior e omite sua antiga comparação de quatro ZIPs. Sem a opção, as duas provas permanecem pendentes. Um PASS técnico não concede aceite de tempo percebido, geração ou fechamento da #12.

### Reprodução e interpretação

scripts/bench-op3.py gera deterministamente quatro ZIPs e quatro SQLs com --generate 137934 em diretório inexistente passado como argumento posicional. Para repetir a amostra menor, usar 14000. Para casos negativos, usar 500 e --edges. Reutilizar os mesmos arquivos com --workspace apontando para diretório inexistente diferente em cada processo e PYTHONPATH apontando somente para src da revisão avaliada. A base fixa é 00dbdd64fd7f01413250bdcf4580ee23bca4ddda. A versão injetada nos dois serviços é OP3-benchmark. A medição abrange CorrelationService.ingest a partir de descritores de fonte com hash e tamanho, sem transferência HTTP, abertura, reabertura ou cálculo do comparador. O pico é o working set máximo do processo até o retorno da importação.

O comparador percorre todas as tabelas por rowid e inclui tipos, ordem, identificadores, bytes, proveniência, auditoria e resumo da correlação. Apenas created_utc de loads e resumo, started_utc, finished_utc e duration_ms de executions e occurred_utc de audit_events são voláteis. Preserva nulidade nas tabelas. Exige igualdade SHA-256 da projeção, estabilidade dos originais e do arquivo SQLite após reabertura com quick_check e foreign_key_check.

Usar --diagnostic separadamente em amostra pequena. cProfile, trace SQLite e amostragem do journal interferem nos tempos. A contagem de trace inclui disparos repetidos de triggers, enquanto changes mede linhas modificadas. O tamanho amostrado do journal é limite inferior. Temporários em memória entram no pico do processo. Os tempos por seção incluem entrega de chunks, CRC, Expat, callbacks e flushes intermediários, excluindo document_end. Custos próprios do profiler auxiliam a localizar leitura, hash, descompressão e preparação de linhas. O residual de archive_ms menos sqlite_flush_ms e resolution_ms agrupa esses custos. Não somar componentes novamente ao total.

### Evidência de engenharia OP3-A em 06/12/2026

Windows 11 amd64 sem elevação, Python 3.13.14, SQLite 3.50.4. Quatro ZIPs com 43.990.281 bytes, 119.276.068 expandidos, quatro SQLs com 13.220 bytes, 12 membros XML, 1.660.800 nós (1.103.544 CURRENT, 551.732 HISTORY, 5.524 COMMENTS), 416.568 atributos, 1.245.581 fragmentos e quatro declarações de namespace. Oito sucessos por execução, 20 blocos, 275.880 ocorrências UUID, 275.896 entidades, 137.940 relações, 137.944 defaults e 4.153.726 alterações SQLite. Igualdade nas 28 tabelas e no resumo em cada par.

| Mediana de três execuções | Base | OP3 | Redução |
|---|---:|---:|---:|
| Processamento total | 213,206 s | 73,656 s | 65,45% |
| ZIP inclusivo | 212,829 s | 72,746 s | 65,82% |
| Flush SQLite | 57,470 s | 28,645 s | 50,16% |
| Resolução | 109,084 s | 28,812 s | 73,59% |
| Residual XML/ZIP | 43,544 s | 15,289 s | 64,89% |
| Demais operações | 0,377 s | 0,910 s | aumento de 141,30% |
| Pico de memória | 46,45 MiB | 46,64 MiB | aumento de 0,40% |
| Banco | 433.111.040 bytes | 432.988.160 bytes | 0,03% |

Medianas independentes por linha. Tempos totais por par em segundos (base → OP3) de 49,756 → 24,216, 215,103 → 73,656 e 213,206 → 86,073. Houve grande variação no host. A primeira dupla antecede a importação do módulo de apoio ao profiling. A execução OP3 de 85,189 s da segunda dupla foi repetida para igualar essa importação entre os processos. A comparação da amostra de 168.662 nós em três pares deu medianas de 5,213 → 2,504 s. Nenhuma dessas medições permite prever a duração dos arquivos do proprietário.

Diagnóstico separado com 6.424 nós e os seis estados (8 ABSENT, 8 EMPTY, 508 PRESENT, 4 INDETERMINATE, 8 AMBIGUOUS, 4 UNRESOLVED) equivalente. Trace de SELECT 13.438 → 286 e de INSERT 16.143 → 4.267, com quatro instruções WITH na candidata. Journal amostrado de 246.752 → 226.232 bytes. A consulta antiga ordenava filhos e materializava DISTINCT. O novo percurso de UUID usa o índice por snapshot/nome, a chave do pai e buscas cobertas por pai/nome e nó/seq. As consultas adicionais de texto ordenado ficam restritas aos UUIDs fragmentados.

Experimentos exploratórios com 8.192 registros e cache de 16 MiB não demonstraram vantagem estável que justificasse aumentar os limites. Grupos SQL de 16, 64 e 128 linhas reduziram o trabalho por chamada. A escolha de 64 limita parâmetros e conserva o orçamento de memória. A avaliação sequencial deixou cerca de quatro quintos do tempo nos componentes de escrita e resolução. Mantido um escritor sem processos auxiliares, pois serializar eventos em filas limitadas no Windows acrescentaria cópias, espera e coordenação de cancelamento, ordem e rollback sem ganho demonstrado.

Regressão local de 167 testes aprovada, sintaxe JS válida e prova HTTP sintética combinada com oito sucessos, progresso, limpeza e reabertura. O procedimento recusou SHA incorreto no PowerShell 5.1. Aceite macro do SHA publicado, experiência visual, MOTW e escala de 43 ocorrências permanecem pendentes na #12.

### Aceite macro OP3 — 06/12/2026

SHA de código `d3465328b9af9ea409a22d1c60220401692b645c`, procedimento `scripts/accept-op3.ps1` blob `ada0ea2bc76ff086b0e94af3be51f16bffa44ce5`. Recuperação inicial por git archive apresentou divergência; recuperação binária por git cat-file blob e gravação de bytes passou, sem relaxar integridade. 72/72 testes focados Windows PASS, dois builds idênticos ao SHA-256 aceito `a1f9cffbff89adad242f250f65bf3b85a1163140a27194a438c2f64df5e33685`, upgrade sintético v7 e seis estados PASS. Comparação de 1.660.800 nós: 48,592 e 61,099 s na base; 24,932 e 23,271 s na candidata; redução agregada 56,06%, igualdade das 28 tabelas. Escala: 43 ocorrências, 42 sucessos e uma falha esperada, 425.233.979 bytes comprimidos, 1.600.622 nós, processamento 21,856 s; MOTW HTTP PASS. Prova manual isolada posterior: duas sondas, 2/2 sucessos, 22 nós, 0,24 s; bytes/ADS intactos, reabertura v7, dois defaults PRESENT, zero SQL, OP3_MOTW_FINAL PASS. A sessão intermediária com carga não sintética não constitui prova MOTW; tratar seu workspace como privado. Carga operacional observada: 347,80 → 125,35 s (63,96%), cardinalidade idêntica, identidade binária não comprovada independentemente; desempenho aceito pelo proprietário. Geração BLOCKED. #12 concluída; nenhum novo teste exigido pela consolidação documental. Referências: comentários 7467188128, 7467255213, 7467268725, 7467378390 da #12.

## OP4-PARTIAL — ferramentas independentes de distribuição (#13)

`releases/op3-analysis.json` é o registro de identificação do ZIP já homologado; não cria uma nova versão nem substitui a prova Windows existente. `scripts/release-tools.py verify-package` lê até 128 MiB do pacote, compara SHA-256 externo antes de interpretar ZIP, exige ZIP_STORED, inventário limitado a 2.048 membros, nomes não ambíguos/seguros, manifesto até 1 MiB, identidade do runtime e hashes internos. Sem extração, instalação, abertura de workspace, acesso à rede ou execução. O hash externo tem origem no aceite documentado de #12. A função de verificação é testável com registros sintéticos; o CLI usa somente o registro fixado.

Recuperação de procedimento sem transformação de encoding ou EOL: em repositório local que já contém os objetos Git confiáveis, usar commit completo, blob completo e caminho de procedimento previamente publicados. Exemplo para o procedimento histórico OP3, sem executá-lo:

```powershell
$Out = Join-Path $env:TEMP ('OP3-procedure-' + [guid]::NewGuid().ToString('N') + '.ps1')
py -3.13 -I scripts/release-tools.py recover-procedure --repo . --commit d3465328b9af9ea409a22d1c60220401692b645c --blob ada0ea2bc76ff086b0e94af3be51f16bffa44ce5 --path scripts/accept-op3.ps1 --output $Out
if ($LASTEXITCODE -ne 0) { throw 'Procedimento nao recuperado; nao executar.' }
```

A ferramenta não faz fetch, checkout, alteração de HEAD ou execução do procedimento. Exige objeto commit, vínculo caminho/blob, objeto blob de até 1 MiB, recomputa SHA-1 Git e cria exclusivamente um novo arquivo .ps1 fora do repositório; usa destino escolhido pelo operador, não um caminho vindo do pacote. Usar pasta local privada, não compartilhar nem substituir arquivos existentes. A verificação de blob não prova autorização para executar o procedimento recuperado; decisões de aceite e SHA exigido continuam independentes. Não reexecutar o aceite OP3 apenas porque o exemplo o recupera.

Testes isolados: `python -m unittest discover -s tests -p test_release_tools.py -v`. 12/12 PASS em sandbox de desenvolvimento Python 3.13.5/Git 2.47.3, somente ZIPs e repositórios sintéticos: hash incorreto antes de parse, manifesto, inventário, hash por membro, duplicatas, nomes inseguros, JSON duplicado, modo/layout, recuperação byte a byte mesmo com working tree divergente, recusa de blob/caminho divergente, destino no repositório e sobrescrita. Blobs testados: scripts/release-tools.py 71293f2a5b4d1e56d65d488d16aeb9e7e7164b00; tests/test_release_tools.py ee431ca9684bdc2a04b53f8faa155f684c2b2b0c; releases/op3-analysis.json e494f9303ba70508b6d325c968ecc609bdfe4572. Prova Windows e verificação do ZIP físico homologado pelo novo utilitário não executadas. Nenhum dado privado, runtime, schema, controle HTTP ou regra de geração alterados. Não repetir regressão macro da versão aceita.

### OP4-PARTIAL-R1 — revisão e aceite focal único

A revisão de recuperação reproduziu quatro falhas no blob original: refs de substituição Git podem alterar o vínculo caminho/blob, um subdiretório pode mascarar a raiz do repositório, a resolução do caminho final pode seguir link simbólico pendente e nome reservado Windows pode ser aceito como destino. Corrigir exclusivamente a ferramenta auxiliar: desabilitar substituições de objetos, confirmar a raiz real, validar nome Windows e resolver somente o pai antes da criação exclusiva. Não constitui sandbox contra processos concorrentes do mesmo SID; usar Git/Python confiáveis e pasta temporária privada local. O verificador ZIP e o registro homologado permanecem inalterados.

Prova isolada Python 3.13.5/Git 2.47.3: quatro regressões falharam na base, 16/16 testes da ferramenta passaram após correção; um teste adicional de integração do executor focal, incluindo pacote adulterado, passou. Testes: python -m unittest discover -s tests -p test_release_tools.py -v e python -m unittest discover -s tests -p test_accept_op4_partial.py -v. O caso de nome reservado é teste da política portátil, não prova de dispositivo Windows. Sem CI desta revisão nem prova do ZIP físico. Não repetir testes da aplicação.

Quando Windows 11/Python 3.13.14 estiverem disponíveis, usar somente o procedimento abaixo em PowerShell 5.1 não elevado, na raiz do repositório confiável, com os objetos Git da publicação R1 disponíveis e o ZIP físico OP3 já homologado. Informar SHA completo da publicação R1 registrado em #13 (não usar SHA da aplicação como se fosse o da ferramenta). O bootstrap verifica o vínculo e o blob do executor antes de executá-lo; somente código ASCII passa pelo pipeline textual, nunca os bytes dos blobs. O executor recupera os blobs fixados da ferramenta e registro em pasta temporária privada, verifica pacote/manifesto/inventário e recupera os bytes históricos de scripts/accept-op3.ps1; tenta repetir a recuperação, exige recusa e bytes intactos, não inicia o PS1 e descarta a pasta temporária. Sem extração do ZIP, instalação, rebuild, regressão macro, importação, benchmark ou MOTW. Se objetos faltarem, obter a publicação confiável antes do aceite; não improvisar com HEAD ou converter EOL.

```powershell
$ErrorActionPreference = 'Stop'
$Repo = (Get-Location).Path
$Package = Read-Host 'Caminho completo do ZIP OP3 homologado (sem aspas)'
$ProcedureCommit = Read-Host 'SHA completo da publicacao R1 da issue 13'
$ProcedureBlob = '9980dd217d7a1ad8d5ad294c52cd975e86c63a3c'
@'
import hashlib, pathlib, re, subprocess, sys, tempfile
repo, package, commit, blob = sys.argv[1:]
def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", repo, *args],
        stderr=subprocess.DEVNULL)
def check(ok):
    if not ok:
        raise ValueError("PROCEDURE_INTEGRITY")
def digest(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw,
                        usedforsecurity=False).hexdigest()
try:
    check(re.fullmatch(r"[0-9a-f]{40}", commit) is not None)
    check(git("rev-parse", commit + ":scripts/accept-op4-partial.py").strip() == blob.encode("ascii"))
    check(git("cat-file", "-t", blob).strip() == b"blob")
    size = int(git("cat-file", "-s", blob))
    check(0 < size <= 1024**2)
    raw = git("cat-file", "blob", blob)
    check(len(raw) == size and digest(raw) == blob)
    with tempfile.TemporaryDirectory(prefix="BS-Skye-OP4-bootstrap-") as folder:
        procedure = pathlib.Path(folder) / "accept-op4-partial.py"
        check(not procedure.resolve().is_relative_to(pathlib.Path(repo).resolve()))
        with procedure.open("xb") as stream:
            stream.write(raw)
        check(digest(procedure.read_bytes()) == blob)
        print("PROCEDURE_INTEGRITY PASS", flush=True)
        code = subprocess.run([sys.executable, "-I", str(procedure),
                               "--repo", repo, "--package", package],
                              check=False).returncode
except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
    print("PROCEDURE_INTEGRITY FAIL")
    code = 2
raise SystemExit(code)
'@ | & py -3.13 -I - $Repo $Package $ProcedureCommit $ProcedureBlob
if ($LASTEXITCODE -ne 0) { throw 'OP4_PARTIAL_FOCUSED FAIL' }
```

Aceite somente com PROCEDURE_INTEGRITY PASS, JSON status PASS, package/manifest_inventory/tool_integrity/recovered_blob/no_overwrite PASS, recovered_procedure_executed false, generation BLOCKED e scope OP4_PARTIAL_FOCUSED. Registrar somente a saída sanitizada em #13. O bootstrap PowerShell e a execução no Windows de referência permanecem pendentes; a integração sintética não substitui este gate. Não fechar #13 antes da evidência focal.

### CONSTRUCTION-PREVIEW — validação focal

CI "Construction preview focused" em Windows/Python 3.13.14, sem volume, sem repetir aceite OP3/OP4-PARTIAL, sem executar SQL. Testar codec/reversibilidade, espaços e valores existentes, Unicode e BOM, preservação de guard/gerador/linhas, replay, rejeições de duplicidade/ausência/alteração de fonte, ausência de escrita e rotas de prévia, inventário e sintaxe JavaScript. Candidato continua análise local; CI não prova compatibilidade do terceiro nem homologa geração. Teste humano crítico posterior: usar nova revisão autorizada coerente com par positivo, conferir prévia original/resultante, alertas, estados e contagens, sem publicar conteúdo real. Não atualizar pacote OP3 homologado por este commit; construir candidato versionado separado somente após avaliação dos testes.

### OP6 — gate focal de geração sintética

O workflow Generation lab focused (mesmo arquivo de CI construction-preview.yml) testa plano, digest, aprovação sintética, alterações e pacote completo, falhas de escrita/rename e não sobrescrita, regressão focal de codec, parser, revisão e HTTP/JS. Executa scripts/gate-op6.py em Windows/Python 3.13.14 e publica um ZIP de demonstração exclusivamente sintético separado do candidato de análise portátil, cuja reprodução, manifesto e runtime embutido são conferidos. A publicação do ensaio é em pasta descartável de CI; não comprova permissões, atomicidade com auditoria persistida ou recuperação de saída real. Não repetir testes de volume/MOTW ou exigir nova ingestão do proprietário nesta onda.

### OP7 — prova de publicação durável

CI Recoverable generation focused: casos de persistência/reabertura de aprovação, digest/operador divergente, revogação, interrupções antes do staging, após staging e após rename, falha de rename, adulteração, arquivo ausente, lock, hardlink e objeto estranho. Gate scripts/gate-op7.py reusa a demonstração OP6, verifica pacote após recuperação e emite apenas JSON sanitizado. A prova de estado/rename/reabertura usa adaptador de teste exclusivamente descartável em Windows, sem afirmar DACL; a prova real usa open_publication no host não elevado, sem substituição de verificador. A CI inicial 47804578213 recusou proprietário/DACL; no runner elevado, registrar BLOCKED_HOST_ELEVATED, testar a recusa antes de criar arquivos e executar o restante da CI separadamente. A prova focal no Windows não elevado continua obrigatória, juntamente com o gate final; não pedir repetição de OP5/OP6. Casos adicionais: staging parcial e término abrupto de processo após rename. A interrupção injetada não simula perda física de energia. Regressão focal de plano/codec/HTTP e distribuição isolada; não repetir volume ou importar dados reais.

OP7-R2 local: 50 blobs PASS, 8 positivos PASS, 5 erros WinError 32 na mesma chamada de rename, 1 skip negativo. OP7-R3 testa rename de filho sob handle real da raiz, recusa de substituição e de rename da própria raiz, sem atribuir prova de DACL ao host elevado. Reexecutar apenas gate focal no Windows não elevado, com recuperação binária de blobs e sem dados reais. A hipótese de conflito de compartilhamento será confirmada pelo resultado local; não presumir antivírus nem desativá-lo.

OP7-R3 foi aceito pelo proprietário em 07/12/2026 (50 arquivos, 15 PASS, 1 skip negativo, recuperação privada integrada PASS). OP8: testes de decisão completa, alerta, plano/patch/digest divergente, manifesto, reabertura de dois bancos, recuperação de pacote e recibo idempotente, journal abortado e saída de outra execução. CI focal com fixtures e adaptador de teste para reconciliação; a plataforma elevada continua distinguida da prova de segurança local já obtida para o mecanismo inalterado. Não solicitar repetição manual nesta onda.

OP8 CI 47809684319 SUCCESS: 113 testes focados PASS, novos 5 de bundle e 3 de reconciliação; 3 testes de plataforma no host elevado, 13 skips por elevação, prova local OP7-R3 anterior permanece válida para o mecanismo inalterado. Aplicação 95 arquivos, build reproduzível e isolamento PASS. Lote seguinte de consumo do mesmo artefato: workflow stage-analysis-candidate.yml baixa exclusivamente o artefato fixado por run e nome, verifica hash interno independente do transporte, testa extração em dois pais novos (espaços/acentos), runtime isolado e recusa de sobrescrita; roda somente regressão de ferramentas de distribuição. Não abre workspace ou reexecuta gate OP7. Testes de staging sintético não executam runtime falso.

## OP9 — regressão de integração

Testes novos em test_generation_lab.py exercitam a consulta real com fixtures, plano disponível/indisponível, retenção corrompida simulada, escopo inválido, categorias desconhecidas, ausência de nomes/digest no retorno sanitizado e zero escrita. O workflow de construção verifica também sintaxe JavaScript e candidato de análise versionado; resultados devem ser obtidos na CI do commit, não presumidos. OP3 e mecanismo privado OP7-R3 não são modificados; nenhum novo aceite humano intermediário.

OP9 CI 47814091486 SUCCESS: 117/117 testes focais, incluindo quatro novos de prontidão, consulta sem escrita, falha de integridade sanitizada e plano indisponível. Sintaxe JS PASS, bundle exclusivamente sintético 8 scripts (3 modificados e 5 preservados), pacote 95 arquivos, reprodução e isolamento PASS. Plataforma elevada: 3 positivos e 13 skips de controles privados, recusa BLOCKED_HOST_ELEVATED; não substitui OP7-R3 já aceito. O lote de distribuição fixa o ZIP pelo hash do log e verifica consumo direto/transportado com staging não destrutivo; sem alteração de mecanismo de segurança, banco ou runtime.

OP9 fechamento técnico do candidato parcial: CI 47814480680 SUCCESS no commit b105fa861b94bdb382c57776c8f853d6e0361f48, 7/7 testes de staging e 16/16 da regressão de integridade. Consumo do ZIP interno e transportado do candidato fixado, 95 arquivos, caminhos com espaços e acentos, runtime isolado, recusa de sobrescrita e workspace não aberto. Total focal final de aplicação e distribuição 140/140; além disso, 3 testes positivos de plataforma e 13 skips de host elevado, sem novo aceite de DACL. Comparação remota confirmou blobs idênticos de releases/op3-analysis.json, releases/op8-analysis-candidate.json, windows.py, publication.py, release-tools.py, generation_bundle.py e generation_reconciliation.py. Não repetir testes locais homologados. Sem aceitação funcional real de OP9.

## OP10 — testes focais

Testes no laboratório já existente exercitam consulta bidirecional sem leitura de BLOB, cardinalidade reconciliada, limite exato e excedido, inconsistência de chave, estado desconhecido sanitizado, escopo de módulo, fila ligada ao digest, navegação real à prévia e ausência de escrita. O workflow Windows compila JS e constrói candidato de análise separado; não confundir com homologação. Preservar OP3/OP7-R3 e não solicitar nova prova humana dos mecanismos inalterados.

OP10 CI 47816664547 SUCCESS: 120/120 testes focais (três novos), JS PASS, pacote 96 arquivos, reprodução e isolamento PASS; prova sintética 8 scripts/3 modificados/5 preservados. Host elevado: 3 testes de plataforma positivos, 13 skips, não substitui OP7-R3. O lote de staging usa o artefato pinado sem reconstrução e acrescenta prova de encadeamento das consultas no runtime instalado, fixture já existente em memória, sem workspace. Resultados deste lote devem ser consultados separadamente.

OP10 fechamento do candidato de análise: CI 47817190101 SUCCESS em f58294813a4a39374061981a0af7e5551d83ca81, 7/7 testes de staging e 16/16 de integridade; total focal 143/143 (120 aplicação + 23 distribuição). Além disso, prova encadeada no runtime instalado PASS (evidências bidirecionais, plano, fila, prévia e zero escrita em SQLite em memória), ZIP interno/externo, isolamento e recusa de sobrescrita PASS. WORKSPACE_NOT_OPENED. Blobs OP3/OP8/OP9, windows.py, publication.py, release-tools.py, generation_bundle.py, generation_reconciliation.py e fixture gate-op6.py idênticos à base. Nenhum novo aceite DACL ou visual/funcional real. A observação bidirecional possui limite explícito de 2.000 por direção; desempenho com acervo real não medido nesta onda.

## OP11-H — orquestração de entrega

Testar somente o novo handoff: ausência de lançamento implícito, workspace novo, pré-condições de host/argumentos, recusa de pai de instalação existente, recusa de staging/recibo divergente e falha de sessão sem aceite. Mocks isolados para host/staging/processo, sem execução de aplicação ou abertura de workspace real; não substituem a prova CI OP10 já registrada ou a sessão humana. Nenhum novo build, teste de DACL ou benchmark. Roteiro em docs/homologation-op10.md.

OP11-H CI 47819741689 SUCCESS no commit c168c934829627c2c227e3c64548f5b048068554: 6/6 testes focais de orquestração, HANDOFF_ORCHESTRATION PASS; NO_REAL_WORKSPACE; GENERATION BLOCKED. Somados aos 143 testes OP10 já registrados, 149 positivos nas duas entregas; não é nova regressão integral. Host/staging/processo simulados nos seis testes; a sessão humana real permanece pendente. Nenhum novo build, runtime, schema, controle de segurança ou evidência E07/E08.

## OP15 — teste focal de fluxo de lote

Testes Node executam funções reais de app.js antes da inicialização do navegador, com DOM mínimo e transporte simulado: ação visível, seleção, rascunho, conflitos, consulta de campos, cancelamento, recusa e falha após persistência. Testes LotService existentes verificam persistência, atomicidade, confirmação/reuso. Não equivalem à prova visual real; CI existente de pacote também executa suas verificações automáticas. Nenhuma exigência de repetir aceite OP10 dos demais itens.

OP15 CI 47844226087 SUCCESS no commit 9ef33339fd6fb22f32cecde0799ac225a74b0ce1: seis testes de LotService, três testes JS do fluxo e 120 testes da regressão automática já configurada, total 129/129 focais/automatizados, mais 3 positivos de plataforma e 13 skips no host elevado. Build reproduzível, 97 arquivos, isolamento embarcado PASS. Não declarar novo aceite DACL ou real; os controles e pins anteriores não foram alterados. O consumo do artefato OP15 fixado é validado separadamente pela CI de staging, com smoke específico de lote em memória sintética.


## OP23-RC — regressão de apresentação

Primeira CI 48057351394: núcleo local de qualificação, fluxo misto/zero, recuperação, HTTP e regressões Python anteriores passaram; 14 skips por necessidade de host Windows não elevado. A CI interrompeu antes do pacote por mudança de app.js incompatível com o pin de bytes legados. Corrigir preservando app.js integralmente e isolando o transporte /qualification no shell V2; manter o teste de integridade legado, sem atualizar o pin para mascarar a divergência. Reexecutar CI do candidato corrigido.

## OP23-FINAL-R2 — correção de fixture

CI 48064724797: configuração 3 PASS, ingestão 11 PASS; teste novo de catálogo falhou por fixture contendo somente History, sem Definition corrente obrigatória. Corrigir fixture incluindo Definition sintética válida em membro independente, manter teste de persistência integral, rollback e código XML_TOKEN_LIMIT. Nenhuma alteração no runtime ou relaxamento da validação de catálogo. Reexecutar CI antes de publicar pacote.
