[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Build directory previously created by configure-cmake-android.')]
    [string]$BuildDir,
    [Parameter(HelpMessage = 'Must match the configured CMAKE_BUILD_TYPE for multi-config generators.')]
    [ValidateSet('Debug', 'Release', 'RelWithDebInfo', 'MinSizeRel')]
    [string]$BuildType = 'Release',
    [Parameter(HelpMessage = 'Parallel jobs. 0 = cmake default.')]
    [int]$Jobs = 0
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command cmake -ErrorAction SilentlyContinue)) {
    throw 'cmake was not found on PATH. Run tools/download-common-tools.ps1 first.'
}
if (-not (Test-Path (Join-Path $BuildDir 'CMakeCache.txt'))) {
    throw "$BuildDir is not a configured CMake build dir (no CMakeCache.txt). Run configure-cmake-android.ps1 first."
}

$args = @('--build', $BuildDir, '--config', $BuildType)
if ($Jobs -gt 0) { $args += @('--parallel', "$Jobs") }

if ($PSCmdlet.ShouldProcess($BuildDir, "cmake --build ($BuildType)")) {
    & cmake @args
    if ($LASTEXITCODE -ne 0) { throw "cmake build failed (exit $LASTEXITCODE)" }
    Write-Host "Build succeeded: $BuildDir"
    Get-ChildItem -Path $BuildDir -Recurse -File -Include *.so | ForEach-Object {
        Write-Host ("  {0} ({1:N0} bytes)" -f $_.FullName, $_.Length)
    }
}
