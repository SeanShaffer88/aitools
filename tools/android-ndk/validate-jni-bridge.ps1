[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Android Kotlin+C++ project directory.')]
    [string]$Dir
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $repoRoot 'harnesses\android\validate_android_jni.py') $Dir
exit $LASTEXITCODE
