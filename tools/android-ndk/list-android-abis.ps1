[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$abis = @(
    [pscustomobject]@{ Abi = 'arm64-v8a';  Arch = 'ARM64';  Notes = 'Required by Google Play for new apps/updates. Always ship this.' },
    [pscustomobject]@{ Abi = 'armeabi-v7a'; Arch = 'ARM32'; Notes = 'Legacy 32-bit ARM devices. Only if you still target them.' },
    [pscustomobject]@{ Abi = 'x86_64';    Arch = 'x64';    Notes = 'Emulators / dev machines. Exclude from release builds.' },
    [pscustomobject]@{ Abi = 'x86';       Arch = 'x86';    Notes = 'Old 32-bit emulators. Exclude from release builds.' }
)

Write-Host 'Android ABI reference'
Write-Host '====================='
$abis | Format-Table -AutoSize | Out-String | Write-Host

Write-Host 'Godot export preset (templates/godot/export-preset-android.cfg):'
Write-Host '  architectures/arm64-v8a=true   (plus armeabi-v7a=true if needed)'
Write-Host ''
Write-Host 'Gradle abiFilters snippet for android/build/build.gradle:'
Write-Host '  android {'
Write-Host '    defaultConfig {'
Write-Host '      ndk { abiFilters "arm64-v8a", "armeabi-v7a" }'
Write-Host '    }'
Write-Host '  }'
Write-Host ''
Write-Host 'CMake equivalent (tools/android-ndk/configure-cmake-android.ps1 -Abi arm64-v8a):'
Write-Host '  -DANDROID_ABI=arm64-v8a'
