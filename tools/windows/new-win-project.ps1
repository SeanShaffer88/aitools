[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Language id: csharp, fsharp, rust, go, cpp, c, python, typescript, java, kotlin, zig, powershell.')]
    [ValidateSet('csharp','fsharp','rust','go','cpp','c','python','typescript','java','kotlin','zig','powershell')]
    [string]$Lang,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Overwrite existing destination.')]
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\windows-langs\$Lang-win11-x64"
if (-not (Test-Path $src)) { throw "Template missing: $src" }
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold Windows 11 x64 $Lang project")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded Windows 11 x64 $Lang project at $Dir"
}
