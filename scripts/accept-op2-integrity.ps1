# OP2-R2-I: consolidated integrity acceptance, no generation or reimport.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [string]$RuntimeZip=''
)
$ErrorActionPreference='Stop'
$ExpectedCommit=$ExpectedCommit.ToLowerInvariant()
$Baseline='e12c0fe95803d9bc04946b965bc7d060af6e6d66'
$RuntimeHash='90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907'
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$base=Join-Path ([IO.Path]::GetTempPath()) ('BS-Skye-OP1-release-'+[guid]::NewGuid().ToString('N'))
$repo=Join-Path $base 'repo'
$package=Join-Path $base 'OP1-analysis.zip'
$repeat=Join-Path $base 'OP1-repeat.zip'
$installed=Join-Path $env:LOCALAPPDATA ('BS-Skye-Workbench-OP1-'+$ExpectedCommit.Substring(0,12))
$workspace=Join-Path $env:LOCALAPPDATA 'BS-Skye-Workbench-Data'
$db=Join-Path $workspace 'catalog-data\workbench.sqlite3'
$oldPath=$env:PATH
$oldPythonPath=$env:PYTHONPATH
$oldBytecode=$env:PYTHONDONTWRITEBYTECODE
$oldLocation=Get-Location
New-Item -ItemType Directory -Path $base | Out-Null
try {
    Write-Host '=== OP2-R2-I - ACEITE CONSOLIDADO DE INTEGRIDADE ==='
    if (Test-Path -LiteralPath $installed) { throw 'Version directory already exists. Preserve it; do not overwrite.' }
    if (-not (Test-Path -LiteralPath (Join-Path $workspace 'analysis-workspace.v1') -PathType Leaf) -or -not (Test-Path -LiteralPath $db -PathType Leaf)) { throw 'Existing operational workspace not found. Preserve it; do not create replacement data.' }
    foreach ($suffix in @('-journal','-wal','-shm')) {
        if (Test-Path -LiteralPath ($db+$suffix)) { throw 'Database sidecar exists. Close previous session and preserve diagnostics.' }
    }
    # User must close all workbench sessions before this procedure.
    $priorDbHash=(Get-FileHash -LiteralPath $db -Algorithm SHA256).Hash
    & git clone --quiet --branch main --single-branch 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed.' }
    & git -C $repo merge-base --is-ancestor $ExpectedCommit origin/main
    if ($LASTEXITCODE -ne 0) { throw 'Expected commit is not an ancestor of main.' }
    & git -C $repo checkout --quiet --detach $ExpectedCommit
    if ($LASTEXITCODE -ne 0) { throw 'Checkout of expected commit failed.' }
    $head=(& git -C $repo rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $ExpectedCommit) { throw 'Unexpected candidate SHA.' }
    & git -C $repo merge-base --is-ancestor $Baseline $head
    if ($LASTEXITCODE -ne 0) { throw 'Accepted baseline not found.' }
    Write-Host ('Commit: '+$head)
    & $PythonExe -c "import sys,sqlite3; assert sys.version_info[:3]==(3,13,14); print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime mismatch.' }
    Set-Location -LiteralPath $repo
    $env:PYTHONPATH=Join-Path $repo 'src'
    $env:PYTHONDONTWRITEBYTECODE='1'
    Write-Host '=== 1 - TESTES FOCADOS DE INTEGRIDADE, REUSO, HTTP E CLI ==='
    foreach ($test in @('test_operational.py','test_byte_verification.py','test_source_preflight.py','test_correlation.py','test_lots.py','test_review_plan.py','test_sql_viewer.py','test_sql_static.py','test_recovered_shape.py','test_web.py','test_cli.py')) {
        & $PythonExe -m unittest discover -s tests -p $test
        if ($LASTEXITCODE -ne 0) { throw 'Focused tests failed.' }
    }
    Write-Host '=== 2 - DISTRIBUICAO REPRODUZIVEL ==='
    if (-not $RuntimeZip) {
        foreach ($dir in (Get-ChildItem -LiteralPath ([IO.Path]::GetTempPath()) -Directory -Filter 'BS-Skye-OP1-*' -ErrorAction SilentlyContinue)) {
            $candidate=Join-Path $dir.FullName 'python-3.13.14-embed-amd64.zip'
            if ((Test-Path -LiteralPath $candidate -PathType Leaf) -and ((Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToLowerInvariant() -eq $RuntimeHash)) {
                $RuntimeZip=$candidate
                break
            }
        }
    }
    if (-not $RuntimeZip) {
        $RuntimeZip=Join-Path $base 'python-3.13.14-embed-amd64.zip'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip' -OutFile $RuntimeZip
    }
    $RuntimeZip=(Resolve-Path -LiteralPath $RuntimeZip).Path
    if ((Get-FileHash -LiteralPath $RuntimeZip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $RuntimeHash) { throw 'Runtime SHA256 mismatch.' }
    Write-Host 'RUNTIME_SHA256 PASS'
    foreach ($target in @($package,$repeat)) {
        & $PythonExe (Join-Path $repo 'scripts\build-op1.py') --commit $head --runtime $RuntimeZip --output $target --analysis
        if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
    }
    $packageHash=(Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash
    if ($packageHash -ne (Get-FileHash -LiteralPath $repeat -Algorithm SHA256).Hash) { throw 'Reproducibility failed.' }
    Write-Host ('PACKAGE_SHA256 '+$packageHash.ToLowerInvariant())
    # New version directory; do not modify previous installs or data.
    New-Item -ItemType Directory -Path $installed | Out-Null
    Expand-Archive -LiteralPath $package -DestinationPath $installed
    $manifest=Get-Content -LiteralPath (Join-Path $installed 'manifest.json') -Raw | ConvertFrom-Json
    if ($manifest.commit -ne $head -or $manifest.kind -ne 'BS_SKYE_OP1_LOCAL_ANALYSIS') { throw 'Manifest mismatch.' }
    $properties=@($manifest.files.PSObject.Properties)
    foreach ($entry in $properties) {
        $file=Join-Path $installed ($entry.Name.Replace('/','\'))
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value) { throw 'Package file integrity failed.' }
    }
    if (@(Get-ChildItem -LiteralPath $installed -Recurse -File -Force).Count -ne ($properties.Count+1)) { throw 'Unexpected package contents.' }
    Write-Host 'PACKAGE_REPRODUCIBLE PASS; MANIFEST PASS'
    Write-Host '=== 3 - ISOLAMENTO E REABERTURA DOS DADOS EXISTENTES ==='
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONPATH=Join-Path $base 'nonexistent-external-python'
    $embedded=Join-Path $installed 'runtime\python.exe'
    Set-Location -LiteralPath $installed
    & $embedded -B -c "import sys,sqlite3,pathlib; root=pathlib.Path(sys.executable).resolve().parents[1]; assert sys.version_info[:3]==(3,13,14) and sys.flags.isolated and sys.flags.no_site; assert all(pathlib.Path(p).resolve().is_relative_to(root) for p in sys.path); print('EMBEDDED_ISOLATION PASS')"
    if ($LASTEXITCODE -ne 0) { throw 'Embedded isolation failed.' }
    if ((Get-FileHash -LiteralPath $db -Algorithm SHA256).Hash -ne $priorDbHash) { throw 'Existing database changed during build. Close other sessions.' }
    & $embedded -B -m bs_skye_workbench workbench-analysis --workspace $workspace --verify-only
    if ($LASTEXITCODE -ne 0) { throw 'Existing data verification failed. Analysis was not opened.' }
    if ((Get-FileHash -LiteralPath $db -Algorithm SHA256).Hash -ne $priorDbHash) { throw 'Database bytes changed during verification; preserve diagnosis before real import.' }
    Write-Host 'EXISTING_DATABASE_BYTES_PRESERVED PASS'
    Write-Host '=== 4 - CONSULTA DO ACERVO OPERACIONAL PRESERVADO ==='
    Write-Host ('Launcher permanente: '+(Join-Path $installed 'INICIAR.cmd'))
    Write-Host ('Dados permanentes: '+(Join-Path $env:LOCALAPPDATA 'BS-Skye-Workbench-Data'))
    Write-Host 'Abra a revisao SQL existente. No Resumo, use Revisar lote e verificar fontes. Confira inventario, ordem, contagens, fontes retidas e geracao bloqueada. Execute Verificar fontes armazenadas, atualize inventario e historico, confira execucao/auditoria e reabra a revisao. Compare com uma revisao existente do mesmo contexto, confira ocorrencias e versoes. Na revisao do lote, use Ver codigo SQL; confira navegacao de arquivos/linhas, realce, contagens e alertas sem alteracao de fontes. Nao reimporte nem reanalise o mesmo lote. Retorne somente contagens e estados sanitizados.'
    & $embedded -B -m bs_skye_workbench workbench-analysis --workspace $workspace
    if ($LASTEXITCODE -ne 0) { throw 'Analysis launch failed.' }
    Write-Host 'Session closed. Report only sanitized acceptance and, if a new authorized import was needed, aggregate transfer/processing/flush/resolution times. Do not share real values, names or identifiers.'
} finally {
    Set-Location -LiteralPath $oldLocation.Path
    $env:PATH=$oldPath
    if ($null -eq $oldPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH=$oldPythonPath }
    if ($null -eq $oldBytecode) { Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue } else { $env:PYTHONDONTWRITEBYTECODE=$oldBytecode }
    Write-Host 'Preserved all installations, data and synthetic diagnostics locally.'
}
