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

## Prova de upload sintético

POST /upload usa os mesmos controles Host/Origin/token, Content-Type application/octet-stream, Content-Length único, nome exato da lista autorizada, tamanho exato e limite central por tipo, leitura em blocos de 64 KiB, prazo de transferência, SHA-256 e rejeição de conteúdo divergente. O corpo não é salvo: após provar bytes idênticos à fixture, a análise reutiliza sua fonte local previamente autorizada, revalidada pelo manifesto. Nomes recebidos não viram caminhos de escrita. Ingestão exige transferência verificada por sessão e consome o conjunto de autorizações. Não é transporte operacional de arquivos arbitrários: staging privado, proveniência BROWSER_UPLOAD, retenção/limpeza e gate específico continuam pendentes. A versão registrada é a ocorrência analisada a partir da fixture; não inventar proveniência do arquivo no computador do navegador. Sem alterações em autorização SQL.

### Rejeição HTTP no Windows

Para POST com Content-Length único e válido, rejeições de corpo ainda não consumido de até 64 KiB descartam os bytes restantes com prazo de dois segundos antes da resposta, sem persistência ou autorização. Corpos grandes, framing inválido ou conexão interrompida não exigem consumo ilimitado; encerramento pode impedir a entrega do JSON. Preflight autenticado valida nome/tamanho antes de transferir e não autoriza ingestão; SHA-256 integral continua obrigatório. A autorização de fixture anterior é invalidada no novo preflight/tentativa autenticada. Mensagens com códigos fixos, sem detalhes privados. Não reduzir controles de Host/Origin/token, limites ou manifesto.

### DS2 — controle de autorização temporária de upload

O cliente candidato usa XHR para progresso real de bytes e cancelamento, com reset autenticado das verificações da sessão antes de novo conjunto de transferências e após falha/cancelamento. O servidor serial limpa somente autorizações efêmeras, sem excluir originais ou dados persistidos. Cancelar não concede ingestão nem reduz controles de manifesto e SHA-256. Se a limpeza não for confirmada, a UI orienta reiniciar a sessão. Ainda não há staging privado de arquivos arbitrários nem retenção operacional. Validar cancelamento e recuperação no navegador Windows antes do aceite.
