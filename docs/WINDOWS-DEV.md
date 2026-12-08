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
