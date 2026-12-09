# DEPRECATED (2026-12-08): this tool uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'PAF root directory (contains App\AppInfo\appinfo.ini).')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Exit 1 on any problem (for CI).')]
    [switch]$Strict
)

$ErrorActionPreference = 'Stop'

$root = (Resolve-Path -Path $Dir).Path
$appinfo = Join-Path $root 'App\AppInfo\appinfo.ini'
if (-not (Test-Path $appinfo)) { throw "Missing $appinfo" }

$ini = @{}
$section = ''
foreach ($line in Get-Content $appinfo) {
    $t = $line.Trim()
    if ($t -match '^\[(.+)\]$') { $section = $Matches[1]; continue }
    if ($t -match '^([^=]+)=(.*)$') {
        $ini["$section.$($Matches[1].Trim())"] = $Matches[2].Trim()
    }
}

$required = @(
    'Details.Name', 'Details.AppID', 'Details.Version', 'Details.Publisher',
    'Version.AppVersion', 'Version.PackageVersion', 'Control.Start'
)
$issues = @()
foreach ($key in $required) {
    if (-not $ini.ContainsKey($key) -or -not $ini[$key]) { $issues += "missing/empty: [$key]" }
}
if ($ini.ContainsKey('Details.AppID') -and $ini['Details.AppID'] -match '^(?<pub>.+)_(?<app>.+)$') {
    if ($Matches.pub -ne $ini['Details.Publisher']) { $issues += "AppID publisher prefix '$($Matches.pub)' != Publisher '$($ini['Details.Publisher'])'" }
}
foreach ($d in @('App', 'Data')) {
    if (-not (Test-Path (Join-Path $root $d))) { $issues += "missing directory: $d" }
}

if ($issues.Count -gt 0) {
    Write-Host "INVALID PAF: $root" -ForegroundColor Yellow
    $issues | ForEach-Object { Write-Host "  $_" }
    if ($Strict) { exit 1 }
} else {
    Write-Host "VALID PAF: $root (AppID $($ini['Details.AppID']), v$($ini['Details.Version']))"
}
