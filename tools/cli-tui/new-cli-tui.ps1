[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Kit: powershell-module-x64, rust-ratatui-x64, go-bubbletea-x64, python-cli-tui, csharp-spectre-cli-x64.')]
    [ValidateSet('powershell-module-x64','rust-ratatui-x64','go-bubbletea-x64','python-cli-tui','csharp-spectre-cli-x64')]
    [string]$Kit,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\cli-tui\$Kit"
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold CLI/TUI kit $Kit")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded CLI/TUI kit $Kit at $Dir"
}
