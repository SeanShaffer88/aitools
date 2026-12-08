[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$Dir)
$ErrorActionPreference = 'Stop'
$zips = Get-ChildItem -Path $Dir -Filter '*.zip'
if (-not $zips) { throw "No .zip archives in $Dir" }
foreach ($z in $zips) {
    $sidecar = "$($z.FullName).sha256"
    if (-not (Test-Path $sidecar)) { throw "Missing sidecar: $sidecar" }
    $actual = (Get-FileHash $z.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $expected = ((Get-Content $sidecar -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    if ($actual -ne $expected) { throw "Checksum mismatch for $($z.Name)" }
    Write-Host "OK   verified $($z.Name)"
}
