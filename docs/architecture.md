# Arquitetura e regras canônicas

Monólito modular: interfaces (CLI e futura UI local) usam serviços de aplicação compartilhados; regras e contratos do núcleo não dependem de UI ou infraestrutura. Adaptadores de persistência/leitura são introduzidos conforme necessidade. Produção exclusivamente Windows, Python 3.13, SQLite via sqlite3, portátil e offline, sem administração ou alteração de PATH. Flask/Jinja2 e WSGI local são candidatos, não dependências aprovadas automaticamente.

## Módulos e motores

Catálogo de Definitions: ingestão, extração, persistência, propriedades, relações, defaults, consultas, histórico e comentários. SQL ausente é não aplicável. Correlação Definition × SQL: cobertura bidirecional, divergências, revisão e eventual geração controlada. Compartilham núcleo, persistência, auditoria e UI. Definitions Engine lê ZIP/XML/histórico/comentários e resolve relações/defaults; SQL Engine lê e analisa estaticamente blocos autorizados; Correlation Engine correlaciona resultados canônicos; Generation Engine permanece bloqueado.

Identidade de Definition por UUID raiz e atributo por UUID exato dentro da Definition. Nome, Text-ID e brick apenas complementam, nunca substituem. Preservar propriedades desconhecidas, valores literais, espaços, zero, false, expressões e distinção entre ausente, vazio, ambíguo, não resolvido, indeterminado e não aplicável. Referências locais ao snapshot. Default direto observado: ProductPolicyAttribute / DefinitionValueRelation / DefinitionValueUUID → ProductValue / UUID / Value. Não equiparar defaults condicionais. Catálogo de relações explícito: DefinitionValueRelation/DefinitionValueUUID/ProductValue; ProductTextRelation/ProductTextUUID/ProductText; ProductValueRangeRelation/ProductValueRangeUUID/ProductValueRange; DefinitionResourceRelation/DefinitionResourceUUID/DefinitionResource; DefinitionBusinessObjectContextRelation/ContextUUID/DefinitionBusinessObjectContext. Histórico History/Entry e Comments/Comment[@Uuid]/Content são fontes distintas do estado atual. Não presumir classificação Product/Generic pela raiz XML.

SQL: somente marcador autorizado `/* -- Add attribute`; identificar value_field estruturalmente, nunca substituir valor preenchido; preservar expressão geradora e condição de existência. Cobertura de raiz não prova correspondência de atributo nem elegibilidade. Geração futura exige cobertura global determinada e completa, codec validado, candidato comprovado, revisão e autorização explícita; preservar originais e identidade binária dos scripts inalterados.

## Persistência e contexto

SQLite é SSOT dos resultados, sem sobrescrever snapshots. Separar conteúdo SHA-256, identidade lógica e proveniência por carga. Contexto explícito DEV/UAT/SIT/HF/PRD; distinguir origem Definition e destino SQL, sem inferir ambiente. Registrar usuário efetivo Windows, UTC operacional, carga, execução, versões, duração, erros e decisões. Apresentar America/Sao_Paulo em DD/MM/AAAA HH24:MI:SS. Separar auditoria, histórico funcional, logs, métricas e histórico Editor. Usar transações, migrações versionadas, FKs, leitura incremental, lotes e paginação. Modelo físico será consolidado em F3-02; não presumir disponibilidade IANA ou identidade Windows sem teste.

## Interface candidata vigente

Central HTML única, servidor local stdlib de loopback e ativos estáticos próprios, sem dependência externa. A seleção do módulo é uma decisão do usuário; não acoplar ciclo de vida da aplicação ao de um módulo. Auditoria geral é função transversal, sem novo modo de carga. Serviços e SQLite permanecem SSOT; projeções de consulta reutilizáveis e somente leitura. Tkinter substituído, sem duas implementações concorrentes. A versão sintética não autoriza upload operacional nem geração. Gate de segurança/aceite da interface pendente.

## Versionamento de importações

Cada ocorrência importada de ZIP ou SQL é uma versão imutável do acervo, inclusive quando o conteúdo é binariamente igual ao de uma importação anterior. Ambiente e módulo são contexto e não partições da versão. O identificador estável da versão é load_artifacts.id; SHA-256 identifica conteúdo, não versão. UUID raiz identifica a Definition lógica; permite localizar versões com nomes diferentes. O número da série documental é contado por tipo e nome original exato, sem inferir equivalência semântica de SQL pelo nome. Falhas antes da persistência do artefato permanecem no histórico de tentativas da carga, não simulam conteúdo importado. Nenhum snapshot histórico é substituído. Comparações e eventual geração permanecem vinculadas à carga e às ocorrências explicitamente selecionadas, nunca à versão mais recente por padrão.


## Acervo compartilhado e lotes reutilizáveis — direção DS2 (#11)

O Catálogo é a visão funcional do acervo completo de Definitions, independentemente do ponto de entrada. A Revisão SQL utiliza o mesmo motor e as mesmas ocorrências, sem importar novamente ou duplicar snapshots. Uma nova transferência/importação efetiva cria uma versão; selecionar uma versão já catalogada para outro trabalho não cria versão. O Catálogo apresenta apenas informações da Definition e da importação; vínculos de análise e de geração ficam na Revisão SQL e na auditoria transversal.

Fluxo preferencial: importar Definitions → consultar e filtrar acervo → selecionar N versões → salvar lote de Definitions → anexar M scripts SQL em uma nova revisão → associar por identidade → analisar → revisar → gerar pacote somente quando autorizado. Também pode iniciar a preparação na Revisão SQL e adicionar novas Definitions ao acervo uma única vez. O usuário pode reutilizar o filtro salvo ou o lote confirmado; não são equivalentes. Filtro é consulta dinâmica; lote confirmado é conjunto explícito e congelado de versões. Rascunho é editável; alterações posteriores exigem nova revisão do lote. Não substituir uma versão selecionada por uma importação mais recente.

Decisões técnicas conservadoras para a primeira implementação: um ambiente de origem por lote e no máximo uma versão válida por UUID raiz, com seleção explícita em caso de versões concorrentes. Ambiente continua sendo contexto, não identidade da Definition. Destino SQL explícito por operação de revisão. Cada script pode referir zero, uma ou várias Definitions; cada Definition pode ser referida por vários scripts. Associação por bloco, UUID raiz exato e único dentro do lote e, a seguir, UUID atributo, brick e Text-ID conforme evidências. Não usar nomes de arquivo como chave semântica, não resolver ambiguidades automaticamente, não buscar fora da seleção e não equiparar vínculo observado à elegibilidade de geração.

A unidade de trabalho SQL referencia o lote confirmado e as ocorrências de scripts; cada nova revisão é independente e auditável. A análise de cada script é feita uma vez por revisão, sem duplicar arquivos por vínculo. O resultado e o pacote futuro preservam a ordem e a totalidade dos scripts selecionados. Falha no processamento SQL não desfaz uma Definition importada com sucesso. Este é o contrato-alvo de #11, implementado como candidato sintético sujeito ao aceite macro; os gates #7/#8 permanecem obrigatórios.

### Incremento DS2-C/D — projeção do Catálogo

A consulta `catalog_versions` usa ocorrências ZIP bem-sucedidas e o snapshot PRESENT existente, sem JOIN a itens SQL nem filtro por modo da carga. `catalog_fields` restringe campos à ocorrência solicitada. Não altera schema, dados ou autorização. Seleção da sessão é estado de interface, não revisão persistida. O modelo-alvo de lotes e filtros salvos continua pendente.

DS2-E/F candidato: LotService centraliza filtros, rascunhos, confirmação e reuso; a projeção effective_catalog_items mantém o escopo explícito da revisão nos relatórios e na análise estrutural, sem buscar outras versões. A associação N:N observada deriva dos blocos e raízes no escopo congelado; a cobertura global continua indeterminada. O fluxo combinado legado permanece disponível para importação, sem fabricar lotes retrospectivos. Ver persistence.md.

O fluxo browser candidato usa staging privado e descritores de fonte; a mesma ingestão processa fonte local ou recebida sem duplicar motores. O hash recebido não substitui o hash recalculado na análise. Retenção binária SQL privada separada de ocorrência e elegibilidade; ZIP original não é modificado. Uso real e geração bloqueados.


## OP1 — Classificação funcional e análise operacional

Regras funcionais confirmadas pelo proprietário: a ausência comprovada de default no atributo identificado não é erro; ignorar o bloco para eventual geração. Default vazio também não autoriza ativação. Distinguir esses casos de atributo ausente, colisão ou referência de default não resolvida, que permanecem indeterminados. Valor preenchido, incluindo zero, false ou espaços, não é vazio nem deve ser sobrescrito. NULL não é literal vazio. Texto e número são categorias de negócio, não prova do tipo físico de value_field.

Detectar potenciais expressões Skye pelo início literal do texto, após reconhecimento seguro do conteúdo: %{{, %{, %(, (. Usar o prefixo mais específico primeiro. Não executar, validar a linguagem, expandir variáveis, aparar espaços ou classificar como falha por esse motivo. Avaliar valor existente no SQL e default direto associado quando determinável, registrando origem; a expressão no default não significa que o SQL já contém aquele valor. Se a decodificação for incerta, registrar a incerteza. Mostrar revisão humana separadamente de erros técnicos, em relatório privado por arquivo/ocorrência, bloco e linhas de origem. Identidade, contexto/revisão e cobertura permanecem distintos de classificação de conteúdo. OP1 não modifica scripts nem gera saída SQL.

A futura remoção de comentário de bloco específico não é habilitada nesta onda; contrato e limites em generation-contract.md. Modo operacional proposto mantém serviços e persistência compartilhados, sem acesso a bancos, e requer gate de segurança próprio conforme security.md.


## Entrada de análise OP1

workbench-analysis é entrada explícita Windows para o mesmo núcleo de análise homologado sinteticamente. Não possui operação de geração nem acesso a bancos. A UI distingue preview, aceite OP1 e análise local autorizada pela configuração da sessão no servidor, não por parâmetro enviado pelo navegador. A identidade do workspace distingue dados permanentes de fixtures. Ver operational-analysis.md e security.md; nenhum motor ou regra de correlação foi modificado nesta transição.


## OP1 — tipo provável de Default Value

A solicitação do proprietário acrescenta inferência lexical somente leitura ao default direto resolvido. Preservar exatamente o texto persistido; uma visão temporária sem espaços ASCII, tabulação e quebras de linha nas extremidades serve exclusivamente à detecção. Detectar prefixos Skye %{{, %{, %(, ( nessa visão, como possibilidade e revisão humana obrigatória, não validação de função; texto no meio da string não aciona o alerta. O reconhecimento do literal SQL existente permanece estrito e inalterado. Numérico provável: inteiro ou decimal ASCII com sinal opcional e um separador; vírgula recebe sugestão de ponto, nunca conversão automática. Separador potencial de milhar, zeros à esquerda, notação exponencial, separadores múltiplos e espaços externos exigem cautela/revisão conforme classificação. Texto somente de espaços é preenchido, não vazio. Limitar inferência a 4096 caracteres; prefixo de função pode sinalizar revisão em conteúdo extenso, mas não classificar número por prévia truncada. Ausente/vazio: não aplicável; sem resolução ou leitura conclusiva: indeterminado. Nenhuma conclusão sobre tipo físico SQL, aspas, codec, geração ou elegibilidade decorre da heurística. #7/#8 continuam bloqueadas.


## OP2-R3-V — visualização de fontes SQL

Separar visualização lexical de análise/correlação e futura geração. O visualizador lê somente uma ocorrência SQL retida com proveniência válida e hash/tamanho conferidos, no escopo da revisão escolhida; não abre arquivos de origem nem escreve no banco. Reutiliza decodificação, lexer e forma de statement já existentes; tokens de apresentação e classificação de blocos ativos não se tornam evidência persistida. A contagem refere-se a seções Add attribute com cabeçalho reconhecido, não a todos os comandos SQL. Distinguir envelope comentado na origem, bloco ativo na origem, ativo sinalizado para revisão humana e marcador indeterminado. Alertas de forma não reconhecida, NULL/vazio, divergência literal de Text-ID, gerador não confirmado e inferência lexical (incluindo expressão Skye) são apenas observações. Não afirmar elegibilidade, cobertura ou semântica de SGBD. Se lexer não puder estabelecer o recorte, não publicar zeros falsos; mostrar texto decodificado sem destaque quando possível. Sem alterar regras da correlação, snapshots ou schema.
