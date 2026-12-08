# OP21-RC1 — roteiro de homologação integrada (candidato parcial)

Status inicial: execução técnica em andamento; este documento não é recibo de CI, pin ou autorização. Base 1abbc282ccc09dbe45e6689f23fb6f152af5c8a4. E07 NOT_PROVEN; E08 INDETERMINATE; geração BLOCKED. Dados reais exclusivamente na estação autorizada.

| Frente | Disponível/reutilizado | Pendente |
|---|---|---|
| A / #7 | Evidências observacionais, replay, navegação para caso atual, censo bidirecional delimitado | Par real E07 autorizado, identidade e proveniência, escopo E08 determinado/completo; compatibilidade física do fornecedor não certificada |
| B / #8 | Plano congelado, conferência explícita em memória, rejeição local, versão e histórico de execução | Aprovação operacional persistida por operação, vinculada ao escopo comprovado, invalidação e cancelamento de aprovação |
| C / #8 | Codec estático, prévia, verificação binária, pacote integral transitório; laboratório misto e sem ajustes já aceito | Integrar geração real somente com autorização e gates |
| D / #8 | Journal privado e reconciliação exclusivamente sintéticos | Publicação real, recuperação operacional, histórico de gerações e resultado publicado |
| E / #14 | UI-V2 e legado; aceites focais anteriores preservados | Teclado/foco, contraste, resoluções alvo, equivalência e desempenho ainda sem evidência individual |
| F / #9 | Build Windows portátil e staging OP18 reutilizados; OP20 fixado | CI do candidato único, pin, staging e transferência verificados |
| G / #10 | Testes sintéticos existentes reutilizados | Resultado CI integrado do commit final e homologação real |
| H / #10 | Roteiro abaixo | Aceite do operador, qualificação e geração não homologadas |

## Preparação e retorno

Obter somente o ZIP do candidato com pin oficial após CI. Preparar pelo seletor fixado usando scripts/prepare-analysis-candidate.py; exigir PASS, installed_bytes PASS, no_overwrite PASS, workspace NOT_OPENED, session NOT_STARTED. Nunca sobrepor pasta anterior. Encerrar todas as sessões antes de backup consistente do workspace privado autorizado conforme security.md e persistence.md. Preservar permissões e dados; não copiar banco aberto ou mover logs para o GitHub. Não iniciar se backup/identidade/permissões falharem. O schema permanece v7. Retorno: encerrar a sessão, reusar a instalação anterior íntegra e o workspace autorizado; preservar backup; não restaurar sobre dados mais novos sem decisão do operador.

## Jornada única (sem repetir os laboratórios humanos OP16)

1. Inicializar UI-V2 pelo launcher da pasta verificada, usuário Windows não elevado. Confirmar acesso ao acervo existente, sem reimportação desnecessária.
2. Catálogo, seleção, lote confirmado, revisão SQL existente ou nova somente com insumo autorizado. Confirmar contexto origem/destino e proveniência.
3. Inventário e correlação: conferir estados, motivos, fontes, original e resultado simulado. Distinguir zero ajustes observados de ausência legítima de default.
4. E07: obter par novo autorizado de fonte responsável; verificar UUID raiz/atributo exatos e únicos, contexto de brick/Text-ID, revisão/proveniência, default direto não vazio, literal originalmente vazio e marcador. Não inferir por nomes/indícios. E08: demonstrar escopo aprovado e cobertura completa determinada em ambas as direções, independentemente do replay. Sem isso registrar pendência; nenhum botão ou JSON vale como evidência autorizada.
5. Conferir todos os scripts, blocos, alertas e decisões no plano; rejeitar uma vez se necessário e verificar limpeza; concluir conferência em memória, verificar resultado e histórico local. Reabrir e verificar que o histórico não equivale a aprovação. Nenhum ZIP SQL deve ser exportado.
6. Conferir UI-V2 por teclado (Tab, Shift+Tab, Enter), foco visível, contraste e legibilidade; testar 1366×768 e 1920×1080 se disponíveis, registrar resolução real e fluidez em relação ao legado na mesma estação/acervo. Encerrar e retornar ao legado sem sessões simultâneas, comparar jornadas essenciais.
7. Somente em versão que implemente qualificação operacional real, aprovação vinculada e publicação privada verificadas, após E07/E08 comprovados e autorização específica: geração do ZIP completo, comparação ajustados/preservados, journal, histórico e recuperação. **Não executar esta etapa no candidato de análise**; status NOT_HOMOLOGATED/BLOCKED. Não executar SQL nem acessar SGBD.
8. Retornar somente estados PASS/FAIL/NOT_EXECUTED, contagens permitidas e limitações; sem nomes, UUIDs, caminhos, hashes de artefatos reais, SQL ou logs privados. Aceite parcial deve ser explícito; não fechar issues sem critérios próprios.

## Resultado esperado

Homologação parcial de análise/revisão, somente após evidência técnica de distribuição e aceite humano. Sem novo caso autorizado, a qualificação e a liberação real permanecem pendentes; o roteiro não comprova nenhuma delas.

## Registro do candidato fixado (2026-12-08)

Aplicação: `dd6f4692f09954fc7a3ec646e68e0e72b1221aa0`; [CI 48052044609](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48052044609), SUCCESS. 141 testes Python programados (128 passaram, 13 ignorados por exigirem Windows não elevado); oito testes JavaScript passaram. Build reproduzível, integridade e isolamento do runtime confirmados. Inventário: 106 arquivos mais manifesto. [Artefato 16163832958](https://github.com/cardozo81/BS-Skye-Artifact-Workbench/actions/runs/48052044609/artifacts/16163832958), retenção até 2027-01-07. SHA-256 interno: `18909929b99eda4d51d7495a97d1c5533883eaf05b8a35cfc1f2222ecca7f5fc`; SHA-256 externo informado pela API de Actions: `453f47b659a70d14e3a902cfc3f13074e34f6930ae59e146324622871a232089`. Pin: `releases/op21-rc1-candidate.json`.

A CI complementar de construção 48052044548 falhou exclusivamente na asserção obsoleta da versão OP15 fixa, após testes e build; esta alteração corrige a asserção para comparar a identidade do manifesto com o commit. A execução de confirmação e o consumo exato do RC1 devem ser verificados antes de declarar esses controles aceitos. O host elevado não comprova os controles privados de publicação operacional. Não há aprovação operacional durável, cancelamento ativo, publicação operacional ou recuperação real integrados. E07/E08 não comprovados. Homologação de análise e revisão somente, sem geração.
