[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Kind: dotnet-windows-service-x64, rust-win-tray-x64, win-scheduled-task-x64.')]
    [ValidateSet('dotnet-windows-service-x64','rust-win-tray-x64','win-scheduled-task-x64')]
    [string]$Kind,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\windows-services\$Kind"
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold Windows 11 x64 service kit $Kind")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded Windows 11 x64 service kit $Kind at $Dir"
}
