# Desenvolvimento e testes

Executar na raiz do repositório, Python 3.13. Não é necessário instalar dependências para F3-01. PowerShell:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'src')
python -m unittest discover -s tests -v
python -m bs_skye_workbench --help
```

Usar o runtime 3.13 previamente validado; conferir código de saída. Para verificar configuração, fornecer `check --data-dir` com caminho absoluto externo ao repositório. Não cria diretórios nem bancos. O caminho informado deve ser distinto também de ancestrais do repositório. Proteções específicas Windows (junctions/reparse points e permissões) requerem validação antes de qualquer escrita operacional.

Governança: um executor, escopo e SHA base definidos, revisão e testes antes do commit direto na main. Publicar somente caminhos revisados. Verificar head e árvore depois. Testes Windows exigem sincronização com SHA exato, sem sobrescrever trabalho local. Registrar diferenças entre teste Linux e homologação Windows. Sem dependências não justificadas, sem custos adicionais.
