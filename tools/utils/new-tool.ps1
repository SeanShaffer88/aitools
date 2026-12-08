[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Category directory under tools/, e.g. asset-pipeline, android-ndk, godot, ci, utils.')]
    [ValidateSet('asset-pipeline', 'android-ndk', 'godot', 'localization', 'save-game', 'publishing', 'profiling', 'testing', 'windows', 'python', 'web', 'userstyles', 'portableapps', 'kotlin', 'cpp', 'database', 'cli-tui', 'ci', 'utils')]
    [string]$Category,
    [Parameter(Mandatory = $true, HelpMessage = 'Tool name in verb-noun form, e.g. convert-video.')]
    [ValidatePattern('^[a-z0-9]+(-[a-z0-9]+)*$')]
    [string]$Name,
    [Parameter(HelpMessage = 'Also scaffold the .sh twin.')]
    [switch]$WithSh
)

$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path -Path (Join-Path $PSScriptRoot '..\..')).Path
$dir = Join-Path $repoRoot "tools\$Category"
New-Item -ItemType Directory -Path $dir -Force | Out-Null

$ps1 = Join-Path $dir "$Name.ps1"
$psBody = @"
[CmdletBinding(SupportsShouldProcess = `$true)]
param(
    [Parameter(Mandatory = `$true, HelpMessage = 'TODO: describe.')]
    [string]`$Path
)

`$ErrorActionPreference = 'Stop'

if (`$PSCmdlet.ShouldProcess(`$Path, 'TODO: describe action')) {
    throw 'Not implemented yet.'
}
"@

if ($PSCmdlet.ShouldProcess($ps1, 'create PowerShell tool scaffold')) {
    if (Test-Path $ps1) { throw "Already exists: $ps1" }
    Set-Content -Path $ps1 -Value $psBody -Encoding UTF8
    Write-Host "Created $ps1"
}

if ($WithSh) {
    $sh = Join-Path $dir "$Name.sh"
    $shBody = @"
#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: $Name.sh [--help]
USAGE
}

while [[ `$# -gt 0 ]]; do
  case "`$1" in
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: `$1" >&2; usage; exit 2 ;;
  esac
done

echo "TODO: implement $Name"
"@
    if ($PSCmdlet.ShouldProcess($sh, 'create bash twin scaffold')) {
        if (Test-Path $sh) { throw "Already exists: $sh" }
        Set-Content -Path $sh -Value $shBody -Encoding UTF8
        Write-Host "Created $sh"
    }
}

Write-Host 'Regenerate tools/manifest.json and docs/AI-CATALOG.json; update the domain guide when needed.'
