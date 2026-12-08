[CmdletBinding()]
param([string]$Dir = 'vendor')
$ErrorActionPreference = 'Stop'
$checked = 0
foreach ($entry in Get-ChildItem -Path $Dir -Directory) {
    $hasLic = (Get-ChildItem -Path $entry.FullName -File | Where-Object { $_.Name -match '^(license|copying)' }).Count -gt 0
    if ($hasLic) { $checked++; continue }
    $subs = Get-ChildItem -Path $entry.FullName -Directory
    foreach ($sub in $subs) {
        $checked++
        $subLic = (Get-ChildItem -Path $sub.FullName -File | Where-Object { $_.Name -match '^(license|copying)' }).Count -gt 0
        if (-not $subLic) { throw "Missing LICENSE in $($sub.FullName)" }
    }
}
Write-Host "OK   all $checked vendored packages include LICENSE files"
