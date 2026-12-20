# Measure native list sorting on Windows

The observer times a real mouse click on the first column header until the first visible row changes in the desktop image. It reverses the sort, checks both expected pixel states, and reports nearest-rank p50 and p95. It does not save images.

## Synthetic example

Use Windows PowerShell 5.1 in a disposable interactive Windows VM. Leave the fixture in front and do not use the mouse while measuring. From the repository root:

    $demo = Start-Process powershell.exe -PassThru -ArgumentList '-NoProfile -File .\tools\windows\examples\win32-list-sort-demo.ps1'
    Start-Sleep -Seconds 4
    .\tools\windows\measure-list-sort-paint.ps1 -ProcessId $demo.Id -ExpectedRows 1000 -UseDisposableDesktop

Use the exact fixture PID. The probe checks that the specified window, header, and sampled region are visible and unobstructed before sending clicks. It does not launch or close the target, scan the registry, save screen captures, or send data. Run with -SelfTest to check percentile math without mouse or screen use.

## Limits

- Requires one directly hosted native SysListView32 in report view. If the foreground focus, header layout, scroll position, or test data changes, discard the run.
- The viewport starts on row one and the first column sorts in both directions. Use distinct first and last labels. The sampled region must contain their different pixels and no transient decoration.
- The timing includes synthetic input, desktop/compositor timing, and the observation cost. It does not isolate the sort algorithm, certify every row's order, measure physical display latency, or prove accessibility. Use separate functional tests for those.
- Compare builds with the same data, viewport, display DPI, guest configuration and machine load. Check the output pass field against the configured threshold; a failed threshold is still a valid measurement.

Validated with 20 alternating clicks against the included 1,000-row demo on an isolated Windows 11 VM, and compiled both scripts using Windows PowerShell 5.1. The observer completed and correctly reported a missed timing target. DPI-unaware fixtures can report 96 logical DPI even when Windows scales their rendered window.
