[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$File)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $repoRoot 'harnesses\save-game\save_validator.py') validate $File
exit $LASTEXITCODE
