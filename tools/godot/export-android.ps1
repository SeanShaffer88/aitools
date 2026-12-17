[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Godot project directory containing project.godot. Default: current directory.')]
    [string]$ProjectDir = '.',
    [Parameter(HelpMessage = 'Export preset name as defined in export_presets.cfg.')]
    [string]$Preset = 'Android',
    [Parameter(HelpMessage = 'Output file path, e.g. build\android\game.apk.')]
    [string]$Output = 'build\android\game.apk',
    [Parameter(HelpMessage = 'Export mode: Release or Debug.')]
    [ValidateSet('Release', 'Debug')]
    [string]$Mode = 'Release',
    [Parameter(HelpMessage = 'Godot executable name or full path. Default: godot on PATH.')]
    [string]$Godot = 'godot'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command $Godot -ErrorAction SilentlyContinue)) {
    throw "Godot executable '$Godot' was not found on PATH. Install Godot 4.x (tools/download-common-tools.ps1) or pass -Godot with a full path."
}

$project = (Resolve-Path -Path $ProjectDir).Path
if (-not (Test-Path (Join-Path $project 'project.godot'))) {
    throw "No project.godot found in $project — pass -ProjectDir pointing at a Godot project."
}

$outFull = [System.IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Output))
$exportFlag = if ($Mode -eq 'Debug') { '--export-debug' } else { '--export-release' }

if ($PSCmdlet.ShouldProcess($project, "import + $exportFlag '$Preset' -> $outFull")) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $outFull) -Force | Out-Null
    Write-Host "Importing project resources..."
    & $Godot --headless --path $project --import
    if ($LASTEXITCODE -ne 0) { throw "Godot import failed (exit $LASTEXITCODE)" }

    Write-Host "Exporting preset '$Preset' ($Mode)..."
    & $Godot --headless --path $project $exportFlag $Preset $outFull
    if ($LASTEXITCODE -ne 0) { throw "Godot export failed (exit $LASTEXITCODE)" }
    if (-not (Test-Path $outFull)) { throw "Export reported success but $outFull was not created — check that the preset's export_path matches." }

    $size = (Get-Item $outFull).Length
    Write-Host "Exported $outFull ($([math]::Round($size / 1MB, 2)) MB)"
}
