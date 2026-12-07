# Verify a portable code copy against a manifest fingerprint independently
# obtained from the trusted preparation machine. No launch, repair or workspace access.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Application,
    [Parameter(Mandatory=$true)][string]$ExpectedCommit,
    [Parameter(Mandatory=$true)][string]$ExpectedManifestSha256,
    [Parameter(Mandatory=$true)][ValidateRange(1,2048)][int]$ExpectedFiles
)
$ErrorActionPreference = 'Stop'
try {
    if ($ExpectedCommit -cnotmatch '^[0-9a-f]{40}$' -or
        $ExpectedManifestSha256 -notmatch '^[0-9a-f]{64}$') { throw 'PIN_FORMAT' }
    if ($Application -notmatch '^[A-Za-z]:\\' -or $Application -match '(^|\\)\.\.?($|\\)') {
        throw 'INSTALL_PATH'
    }
    $Root = Get-Item -LiteralPath $Application -Force
    if (-not $Root.PSIsContainer -or $Root.Name -cne ('BS-Skye-' + $ExpectedCommit.Substring(0,12))) {
        throw 'INSTALL_DIRECTORY'
    }
    $Drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Root.FullName))
    if ($Drive.DriveType -ne [IO.DriveType]::Fixed) { throw 'INSTALL_VOLUME' }
    for ($Dir = $Root; $null -ne $Dir; $Dir = $Dir.Parent) {
        if ($Dir.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'INSTALL_REPARSE' }
        foreach ($Marker in @('analysis-workspace.v1','catalog-data')) {
            if (Test-Path -LiteralPath (Join-Path $Dir.FullName $Marker)) { throw 'INSTALL_WORKSPACE' }
        }
        if ($Dir.FullName -ne $Root.FullName -and
            (Test-Path -LiteralPath (Join-Path $Dir.FullName 'manifest.json'))) { throw 'EXISTING_APPLICATION_PARENT' }
    }
    $ManifestPath = Join-Path $Root.FullName 'manifest.json'
    $MF = Get-Item -LiteralPath $ManifestPath -Force
    if ($MF.PSIsContainer -or ($MF.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $MF.Length -gt 1MB) { throw 'INSTALL_MANIFEST_FORMAT' }
    # Read once; use the same bytes for digest and JSON parse.
    $Bytes = [IO.File]::ReadAllBytes($MF.FullName)
    if ($Bytes.Length -gt 1MB) { throw 'INSTALL_MANIFEST_FORMAT' }
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try { $Actual = [BitConverter]::ToString($Hasher.ComputeHash($Bytes)).Replace('-','') }
    finally { $Hasher.Dispose() }
    if ($Actual -ine $ExpectedManifestSha256) { throw 'INSTALL_MANIFEST_HASH' }
    $Manifest = [Text.Encoding]::UTF8.GetString($Bytes) | ConvertFrom-Json
    $Entries = @($Manifest.files.PSObject.Properties)
    if ($Manifest.commit -cne $ExpectedCommit -or $Manifest.kind -cne 'BS_SKYE_OP1_LOCAL_ANALYSIS' -or
        $Entries.Count -ne $ExpectedFiles) { throw 'MANIFEST_IDENTITY' }
    $Hashes = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
    $Dirs = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $Hashes.Add('manifest.json',$ExpectedManifestSha256)
    foreach ($Entry in $Entries) {
        $Name = $Entry.Name
        if ($Name -match '[\\:<>\"|?*\x00-\x1f]' -or $Name.StartsWith('/') -or
            $Name.EndsWith('/') -or $Entry.Value -cnotmatch '^[0-9a-f]{64}$') { throw 'MANIFEST_MEMBER' }
        foreach ($Part in $Name.Split('/')) {
            if ($Part -eq '' -or $Part.EndsWith('.') -or $Part.EndsWith(' ') -or
                $Part -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)') { throw 'MANIFEST_MEMBER' }
        }
        $Hashes.Add($Name,$Entry.Value)
        $At = $Name.LastIndexOf('/')
        while ($At -ge 0) {
            $Name = $Name.Substring(0,$At)
            [void]$Dirs.Add($Name)
            $At = $Name.LastIndexOf('/')
        }
    }
    $Seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $SeenDirs = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $Pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $Pending.Push($Root)
    [long]$Total = 0
    while ($Pending.Count -gt 0) {
        $Folder = $Pending.Pop()
        foreach ($Item in (Get-ChildItem -LiteralPath $Folder.FullName -Force)) {
            if ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'INSTALL_REPARSE' }
            $Rel = $Item.FullName.Substring($Root.FullName.Length + 1).Replace('\','/')
            if ($Item.PSIsContainer) {
                if (-not $Dirs.Contains($Rel) -or -not $SeenDirs.Add($Rel)) { throw 'INSTALL_INVENTORY' }
                $Pending.Push($Item)
            } else {
                if (-not $Hashes.ContainsKey($Rel) -or -not $Seen.Add($Rel)) { throw 'INSTALL_INVENTORY' }
                $Total += $Item.Length
                if ($Total -gt 128MB) { throw 'INSTALL_SIZE_LIMIT' }
                if ((Get-FileHash -LiteralPath $Item.FullName -Algorithm SHA256).Hash -ine $Hashes[$Rel]) {
                    throw 'INSTALL_FILE_HASH'
                }
            }
        }
    }
    if ($Seen.Count -ne $Hashes.Count -or $SeenDirs.Count -ne $Dirs.Count) { throw 'INSTALL_INVENTORY' }
    [ordered]@{status='PASS';commit=$ExpectedCommit;files=$ExpectedFiles;copy_bytes='PASS';
        workspace='NOT_OPENED';session='NOT_STARTED';generation='BLOCKED'} | ConvertTo-Json -Compress
    exit 0
} catch {
    $Code = $_.Exception.Message
    if ($Code -cnotmatch '^[A-Z_]+$') { $Code = 'IO_OR_FORMAT' }
    [ordered]@{status='FAIL';code=$Code;workspace='NOT_OPENED';session='NOT_STARTED';
        generation='BLOCKED'} | ConvertTo-Json -Compress
    exit 2
}
