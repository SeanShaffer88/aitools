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
- **Harnesses:** `harnesses/windows/validate_win_kits.py`, `validate_win_gui.py`, `validate_win_installers.py`.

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
