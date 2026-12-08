[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Golden,
    [switch]$Update,
    [Parameter(Mandatory = $true)][string[]]$Command
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
$a = @((Join-Path $repoRoot 'harnesses\testing\golden_diff.py'), '--golden', $Golden)
if ($Update) { $a += '--update' }
$a += '--'
$a += $Command
& $py @a
exit $LASTEXITCODE
