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

## Optional phase diagnostics and native reference control

Use only an explicitly owned, disposable Windows 11 x64 desktop. The reference
control contains exactly 1,000 fabricated labels and no application records.
Build from an x64 Visual Studio Developer Command Prompt using an installed
Windows SDK (put build outputs in a disposable scratch directory):

    cl /nologo /std:c++17 /EHsc /W4 /WX /O2 /Fe:control.exe tools\windows\examples\native-list-sort-control.cpp /link /SUBSYSTEM:WINDOWS user32.lib comctl32.lib gdi32.lib shell32.lib

Run its non-GUI self-test first; it returns 0 on success. In Windows PowerShell
5.1, from the repository root, using a new absolute CSV path:

    (Start-Process .\control.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
    $trace = Join-Path $env:TEMP ('native-sort-' + [guid]::NewGuid() + '.csv')
    $fixtureExe = (Resolve-Path .\control.exe).Path
    $fixtureHash = (Get-FileHash -LiteralPath $fixtureExe -Algorithm SHA256).Hash
    $control = Start-Process $fixtureExe -PassThru -ArgumentList ('--use-disposable-desktop --fixture "' + $trace + '"')
    Start-Sleep -Seconds 4
    $report = .\tools\windows\measure-list-sort-paint.ps1 -ProcessId $control.Id -ExpectedRows 1000 -Samples 25 -RegionWidth 480 -RegionHeight 25 -UseDisposableDesktop -PhaseDiagnostics -VerifySyntheticRanks -IdleSamples 100 -ExpectedFixtureExecutable $fixtureExe -ExpectedFixtureSha256 $fixtureHash -ExpectedFixtureStartUtcTicks $control.StartTime.ToUniversalTime().Ticks -ExpectedFixtureSessionId $control.SessionId
    $report | ConvertTo-Json -Depth 5

Ensure the control is actually foreground and the first row is visible. If not,
arrange the disposable desktop before measuring; do not bypass the observer's
foreground guards. Close the owned control normally after measurement to save
its CSV. It uses CREATE_NEW and refuses existing output paths. A failed or
incomplete trace is not evidence. Exit 2 is fixture/setup/write failure; exit 1
is a failed pure self-test. No trace is written by the self-test.

Default observer invocation and result fields are unchanged; opt-in
-PhaseDiagnostics adds raw samples, QPC frequency, per-click phase timestamps,
sampled pixel hashes and capture counts. It also requires a stationary first
row before clicking. Optional -IdleSamples 100 checks stationary capture cost
before the first click. Without -VerifySyntheticRanks the rank fields are zero
and synthetic_ranks_verified is false. With it, the initial and alternating
first/last labels must be precisely "Synthetic sort probe " plus a five-digit
rank; the observer uses bounded 512-byte LVITEMW scratch in the explicit
native x64 target PID (not a managed list). Run only against a fabricated test
fixture you own, never a real application dataset. The caller must pin the
exact executable absolute local path and SHA-256 before launch, then the
returned process start UTC ticks and interactive session ID. The observer
checks all identity pins and hashes the actual executable before input,
retains a read-only file handle denying modification/deletion, retains a
process identity handle, and rechecks HWND ownership/start/session/path before
clicks and every scratch query. Missing/mismatched pins stop before any input
or remote allocation. A failed message may leave
one scratch allocation in the disposable target until it exits; stop the
fixture rather than continue or retry. No target file or registry is touched.

Compare independent samples by run index, verifying expected descending/
ascending ranks, identical QPC frequency in both logs, one row per click, and
monotonic timestamps. Compute milliseconds as (end - start) * 1000 / frequency:

- Observer click_qpc → changed_hash_end_qpc: capture-inclusive observation.
- first_copy_begin_qpc → first_copy_end_qpc: first GDI copy cost.
- Control notify_qpc → sort_end_qpc: native sorting (notification is after input).
- Observer click_qpc → control paint_end_qpc: this fixture's input-to-WM_PAINT
  completion, only when paired raw traces prove the corresponding click/rank.
- Stationary copy_begin_qpc → copy_end_qpc: unrelated capture overhead.

Do not subtract a percentile from another percentile or infer unseen display
presentation from a late screenshot. This fixture's WM_PAINT does not prove
another app painted or that pixels reached a monitor. The observer only
measures capture-inclusive timing; its existing pass flag remains tied to that
threshold, even in phase mode. An application-owned gate requires a separate,
equivalent reviewed app trace. Check independently all samples, retain actual
DPI/viewport and machine conditions, preserve invalid attempts and do not
classify a failed threshold as a passing product.

The synthetic native control and original phase/rank technique were exercised
with 25 real clicks in an isolated native Windows 11 VM. The public safety
guards and CLI adaptation have compile/pure regression coverage; no new
interactive native qualification of this adapted source is claimed. Run
-InteropSelfTest to compile the observer and check the rank parser, exact identity matching and x64
LVITEMW layout without invoking any desktop APIs.
