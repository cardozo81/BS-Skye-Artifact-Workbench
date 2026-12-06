# OP3-PERFORMANCE. Windows PowerShell 5.1, synthetic workspaces only.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [string]$RuntimeZip='',
    [switch]$IncludeScaleAndMotw
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$baseline='00dbdd64fd7f01413250bdcf4580ee23bca4ddda'
$runtimeHash='90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907'
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
if ($RuntimeZip) { $RuntimeZip=(Resolve-Path -LiteralPath $RuntimeZip).Path }
$base=Join-Path ([IO.Path]::GetTempPath()) ('BS-Skye-OP3-'+[guid]::NewGuid().ToString('N'))
$repo=Join-Path $base 'repo'
$old=Join-Path $base 'baseline'
$inputs=Join-Path $base 'inputs'
$location=Get-Location
$pythonPath=$env:PYTHONPATH
$bytecode=$env:PYTHONDONTWRITEBYTECODE
function Check([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw ($Step+' failed') }
}
function Measure-Import([string]$Source,[string]$Label) {
    $env:PYTHONPATH=Join-Path $Source 'src'
    $output=@(& $PythonExe $bench $inputs --workspace (Join-Path $base $Label))
    Check $Label
    if ($output.Count -ne 1) { throw 'Missing benchmark result.' }
    $row=$output[0] | ConvertFrom-Json
    if ($row.total_ms -le 0 -or $row.diagnostic -or $row.counts.xml_nodes -ne 1660800 -or
        $row.equivalence -notmatch '^[a-f0-9]{64}$') { throw 'Invalid measurement.' }
    Write-Host $Label $output[0]
    return $row
}
New-Item -ItemType Directory -Path $base | Out-Null
try {
    & $PythonExe -I -c "import sys,sqlite3; sys.exit(0 if sys.version_info[:3]==(3,13,14) and sqlite3.sqlite_version=='3.50.4' and sys.maxsize>2**32 else 1)"
    Check 'Python/SQLite'
    & git clone --quiet --branch main --single-branch 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    Check 'Clone'
    Set-Location -LiteralPath $repo
    $head=& git rev-parse HEAD
    Check 'HEAD'
    if ($head -ne $ExpectedCommit) { throw 'Unexpected main SHA.' }
    & git merge-base --is-ancestor $baseline $head
    Check 'Baseline ancestry'
    $blob=& git rev-parse ($head+':scripts/accept-op3.ps1')
    Check 'Procedure blob'
    $local=& git hash-object --path=scripts/accept-op3.ps1 -- $PSCommandPath
    Check 'Local procedure'
    if ($blob -ne $local) { throw 'Procedure mismatch.' }
    $dirty=& git status --porcelain
    Check 'Clean tree'
    if ($dirty) { throw 'Unexpected changes.' }
    $archive=Join-Path $base 'baseline.zip'
    & git archive --format=zip "--output=$archive" $baseline src
    Check 'Baseline export'
    Expand-Archive -LiteralPath $archive -DestinationPath $old
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTHONPATH=Join-Path $repo 'src'
    foreach ($name in 'catalog','ingestion','correlation','recovered_shape','storage','op1_upload','web','cli') {
        & $PythonExe -m unittest discover -s tests -p ("test_"+$name+".py")
        Check $name
    }
    if (-not $RuntimeZip) {
        $RuntimeZip=Join-Path $base 'runtime.zip'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip' -OutFile $RuntimeZip
    }
    if ((Get-FileHash -LiteralPath $RuntimeZip).Hash -ne $runtimeHash) { throw 'Runtime integrity.' }
    $package=Join-Path $base 'OP3-PERFORMANCE-candidate.zip'
    $repeat=Join-Path $base 'repeat.zip'
    foreach ($target in $package,$repeat) {
        & $PythonExe -I scripts/build-op1.py --commit $head --runtime $RuntimeZip --output $target --analysis
        Check 'Build'
    }
    if ((Get-FileHash $package).Hash -ne (Get-FileHash $repeat).Hash) { throw 'Reproducibility.' }
    $app=Join-Path $base 'app'
    Expand-Archive -LiteralPath $package -DestinationPath $app
    $manifest=Get-Content -LiteralPath (Join-Path $app 'manifest.json') -Raw | ConvertFrom-Json
    if ($manifest.commit -ne $head -or $manifest.kind -ne 'BS_SKYE_OP1_LOCAL_ANALYSIS') { throw 'Manifest mismatch.' }
    $entries=@($manifest.files.PSObject.Properties)
    foreach ($entry in $entries) {
        if ((Get-FileHash -LiteralPath (Join-Path $app $entry.Name)).Hash -ne $entry.Value) { throw 'Package integrity.' }
    }
    if (@(Get-ChildItem $app -Recurse -Force -File).Count -ne ($entries.Count+1)) { throw 'Unexpected package files.' }
    & (Join-Path $app 'runtime\python.exe') -B -c "import sys,sqlite3,pathlib; from bs_skye_workbench.analysis_entry import APP_VERSION; root=pathlib.Path(sys.executable).resolve().parents[1]; sys.exit(0 if sys.flags.isolated and sys.flags.no_site and all(pathlib.Path(p).resolve().is_relative_to(root) for p in sys.path) and APP_VERSION=='OP3-PERFORMANCE-candidate' and sqlite3.sqlite_version=='3.50.4' else 1)"
    Check 'Embedded isolation'
    & $PythonExe -I scripts/probe-op1-upgrade.py $old $app $base
    Check 'Synthetic v7 upgrade'
    $bench=Join-Path $repo 'scripts\bench-op3.py'
    $edgeInputs=Join-Path $base 'edges'
    & $PythonExe $bench $edgeInputs --generate 500 --edges
    Check 'Edge fixtures'
    $prior=$null
    foreach ($source in $old,$repo) {
        $env:PYTHONPATH=Join-Path $source 'src'
        $edge=& $PythonExe $bench $edgeInputs --workspace (Join-Path $base ('edge-'+[guid]::NewGuid().ToString('N')))
        Check 'Edge comparison'
        $edge=$edge | ConvertFrom-Json
        foreach ($state in 'ABSENT','EMPTY','PRESENT','INDETERMINATE','AMBIGUOUS','UNRESOLVED') {
            if ($edge.defaults.$state -lt 1) { throw 'Missing scalar state.' }
        }
        if ($prior -and $prior -cne $edge.equivalence) { throw 'Edge mismatch.' }
        $prior=$edge.equivalence
    }
    Write-Host 'OP3_EDGE_STATES PASS'
    & $PythonExe $bench $inputs --generate 137934
    Check 'Synthetic inputs'
    $a=Measure-Import $old 'baseline-1'
    $b=Measure-Import $repo 'candidate-1'
    if ($a.equivalence -cne $b.equivalence) { throw 'Data mismatch. Discard timings.' }
    $c=Measure-Import $repo 'candidate-2'
    $d=Measure-Import $old 'baseline-2'
    if ($a.equivalence -cne $c.equivalence -or $a.equivalence -cne $d.equivalence) { throw 'Repeat mismatch. Discard timings.' }
    Write-Host 'OP3_EQUIVALENCE PASS' $head $blob
    Write-Host 'OP3_REDUCTION_PERCENT' ([math]::Round(100*(1-($b.total_ms+$c.total_ms)/($a.total_ms+$d.total_ms)),2))
    if ($IncludeScaleAndMotw) {
        & .\scripts\accept-op1-perf-remaining.ps1 -PythonExe $PythonExe -Op3Commit $head
    } else { Write-Host 'SCALE_43 AND MOTW_BROWSER PENDING' }
    Write-Host 'GENERATION BLOCKED. Manual performance review required.'
    Write-Host 'Local package:' $package
} finally {
    Set-Location -LiteralPath $location
    $env:PYTHONPATH=$pythonPath
    $env:PYTHONDONTWRITEBYTECODE=$bytecode
}
