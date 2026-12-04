# Instruções para agentes de IA

Escopo: todo o repositório. ChatGPT é o orquestrador; apenas um executor por lote. Codex é excepcional e exige designação explícita, modelo, esforço, escopo, SHA base e testes.

Antes de editar, leia README e os documentos pertinentes: architecture.md (regras), security.md (confidencialidade), development.md (procedimentos), decisions.md (gates), persistence.md (modelo físico e migrações), ux.md (experiência) e implementation-plan.md (sequência e gates da onda vigente). Esses documentos são fontes canônicas por assunto; não duplique regras em prompts ou instruções específicas de ferramentas. Em conflito material, interrompa a mudança afetada e encaminhe ao orquestrador.

Verifique a main e o SHA base, declare arquivos e critérios, implemente apenas o lote designado, revise o diff e execute os testes. Publique diretamente na main, sem branch auxiliar, PR automático, force push ou reset destrutivo. Não sobrescreva alterações não avaliadas. Faça staging por caminhos explícitos. Não use dados reais nem acesse diretórios privados, bancos de origem ou serviços externos em runtime. Não execute SQL importado. A geração operacional está bloqueada.

Use Python 3.13, stdlib quando suficiente, DRY, SSOT, KISS e limites de responsabilidade claros. Não adicione dependências, abstrações ou agentes sem justificativa. Preserve regras de parametrização e UX. Relate SHA, arquivos, testes executados, resultados reais, limites, riscos e próximo gate. Não invente evidências nem declare aceite não registrado.

A unidade de trabalho é a issue vigente da fila em implementation-plan.md. Respeite dependências e critérios de aceite. Registre início, SHA base, executor, evidências sanitizadas e resultado na issue; não feche automaticamente por commit. Feche explicitamente como concluída somente após o gate. A sequência de candidatos e aceite macro segue implementation-plan.md e decisions.md. Se bloqueada, mantenha aberta e registre motivo; replanejamento de dependências exige decisão explícita. Consulte development.md para testes proporcionais ao risco.
