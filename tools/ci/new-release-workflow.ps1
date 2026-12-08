[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Workflow: release-win11-x64, release-godot4-win-android, release-wow-addon, release-paf-win11-x64.')]
    [ValidateSet('release-win11-x64','release-godot4-win-android','release-wow-addon','release-paf-win11-x64')]
    [string]$Workflow,
    [Parameter(Mandatory = $true, HelpMessage = 'Target repo root directory.')]
    [string]$RepoDir
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\ci\$Workflow.yml"
$dest = Join-Path $RepoDir ".github\workflows\$Workflow.yml"
if ($PSCmdlet.ShouldProcess($dest, "Install GitHub Actions workflow $Workflow")) {
    New-Item -ItemType Directory -Path (Split-Path $dest) -Force | Out-Null
    Copy-Item -Path $src -Destination $dest -Force
    Write-Host "Installed $dest"
}
