<#
.SYNOPSIS
Compare interactive Win32 application startup until a visible list is populated.
.DESCRIPTION
Launches two trusted Windows 11 x64 test executables in the interactive session.
Each must expose a direct SysListView32 child with the exact expected item count.
Use a disposable test session and identical synthetic data for both executables.
This observer does not install programs, seed a registry, run cleanup, or kill processes.
#>
[CmdletBinding(DefaultParameterSetName='Probe')]
param(
    [Parameter(Mandatory,ParameterSetName='Probe')][string]$Baseline,
    [Parameter(Mandatory,ParameterSetName='Probe')][string]$Candidate,
    [Parameter(Mandatory,ParameterSetName='Probe')][ValidateRange(1,100000)][int]$Count,
    [Parameter(ParameterSetName='Probe')][ValidateRange(20,100)][int]$Runs = 20,
    [Parameter(ParameterSetName='Probe')][ValidateRange(1,30)][int]$TimeoutSeconds = 6,
    [Parameter(ParameterSetName='Probe')][ValidateRange(1,60000)][int]$MaxP95Ms = 500,
    [Parameter(ParameterSetName='Probe')][ValidateRange(0,100)][double]$MaxRegressionPct = 10,
    [Parameter(Mandatory,ParameterSetName='SelfTest')][switch]$SelfTest
)
$ErrorActionPreference = 'Stop'

function Measure-Samples([double[]]$Samples) {
    [array]::Sort($Samples)
    $p50 = [int][Math]::Ceiling($Samples.Length * 0.50) - 1
    $p95 = [int][Math]::Ceiling($Samples.Length * 0.95) - 1
    [ordered]@{ p50_ms = [Math]::Round($Samples[$p50], 2); p95_ms = [Math]::Round($Samples[$p95], 2) }
}
if ($SelfTest) {
    $test = Measure-Samples @(20..1)
    if ($test.p50_ms -ne 10 -or $test.p95_ms -ne 19) { throw 'Nearest-rank self-test failed.' }
    'PASS: nearest-rank self-test (no executable launched)'
    exit 0
}
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitProcess) {
    throw 'Run in an interactive Windows 11 x64 PowerShell session.'
}
function Resolve-Exe([string]$Path) {
    $item = Get-Item -LiteralPath $Path
    if ($item.PSIsContainer -or $item.Extension -ine '.exe') { throw 'Expected a local executable file.' }
    if ($item.FullName -notmatch '^[A-Za-z]:\\' -or [IO.DriveInfo]::new($item.PSDrive.Name + [char]58).DriveType -eq 'Network') {
        throw 'Use a local executable, not a network path.'
    }
    $item.FullName
}
$Baseline = Resolve-Exe $Baseline
$Candidate = Resolve-Exe $Candidate
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Win32ListProbe {
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr FindWindowEx(IntPtr hwnd, IntPtr after, string name, string text);
    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr SendMessageTimeout(IntPtr hwnd,uint message, UIntPtr w, IntPtr l, uint flags, uint timeout, out UIntPtr result);
}
"@
function Measure-List([string]$Path) {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $app = Start-Process -FilePath $Path -WorkingDirectory (Split-Path -Parent $Path) -WindowStyle Normal -PassThru
    try {
        $last = -1
        do {
            $app.Refresh()
            if ($app.HasExited) { throw 'Test executable exited before its list was ready.' }
            if ($app.MainWindowHandle -ne [IntPtr]::Zero) {
                $list = [Win32ListProbe]::FindWindowEx($app.MainWindowHandle, [IntPtr]::Zero, 'SysListView32', $null)
                if ($list -ne [IntPtr]::Zero -and [Win32ListProbe]::IsWindowVisible($list)) {
                    $result = [UIntPtr]::Zero
                    # LVM_GETITEMCOUNT (LVM_FIRST + 4) does not pass a cross-process pointer.
                    $answered = [Win32ListProbe]::SendMessageTimeout($list, 4100, [UIntPtr]::Zero, [IntPtr]::Zero, 2, 150, [ref]$result)
                    if ($answered -ne [IntPtr]::Zero) {
                        $last = $result.ToUInt64()
                        if ($last -eq $Count) { return $watch.Elapsed.TotalMilliseconds }
                        if ($last -gt $Count) { throw "Expected $Count rows but found $last." }
                    }
                }
            }
            Start-Sleep -Milliseconds 8
        } while ($watch.Elapsed.TotalSeconds -lt $TimeoutSeconds)
        throw "Timed out waiting for $Count visible list rows. Last count: $last."
    } finally {
        if (!$app.HasExited) {
            [void]$app.CloseMainWindow()
            if (!$app.WaitForExit(3000)) { throw 'A test executable did not close normally; check the disposable session.' }
        }
        $app.Dispose()
    }
}
$firstBaseline = Measure-List $Baseline
$firstCandidate = Measure-List $Candidate
$before = [double[]]::new($Runs)
$after = [double[]]::new($Runs)
for ($i=0; $i -lt $Runs; $i++) {
    if ($i % 2 -eq 0) {
        $before[$i] = Measure-List $Baseline
        $after[$i] = Measure-List $Candidate
    } else {
        $after[$i] = Measure-List $Candidate
        $before[$i] = Measure-List $Baseline
    }
}
$statsBefore = Measure-Samples $before
$statsAfter = Measure-Samples $after
$change = [Math]::Round(100 * ($statsAfter.p95_ms / $statsBefore.p95_ms - 1), 2)
$pass = $statsAfter.p95_ms -le $MaxP95Ms -and $change -le $MaxRegressionPct
[ordered]@{
    rows = $Count; measured_runs_per_build = $Runs
    first_baseline_ms = [Math]::Round($firstBaseline, 2)
    first_candidate_ms = [Math]::Round($firstCandidate, 2)
    baseline = $statsBefore; candidate = $statsAfter; p95_change_pct = $change
    budget_ms = $MaxP95Ms; max_regression_pct = $MaxRegressionPct; pass = $pass
} | ConvertTo-Json -Depth 3
if (!$pass) { exit 1 }
