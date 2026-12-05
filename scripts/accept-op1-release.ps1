# OP1 operational handoff: focused checks, separate installation, one real local session.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [string]$RuntimeZip=''
)
$ErrorActionPreference='Stop'
$ExpectedCommit=$ExpectedCommit.ToLowerInvariant()
$Baseline='27c8588ed3b55eab810438eff416271bc7626c5a'
$RuntimeHash='90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907'
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$base=Join-Path ([IO.Path]::GetTempPath()) ('BS-Skye-OP1-release-'+[guid]::NewGuid().ToString('N'))
$repo=Join-Path $base 'repo'
$baselineSource=Join-Path $base 'baseline-source'
$archive=Join-Path $base 'baseline.zip'
$package=Join-Path $base 'OP1-analysis.zip'
$repeat=Join-Path $base 'OP1-repeat.zip'
$installed=Join-Path $env:LOCALAPPDATA ('BS-Skye-Workbench-OP1-'+$ExpectedCommit.Substring(0,12))
$oldPath=$env:PATH
$oldPythonPath=$env:PYTHONPATH
$oldBytecode=$env:PYTHONDONTWRITEBYTECODE
$oldLocation=Get-Location
New-Item -ItemType Directory -Path $base | Out-Null
try {
    Write-Host '=== OP1 - LIBERACAO CONTROLADA DE ANALISE ==='
    if (Test-Path -LiteralPath $installed) { throw 'Version directory already exists. Preserve it; do not overwrite.' }
    & git clone --quiet --branch main --single-branch 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed.' }
    $head=(& git -C $repo rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $ExpectedCommit) { throw 'Unexpected main HEAD.' }
    & git -C $repo merge-base --is-ancestor $Baseline $head
    if ($LASTEXITCODE -ne 0) { throw 'Accepted baseline not found.' }
    Write-Host ('Commit: '+$head)
    & $PythonExe -c "import sys,sqlite3; assert sys.version_info[:3]==(3,13,14); print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime mismatch.' }
    Set-Location -LiteralPath $repo
    $env:PYTHONPATH=Join-Path $repo 'src'
    $env:PYTHONDONTWRITEBYTECODE='1'
    Write-Host '=== 1 - TESTES FOCADOS DE ENTRADA E HTTP ==='
    foreach ($test in @('test_cli.py','test_web.py')) {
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
    if ((Get-FileHash -LiteralPath $package).Hash -ne (Get-FileHash -LiteralPath $repeat).Hash) { throw 'Reproducibility failed.' }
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
    Write-Host '=== 3 - PRESERVACAO DE DADOS DA BASELINE V7 ==='
    & git -C $repo archive --format=zip "--output=$archive" $Baseline src/bs_skye_workbench
    if ($LASTEXITCODE -ne 0) { throw 'Baseline archive failed.' }
    Expand-Archive -LiteralPath $archive -DestinationPath $baselineSource
    $env:PATH="$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONPATH=Join-Path $base 'nonexistent-external-python'
    $embedded=Join-Path $installed 'runtime\python.exe'
    Set-Location -LiteralPath $installed
    & $embedded -B -c "import sys,sqlite3,pathlib; root=pathlib.Path(sys.executable).resolve().parents[1]; assert sys.version_info[:3]==(3,13,14) and sys.flags.isolated and sys.flags.no_site; assert all(pathlib.Path(p).resolve().is_relative_to(root) for p in sys.path); print('EMBEDDED_ISOLATION PASS')"
    if ($LASTEXITCODE -ne 0) { throw 'Embedded isolation failed.' }
    & $embedded -B (Join-Path $repo 'scripts\probe-op1-upgrade.py') $baselineSource $installed $base
    if ($LASTEXITCODE -ne 0) { throw 'Upgrade probe failed. Real analysis was not opened.' }
    Write-Host '=== 4 - ANALISE LOCAL AUTORIZADA ==='
    Write-Host ('Launcher permanente: '+(Join-Path $installed 'INICIAR.cmd'))
    Write-Host ('Dados permanentes: '+(Join-Path $env:LOCALAPPDATA 'BS-Skye-Workbench-Data'))
    Write-Host 'Selecione apenas artefatos autorizados. Nenhum SQL sera alterado ou executado.'
    & $embedded -B -m bs_skye_workbench workbench-analysis
    if ($LASTEXITCODE -ne 0) { throw 'Analysis launch failed.' }
    Write-Host 'Real analysis session closed. Report only sanitized counts and acceptance; no private paths or files.'
} finally {
    Set-Location -LiteralPath $oldLocation.Path
    $env:PATH=$oldPath
    if ($null -eq $oldPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH=$oldPythonPath }
    if ($null -eq $oldBytecode) { Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue } else { $env:PYTHONDONTWRITEBYTECODE=$oldBytecode }
    Write-Host 'Preserved all installations, data and synthetic diagnostics locally.'
}
