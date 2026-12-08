# Windows software development

Helpers for day-to-day Windows dev work. All PowerShell, run with `pwsh -NoProfile -File`.

| Task | Tool |
| --- | --- |
| List installed software (winget + MSI registry) | `tools/windows/list-installed-software.ps1` |
| Enable Developer Mode (symlinks without admin) | `tools/windows/enable-dev-mode.ps1` |
| Force UTF-8 console output for scripts/tools | `tools/windows/set-console-utf8.ps1` |
| Scaffold a .NET console/WPF project | `tools/windows/dotnet-scaffold.ps1` |
| Open the repo in VS Code | `tools/windows/open-in-vscode.ps1` |

Notes:

- Developer Mode is a per-user registry setting (`AllowDevelopmentWithoutDevLicense`);
  the script sets it and reports whether a reboot/logon is needed.
- .NET SDK is installed by `tools/download-common-tools.ps1`? No — install
  `Microsoft.DotNet.SDK.8` via winget if you need `dotnet` (external-only
  installer package, see `docs/RESOURCES.md`).

## Windows 11 x64 Multi-Language Packs (12 Languages, Zero ARM64)

All templates in `templates/windows-langs/` target **Windows 11 x64** exclusively (no ARM64 targets):
`csharp`, `fsharp`, `rust`, `go`, `cpp`, `c`, `python`, `typescript`, `java`, `kotlin`, `zig`, `powershell`.

- **Tools (`tools/windows/`):** `new-win-project.(ps1|sh)`, `build-win-x64.(ps1|sh)`, `test-win-x64.(ps1|sh)`, `package-win-x64.(ps1|sh)`, `check-win-toolchain.(ps1|sh)`, `audit-no-arm64.(ps1|sh)`
- **Harnesses (`harnesses/windows/`):** `validate_win_kits.py`, `cli_contract_harness.py`
- **Fixtures (`fixtures/windows/`):** Win11 PerMonitorV2 DPI/UTF-8 manifest, WiX v4 x64 MSI `.wxs`, WinGet x64 manifest, CLI contract JSON, 12-language toolchain matrix
- **Walkthroughs (`tutorials/windows/`):** `01-win11-x64-cli-contract`, `02-cross-language-x64-packaging`
- **Vendored libs (`vendor/windows/`):** `doctest` (MIT), `cxxopts` (MIT), `utest` (Unlicense), `ordered-map` (MIT)

## Windows 11 x64 GUI Frameworks (WinUI 3, Avalonia, Tauri v2, WPF)

- **Templates (`templates/windows-gui/`):** `winui3-win11-x64/`, `avalonia-win11-x64/`, `tauri-win11-x64/`, `wpf-win11-x64/` (all strictly x64, zero ARM64)
- **Tools (`tools/windows/`):** `new-win-gui.(ps1|sh)`, `validate-win-gui.(ps1|sh)`
- **Harness & Fixture:** `harnesses/windows/validate_win_gui.py`, `fixtures/windows/gui-frameworks-matrix.json`
- **Additional MIT Vendored Libraries (`vendor/windows/`):** `tomlplusplus`, `magic_enum`, `cpp-httplib`, `argparse`, `cjson`, `logc`

## Windows 11 x64 Installer Pipelines (MSIX, WiX v4, NSIS, Inno Setup)

- **Templates (`templates/windows-installers/`):** `msix-win11-x64/`, `wix4-win11-x64/`, `nsis-win11-x64/`, `inno-win11-x64/` (all strictly x64, zero ARM64)
- **Tools (`tools/windows/`):** `new-win-installer.(ps1|sh)`, `validate-win-installers.(ps1|sh)`
- **Harness & Fixture:** `harnesses/windows/validate_win_installers.py`, `fixtures/windows/installer-pipelines-matrix.json`
