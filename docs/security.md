# Segurança e confidencialidade

Repositório público: somente código, documentação sanitizada e fixtures integralmente sintéticas. Proibidos artefatos reais, UUIDs internos, caminhos, credenciais, configurações sensíveis, relatórios, logs e bases operacionais, inclusive dados derivados. Não enviar dados reais a agentes, CI ou serviços externos. Não modificar originais, executar SQL importado, conectar a bancos de origem ou transmitir telemetria.

Dados privados e diretório operacional fora do repositório. .gitignore é defesa auxiliar; revisar conteúdo e nomes, selecionar caminhos explicitamente e verificar o diff antes de publicar. Nunca usar git add . ou inclusão forçada indiscriminada. Fixtures preferencialmente geradas em diretórios temporários por testes.

Antes de ingestão: validar tamanho, quantidade e tipos; tratar ZIP traversal/bombs, links, junctions, colisões, XML inseguro (DTD e entidades), encodings e limites de memória/tempo. Nunca extrair caminhos não confiáveis para o sistema de arquivos. Parametrizar consultas SQLite e escapar saída HTML. Não expor payloads em logs.

Antes de UI web: restringir loopback, validar Host e origem, proteger operações de estado contra CSRF, não habilitar debug, CORS permissivo ou recursos remotos. Upload local deve usar staging privado, nomes internos seguros, limites e limpeza; não confiar em nome, MIME ou extensão declarados. Provar controles e desempenho antes de homologar.

## Diretório operacional Windows — candidato O1-L01

O adaptador nativo (ctypes/Win32) admite apenas caminho absoluto canônico em unidade fixa local NTFS com mapeamento direto de volume; recusa UNC, dispositivos, SUBST, componentes reservados, ADS, travessia, aliases resolvidos e reparse points inclusive ancestrais. Manter handles de diretórios abertos sem compartilhar escrita/exclusão durante a sessão; recusar falhas de abertura. Diretório dedicado novo (um único nível com pai existente) criado com modo 0o700 do Python 3.13; diretório existente exige proprietário igual ao SID do token, DACL protegida, regras allow restritas ao operador, OWNER RIGHTS, SYSTEM e Administradores e herança para arquivos/subdiretórios. Arquivos previstos exigem tipo regular, um único hard link, proprietário e DACL restrita; recusar conteúdo estranho. A identidade vem do token primário e GetUserNameW, recusando impersonação de thread, não de variáveis de ambiente. SID/nome são privados e não aparecem em logs técnicos.

A exclusividade usa handle do arquivo de lock sem compartilhamento, mantido até fechamento da conexão. A proteção visa terceiros sem as permissões do operador; não constitui sandbox contra outros processos do mesmo SID, SYSTEM ou administradores. A política é conservadora: volumes não NTFS, perfis redirecionados, ACLs fora da lista permitida ou diretórios com handles incompatíveis são recusados; não ampliar permissões automaticamente nem solicitar elevação. Somente a prova sintética no Windows de referência poderá liberar escrita operacional. Consultar persistence.md para recuperação e limites.

Referências técnicas: https://docs.python.org/3.13/library/os.html#os.mkdir ; https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-createfilew ; https://learn.microsoft.com/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo .

## Ingestão candidata

A leitura usa apenas streams locais seekable; não extrai membros para disco. A fase de UI deverá reutilizar o transporte local que mantém handles de leitura e recusa reparse points. Limites centrais, rejeição de ZIP64/multivolume, nomes ambíguos, links, criptografia e métodos não autorizados; validar CRC e contagem real dos bytes. XML por Expat incremental, apenas UTF-8/UTF-16, sem DTD, entidades declaradas ou referências externas; preservar nomes qualificados e eventos de texto. Não enviar conteúdo ou caminhos em diagnósticos públicos. Aceite exclusivamente sintético até gate macro.

Correção do gate O1: validar o nome original de cada membro, rejeitar explicitamente dois-pontos (inclusive prefixos de unidade) e barras invertidas antes de aplicar isreserved; recusar nomes alternativos via Unicode Path extra field (0x7075), divergência de nome efetivo e ZIP64 extra field. Nomes UTF-8 nativos continuam suportados. Fixtures de nomes inválidos escrevem diretamente os bytes nos cabeçalhos ZIP para evitar que o escritor zipfile normalize as barras conforme o sistema operacional.

## Candidato HTML local

Servidor HTTP stdlib vinculado exclusivamente a 127.0.0.1 e porta efêmera; Host exato, Origin de mesma origem e bearer aleatório de sessão obrigatórios na API POST, token no fragmento inicial retirado da URL pelo cliente, sem logs de requisição. CSP restritiva, sem CORS, sem recursos remotos, no-store, nosniff e bloqueio de frames. Rotas estáticas fechadas, JSON limitado, lista explícita de operações e consultas parametrizadas; renderização de dados com textContent. Uma thread proprietária da conexão SQLite e um trabalho por vez. Não implementa multipart, upload de arquivos externos, escrita de pacote ou autorização de geração. Verificar controles e navegador no Windows; não é isolamento contra processos do mesmo usuário. Encerrar pelo botão ou Ctrl+C; fechar a aba não inicia outro módulo. Uso real não liberado.

## Prova de upload sintético — histórico DS1

POST /upload usa os mesmos controles Host/Origin/token, Content-Type application/octet-stream, Content-Length único, nome exato da lista autorizada, tamanho exato e limite central por tipo, leitura em blocos de 64 KiB, prazo de transferência, SHA-256 e rejeição de conteúdo divergente. O corpo não é salvo: após provar bytes idênticos à fixture, a análise reutiliza sua fonte local previamente autorizada, revalidada pelo manifesto. Nomes recebidos não viram caminhos de escrita. Ingestão exige transferência verificada por sessão e consome o conjunto de autorizações. Não é transporte operacional de arquivos arbitrários: staging privado, proveniência BROWSER_UPLOAD, retenção/limpeza e gate específico continuam pendentes. A versão registrada é a ocorrência analisada a partir da fixture; não inventar proveniência do arquivo no computador do navegador. Sem alterações em autorização SQL.

### Rejeição HTTP no Windows

Para POST com Content-Length único e válido, rejeições de corpo ainda não consumido de até 64 KiB descartam os bytes restantes com prazo de dois segundos antes da resposta, sem persistência ou autorização. Corpos grandes, framing inválido ou conexão interrompida não exigem consumo ilimitado; encerramento pode impedir a entrega do JSON. Preflight autenticado valida nome/tamanho antes de transferir e não autoriza ingestão; SHA-256 integral continua obrigatório. A autorização de fixture anterior é invalidada no novo preflight/tentativa autenticada. Mensagens com códigos fixos, sem detalhes privados. Não reduzir controles de Host/Origin/token, limites ou manifesto.

### DS2 — controle de autorização temporária de upload (incremento anterior ao staging)

O cliente candidato usa XHR para progresso real de bytes e cancelamento, com reset autenticado das verificações da sessão antes de novo conjunto de transferências e após falha/cancelamento. O servidor serial limpa somente autorizações efêmeras, sem excluir originais ou dados persistidos. Cancelar não concede ingestão nem reduz controles de manifesto e SHA-256. Se a limpeza não for confirmada, a UI orienta reiniciar a sessão. Ainda não há staging privado de arquivos arbitrários nem retenção operacional. Validar cancelamento e recuperação no navegador Windows antes do aceite.

## DS2 — transporte sintético com staging privado

O workspace autorizado possui área upload-stage privada exclusiva, DACL/NTFS e handles de ancestrais verificados; lock exclusivo, nomes internos aleatórios com extensão permitida, recusa de objetos estranhos, reparse points e hard links, recuperação sob exclusividade. O corpo é gravado em arquivo exclusivo, SHA-256 comparado ao manifesto durante a transferência, flush/fsync, tamanho e DACL conferidos; processamento usa os bytes transferidos e confere hash/tamanho novamente antes de registrar a ocorrência. Não reutiliza a fixture de origem como fonte de processamento. Revalidação do manifesto mantém gate fechado a arquivos arbitrários. Limite de quantidade e total por lote; reserva de 256 MiB de disco para staging, não garantia de espaço para expansão/SQLite. Cancelamento/reset/falha descartam temporários; após submit a propriedade dos temporários passa ao worker, que limpa antes de publicar o resultado. Falha de limpeza exige reabertura; recuperação elimina somente nomes internos validados. Não usar dados reais. Retenção de bytes SQL até 8 MiB por conteúdo ocorre no banco privado, sem execução; integridade verificada novamente na futura geração. Aceite Windows ainda obrigatório.


## OP1 — Gate próprio antes do uso real

Separar modo preview (manifesto sintético obrigatório) de modo operacional explicitamente iniciado, somente após aceite do gate Windows. Não aceitar opção que desabilite controles ou libere geração. Workspace dedicado privado, externo ao repositório e originais; manter NTFS, DACL, exclusividade, validação de ancestrais e limites. Receber somente ZIP/SQL selecionados pelo operador, identificar transferência por ocorrência e nome de exibição (Unicode permitido sob regras de validação), não usar nome externo como caminho; nomes repetidos não se confundem. Staging com integridade, tamanho/quantidade/expansão, cancelamento e limpeza, recuperação sem excluir objetos desconhecidos. Definir política de reserva/capacidade SQLite, retenção, backup e recuperação; não expurgar silenciosamente registros ou arquivos originais. Revisar controles locais HTTP e escaping também para relatórios. Aceite sintético com nomes arbitrários e cenários negativos antes de qualquer prova real, esta exclusivamente local pelo proprietário. Não publicar dados, logs, nomes, hashes ou identificadores reais. Sem geração, execução ou conexão com banco. Critérios de implementação e aceite na #12.


### OP1-A/B candidato interno

open_analysis_workspace valida separação do repositório antes da criação, pin de ancestrais, raiz privada NTFS e somente diretórios dedicados conhecidos. O modo operacional interno não é selecionável por solicitação HTTP nem pela CLI pública; preview mantém manifesto. Preflight JSON valida nome Unicode, tipo, tamanho e orçamento, emite ID aleatório de uso único, não nome no cabeçalho. Nomes idênticos são ocorrências distintas. O servidor calcula SHA-256 durante transferência e novamente no arquivo privado, processamento reconfirma bytes/tamanho; não confundir com hash autenticado do original do cliente. Reset revoga reservas e apaga somente staging controlado. Ainda pendentes política de capacidade/backup, gate real HTTP Windows e distribuição; não liberar uso real.


### Capacidade e preservação OP1

Decisão inicial conservadora: máximo de 8 GiB para páginas do arquivo SQLite (não inclui journal, temporários ou outros arquivos), mínimo de 1 GiB livre antes de nova ingestão, além da reserva de staging. Não é garantia de expansão ou de sucesso de escrita; SQLite FULL e falhas devem abortar sem geração. Sem expurgo automático, sem exclusão de originais. Backup offline: encerrar sessão, preservar cópia íntegra de todo o workspace dedicado em destino privado local, sem copiar durante transação, manter controles de acesso e validar reabertura/integridade antes de confiar em restauração. Atualizar código em diretório separado, nunca sobre dados. Capacidade, recuperação e distribuição precisam de aceite Windows; não disponibilizar dados reais no candidato.


## OP1 — entrada operacional após aceite sintético

O gate sintético e UI foram aprovados no SHA 27c8588ed3b55eab810438eff416271bc7626c5a. A nova CLI workbench-analysis recusa sessão elevada e usa a mesma segurança NTFS/DACL/staging/SQLite validada. Marca raiz operacional vazia com analysis-workspace.v1 (arquivo privado, conteúdo fixo, sem hardlink/reparse, abertura exclusiva na criação); recusa adoção de raiz não vazia sem marcador e preview não aceita marcador. Não é isolamento de processos do mesmo SID. LOCALAPPDATA define localização padrão, caminho explícito opcional sujeito aos mesmos controles. --verify-only abre e recupera normalmente sem ingestão. Não modificar o marcador, não usar diretórios de originais ou código. Distribuição e aceite real condicionados ao procedimento focado em operational-analysis.md; nenhum gate de geração é dispensado.


### Correção focal de importação OP1

O primeiro uso real revelou falso positivo do limite de token pendente no History quando Expat retorna CurrentByteIndex=-1 por reparse deferido. O cálculo passa a manter o maior offset não negativo observado durante callbacks e após cada chunk. Somente documento raiz History sem namespace recebe limite de 2.097.152 caracteres decodificados por token (soma de nomes/atributos no evento) e janela de bytes pendentes de até 4 MiB + chunk (64 KiB padrão); Product/Definition e History aninhado mantêm limites correntes. Comentários/PI também passam por controle de tamanho; DTD, entidades externas, encoding, profundidade, membros, expansão e CRC mantêm controles. Não desativar reparse deferral. Transação por ZIP e rollback em falha permanecem; nenhum artefato privado ou valor de negócio integra código/testes. Não implica garantia de suporte a todos os históricos arbitrários.


## OP1-PERF — acesso a arquivos e capacidade

MOTW (Zone.Identifier) não é indicador suficiente de impedimento de leitura. O navegador não expõe o ADS nem o caminho confiável; preflight lê apenas as primeiras e últimas fatias (até 64 KiB cada), não remove a marca nem modifica originais. Se legível, transferir normalmente; erro de acesso tem orientação contextual, sem inferir causa. Preservar verificação integral de conteúdo, reservas, autorização, CRC, limites e staging. A capacidade nominal passa a 64 ocorrências de importação por carga, mantendo limites de bytes/expansão, espaço e 8 GiB de páginas SQLite; não confundir com o limite independente de 32 membros em lote reutilizável. Capacidade efetiva em escala ainda depende do gate.


## OP2-R3-V — visualizador privado

Consulta autenticada e serial existente, com carga CORRELATION e item pertencente a ela, proveniência e ausência de ocorrência duplicada; usa somente bytes retidos já sujeitos a limite de 8 MiB e SHA-256/tamanho conferidos. Não abrir originais, aceitar caminho de arquivo, chamar banco de destino, gerar SQL ou expor payload em log. Resposta limitada por página (12.000 caracteres, até 100 quebras físicas, 40 blocos) e limites do lexer; CRLF tratado como unidade, fragmentos de linha extensa explicitamente sinalizados. Conteúdo inserido exclusivamente como texto no DOM; sem CDN, editor externo, HTML interpretado ou download automático. Recusar encoding não confirmado; não usar substituição de caracteres. Destaque léxico não é validação SQL, e nenhum comando é executado. Dados privados não integram CI ou documentação.

## OP6 — isolamento do laboratório

Plano real é leitura transitória no worker exclusivo; somente hash e resumo ao navegador local, sem endpoint de saída ou aprovação. Os bytes candidatos permanecem em memória e nunca são gravados pelo módulo operacional. Nenhum parâmetro HTTP ou flag libera a geração. O laboratório separado em scripts/gate-op6.py não abre workspaces ou bancos existentes nem aceita entradas, utiliza fixtures artificiais geradas em memória e saída fixa em diretório novo descartável. A publicação Windows com rename sem substituição prova completude do ZIP sintético e ausência de sobrescrita/rollback em falha controlada; não é prova dos controles NTFS/DACL, ACL de staging, recovery ou atomicidade conjunta com SQLite do futuro fluxo real. Essas provas permanecem obrigatórias antes de exportação operacional.

## OP7 — publicação privada e recuperação candidata

Primitiva `open_publication` valida unidade NTFS local, ancestrais, diretório canônico separado do repositório, owner/DACL protegida, marcador de identidade, nomes fixos, arquivos sem reparse/hardlink, lock exclusivo; SQLite dedicado com DELETE/FULL, trusted_schema OFF, FK, integridade e identidade própria. Não adota diretório com conteúdo não reconhecido nem um banco do acervo. Não é isolamento de administrador/mesmo SID. O journal fixa aprovação e hash/tamanho antes do staging e só permite consumo de pacote COMMITTED com integridade. Testes com interrupções controladas em fronteiras e reabertura não equivalem a prova física de perda de energia. A área experimental não é instalada dentro do workspace de análise; nenhum SQL real sai. O CI não publica journal, SID ou paths; somente evidência sintética sanitizada. A verificação de DACL deve passar em Windows não elevado, sem modo de bypass. A recusa do runner inicial 47804578213 é limitação explícita de plataforma, não PASS. A primitiva real recusa elevação antes da criação da pasta. O adaptador de testes de journal não integra o runtime e não comprova permissões reais.
