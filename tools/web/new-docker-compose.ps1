[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot 'templates\web\docker'
if ($PSCmdlet.ShouldProcess($Dir, 'Copy Docker Compose stack (linux/amd64)')) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Copied Docker Compose stack to $Dir"
}
