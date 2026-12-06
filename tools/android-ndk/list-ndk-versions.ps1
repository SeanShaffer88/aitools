[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$ndks = @(
    [pscustomobject]@{ Revision = 'r25c';  VersionDir = '25.2.9519653';  Godot = 'Godot 4.0–4.2 era' },
    [pscustomobject]@{ Revision = 'r26b';  VersionDir = '26.1.10909125'; Godot = 'Godot 4.3 era' },
    [pscustomobject]@{ Revision = 'r27c';  VersionDir = '27.2.12479018'; Godot = 'Godot 4.4+ (recommended)' },
    [pscustomobject]@{ Revision = 'r28';   VersionDir = '28.x';          Godot = 'Newest toolchain; verify against your Godot version docs' }
)

Write-Host 'Known Android NDK revisions'
Write-Host '==========================='
$ndks | Format-Table -AutoSize | Out-String | Write-Host
Write-Host 'Install one with:'
Write-Host '  tools/android-ndk/install-android-ndk.ps1 -NdkRevision r27c -Version 27.2.12479018 -SetEnvVar'
Write-Host '  tools/android-ndk/install-android-ndk.sh --revision r27c --version 27.2.12479018 --set-env'
Write-Host ''
Write-Host 'Download URL pattern: https://dl.google.com/android/repository/android-ndk-<revision>-<windows|linux|darwin>.zip'
