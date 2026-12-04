# Segurança e confidencialidade

Repositório público: somente código, documentação sanitizada e fixtures integralmente sintéticas. Proibidos artefatos reais, UUIDs internos, caminhos, credenciais, configurações sensíveis, relatórios, logs e bases operacionais, inclusive dados derivados. Não enviar dados reais a agentes, CI ou serviços externos. Não modificar originais, executar SQL importado, conectar a bancos de origem ou transmitir telemetria.

Dados privados e diretório operacional fora do repositório. .gitignore é defesa auxiliar; revisar conteúdo e nomes, selecionar caminhos explicitamente e verificar o diff antes de publicar. Nunca usar git add . ou inclusão forçada indiscriminada. Fixtures preferencialmente geradas em diretórios temporários por testes.

Antes de ingestão: validar tamanho, quantidade e tipos; tratar ZIP traversal/bombs, links, junctions, colisões, XML inseguro (DTD e entidades), encodings e limites de memória/tempo. Nunca extrair caminhos não confiáveis para o sistema de arquivos. Parametrizar consultas SQLite e escapar saída HTML. Não expor payloads em logs.

Antes de UI web: restringir loopback, validar Host e origem, proteger operações de estado contra CSRF, não habilitar debug, CORS permissivo ou recursos remotos. Upload local deve usar staging privado, nomes internos seguros, limites e limpeza; não confiar em nome, MIME ou extensão declarados. Provar controles e desempenho antes de homologar.
