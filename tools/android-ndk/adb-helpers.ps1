[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Action: Devices, Install, Uninstall, Logcat, Clear, Push, Pull, ScreenRecord, Reboot')]
    [ValidateSet('Devices', 'Install', 'Uninstall', 'Logcat', 'Clear', 'Push', 'Pull', 'ScreenRecord', 'Reboot')]
    [string]$Action,
    [Parameter(HelpMessage = 'APK path for Install.')]
    [string]$Apk,
    [Parameter(HelpMessage = 'Package name for Uninstall/Clear, e.g. com.example.game.')]
    [string]$Package = 'com.example.game',
    [Parameter(HelpMessage = 'Logcat filter tag, e.g. godot. Empty = all.')]
    [string]$Tag = '',
    [Parameter(HelpMessage = 'Local file for Push, remote path for Pull, output mp4 for ScreenRecord.')]
    [string]$File = '',
    [Parameter(HelpMessage = 'Remote destination path (Push) or remote source (Pull).')]
    [string]$Remote = '/sdcard/',
    [Parameter(HelpMessage = 'Serial of a specific device (from Devices).')]
    [string]$Serial = '',
    [Parameter(HelpMessage = 'adb executable name or path.')]
    [string]$Adb = 'adb'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command $Adb -ErrorAction SilentlyContinue)) {
    throw "adb was not found on PATH. Install Android SDK platform-tools (tools/android-ndk/sdkmanager-install.ps1)."
}

$serialArgs = @()
if ($Serial) { $serialArgs = @('-s', $Serial) }

function Invoke-Adb {
    param([string[]]$AdbArgs)
    & $Adb @serialArgs @AdbArgs
    if ($LASTEXITCODE -ne 0 -and $Action -ne 'Devices') { throw "adb $($AdbArgs -join ' ') failed (exit $LASTEXITCODE)" }
}

switch ($Action) {
    'Devices'      { Invoke-Adb @('devices', '-l') }
    'Install'      {
        if (-not $Apk) { throw '-Apk is required for Install' }
        Invoke-Adb @('install', '-r', $Apk)
    }
    'Uninstall'    { Invoke-Adb @('uninstall', $Package) }
    'Logcat'       {
        $filter = if ($Tag) { "${Tag}:V *:S" } else { '*:V' }
        Invoke-Adb @('logcat', '-d', $filter)
    }
    'Clear'        { Invoke-Adb @('shell', 'pm', 'clear', $Package) }
    'Push'         {
        if (-not $File) { throw '-File is required for Push' }
        Invoke-Adb @('push', $File, $Remote)
    }
    'Pull'         {
        if (-not $File) { throw '-File (remote source) is required for Pull' }
        Invoke-Adb @('pull', $File, $Remote)
    }
    'ScreenRecord' {
        if (-not $File) { $File = 'recording.mp4' }
        Invoke-Adb @('shell', 'screenrecord', '--time-limit', '30', "/sdcard/$File")
        Invoke-Adb @('pull', "/sdcard/$File", $File)
    }
    'Reboot'       { Invoke-Adb @('reboot') }
}
