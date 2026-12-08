[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory for Android Kotlin+C++ JNI starter.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Overwrite existing destination.')]
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot 'templates\android-kotlin-cpp'
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, 'Scaffold Android Kotlin+C++ JNI starter')) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded Android Kotlin+C++ JNI starter at $Dir"
}
