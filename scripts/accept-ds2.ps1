# Synthetic-only consolidated acceptance; Windows PowerShell 5.1.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$PythonExe
)
$ErrorActionPreference = 'Stop'
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$base = Join-Path ([System.IO.Path]::GetTempPath()) ('BS-Skye-DS2-' + [guid]::NewGuid().ToString('N'))
$repo = Join-Path $base 'repo'
$workspace = Join-Path $base 'workspace'
$oldPythonPath = $env:PYTHONPATH
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
$oldLocation = Get-Location
New-Item -ItemType Directory -Path $base | Out-Null
try {
    Write-Host '=== DS2 - CONSOLIDATED ACCEPTANCE ==='
    & git clone --quiet --branch main --single-branch --depth 1 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed.' }
    $head = (& git -C $repo rev-parse HEAD)
    if ($LASTEXITCODE -ne 0 -or $head.Trim() -ne $ExpectedCommit.ToLowerInvariant()) { throw 'Unexpected main HEAD. Stop without testing another commit.' }
    Write-Host ('Commit: ' + $head.Trim())
    & $PythonExe -c "import sys, sqlite3; assert sys.version_info[:3] == (3,13,14), sys.version; print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime mismatch.' }
    Set-Location -LiteralPath $repo
    $env:PYTHONPATH = Join-Path $repo 'src'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    Write-Host '=== 1 - REGRESSION ==='
    & $PythonExe -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { throw 'Regression failed. Gate and UI were not started.' }
    Write-Host '=== 2 - DS2 MACRO GATE ==='
    & $PythonExe -m bs_skye_workbench gate-ds2 --workspace $workspace
    if ($LASTEXITCODE -ne 0) { throw 'DS2 gate failed. UI was not started.' }
    Write-Host '=== 3 - SINGLE BROWSER ACCEPTANCE ==='
    Write-Host 'Synthetic fixtures are in the workspace below. Select only those files.'
    Write-Host $workspace
    & $PythonExe -m bs_skye_workbench workbench-preview --workspace $workspace
    if ($LASTEXITCODE -ne 0) { throw 'Local workbench returned an error.' }
    Write-Host 'Automated checks passed. Visual acceptance still requires explicit confirmation.'
} finally {
    Set-Location -LiteralPath $oldLocation.Path
    if ($null -eq $oldPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH = $oldPythonPath }
    if ($null -eq $oldBytecode) { Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue } else { $env:PYTHONDONTWRITEBYTECODE = $oldBytecode }
    Write-Host 'Synthetic workspace preserved locally for acceptance/diagnosis; do not upload its contents.'
}
