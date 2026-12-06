[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory of <locale>.json files.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Reference locale filename (without extension). Default: en')]
    [string]$Reference = 'en',
    [Parameter(HelpMessage = 'Exit 1 on any missing/stale key (for CI).')]
    [switch]$Strict
)

$ErrorActionPreference = 'Stop'

$root = (Resolve-Path -Path $Dir).Path
$files = Get-ChildItem -Path $root -File -Filter *.json
if ($files.Count -eq 0) { throw "No .json locale files in $root" }

$refFile = Join-Path $root "$Reference.json"
if (-not (Test-Path $refFile)) { throw "Reference locale not found: $refFile" }

function Get-Keys {
    param([string]$File)
    $obj = Get-Content -Path $File -Raw | ConvertFrom-Json -AsHashtable
    $keys = @()
    $stack = @(@('', $obj))
    while ($stack.Count -gt 0) {
        $pair = $stack[0]; $stack = $stack[1..($stack.Count - 1)]
        $prefix = $pair[0]; $node = $pair[1]
        foreach ($k in $node.Keys) {
            $path = if ($prefix) { "$prefix.$k" } else { "$k" }
            if ($node[$k] -is [System.Collections.IDictionary]) {
                $stack += , @($path, $node[$k])
            } else {
                $keys += $path
            }
        }
    }
    return ($keys | Sort-Object)
}

$refKeys = Get-Keys $refFile
Write-Host "Reference '$Reference': $($refKeys.Count) keys"

$failed = $false
foreach ($f in $files) {
    if ($f.Name -eq "$Reference.json") { continue }
    $keys = Get-Keys $f.FullName
    $missing = @($refKeys | Where-Object { $keys -notcontains $_ })
    $stale = @($keys | Where-Object { $refKeys -notcontains $_ })
    if ($missing.Count -or $stale.Count) {
        $failed = $true
        Write-Host "$($f.Name): missing=$($missing.Count) stale=$($stale.Count)" -ForegroundColor Yellow
        $missing | ForEach-Object { Write-Host "  MISSING  $_" }
        $stale | ForEach-Object { Write-Host "  STALE    $_" }
    } else {
        Write-Host "$($f.Name): OK ($($keys.Count) keys)"
    }
}

if ($failed -and $Strict) { exit 1 }
if (-not $failed) { Write-Host 'All locales match the reference.' }
