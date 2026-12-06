[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'logcat capture containing the native backtrace, e.g. crash.log')]
    [string]$LogFile,
    [Parameter(HelpMessage = 'Directory containing the unstripped .so files. Default: $env:ANDROID_NDK_ROOT')]
    [string]$SoDir = '',
    [Parameter(HelpMessage = 'NDK root used to locate ndk-stack. Default: $env:ANDROID_NDK_ROOT')]
    [string]$NdkPath = $env:ANDROID_NDK_ROOT,
    [Parameter(HelpMessage = 'Write the symbolized output to this file instead of the console.')]
    [string]$OutFile = 'crash.symbolized.txt'
)

$ErrorActionPreference = 'Stop'

if (-not $NdkPath) { throw 'NDK path unknown. Set ANDROID_NDK_ROOT or pass -NdkPath.' }
$ndkStack = Join-Path $NdkPath 'ndk-stack.cmd'
if (-not (Test-Path $ndkStack)) { $ndkStack = Join-Path $NdkPath 'ndk-stack' }
if (-not (Test-Path $ndkStack)) { throw "ndk-stack not found under $NdkPath" }
if (-not $SoDir) { $SoDir = $NdkPath }
$SoDir = (Resolve-Path -Path $SoDir).Path
$log = (Resolve-Path -Path $LogFile).Path

if ($PSCmdlet.ShouldProcess($log, "symbolize via ndk-stack -sym $SoDir -> $OutFile")) {
    $result = Get-Content -Path $log -Raw | & $ndkStack -sym $SoDir 2>&1 | Out-String
    $result | Set-Content -Path $OutFile -Encoding UTF8
    Write-Host $result
    Write-Host "Symbolized output written to $OutFile"
}
