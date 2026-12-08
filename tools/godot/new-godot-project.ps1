[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Template: starter-2d-game, starter-3d-mobile, gdextension-cpp, android-plugin-kotlin.')]
    [ValidateSet('starter-2d-game','starter-3d-mobile','gdextension-cpp','android-plugin-kotlin')]
    [string]$Template,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Overwrite existing directory.')]
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\godot\$Template"
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold Godot 4 template $Template")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded Godot 4 $Template at $Dir"
}
