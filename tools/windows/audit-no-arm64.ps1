[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory to scan for ARM64 build targets.')]
    [string]$Dir
)

$ErrorActionPreference = 'Stop'
$hits = Get-ChildItem -Path $Dir -Recurse -File | Select-String -Pattern '\b(arm64|aarch64|win-arm64)\b' -CaseSensitive:$false
if ($hits) {
    $hits | ForEach-Object { Write-Host "ARM64 HIT: $($_.Path):$($_.LineNumber): $($_.Line.Trim())" -ForegroundColor Red }
    exit 1
}
Write-Host "OK: zero ARM64 targets found in $Dir"
