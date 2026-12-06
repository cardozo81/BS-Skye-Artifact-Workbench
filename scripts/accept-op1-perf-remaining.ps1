# OP2-FINAL: only the outstanding synthetic performance/capacity/browser gate.
# No install, regression, build, operational workspace access or real imports.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$PythonExe,
      [ValidatePattern('^[0-9a-fA-F]{40}$')][string]$Op3Commit)
$ErrorActionPreference='Stop'
$Baseline='bd20701f8ce63cce74a227bd925b9b030d9a118e'
$Candidate='4e0544d6ae4b9e826e5856a641a27e413cc556f9'
if ($Op3Commit) {
    $Candidate=$Op3Commit
    $Baseline='00dbdd64fd7f01413250bdcf4580ee23bca4ddda'
}
$PythonExe=(Resolve-Path -LiteralPath $PythonExe).Path
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Use non-elevated PowerShell.' }
$base=Join-Path ([IO.Path]::GetTempPath()) ('BS-Skye-OP1-PERF-REMAINING-'+[guid]::NewGuid().ToString('N'))
$repo=Join-Path $base 'repo'
$inputs=Join-Path $base 'perf-inputs'
$oldPythonPath=$env:PYTHONPATH
$oldBytecode=$env:PYTHONDONTWRITEBYTECODE
$oldLocation=Get-Location

function Invoke-Benchmark {
    param([string]$Label,[string]$Source,[string]$Workspace,[int]$Count)
    $env:PYTHONPATH=Join-Path $Source 'src'
    Write-Host ('=== '+$Label+' ===')
    $output=@(& $PythonExe $bench --inputs $inputs --workspace $Workspace --repo $Source --count $Count)
    $exitCode=$LASTEXITCODE
    $output | ForEach-Object { Write-Host $_ }
    if ($exitCode -ne 0 -or $output.Count -ne 1) { throw ('Benchmark failed: '+$Label) }
    $result=$output[0] | ConvertFrom-Json
    $extra=0
    $failed=0
    if ($Count -eq 40) { $extra=2; $failed=1 }
    if ($result.status -ne 'PASS' -or $result.generation -ne 'BLOCKED' -or
        $result.files -ne ($Count+$extra+$failed) -or $result.succeeded -ne ($Count+$extra) -or
        $result.failed_as_expected -ne $failed -or $result.nodes -lt ($Count*40000) -or
        $result.compressed_bytes -le 0 -or $result.database_bytes -le 0 -or
        $result.transfer_seconds -lt 0 -or $result.ingest_seconds -le 0 -or
        $result.query_seconds -lt 0 -or $result.reopen_seconds -lt 0) {
        throw ('Unexpected benchmark result: '+$Label)
    }
    return $result
}

New-Item -ItemType Directory -Path $base | Out-Null
try {
    Write-Host '=== OP2-FINAL - GATE DE DESEMPENHO PENDENTE ==='
    Write-Host ('Baseline: '+$Baseline)
    Write-Host ('Candidate: '+$Candidate)
    & $PythonExe -c "import sys,sqlite3; assert sys.version_info[:3]==(3,13,14) and sqlite3.sqlite_version=='3.50.4'; print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime mismatch.' }
    & git clone --quiet --branch main --single-branch 'https://github.com/cardozo81/BS-Skye-Artifact-Workbench.git' $repo
    if ($LASTEXITCODE -ne 0) { throw 'Clone failed.' }
    & git -C $repo merge-base --is-ancestor $Candidate origin/main
    if ($LASTEXITCODE -ne 0) { throw 'Accepted candidate is not on main.' }
    & git -C $repo checkout --quiet --detach $Candidate
    if ($LASTEXITCODE -ne 0) { throw 'Checkout failed.' }
    $head=(& git -C $repo rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $Candidate) { throw 'Candidate SHA mismatch.' }
    & git -C $repo merge-base --is-ancestor $Baseline $head
    if ($LASTEXITCODE -ne 0) { throw 'Baseline is not an ancestor.' }
    $env:PYTHONPATH=Join-Path $repo 'src'
    $env:PYTHONDONTWRITEBYTECODE='1'
    Set-Location -LiteralPath $repo
    $bench=Join-Path $repo 'scripts\bench-op1-perf.py'
    Write-Host '=== 1 - GERACAO EXCLUSIVAMENTE SINTETICA ==='
    & $PythonExe $bench --generate --inputs $inputs
    if ($LASTEXITCODE -ne 0) { throw 'Fixture generation failed.' }
    if (-not $Op3Commit) {
    $baselineZip=Join-Path $base 'baseline-source.zip'
    $baselinePath=Join-Path $base 'baseline-source'
    & git -C $repo archive --format=zip "--output=$baselineZip" $Baseline
    if ($LASTEXITCODE -ne 0) { throw 'Baseline archive failed.' }
    Expand-Archive -LiteralPath $baselineZip -DestinationPath $baselinePath
    $sameInputs=@(Get-ChildItem -LiteralPath $inputs -Filter 'synthetic-*.zip' -File | Sort-Object Name | Select-Object -First 4)
    if ($sameInputs.Count -ne 4) { throw 'Comparable fixtures missing.' }
    $priorHashes=@($sameInputs | ForEach-Object { (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash })
    $old=Invoke-Benchmark -Label '2 - BASELINE 4 ZIPs' -Source $baselinePath -Workspace (Join-Path $base 'perf-baseline') -Count 4
    $new=Invoke-Benchmark -Label '3 - CANDIDATE 4 ZIPs' -Source $repo -Workspace (Join-Path $base 'perf-candidate') -Count 4
    $afterHashes=@($sameInputs | ForEach-Object { (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash })
    if (($priorHashes -join ',') -ne ($afterHashes -join ',') -or
        $old.compressed_bytes -ne $new.compressed_bytes -or $old.nodes -ne $new.nodes) {
        throw 'Comparable fixture evidence differs. No speed comparison.'
    }
    Write-Host 'PERF_COMPARABLE_INPUTS PASS'
    $comparison=[ordered]@{
        comparable='PASS'
        baseline_ingest_seconds=$old.ingest_seconds
        candidate_ingest_seconds=$new.ingest_seconds
        ingest_speedup=[math]::Round($old.ingest_seconds/$new.ingest_seconds,3)
        baseline_transfer_seconds=$old.transfer_seconds
        candidate_transfer_seconds=$new.transfer_seconds
        baseline_query_seconds=$old.query_seconds
        candidate_query_seconds=$new.query_seconds
        baseline_reopen_seconds=$old.reopen_seconds
        candidate_reopen_seconds=$new.reopen_seconds
    }
    Write-Host ($comparison | ConvertTo-Json -Compress)
    }
    $scale=Invoke-Benchmark -Label '4 - CANDIDATE ESCALA 43 OCORRENCIAS' -Source $repo -Workspace (Join-Path $base 'perf-scale') -Count 40
    if ($scale.compressed_bytes -le 300*1MB -or $scale.motw_python_http -ne 'PASS') {
        throw 'Scale volume or HTTP probe not demonstrated.'
    }
    Write-Host 'PERF_SCALE PASS'
    Write-Host '=== 5 - MOTW NO NAVEGADOR (NOVO WORKSPACE SINTETICO) ==='
    $marked=Join-Path $inputs 'probe-marked.zip'
    $unmarked=Join-Path $inputs 'probe-unmarked.zip'
    $markedHash=(Get-FileHash -LiteralPath $marked -Algorithm SHA256).Hash
    $unmarkedHash=(Get-FileHash -LiteralPath $unmarked -Algorithm SHA256).Hash
    $adsBefore=Get-Content -LiteralPath $marked -Stream Zone.Identifier -Raw
    if ($markedHash -ne $unmarkedHash -or $adsBefore -notmatch 'ZoneId=3') { throw 'MOTW fixture mismatch.' }
    $browserWorkspace=Join-Path $base 'perf-browser'
    $env:PYTHONPATH=Join-Path $repo 'src'
    Write-Host ('Pasta EXCLUSIVAMENTE SINTETICA dos ZIPs: '+$inputs)
    Write-Host 'No Catalogo, importe apenas probe-marked.zip e probe-unmarked.zip juntos (DEV).'
    Write-Host 'Nao remova MOTW. Confira resultados e default presente. Se o navegador recusar, registre a recusa sem contornar a politica.'
    Write-Host 'Encerre pelo botao da interface. Nenhum workspace real sera aberto.'
    & $PythonExe -B -m bs_skye_workbench workbench-analysis --workspace $browserWorkspace
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic browser session failed.' }
    if ((Get-FileHash -LiteralPath $marked -Algorithm SHA256).Hash -ne $markedHash -or
        (Get-FileHash -LiteralPath $unmarked -Algorithm SHA256).Hash -ne $unmarkedHash -or
        (Get-Content -LiteralPath $marked -Stream Zone.Identifier -Raw) -cne $adsBefore) {
        throw 'Synthetic probe originals changed.'
    }
    Write-Host 'PERF_MOTW_SOURCE_BYTES_AND_ADS PASS'
    & $PythonExe -B -m bs_skye_workbench workbench-analysis --workspace $browserWorkspace --verify-only
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic browser workspace verification failed.' }
    Write-Host 'PERF_GATE_AUTOMATED PASS; MOTW_BROWSER_MANUAL_REVIEW_REQUIRED'
    Write-Host 'Retorne somente JSONs agregados, marcadores PASS/FAIL e resultado observado das duas sondas no navegador.'
} finally {
    Set-Location -LiteralPath $oldLocation.Path
    if ($null -eq $oldPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH=$oldPythonPath }
    if ($null -eq $oldBytecode) { Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue } else { $env:PYTHONDONTWRITEBYTECODE=$oldBytecode }
    Write-Host 'Diagnosticos sinteticos preservados localmente. Nenhuma instalacao ou base operacional acessada.'
}
