[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][switch]$DisposableWindowsSession,
    [ValidateRange(1,100000)][int]$MinRows = 1,
    [ValidateRange(1,120)][int]$TimeoutSeconds = 30
)
$ErrorActionPreference = 'Stop'
if(-not $DisposableWindowsSession){throw 'Use a disposable Windows test session.'}
$path=(Resolve-Path -LiteralPath $Executable).Path
if(-not (Test-Path -LiteralPath $path -PathType Leaf) -or [IO.Path]::GetExtension($path) -ine '.exe'){
    throw 'Supply the local executable to measure.'
}
if(-not ('NativeInventoryMeasure' -as [type])){
    Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class NativeInventoryMeasure {
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr FindWindowEx(IntPtr owner, IntPtr sibling, string name, string title);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr SendMessage(IntPtr hwnd, uint message, IntPtr wparam, IntPtr lparam);
}
"@
}
$timer=[Diagnostics.Stopwatch]::StartNew()
$process=Start-Process -FilePath $path -WorkingDirectory ([IO.Path]::GetDirectoryName($path)) -WindowStyle Normal -PassThru
$count=0
while($timer.Elapsed.TotalSeconds -lt $TimeoutSeconds){
    $process.Refresh()
    if($process.HasExited){throw "The measured process exited: $($process.ExitCode)."}
    if($process.MainWindowHandle -ne 0){
        $list=[NativeInventoryMeasure]::FindWindowEx($process.MainWindowHandle,[IntPtr]::Zero,'SysListView32',$null)
        if($list -ne 0){
            $count=[NativeInventoryMeasure]::SendMessage($list,4100,[IntPtr]::Zero,[IntPtr]::Zero).ToInt32()
            if($count -ge $MinRows){break}
        }
    }
    Start-Sleep -Milliseconds 25
}
if($count -lt $MinRows){throw 'The native list did not reach the requested row count.'}
$ms=$timer.ElapsedMilliseconds
Start-Sleep -Seconds 3
$process.Refresh()
if($process.HasExited){throw 'The measured process exited before its idle sample.'}
[ordered]@{
    rows = $count
    startToListMilliseconds = $ms
    workingSetBytes = $process.WorkingSet64
    privateMemoryBytes = $process.PrivateMemorySize64
    idleSampleDelaySeconds = 3
} | ConvertTo-Json
