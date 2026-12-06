[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'CMake project directory containing CMakeLists.txt.')]
    [string]$ProjectDir,
    [Parameter(HelpMessage = 'Build directory (created if missing). Default: <ProjectDir>\build-android')]
    [string]$BuildDir = '',
    [Parameter(HelpMessage = 'Android ABI to build for.')]
    [ValidateSet('arm64-v8a', 'armeabi-v7a', 'x86_64', 'x86')]
    [string]$Abi = 'arm64-v8a',
    [Parameter(HelpMessage = 'Minimum Android API level (Godot 4.3+ needs 24).')]
    [int]$ApiLevel = 24,
    [Parameter(HelpMessage = 'NDK root. Default: $env:ANDROID_NDK_ROOT')]
    [string]$NdkPath = $env:ANDROID_NDK_ROOT,
    [Parameter(HelpMessage = 'CMake build type.')]
    [ValidateSet('Debug', 'Release', 'RelWithDebInfo', 'MinSizeRel')]
    [string]$BuildType = 'Release',
    [Parameter(HelpMessage = 'CMake generator. Ninja is bundled with the NDK-adjacent SDK cmake; fall back to default if missing.')]
    [string]$Generator = 'Ninja'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command cmake -ErrorAction SilentlyContinue)) {
    throw 'cmake was not found on PATH. Run tools/download-common-tools.ps1 first.'
}
if (-not $NdkPath) {
    throw 'NDK path is unknown. Set ANDROID_NDK_ROOT or pass -NdkPath (see tools/android-ndk/install-android-ndk.ps1).'
}
$NdkPath = (Resolve-Path -Path $NdkPath).Path
$toolchain = Join-Path $NdkPath 'build\cmake\android.toolchain.cmake'
if (-not (Test-Path $toolchain)) {
    throw "android.toolchain.cmake not found at $toolchain — is $NdkPath a real NDK root?"
}

$src = (Resolve-Path -Path $ProjectDir).Path
if (-not $BuildDir) { $BuildDir = Join-Path $src 'build-android' }
New-Item -ItemType Directory -Path $BuildDir -Force | Out-Null

$cmakeArgs = @(
    '-S', $src,
    '-B', $BuildDir,
    "-DCMAKE_TOOLCHAIN_FILE=$toolchain",
    "-DANDROID_ABI=$Abi",
    "-DANDROID_PLATFORM=android-$ApiLevel",
    '-DANDROID_STL=c++_shared',
    "-DCMAKE_BUILD_TYPE=$BuildType"
)
if (Get-Command ninja -ErrorAction SilentlyContinue) {
    $cmakeArgs += @('-G', $Generator)
}

if ($PSCmdlet.ShouldProcess($BuildDir, "cmake configure ($Abi, android-$ApiLevel, $BuildType)")) {
    & cmake @cmakeArgs
    if ($LASTEXITCODE -ne 0) { throw "cmake configure failed (exit $LASTEXITCODE)" }
    Write-Host "Configured: $BuildDir"
    Write-Host "Build with: tools/android-ndk/build-cmake-android.ps1 -BuildDir '$BuildDir' -BuildType $BuildType"
}
