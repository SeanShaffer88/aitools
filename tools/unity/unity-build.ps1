[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Unity project path (contains Assets/ and ProjectSettings/).')]
    [string]$ProjectPath,
    [Parameter(HelpMessage = 'Unity.exe path. Default: newest under C:\Program Files\Unity\Hub\Editor.')]
    [string]$EditorPath = '',
    [Parameter(HelpMessage = 'Batch-mode entry point. Requires templates/unity/EditorBuild.example.cs in Assets/Editor.')]
    [string]$Method = 'EditorBuild.Build',
    [Parameter(HelpMessage = 'Build target: Android, StandaloneWindows64, WebGL, ...')]
    [string]$BuildTarget = 'Android',
    [Parameter(HelpMessage = 'Unity log file.')]
    [string]$LogFile = 'unity-build.log',
    [Parameter(HelpMessage = 'Output path; also set as BUILD_OUTPUT env for the build method.')]
    [string]$Output = ''
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path (Join-Path $ProjectPath 'ProjectSettings'))) {
    throw "Not a Unity project (no ProjectSettings): $ProjectPath"
}
if (-not $EditorPath) {
    $editors = Get-ChildItem 'C:\Program Files\Unity\Hub\Editor' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending
    foreach ($e in $editors) {
        $exe = Join-Path $e.FullName 'Editor\Unity.exe'
        if (Test-Path $exe) { $EditorPath = $exe; break }
    }
}
if (-not $EditorPath -or -not (Test-Path $EditorPath)) {
    throw 'Unity.exe not found. Run tools/unity/unity-find-install.ps1 or pass -EditorPath.'
}

$env:BUILD_OUTPUT = $Output
$args = @('-batchmode', '-quit', "-projectPath", $ProjectPath, '-executeMethod', $Method, '-buildTarget', $BuildTarget, '-logFile', $LogFile)

if ($PSCmdlet.ShouldProcess($ProjectPath, "Unity batch build ($BuildTarget)")) {
    & $EditorPath @args
    if ($LASTEXITCODE -ne 0) { throw "Unity build failed (exit $LASTEXITCODE) — see $LogFile" }
    Write-Host "Unity build succeeded ($BuildTarget). Log: $LogFile"
}
