[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Path to the .uproject file.')]
    [string]$Project,
    [Parameter(HelpMessage = 'UE install root, e.g. C:\Program Files\Epic Games\UE_5.5')]
    [string]$EngineDir = 'C:\Program Files\Epic Games\UE_5.5'
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Project)) { throw "Project not found: $Project" }
$gen = Join-Path $EngineDir 'Engine\Binaries\DotNET\UnrealBuildTool\GenerateProjectFiles.bat'
if (-not (Test-Path $gen)) { $gen = Join-Path $EngineDir 'Engine\Build\BatchFiles\GenerateProjectFiles.bat' }
if (-not (Test-Path $gen)) { throw "GenerateProjectFiles not found under $EngineDir — check -EngineDir." }

if ($PSCmdlet.ShouldProcess($Project, 'GenerateProjectFiles')) {
    & $gen -project="$Project" -game -engine
    if ($LASTEXITCODE -ne 0) { throw "GenerateProjectFiles failed (exit $LASTEXITCODE)" }
    Write-Host "Project files generated for $Project"
}
