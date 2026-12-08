[CmdletBinding()]
param([Parameter(Mandatory = $true)][string[]]$Command)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $repoRoot 'harnesses\testing\fuzz_json.py') -- @Command
exit $LASTEXITCODE
