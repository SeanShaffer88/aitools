# Measure the Windows display test bench

List the extended monitors Windows reports, their full and usable work
areas in physical desktop coordinates, and their effective DPI. The
harness creates a hidden, per-monitor-aware sample window on each
monitor. Each sample is a one-pixel hidden popup within the work area,
and the probe checks its exact per-monitor v2 awareness and monitor
association. It removes those windows before it exits and restores the
probe thread awareness. It does not change
display settings, move another app, or capture the screen.

Build from the repository root on Windows 11 x64 with .NET Framework:

```powershell
$source = (Resolve-Path .\harnesses\windows\display-inventory\DisplayInventory.cs).Path
$out = Join-Path ([IO.Path]::GetTempPath()) 'DisplayInventory.exe'
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 "/out:$out" $source
if ($LASTEXITCODE -eq 0) { & $out --require-mixed }
```

Run without an option to list the displays. `--require-mixed` exits 0 only
when two reported monitor rectangles do not overlap and their measured
DPI is different. For a negative control, run that option on a one-display
bench, or extend to two displays at the same scale: expect exit 1.
For a positive control on an authorized disposable bench, extend the desktop and set one display to 100%
and the other to 150% in Windows Settings. Expect readings of 96 and 144,
with non-overlapping monitor rectangles. Exit 2 means invalid arguments
or an unsupported process architecture.

For a more reliable bench prerequisite, add an optional bounded stability
check:

```powershell
& $out --require-mixed --stable-samples 5
& $out --stable-samples 3
& $out --self-test
```

`--stable-samples` accepts integers 2 through 20, waits 100 ms between
complete samples, and compares the monitor set by name rather than callback
order. It checks device identities, handles within the same run, physical
full and work rectangles, primary flag and effective DPI. Invalid or
duplicate identities, empty or out-of-bounds work areas, zero DPI, missing
or multiple primaries, missing/changed monitors and failed hidden-window
cleanup fail with exit 1. Exit 2 means invalid arguments or unsupported
platform/architecture. Default single-sample invocation and mixed-DPI
output remain supported. This is bounded sampling, not continuous
monitoring; a transient change between samples can go undetected.
Do not change display settings to force a pass on a user's host.

The synthetic `--self-test` exercises 29 cases without native calls,
including reordered enumeration, changed DPI/work area/topology, primary
changes, invalid geometry, identity duplication and argument limits.
The Python test runner compiles and runs only these pure cases on Windows
CI (source-scope checks also run on Linux). It does not execute the actual
display probe in hosted CI.

Passing means that the **bench** can provide a mixed-DPI case. It does
not measure an application's viewport, response to a monitor transition,
keyboard focus, screen-reader output, or installer behavior. A VM may
pass the bench check without testing physical display hardware.
