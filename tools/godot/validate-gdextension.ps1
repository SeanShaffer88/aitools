[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Godot 4 project or GDExtension directory.')]
    [string]$Dir
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $repoRoot 'harnesses\godot\validate_godot_project.py') $Dir
exit $LASTEXITCODE
