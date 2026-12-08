[CmdletBinding()]
param([string]$Dir = '.')
$ErrorActionPreference = 'Stop'
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py -m compileall -q $Dir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "OK   compiled Python files in $Dir"
