# Measure the Windows display test bench

List the extended monitors Windows reports, their full and usable work
areas in physical desktop coordinates, and their effective DPI. The
harness creates a hidden, per-monitor-aware sample window on each
monitor. It removes those windows before it exits. It does not change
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
For a positive control, extend the desktop and set one display to 100%
and the other to 150% in Windows Settings. Expect readings of 96 and 144,
with non-overlapping monitor rectangles. Exit 2 means invalid arguments
or an unsupported process architecture.

Passing means that the **bench** can provide a mixed-DPI case. It does
not measure an application's viewport, response to a monitor transition,
keyboard focus, screen-reader output, or installer behavior. A VM may
pass the bench check without testing physical display hardware.
