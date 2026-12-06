[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'NDK revision to install, e.g. r27c. Used to build the download URL.')]
    [string]$NdkRevision = 'r27c',
    [Parameter(HelpMessage = 'SDK-style version directory name the NDK unpacks into, e.g. 27.2.12479018.')]
    [string]$Version = '27.2.12479018',
    [Parameter(HelpMessage = 'Parent directory that receives the NDK as <InstallRoot>\<Version>. Default: %LOCALAPPDATA%\Android\Sdk\ndk')]
    [string]$InstallRoot = (Join-Path $env:LOCALAPPDATA 'Android\Sdk\ndk'),
    [Parameter(HelpMessage = 'Override the download URL entirely.')]
    [string]$DownloadUrl = "https://dl.google.com/android/repository/android-ndk-$NdkRevision-windows.zip",
    [Parameter(HelpMessage = 'Also persist ANDROID_NDK_ROOT as a user environment variable.')]
    [switch]$SetEnvVar,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

$dest = Join-Path $InstallRoot $Version
if ((Test-Path $dest) -and -not $Force) {
    Write-Host "NDK already present: $dest"
} else {
    if ($PSCmdlet.ShouldProcess($DownloadUrl, "download & unpack NDK $NdkRevision ($Version) -> $dest")) {
        $zip = Join-Path $env:TEMP "android-ndk-$NdkRevision.zip"
        Write-Host "Downloading $DownloadUrl ..."
        Invoke-WebRequest -Uri $DownloadUrl -OutFile $zip -UseBasicParsing
        New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
        $staging = Join-Path $env:TEMP "ndk-unpack-$Version"
        if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
        Expand-Archive -Path $zip -DestinationPath $staging -Force
        $inner = Get-ChildItem -Path $staging -Directory | Select-Object -First 1
        if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
        Move-Item -Path $inner.FullName -Destination $dest
        Remove-Item $staging -Recurse -Force
        Remove-Item $zip -Force
        Write-Host "Installed NDK to $dest"
    }
}

if ($SetEnvVar -and $PSCmdlet.ShouldProcess('user env ANDROID_NDK_ROOT', "set to '$dest'")) {
    [Environment]::SetEnvironmentVariable('ANDROID_NDK_ROOT', $dest, [EnvironmentVariableTarget]::User)
    Write-Host "Set user env ANDROID_NDK_ROOT = $dest (new terminal required)"
}

Write-Host "NDK ready at: $dest"
if (-not $SetEnvVar) {
    Write-Host "Tip: re-run with -SetEnvVar (or tools/utils/set-user-env.ps1) to persist ANDROID_NDK_ROOT."
}
