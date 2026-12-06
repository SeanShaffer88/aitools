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
