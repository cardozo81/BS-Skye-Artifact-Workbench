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
