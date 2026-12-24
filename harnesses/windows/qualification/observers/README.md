# Optional native observers for Windows qualification

These companions belong alongside the existing Windows qualification lab
(WQLAB), not as another package runner. WQLAB defines/install-upgrade-removal
acceptance dimensions and captures independent reviewed evidence. These
observers provide **one narrow native signal each**, not a product verdict.
The existing project-specific actual lifecycle runner must still prove old/new
identity, exit, install location, registration, launch, state hashes and removal.
Do not replace that runner with synthetic or source-only checks.

## Safety and privacy defaults

Use a dedicated ordinary-user interactive Windows 11 x64 VirtualBox guest with
synthetic data only. Review VM isolation from the host: no NIC, shared folders,
clipboard, drag/drop, USB passthrough or unrelated visible windows. The in-guest
guard checks some of these facts, not all. Do not bypass it or use it for UAC,
real desktop, personal windows or user data. The observers neither install nor
uninstall a product, nor launch an arbitrary target. Only the fixed controls
launch their own synthetic fixture; they never terminate somebody else's PID.

No window titles, command lines, file contents, clipboard, general keyboard input,
process memory or private host paths are collected. The fixed-chord observer
records only a matching native notification for its own registered test chord;
it does not observe unrelated input. Console classification uses
window class and executable basename, which are still metadata. First-render
samples use actual cropped screen pixels: focus/window identity checks reduce
race risk but cannot exclude overlays or every compositor surface. Only a clean
synthetic guest makes that scope acceptable. Retain any raw observations
privately. Public test examples must contain invented values only, not actual
installer logs, screenshots, filenames, or environment identifiers.

The installer console/first-render observers require a newly created, entirely
empty ordinary scratch directory
(including hidden entries), with no reparse ancestors. Output files use create-new
semantics, including contact sheets; unrelated pre-existing entries refuse at
admission. The sole external writer is the authorized test controller creating
the stop marker after readiness. This does not claim protection against a hostile
concurrent process, directory replacement, hardlink races, or malicious changes
to the fixture between checks. Keep the dedicated scratch under exclusive control.

Review and hash every script and exact target separately; read-only media is
recommended. The runtime target proof is path identity with an initial exact
hash, not continuous executable content attestation: rehash the file after
observation and do not replace or mutate the target. Qualification requires a
fresh positive and negative control per environment and exact observer bytes;
report the actual coverage interval and measured gaps. Timeout, caps, missing
or ambiguous evidence are holds, not passes. Never infer universal absence of
console or rendering flashes from one observed interval.

## Static source check

From Windows PowerShell 5.1 in an approved script-execution environment,
run `Test-Source.ps1` in this folder. It parses the four scripts, checks the
minimum guest/privacy markers, exercises the isolated empty-folder admission
function and create-new helper on unique synthetic TEMP entries (including hidden
contact files, a hardlink, and a junction), and compiles the three embedded C# declarations
without invoking any watcher, control, window API or installer. It is a narrow
source/filesystem check, not a security guarantee or native window observation.
If the environment prevents synthetic hardlink/junction creation the test is
blocked, not passed. A script policy
refusal is not a failure of observer logic; use approved source-only compile
workflows, not policy changes.

## Fixed-chord native receipt observer

`Watch-OwnedHotkey.ps1` isolates a single ownership question: did a native
`WM_HOTKEY` message for the **one selected fixed test shortcut** reach the
observer's own message-only window within the bounded interval? It is not a
product test. Use an approved, disposable, ordinary-user Windows 11 x64
VirtualBox guest with only synthetic windows/data, no other test observer or
product instance that might own the shortcut, and independently verified host
isolation. Do not run on a personal desktop. The explicit switch and in-guest
admission do not replace those independent checks.

Before starting, establish the Print Screen setting for the experiment through
ordinary Windows Settings if necessary, then record it separately. The script
checks the selected precondition read-only (`off`, `on`, or `absent`) and
refuses unexpected values/types; it never changes the registry, system settings,
other applications, their hotkeys or the clipboard. If the setting is absent, that
means only that the value is absent, not that an OS feature is off. Do not
modify live host settings for this test. Restore any deliberately changed
synthetic guest settings through the reviewed fixture workflow.

From an approved Windows PowerShell 5.1 guest session (use the reviewed copy;
do not change script execution policy), example invocations:

```powershell
.\Watch-OwnedHotkey.ps1 -ConfirmSyntheticGuest -Chord PrintScreen `
  -ExpectedPrintScreenSetting off -TimeoutSeconds 12
.\Watch-OwnedHotkey.ps1 -ConfirmSyntheticGuest -Chord CtrlShiftF9 `
  -ExpectedPrintScreenSetting off -TimeoutSeconds 12
```

Wait for `READY` on the standard error stream. Press only the selected test
chord once in the synthetic guest. There is no input synthesis or general
keyboard-state query. One registration, own HWND, fixed ID 1, selected chord
with `MOD_NOREPEAT`, timeout 3–30 seconds and maximum 32 inspected own-window
hotkey messages. The receipt records only a matching allowed tuple, counts
mismatched messages bearing the test ID without recording their contents, and
stops on the first match. The `finally` path unregisters and destroys its own
window; immediate Win32 errors are retained for failed registration/release.
The JSON object is written to stdout and exit 0 means registration, matching
receipt and release all succeeded; exit 1 means negative/incomplete evidence or
cleanup failure, including timeout. An admission or compile failure produces
an error before registration, not a passing result.

Illustrative protocol result only (invented values, not native evidence):

```json
{"schema":1,"chord":"PrintScreen","print_screen_setting":"off","duration_seconds":12,"elapsed_ms":850,"registered":true,"register_error":null,"received":true,"received_tuple":"0x002C0000","ignored_own_id_tuple":0,"message_limit_reached":false,"released":true,"release_error":null}
```

For a negative control, run a fresh matching fixture without pressing the key;
expect registration success, `received:false`, `received_tuple:null`, successful
release, exit 1. A separate reviewed fixed-chord holder may intentionally test
registration collision; do not stop another application's registration. Record
actual foreground/background state, OS setting, exact fixture revision and
input method independently before comparison. Windows handles Print Screen as
a special key: some OS reservations can coexist with app registration, and
foreground state may affect delivery. Registration success is not delivery;
no receipt cannot prove whether a key was pressed, nor identify a blocking app.
Guest scancodes, software messages and even a matching tuple do not prove a
physical hardware key; an injected message can match. The observer proves only
its own receipt and cleanup in the observed interval; it does not establish
product routing, capture success, complete screen or physical keyboard behavior.
A timeout or failed release must not be represented as a pass.

For source-only review, run `Test-OwnedHotkeySource.ps1` in an approved Windows
PowerShell 5.1 session. It parses source and compiles declarations, checks the
narrow native API surface, and tests nine invented pure tuple matches without
registering a shortcut, calling a window API, or observing input. This exact
sanitized version still requires independent disposable-guest calibration;
source review is not native qualification.

## Provenance and license

Original Windows test companions authored for a local installer qualification
workflow; no third-party product source, binaries, artwork, or raw evidence is
included. The existing public repository uses the MIT license (2026 ProTechSean),
which this source-only contribution follows. Existing Windows APIs are used
under their normal platform contracts. The sanitized draft removes title
collection, requires matching ordinary-user offline guards on both fixed control
and observer scripts, and requires fresh separate control sessions. It has not
been deployed or published, and native proof for older script revisions must not
be represented as proof of this version. See the parent qualification README for
reviewed artifact and raw-receipt intake conventions.

## Installer console-window observation

The observer is a native-window test companion, not a process-security monitor. Use it only in an authorized, isolated, interactive Windows 11 VirtualBox guest with all guest NICs removed. Do not run it on the host or another person's live desktop. Only synthetic fixtures should be present.

Files:
- Watch-InstallerConsoles.ps1: native WinEvent foreground/show/hide hooks and 15 ms top-level EnumWindows polling. Recognizes classic Windows console, Terminal, pseudoconsole and PowerShell/cmd process-owned windows. Records UTC, elapsed time, event, HWND, PID, image name, class, Win32 visible and DWM cloak states, size and whether window was initially visible. It never reads command lines, file content, process memory, screenshots, keystrokes or clipboard.
- Run-ConsoleObserverControl.ps1: deliberate visible cmd control or CREATE_NO_WINDOW hidden PowerShell control. Only exits the processes it launched and uses the observer's stop marker.

### Start an observer

In a disposable guest, use a fresh scratch dir and start watcher as a separate process from an already-open hidden/test orchestrator. Prefer no pre-existing visible terminal windows; otherwise observer excludes baseline handles and reports their count.

    $scratch=Join-Path $env:TEMP ('ConsoleObserver-'+[Guid]::NewGuid())
    New-Item -ItemType Directory $scratch | Out-Null
    $script='D:\Watch-InstallerConsoles.ps1' # guest read-only fixture media
    $psi=[Diagnostics.ProcessStartInfo]::new(
      "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe",
      ('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -Scratch "{1}" -TimeoutSeconds 300' -f $script,$scratch))
    $psi.UseShellExecute=$false
    $psi.CreateNoWindow=$true
    $watcher=[Diagnostics.Process]::Start($psi)
    $deadline=[DateTime]::UtcNow.AddSeconds(25)
    while(!(Test-Path "$scratch\ready.json") -and [DateTime]::UtcNow -lt $deadline){
      if($watcher.HasExited){throw 'Observer exited before readiness'}
      Start-Sleep -Milliseconds 100
    }
    if(!(Test-Path "$scratch\ready.json")){throw 'Observer failed to become ready'}
    Get-Content "$scratch\ready.json"

Verify two separate positive/negative-control runs first. Start a fresh observer for each, then:

    & 'D:\Run-ConsoleObserverControl.ps1' -Scratch $scratch -Mode Visible
    # or separate observer:
    & 'D:\Run-ConsoleObserverControl.ps1' -Scratch $scratch -Mode Hidden
    $watcher.WaitForExit(10000)
    Get-Content "$scratch\summary.json"

The visible control should produce new_visible >= 1 and a nonbaseline visible ConsoleWindowClass / Terminal window in events.jsonl. The hidden control should produce new_visible = 0. Require ended=stop, hooks=true, callback_failures=0, bounded_out=false in both. A new visible window is required for positive control; do not infer visibility from starting cmd.exe alone (e.g. terminal reuse may mask the fixture). If the control cannot be observed, do not qualify installer visibility.

### Install test

Start a fresh watcher with the above instructions. Run the exact hash-pinned installer and real guest GUI actions while the observer is active, including clean install, upgrade, finish/launch, and registered removal. For a test orchestrator, launch the installer from a separate native window, not a hidden headless-only path. Keep other shell activity and unrelated apps out of the observation window. After test completion:

    New-Item -ItemType File "$scratch\stop" | Out-Null
    if(!$watcher.WaitForExit(10000)){throw 'Observer did not stop'}
    $report=Get-Content "$scratch\summary.json" -Raw | ConvertFrom-Json
    if($report.ended -ne 'stop' -or !$report.hooks -or $report.callback_failures -ne 0 -or $report.bounded_out){throw 'Invalid observer run'}
    if($report.new_visible -ne 0){throw 'Unexpected visible console window'}
    if($report.nonbaseline_show_signals -ne 0){throw 'Review console show events before claiming pass'}
    $report

Confirm actual application lifecycle separately; this monitor cannot prove installation succeeded. Copy only synthetic guest receipt data, preserving full exact installer SHA and observation range. Use guest serial or a verified read-only fixture transport; do not expose existing user windows or titles. If the observer sees a shell, record scope and diagnose; do not silently suppress the failure.

### Evidence limits

A zero count is evidence for this guest/desktop/time interval, not a guarantee that every possible OS shell window will never flash. Event delivery can race destruction, polling has a finite interval, classification covers known native console/Terminal classes/processes, and windows on other desktops (including secure UAC desktop) are outside scope. Baseline visible handles are deliberately excluded, so a reused existing Terminal window/tab may not be detected. A hook show signal without currently visible HWND is ambiguous and requires review. A hidden process can still create descendants; the observer detects qualifying visible windows, not causality. Secure desktop, physical multi-display and accessibility require separate evidence. No network, user-profile, content or input capture is performed.

The source-only test does not exercise hooks or an installer; freshly calibrate these exact sanitized bytes before assigning any observation result.


## First-visible render recorder (Windows native test fixture)

Observe unintended initial UI flashes, such as an embedded installer
briefly rendering the author's Studio before its proper installer view.
This is an installer qualification companion, not desktop monitoring.

**Use only in a disposable interactive Windows 11 VirtualBox guest with NICs,
sharing, clipboard and drag/drop disabled and synthetic data only.** Never
start it on a real user desktop. It refuses non-guest/non-interactive/networked
sessions and mismatched executable hashes.

### Source layout and controls

- Watch-FirstVisibleRender.ps1: native WinEvent show/hide/foreground hooks and
  bounded foreground polling. Compares process image path against the independently
  hash-pinned exact target executable. Captures screen pixels cropped to the target top-level foreground window
  rectangle, not a desktop-wide screenshot; other overlapping pixels may be
  present. Rechecks its
  identity, visibility and foreground ownership after each capture and discards
  samples that raced. Saves changed PNG frames, frame SHA-256, UTC/monotonic
  milliseconds, capture duration, native window metadata and contact sheets.
  Caps output at 160 changed frames or 64 MiB. Does not read process command
  lines, app files, note contents, clipboard or keyboard.
- New-SyntheticRenderFixture.ps1: compile in the disposable guest only.
  An original small Windows Forms control, with flash mode showing a gold
  CONTROL: AUTHORING FLASH frame for 200 ms before blue progress; gated
  mode starts directly at blue progress. Tests detection of short actual
  on-screen first-render changes.

Static AST parsing and embedded C# compilation can be performed without invoking
recorder or fixture code. The exact sanitized controls have not been run in a VM.
Calibrate these same bytes in an isolated guest before assigning native results.

### Example: synthetic control

Create a fresh guest scratch path. Run commands from a hidden test
orchestrator or already-open guest console with unobstructed screen:

    $root=Join-Path $env:TEMP ('FirstRenderControl-'+[guid]::NewGuid())
    New-Item -ItemType Directory $root | Out-Null
    & D:\New-SyntheticRenderFixture.ps1 -Output "$root\Control.exe"
    $digest=(Get-FileHash "$root\Control.exe").Hash
    $scratch=Join-Path $root 'flash'
    New-Item -ItemType Directory $scratch | Out-Null
    $exe="$root\Control.exe"
    $watcherScript='D:\Watch-FirstVisibleRender.ps1'
    $line='-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -Setup "{1}" -Sha256 {2} -Scratch "{3}" -TimeoutSeconds 45 -VisibleSeconds 3' -f $watcherScript,$exe,$digest,$scratch
    $psi=[Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe",$line)
    $psi.UseShellExecute=$false
    $psi.CreateNoWindow=$true
    $psi.RedirectStandardOutput=$true
    $psi.RedirectStandardError=$true
    $observer=[Diagnostics.Process]::Start($psi)
    $out=$observer.StandardOutput.ReadToEndAsync()
    $err=$observer.StandardError.ReadToEndAsync()
    $deadline=[DateTime]::UtcNow.AddSeconds(40)
    while(!(Test-Path "$scratch\ready.json") -and [DateTime]::UtcNow -lt $deadline) {
      if($observer.HasExited){throw 'Observer exited before readiness'}
      Start-Sleep -Milliseconds 50
    }
    if(!(Test-Path "$scratch\ready.json")){throw 'Observer not ready'}
    $control=Start-Process -FilePath $exe -ArgumentList 'flash' -PassThru
    if(!$control.WaitForExit(15000)){throw 'Fixture did not finish'}
    if(!$observer.WaitForExit(15000)){
      New-Item -ItemType File "$scratch\stop" | Out-Null
      if(!$observer.WaitForExit(15000)){throw 'Observer did not stop'}
    }
    Get-Content "$scratch\summary.json"
    Get-ChildItem "$scratch\contact-*.png"

Inspect the first frame and subsequent contact sheets in the guest
(e.g. open the first contact sheet in Paint and capture the synthetic
sheet only through the VM operator). The flash control must show both
gold and blue in sequence; gated control (repeat with fresh scratch
directory and argument gated) must show only blue progress design.
Preserve event/frame hashes and measured sample gaps. If guest is slow,
do not claim a 200 ms flash unless the actual gold frame was captured.
Increasing control duration requires reporting the new sensitivity limit.

### Actual installer test

Use independently hash-verified exact installer path. Start new recorder
and wait for ready.json before normal interactive Setup launch. Keep
installer unobstructed. Do not hide it, start suspended, change process
flags or enable diagnostic modes that affect initial rendering. Recorder
stops three seconds after first visible event/sample; the console visibility
monitor and native install success checks run separately, continuously.

Require valid bounded summary with hooks true, errors 0, exactly one target
process, nonnegative first_visible_ms, positive foreground_samples and
changed_frames, ended visible-interval-complete (or deliberate stop after
target exits). Review first frame and changed-frame sequence visually:
no authoring UI before installer/progress. Use separate fresh and running
compatible upgrade / hidden-tray upgrade checks as applicable. For fast closed
process with no foreground frames report not observed rather than pass.
A cap, timeout without target, ambiguous PID, foreground race, missing
or unreviewed frame sequence is not a no-flash qualification.

For comparable timing record launch UTC/monotonic timestamp before normal
Setup launch, exit and elapsed, first visible event/frame and last sample,
exact Setup/payload SHA, preserved fixture and native lifecycle outcome.
Keep recorder separate from timing-only baselines: screenshot overhead changes
workload, so compare old/new under same recorder mode or with equally timed
recording disabled. Report per-stage log timestamps; don't infer faster
progress from shorter animation.

### Limits

WinEvent callbacks may race window destruction; screenshot polling/PNG encoding
is finite. Summary includes capture durations and max gap among actual target
foreground samples. An occluded, off-screen, cloaked, ambiguous or non-foreground
target is not fully observed; discarded frames cannot certify absence. A flash
shorter than sampling interval may be missed. No secure desktop, GPU compositor
instrumentation, physical display or every future OS configuration is implied.
Guest controls and actual source gating are complementary evidence.
Only sanitized fixture JSON/screenshots may be exported, no user desktop/data.
