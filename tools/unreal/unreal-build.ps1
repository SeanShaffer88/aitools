[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Path to the .uproject file.')]
    [string]$Project,
    [Parameter(HelpMessage = 'UE install root.')]
    [string]$EngineDir = 'C:\Program Files\Epic Games\UE_5.5',
    [Parameter(HelpMessage = 'Target platform: Win64, Android, Linux, ...')]
    [string]$Platform = 'Win64',
    [Parameter(HelpMessage = 'Development, Shipping, DebugGame, ...')]
    [ValidateSet('Development', 'Shipping', 'DebugGame', 'Debug', 'Test')]
    [string]$Configuration = 'Development',
    [switch]$Cook,
    [switch]$Stage,
    [switch]$Package,
    [Parameter(HelpMessage = 'Archive/package output directory (implies -package -archive).')]
    [string]$ArchiveDir = ''
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Project)) { throw "Project not found: $Project" }
$uat = Join-Path $EngineDir 'Engine\Build\BatchFiles\RunUAT.bat'
if (-not (Test-Path $uat)) { throw "RunUAT.bat not found under $EngineDir — check -EngineDir." }

$args = @(
    'BuildCookRun',
    "-project=$Project",
    "-platform=$Platform",
    "-clientconfig=$Configuration",
    '-utf8output'
)
if ($Configuration -ne 'Development') { $args += "-serverconfig=$Configuration" }
if ($Cook) { $args += '-build' ; $args += '-cook' }
if ($Stage) { $args += '-stage' }
if ($Package -or $ArchiveDir) {
    $args += '-package'
    if ($ArchiveDir) { $args += "-archivedirectory=$ArchiveDir" }
}

if ($PSCmdlet.ShouldProcess($Project, "RunUAT BuildCookRun ($Platform/$Configuration)")) {
    & $uat @args
    if ($LASTEXITCODE -ne 0) { throw "Unreal build failed (exit $LASTEXITCODE)" }
    Write-Host "Unreal build succeeded ($Platform/$Configuration)."
    if ($ArchiveDir) { Write-Host "Packaged output: $ArchiveDir" }
}
