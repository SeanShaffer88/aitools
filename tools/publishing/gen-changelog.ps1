[CmdletBinding()]
param([string]$Since = '')
$ErrorActionPreference = 'Stop'
if (-not $Since) {
    $Since = (git describe --tags --abbrev=0 2>$null)
}
$range = if ($Since) { "${Since}..HEAD" } else { 'HEAD' }
Write-Output "## Changelog ($range)"
git log $range --pretty=format:"- %s (%h)"
