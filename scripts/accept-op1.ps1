# Consolidated synthetic acceptance, Windows PowerShell 5.1 (not elevated).
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [string]$RuntimeZip = ''
)
$ErrorActionPreference = 'Stop'
$ExpectedCommit = $ExpectedCommit.ToLowerInvariant()
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$base = Join-Path ([System.IO.Path]::GetTempPath()) ('BS-Skye-OP1-' + [guid]::NewGuid().ToString('N'))
$repo = Join-Path $base 'repo'
$workspace = Join-Path $base 'workspace'
$package = Join-Path $base 'OP1-candidate.zip'
$repeat = Join-Path $base 'OP1-reproducibility.zip'
$installed = Join-Path $base 'OP1 teste isolado'
$oldPythonPath = $env:PYTHONPATH
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
$oldPath = $env:PATH
$oldLocation = Get-Location
New-Item -ItemType Directory -Path $base | Out-Null
try {
    Write-Host '=== OP1 - ACEITE MACRO CONSOLIDADO ==='
    & git clone --quiet --branch main --single-branch --depth 1 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed.' }
    $head = (& git -C $repo rev-parse HEAD)
    if ($LASTEXITCODE -ne 0 -or $head.Trim() -ne $ExpectedCommit) { throw 'Unexpected main HEAD.' }
    Write-Host ('Commit: ' + $head.Trim())
    & $PythonExe -c "import sys, sqlite3; assert sys.version_info[:3] == (3,13,14), sys.version; print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime mismatch.' }
    Set-Location -LiteralPath $repo
    $env:PYTHONPATH = Join-Path $repo 'src'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    Write-Host '=== 1 - REGRESSAO ACUMULADA ==='
    & $PythonExe -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { throw 'Regression failed. Package and gate not started.' }
    Write-Host '=== 2 - BUILD PORTATIL REPRODUZIVEL ==='
    if (-not $RuntimeZip) {
        $RuntimeZip = Join-Path $base 'python-3.13.14-embed-amd64.zip'
        Write-Host 'Obtaining official embedded runtime ZIP (build only; no installation).'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip' -OutFile $RuntimeZip
    }
    $RuntimeZip = (Resolve-Path -LiteralPath $RuntimeZip).Path
    $expectedRuntimeHash = '90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907'
    $actualRuntimeHash = (Get-FileHash -LiteralPath $RuntimeZip -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Host ('Runtime bytes: ' + (Get-Item -LiteralPath $RuntimeZip).Length)
    Write-Host ('Runtime SHA256: ' + $actualRuntimeHash)
    if ($actualRuntimeHash -ne $expectedRuntimeHash) {
        Write-Host ('Expected SHA256: ' + $expectedRuntimeHash)
        throw 'Official runtime SHA256 mismatch. Do not extract or execute.'
    }
    Write-Host 'RUNTIME_SHA256 PASS'
    foreach ($target in @($package,$repeat)) {
        & $PythonExe (Join-Path $repo 'scripts\build-op1.py') --commit $ExpectedCommit --runtime $RuntimeZip --output $target
        if ($LASTEXITCODE -ne 0) { throw 'Package build failed.' }
    }
    if ((Get-FileHash -LiteralPath $package).Hash -ne (Get-FileHash -LiteralPath $repeat).Hash) { throw 'Package reproducibility failed.' }
    Expand-Archive -LiteralPath $package -DestinationPath $installed
    $manifest = Get-Content -LiteralPath (Join-Path $installed 'manifest.json') -Raw | ConvertFrom-Json
    if ($manifest.commit -ne $ExpectedCommit -or $manifest.kind -ne 'BS_SKYE_OP1_SYNTHETIC_CANDIDATE') { throw 'Manifest mismatch.' }
    $properties = @($manifest.files.PSObject.Properties)
    foreach ($entry in $properties) {
        $file = Join-Path $installed ($entry.Name.Replace('/','\'))
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value) { throw 'Package file integrity failed.' }
    }
    if (@(Get-ChildItem -LiteralPath $installed -Recurse -File -Force).Count -ne ($properties.Count + 1)) { throw 'Package contents mismatch.' }
    Write-Host 'PACKAGE_REPRODUCIBLE PASS; MANIFEST PASS'
    Write-Host '=== 3 - GATE OP1 NO RUNTIME EMBUTIDO E ACEITE VISUAL UNICO ==='
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONPATH = Join-Path $base 'nonexistent-external-python'
    $embedded = Join-Path $installed 'runtime\python.exe'
    Set-Location -LiteralPath $installed
    & $embedded -B -c "import sys, sqlite3, pathlib; root=pathlib.Path(sys.executable).resolve().parents[1]; assert sys.version_info[:3]==(3,13,14) and sys.flags.isolated and sys.flags.no_site; assert all(pathlib.Path(p).resolve().is_relative_to(root) for p in sys.path); print('EMBEDDED_ISOLATION PASS; Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Embedded runtime isolation failed.' }
    & $embedded -B -m bs_skye_workbench gate-op1 --workspace $workspace --manual-ui
    if ($LASTEXITCODE -ne 0) { throw 'Gate or browser session failed.' }
    Write-Host 'Automated OP1 candidate checks passed; visual and operational release require explicit acceptance.'
} finally {
    Set-Location -LiteralPath $oldLocation.Path
    $env:PATH = $oldPath
    if ($null -eq $oldPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH = $oldPythonPath }
    if ($null -eq $oldBytecode) { Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue } else { $env:PYTHONDONTWRITEBYTECODE = $oldBytecode }
    Write-Host 'Synthetic package and workspace preserved locally; do not upload their contents.'
}
