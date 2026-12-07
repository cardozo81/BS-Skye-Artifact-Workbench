# UI-V2 — roteiro único de homologação final de interface (#14)

**Escopo:** interface de análise OP15, não geração operacional nem aceite integral das issues #7–#10.
**Base de implementação funcional:** 924fe05771e731f1abb429b7c7bf4daf33335a67. O SHA de distribuição final será aquele do registro fixado após CI, com eventuais correções de workflow e documentação.
**Baseline funcional:** 9ef33339fd6fb22f32cecde0799ac225a74b0ce1 (OP15 aceito).
**Aceite do protótipo:** proprietário, 07/12/2026. Aceite da interface funcional ainda não registrado.

A nova apresentação reutiliza exatamente o cliente OP15. Não recriar acervo ou repetir ingestão apenas para homologar visualmente a interface. Não utilizar resultados de CI como aceite humano.

## 1. Preparação — responsabilidade técnica do executor

- Confirmar sucesso do workflow UI-V2 focused candidate para o SHA de distribuição identificado no pin, artefato de código e hash interno. Fixar o registro confiável no repositório antes de orientar instalação. Usar exclusivamente o pacote identificado nesse registro. O ZIP de transporte e seu SHA256.txt não são autoridade de integridade.
- Verificar diff e hashes dos três ativos legados (index.html, style.css, app.js), ausência de alteração dos motores e handlers e preservação do schema v7. As mudanças compartilhadas se limitam à seleção estática no web_local.py, propagação da opção em analysis_entry.py e __main__.py, e launcher adicional no build-op1.py. Os handlers de /api e /upload não mudam.
- Preservar OP15 e OP3, não sobrescrever instalação existente. Usar staging versionado e manifesto; a extração não abre workspace. CI e staging não provam DACL do computador do operador nem aceite operacional.
- Antes de abrir a versão candidata com acervo já autorizado, encerrar a sessão e fazer backup privado íntegro conforme [manual operacional](../../operational-analysis.md#atualização-e-backup). Não copiar banco aberto. Abrir apenas o mesmo workspace explícito que se pretende comparar. Nunca iniciar os dois layouts simultaneamente. Não usar o launcher padrão sem confirmar o workspace correspondente.
- Nenhum arquivo SQL deverá ser executado, alterado ou gerado. Não compartilhar nomes, caminhos, UUIDs, hashes de dados, código SQL, imagens de telas com dados privados ou logs brutos.

## 2. Matriz de equivalência e risco residual

As chamadas e condições abaixo continuam no app.js original; a UI-V2 não implementa outra camada de negócio. Para a lista de consultas e entidades por jornada, ver [matriz UX-01](README.md#3-inventário-de-fronteiras-e-matriz-inicial-de-rastreabilidade). Paridade por compartilhamento é evidência estrutural, não substitui prova de layout ou operação em navegador.

| Jornada e ação | Cliente único / motor | Contrato reutilizado | Evidência técnica / validação final |
|---|---|---|---|
| Abrir, alternar, encerrar | inicialização, home, context, lock; Session/LocalServer | status, fixtures, close; raiz / selecionada pelo launcher | test_ui_v2.py: rotas estáticas, token, Origin, Host, CLI; verificar retorno ao legado |
| Importar ZIP ou ZIP+SQL, cancelar | prepare, fileList, uploadFiles, job; staging/ingestão | upload_reset, upload_check, /upload, ingest, cancel | cliente e handlers intactos; conferir controles de seleção, etapa, duração e falha sem reimportar dados reais |
| Localizar, selecionar, consultar campos, salvar filtros | catalogBrowse, catalogReview, catalogSelectedFields; web_queries/LotService | catalog_versions, catalog_version, catalog_fields, catalog_selection_fields, saved_filters, lot/filter_save | test_catalog_lot_ui.js e consultas anteriores; conferir seleção e detalhe existente |
| Inspecionar XML, propriedades, relações, defaults | openView, renderField; CatalogService | items, snapshots, nodes, properties, attributes, literal_piece, text_fragments, relations, fields, field_detail | cliente e motor intactos; observar literal e estados com a mesma versão, não normalizar |
| Criar, editar, confirmar e revisar lote | createLot, lotDetail, lotSelectionIssue; LotService | lot/create, edit, confirm, revise; lot_list, lot_detail | testes focais de lote e DOM; conferir que ações existem e lote confirmado anterior continua disponível |
| Analisar a partir de lote confirmado | reviewHome, prepareLotReview; correlação e ingestão | query lot_detail, ingest com revisão exata, upload | abrir uma revisão SQL existente e verificar composição; não criar nova carga real para provar layout |
| Revisar divergências, diagnóstico, cobertura, alertas | renderReport, renderReviewDetail, openView; correlação/review_plan | report, sql_coverage, definition_coverage, review_reasons, attribute_diagnosis e consultas correlatas | mesma lógica de apresentação e consulta; E07/E08 não promovidos |
| Verificar fontes, reanalisar, comparar revisões | sourceIntegrityCard, renderReuse, renderComparison | verify_sources, reanalyze, compare_reviews, reuse_options, comparison_options | paridade estrutural; conferir disponibilidade, sem reanálise redundante |
| Fonte, plano, fila, observações | renderSqlSource, renderConstructionPreview, renderConstructionBatch, renderOperationalReadiness, renderReviewQueue | sql_source, construction_preview, construction_batch, construction_plan, qualification_observations | mesmo motor e render; conferir original/simulado e indicação de bloqueio |
| Consultar versões e histórico | versionView, catalogHistory, historyView | versions, loads, catalog_history, catalog_attempts, catalog_history_executions | atalhos V2 delegam ao cliente; conferir dados existentes e reabertura |
| Consultar auditoria | globalAudit, workspaceAudit | audit_overview, workspace_events, executions, audit | mesmo contrato, data São Paulo, operador Windows; conferir acesso e contexto |

Não alegar cobertura maior que a observada. O shell V2 acrescenta atalhos de importação e histórico, menu retrátil, semântica de navegação e rolagem de tabelas. O conteúdo detalhado e os estados são os mesmos componentes oficiais, com tokens visuais V2. Não há novo dashboard de KPIs transversais sem serviço oficial, nem reconstrução pixel a pixel do protótipo. Essas decisões evitam inferências e duplicação; a adequação visual deve ser aceita pelo proprietário.

## 3. Uma única avaliação consolidada no Windows

Usar o candidato **somente após o gate técnico e pin publicado**. Confirmar que a sessão abre sem privilégios administrativos e sem dependências de rede. Com o mesmo acervo autorizado e backup prévio, encerrar o legado antes de iniciar V2. O launcher adicional inicia V2 no workspace padrão; para workspace não padrão, usar o Python embarcado explicitamente com `workbench-analysis --ui v2 --workspace <workspace-autorizado>`. A opção `--ui legacy` (ou omissão de --ui) volta à interface anterior; não abre duas sessões.

Concentrar a avaliação em cinco critérios:

1. **Abertura e coexistência:** interface V2 inicia, apresenta o acervo existente, menu/atalhos e encerramento funcionam; retornar ao legado com os mesmos dados, sem instalação sobreposta ou reimportação.
2. **Jornada funcional:** localizar uma versão já processada, abrir seus campos/defaults; abrir lote confirmado; consultar revisão SQL existente, fila, fonte/resultado simulado, evidências e histórico/auditoria. Verificar estado explícito de seleção e controles de criação/importação. Não é necessário recriar lotes nem executar nova ingestão real. Se houver lacuna que só possa ser demonstrada por mutação, usar fixture sintética em workspace dedicado, não acervo real.
3. **Visual e acessibilidade:** nas resoluções-alvo 1366×768 e 1920×1080 quando disponíveis, verificar legibilidade, menu recolhido, navegação por Tab, foco, rolagem de tabelas, formulários, diálogo e código. Testar zoom 125% e 200% onde pertinente. Registrar resolução não disponível como NOT_TESTED. Não declarar conformidade WCAG 2.2 AA sem auditoria.
4. **Desempenho de apresentação:** comparar no mesmo Windows/navegador e mesmo recorte autorizado, sem concorrência, primeira tela útil, catálogo, filtro e abertura de detalhe. Se medido, usar três repetições alternadas e mediana em ms; distinguir impressão qualitativa de medição. Não inventar P95. Importação/análise e desempenho do motor são a baseline histórica (código intacto), não nova medição V2. Repetir benchmark sintético apenas se houver regressão percebida ou impacto compartilhado. Se não houver medição comparativa, registrar NOT_MEASURED e tratar a pendência de performance para fechamento da issue, não declarar ganho.
5. **Segurança e gates:** E07 NOT_PROVEN, E08 INDETERMINATE e geração BLOCKED; nenhuma ação real de geração/exportação. Rejeições, originais e histórico preservados. Não tentar contornar controles.

## 4. Retorno sanitizado único

```text
UI_V2_FINAL
APPLICATION_COMMIT <SHA do pacote fixado>
PACKAGE_INTEGRITY PASS|FAIL
VERSIONED_STAGING PASS|FAIL
WINDOWS_NON_ELEVATED PASS|FAIL
LEGACY_ROUNDTRIP PASS|FAIL
FUNCTIONAL_JOURNEY PASS|FAIL
VISUAL_KEYBOARD PASS|FAIL|NOT_TESTED
RESOLUTION_1366x768 PASS|FAIL|NOT_TESTED
RESOLUTION_1920x1080 PASS|FAIL|NOT_TESTED
PRESENTATION_PERFORMANCE PASS|FAIL|NOT_MEASURED
GENERATION BLOCKED
ACCEPTANCE APPROVED|REJECTED|PARTIAL
LIMITATIONS <somente observações sanitizadas>
```

Aceite explícito final exige critérios realmente observados, incluindo limitações e comparação de apresentação. Não preencher campos não testados como PASS. Se houver falha crítica, preservar OP15 e devolver apenas etapa e código/descrição sanitizada. Sem homologação integral da geração, sem remoção de legado. Fechar #14 somente após avaliação dos critérios e aceite explícito; #7/#8/#9/#10 continuam independentes.

### Correção de validação da distribuição

CI 47873361681: testes focais Python (3) e JS (4) PASS, build reproduzível; falha na comparação entre blob Git de texto e bytes de arquivo extraído, antes de publicar o ZIP. A causa exata da diferença não foi demonstrada; conversão de fim de linha pelo Git é hipótese. A comparação agora verifica o pacote OP15 histórico pelo pin e confronta diretamente os três arquivos extraídos com seus bytes distribuídos, sem normalização e sem relaxar manifesto ou integridade. Nenhuma mudança no runtime. O artefato do workflow histórico não substitui o candidato UI-V2 dedicado.

## 5. Pacote de homologação fixado

CI 47874046353 SUCCESS, artefato 16083793774, aplicação `38ad13caaf597ad63f10e81a139182fd31003225`, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `5df57028e5506cd17d31bd68f90b2978e591949ae6415c4fb98aaaf185d5b978`, 104 arquivos verificados. Python 3 testes PASS e JS 4 testes PASS. Runtime oficial isolado, build reproduzível, staging sem sobrescrita, workspace não aberto. Comparação exata com o pacote OP15 historicamente aceito: index.html, style.css e app.js PASS byte a byte. A primeira execução dedicada falhou na comparação com blob Git textual; a nova verificação preserva bytes distribuídos e não altera runtime. O pacote fixado é candidato para homologação de interface, não aceite final. Artefato CI não expirado em 07/12/2026, expiração prevista 06/01/2027.

[Artefato CI](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47874046353/artifacts/16083793774) · [Registro de confiança](../../../releases/ui-v2-analysis-candidate.json). A partir do repositório confiável atualizado em Windows PowerShell não elevado/Python 3.13:

```powershell
py -3.13 -B -I scripts/stage-analysis-candidate.py --candidate uiv2 --package "C:\pasta-privada\UI-V2-OP15-candidate.zip" --install-parent "C:\pasta-de-codigo-existente"
```

O parâmetro package pode indicar ZIP interno ou transporte contendo exatamente o membro esperado. Caminhos ilustrativos; destino versionado `BS-Skye-38ad13caaf59`. Não abrir workspace durante staging. Preservar a versão OP15 anterior. Após encerrar sessão anterior e backup privado, abrir a V2 com o launcher ou workspace explícito conforme seção 3. Retorno ao legado no mesmo candidato ou instalação OP15 preservada. A confirmação final visual/funcional Windows e comparação de performance ainda não foram realizadas.

## 6. Aceite declarado e refinamento R1

O proprietário declarou aceite OK da aplicação instalada 38ad13caaf597ad63f10e81a139182fd31003225 e solicitou conferir fluxo, botões, rótulos e orientação. O aceite informado fica registrado; métricas específicas, resoluções e conformidade de acessibilidade não foram individualmente reportadas. A versão anterior permanece aceita por declaração, sem sobrescrita.

CI 47877469062 SUCCESS; aplicação `3cf97b2aa32f0661d4ef659bc53a0751b6fab367`, artefato 16084918514, ZIP interno `UI-V2-OP15-candidate.zip`, SHA-256 `6f8166642d4ce2632e69265db8cec6b78014509a40800efc767a34d9229287fa`, 104 arquivos. 3 testes Python + 7 JS PASS (4 de shell V2 incluindo os novos casos, 3 de lote OP15); build reproduzível, isolamento, staging, no-overwrite e igualdade exata dos 3 ativos legados com o OP15 PASS. Workspace não aberto. Sem teste de renderização real ou medição comparativa de apresentação nesta onda.

[Pacote R1](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/47877469062/artifacts/16084918514) e [pin](../../../releases/ui-v2-r1-analysis-candidate.json). Usar o seletor explícito `uiv2r1` após atualizar o repositório, mesmo se o nome do ZIP baixado coincidir com o da versão anterior. Instalar em novo diretório; verificar o SHA e receipt. Encerrar a sessão, manter backup privado e informar o mesmo workspace autorizado, conforme seção 3. Não é necessário repetir ingestão, criar lotes reais ou revalidar motores.

Aceite focal do refinamento: navegar da Central ao Catálogo, localizar uma versão, revisar seleção, abrir lote existente e acessar revisão SQL existente; conferir que o botão de diagnóstico geral está destacado, inventário e conferência de fontes são distintos, simulação não sugere geração, guias são curtos e expansíveis e o menu sinaliza corretamente importação/histórico/lotes. Conferir fluidez, teclado e comportamento em tela reduzida no ambiente real. Retornar aceite ou problemas sanitizados. Não declarar testes não executados; nenhuma mudança de regra nem liberação de geração.

## 7. Consolidação do aceite focal R1 — 07/12/2026

O proprietário declarou aceite OK do refinamento R1 após a recuperação da instalação versionada. Aplicação `3cf97b2aa32f0661d4ef659bc53a0751b6fab367`, pin `uiv2r1` inalterado. O resultado local do verificador corrigido foi `INSTALL_REUSABLE`, status PASS: pacote, manifesto, inventário de 104 arquivos mais manifesto, hashes instalados, runtime e inicializadores, não sobrescrita e integridade do procedimento PASS; workspace NOT_OPENED durante a verificação. A ocorrência INSTALL_EXISTS está resolvida. Ver [evidência local](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/issues/14#issuecomment-7490603752).

Aceite focal da apresentação: APPROVED por declaração explícita. Usar a instalação existente, sem reinstalar ou reimportar. O aceite anterior da UI-V2 e do OP15 permanece. Não houve relato individual de medição comparativa de apresentação (NOT_MEASURED), resoluções, teclado, retorno ao legado ou auditoria WCAG; não atribuir PASS individual a esses critérios. #14 permanece aberta apenas quanto aos critérios de encerramento ainda sem evidência suficiente, em particular performance comparativa conforme seção 3. Não repetir homologação de motores nem construir novo candidato para registrar aceite. Preservar legado, schema v7, contratos e pins. E07 NOT_PROVEN, E08 INDETERMINATE, geração BLOCKED. A sequência integral #7 → #8 → #9 → #10 é independente.
