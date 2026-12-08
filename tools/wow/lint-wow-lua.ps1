[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Addon directory to lint.')]
    [string]$Dir
)

$ErrorActionPreference = 'Stop'
if (Get-Command luacheck -ErrorAction SilentlyContinue) {
    & luacheck $Dir
    exit $LASTEXITCODE
}
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$validator = Join-Path $repoRoot 'harnesses\wow\toc_validator.py'
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
Write-Host "luacheck not found; running Python TOC + deprecated-API check."
& $py $validator $Dir --strict-deprecated
exit $LASTEXITCODE
