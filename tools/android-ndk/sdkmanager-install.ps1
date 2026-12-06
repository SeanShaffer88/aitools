[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'SDK packages to install via sdkmanager.')]
    [string[]]$Packages = @(
        'platform-tools',
        'platforms;android-35',
        'build-tools;35.0.0',
        'cmake;3.22.1',
        'ndk;27.2.12479018'
    ),
    [Parameter(HelpMessage = 'sdkmanager path. Default: $env:ANDROID_SDK_ROOT\cmdline-tools\latest\bin\sdkmanager.bat')]
    [string]$Sdkmanager = "$env:ANDROID_SDK_ROOT\cmdline-tools\latest\bin\sdkmanager.bat"
)

$ErrorActionPreference = 'Stop'

if (-not $env:ANDROID_SDK_ROOT) {
    throw 'ANDROID_SDK_ROOT is not set. Install Android Studio (tools/download-common-tools.ps1) or set it to your SDK path.'
}
if (-not (Test-Path $Sdkmanager)) {
    throw "sdkmanager not found at $Sdkmanager — install 'Android SDK Command-line Tools' via Android Studio's SDK Manager."
}

foreach ($pkg in $Packages) {
    if ($PSCmdlet.ShouldProcess($pkg, 'sdkmanager install')) {
        & $Sdkmanager --licenses --sdk_root=$env:ANDROID_SDK_ROOT | Out-Null
        & $Sdkmanager --sdk_root=$env:ANDROID_SDK_ROOT $pkg
        if ($LASTEXITCODE -ne 0) { Write-Warning "sdkmanager failed for $pkg (exit $LASTEXITCODE)" } else { Write-Host "Installed: $pkg" }
    }
}
