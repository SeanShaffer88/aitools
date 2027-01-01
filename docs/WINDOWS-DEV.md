# Windows development — Windows 11 x64

Windows app/tool targets in this repository are x64 only. The repo supports 12
language starters (`templates/windows-langs/`), 4 GUI frameworks, 4 installer
pipelines, background/service patterns, and CLI/TUI kits. No Windows ARM64
build targets are supported.

- **Language kits:** C, C++, C#, F#, Go, Java, Kotlin, PowerShell, Python, Rust,
  TypeScript, Zig.
- **GUI:** WinUI 3, Avalonia, Tauri v2, WPF in `templates/windows-gui/`.
- **Installers:** MSIX, WiX v4 MSI, NSIS, Inno Setup in `templates/windows-installers/`.
- **Background work:** .NET Windows Service, Rust tray starter, Task Scheduler in `templates/windows-services/`.
- **Tools:** `tools/windows/`; find exact commands in `tools/manifest.json`.
- **Cross-volume file tests:** [NTFS fixture helper](NTFS-CROSS-VOLUME-FIXTURE.md).
- **Harnesses:** `harnesses/windows/validate_win_kits.py`, `validate_win_gui.py`, `validate_win_installers.py`.
- **Offline UI Automation observation reduction:** [UIA observation reducer](../harnesses/windows/uia-observation-reducer/README.md) compares pinned, already collected observations with a reviewed plan; it does not invoke a provider or establish native qualification.
- **Synthetic MP4 encoder negotiation:** [MediaStreamSource encoder probe](../harnesses/windows/media-stream-source-encoder-probe/README.md) compares requested hardware/software modes using deterministic BGRA8 buffers, with independent decoding. It does not capture a desktop or qualify a real recorder.

Scaffold a GUI app with `tools/windows/new-win-gui.ps1 -Framework <winui3|avalonia|tauri|wpf> -Dir <path>`.
Scaffold an installer with `tools/windows/new-win-installer.ps1 -Kind <msix|wix4|nsis|inno> -Dir <path>`.
Read `Get-Help` first. Use `-WhatIf` before writes where supported.

Run Windows checks with `pwsh -NoProfile -File tools/ci/run-all-checks.ps1`.
For prerequisites and external SDKs, see `docs/PREREQUISITES.md`.

### FreezeLab: synthetic UI freeze check

Run from the repository root on Windows 11 x64 with Python 3:

```powershell
python harnesses/windows/freezelab.py
python harnesses/windows/freezelab.py --mode blocking
```

Expect exit 0 for the first command and exit 1 for the blocking control.
The JSON report gives monotonic milliseconds from fixture start, including when
the worker queued the request and when the UI handled it. Use
`--max-dispatch-ms` (1 to 600; default 300) to set the deadline from fixture start.

The fixture uses a real, windowless Win32 message loop. A worker queues a view
switch and cancellation after about 100 ms. In responsive mode, the UI handles
both and discards a late preview result at about 750 ms. In blocking mode the
message loop cannot handle the request until the synthetic work ends. A 20-second
subprocess timeout stops a hung fixture. The harness does not show a window,
send keyboard or mouse input, or open user files.

This checks message dispatch and stale-result rejection **in the fixture only**.
It does not prove visual responsiveness or cancellation of actual background
work. It does not replace an app-specific test with real preview, input,
rendering, or disk activity.

### Synthetic app-data fixture

From the repository root, run:

```powershell
python harnesses/windows/app_data_fixture.py --require-windows-lock
python harnesses/windows/app_data_fixture.py --scenario changed-canary
python harnesses/windows/app_data_fixture.py --scenario missing-canary
```

Expect exit 0 for the first command on Windows, and exit 1 for both negative
controls. The harness uses Python 3.10 or later and no external tools. It makes
a new temporary directory (never an existing profile) with a Unicode path,
version 1 settings, a canary document and a file to lock. It simulates a settings
upgrade. The JSON contains relative paths, byte counts and SHA-256 hashes before
and after. It does not include file contents or the temporary directory path.

On Windows, the fixture opens the lock file exclusively, checks that a second
open fails with sharing violation 32, closes the first handle, and checks that
the file can reopen with the expected bytes. It does not wait or start another
process. On other platforms, the lock is marked `not-run`; use
`--require-windows-lock` to make this an error.

To use the fixture in your own isolated Python test, import
`seeded_fixture` from `harnesses/windows/app_data_fixture.py`. The context
manager seeds the tree before returning. Use its `path(relative)` and
`snapshot()` methods before and after your synchronous test. Do not attach a
live app or run concurrent, untrusted writers against the tree. The snapshot
rejects links, junctions, hard links and special files, and has limits on file
size, total bytes, entry count and depth. Cleanup removes the three seed files
and their directories only. Remove any files your test adds before leaving the
context. The fixture does not change environment variables or access your
actual application data, registry, permissions or installed applications.

A pass verifies the synthetic case only. It does not replace a live app,
installer, permissions, recovery or migration check.

See also [CtxDrop CLI and MCP plan proof](CTXDROP-MCP-PLAN-PROOF.md) for exact-bundle preview and synthetic conversion checks.

## Native Win32 smoke tests on an off-screen desktop

For a separate, explicitly authorized short hardware-GPU fixture, use the
[bounded offscreen D3D11 workload](../harnesses/windows/d3d11-bounded-fixture/README.md).
Its default plan never launches the workload; the standalone opt-in check
verifies fixture completion only, not GPU counters or product behavior.


Run the [off-screen Win32 harness](../harnesses/windows/offscreen_win32.py) with
64-bit Python 3.11 or newer on Windows 11 x64. It creates a private desktop for
known test children without switching the user's visible desktop or using
global input. The self-test launches two
[synthetic dialog fixtures](../harnesses/windows/offscreen_win32_fixture.py),
closes one, stops the other, and verifies that the runner returned to its
original desktop.

    python harnesses/windows/offscreen_win32.py --self-test

For a project-specific smoke test, import the helper from the harness
directory and pass the exact absolute path of a **trusted test build**,
synthetic arguments, and an explicit scratch working directory:

    from offscreen_win32 import TestDesktop

    with TestDesktop() as desktop:
        child = desktop.start(test_exe, synthetic_document, cwd=scratch)
        desktop.window(child, "MyAppWindowClass")
        desktop.message(child, "MyAppWindowClass", 0x0010)  # WM_CLOSE
        assert desktop.wait(child) == 0

Use the helper from a fresh Python process or a thread with no windows or
hooks. Find windows only through the owned test process. In tests that need
state recovery, isolate the app's settings, Recent Documents, and output
paths separately and use only synthetic inputs.

This proves that owned Win32 processes and top-level windows can be exercised
without taking desktop focus. It does not isolate files, registry, network,
clipboard, or child services. It does not prove DPI, focus across desktop
applications, assistive technology, Explorer integration, visual layout, or
power-loss behavior. Do not substitute it for those release checks.

## Split launch, owner and receipt control

Use the [fixed synthetic split-launch harness](../harnesses/windows/qualification/split-launch/README.md)
for a bounded example of binding the actual returned child handle, checking
its own invisible window and confirming an exact create-new receipt. It does
not qualify real application restart or replace the native qualification lab.
