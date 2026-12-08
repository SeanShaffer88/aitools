[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Addon directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Lua test spec file.')]
    [string]$Spec,
    [Parameter(HelpMessage = 'Optional explicit .toc file.')]
    [string]$Toc
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$runner = Join-Path $repoRoot 'harnesses\wow\test_runner.lua'
$lua = Get-Command lua -ErrorAction SilentlyContinue
if (-not $lua) { $lua = Get-Command luajit -ErrorAction SilentlyContinue }
if ($lua -and $Spec) {
    $argsList = @($runner, $Dir, $Spec)
    if ($Toc) { $argsList += $Toc }
    & $lua.Source @argsList
    exit $LASTEXITCODE
}
Write-Host "lua/luajit not found or -Spec omitted; running TOC validator instead."
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $repoRoot 'harnesses\wow\toc_validator.py') $Dir
exit $LASTEXITCODE
