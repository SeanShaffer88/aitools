# Templates

Copy these into the target project; do not edit them in place. Paths use `~`
for the user home directory where relevant. The generated `docs/AI-CATALOG.json`
lists every resource path under `templates/`.

| Template | Use it for |
| --- | --- |
| [Local development starters](local-dev-starters/README.md) | Local browser, Godot, mock service, and Blender checks with synthetic data |
| `godot/export-preset-android.cfg` | Android APK/AAB export (Godot 4.3+) |
| `godot/export-preset-android-ci.cfg` | Same preset with CI-friendly debug signing |
| `godot/export-preset-windows.cfg` | Windows PC export |
| `godot/export-preset-linux.cfg` | Linux PC export |
| `godot/export-preset-web.cfg` | Web (HTML5) export |
| `android/build.gradle.snippet` | Custom Gradle config merged into the Godot Android build (`android/build/build.gradle`) |
| `android/settings.gradle.snippet` | Gradle settings for custom builds |
| `android/AndroidManifest.snippet.xml` | Manifest entries merged via `android/build/src/main/AndroidManifest.xml` |
| `android/proguard-rules.pro` | R8/ProGuard keep rules for release builds |
| `cmake/CMakeLists.android.txt` | CMake project for a native library consumed by a Godot Android plugin |
| `localization/en.example.json` | Reference-locale JSON (ICU plural example included) |
| `localization/locales.example.csv` | Godot StringTable-style CSV locale sheet |
| `save/save-schema.example.json` | Save schema used by `tools/save-game/validate-save.ps1` and `migrate-save.ps1` |
| `portableapps/appinfo.ini` | PortableApps.com Format manifest skeleton |
| `portableapps/installer.ini` | PortableApps.com Installer config skeleton |
| `web/index.html` | Minimal static HTML page |
| `userstyle/style.user.css` | Stylus userstyle scaffold (==UserStyle== meta block) |
| `python/pyproject.toml` | src-layout Python project (setuptools + ruff config) |
| `kotlin/build.gradle.kts` / `settings.gradle.kts` | Gradle Kotlin DSL project files |
| `cpp/CMakeLists.host.txt` | Host CMake project wired to the vendored libs in `vendor/` |
| `ci/rust-ci.yml` / `ci/rust-release.yml` | Rust CI + release workflow templates (copied from forgeStat, MIT) |
| `prompts/rust-file-split-policy.md` | Recreated policy for splitting large Rust files (original) |
| `prompts/dotfiles-coach-prompt.md` | Recreated privacy-first shell-history coaching prompt (original) |
| `prompts/staged-windows-release-proof.md` | Record proof for the exact staged Windows Setup |
| `prompts/smallest-complete-change/SKILL.md` | Reuse existing behavior and keep required checks |
| `prompts/toolbox-project-checks/SKILL.md` | Plan and verify project checks without publishing |

After copying a preset into `export_presets.cfg`, renumber the `[preset.N]`
sections so they stay sequential.

## Expanded Domain Templates

| Template | Use it for |
| --- | --- |
| `wow/minimal-addon/`, `wow/modular-addon/`, `wow/frame-ui-addon/`, `wow/slash-savedvars-addon/`, `wow/ci/wow-addon-ci.yml` | World of Warcraft Retail & Classic addon starters + CI |
| `windows-langs/<lang>-win11-x64/` | 12 Windows 11 x64-only language starters (`csharp`, `fsharp`, `rust`, `go`, `cpp`, `c`, `python`, `typescript`, `java`, `kotlin`, `zig`, `powershell`) |
| `godot/starter-2d-game/`, `godot/starter-3d-mobile/`, `godot/gdextension-cpp/`, `godot/android-plugin-kotlin/`, `godot/shaders/` | Godot 4 projects, GDExtension C++, Android Kotlin+C++ plugin, and 2D shaders |
| `android-kotlin-cpp/` | Standalone Android Kotlin + C++20 JNI starter app |
| `portableapps/full-paf-skeleton/`, `portableapps/launcher-ini/`, `portableapps/nsis-launcher/` | PortableApps.com Format 3.8 full package skeleton, PAL Launcher INI, and x64 NSIS wrapper |
| `windows-gui/winui3-win11-x64/`, `avalonia-win11-x64/`, `tauri-win11-x64/`, `wpf-win11-x64/` | Windows 11 x64 desktop GUI starters (WinUI 3, Avalonia 11, Tauri v2, WPF Fluent; zero ARM64) |
| `windows-installers/msix-win11-x64/`, `wix4-win11-x64/`, `nsis-win11-x64/`, `inno-win11-x64/` | Windows 11 x64 installer pipelines (MSIX, WiX v4 MSI, NSIS 3, Inno Setup 6; zero ARM64) |
| `ci/release-win11-x64.yml`, `release-godot4-win-android.yml`, `release-wow-addon.yml`, `release-paf-win11-x64.yml` | GitHub Actions release workflows for Windows 11 x64, Godot 4, WoW addons, and PortableApps |
| `web/static-html-css-js/`, `vite-ts-tailwind/`, `express-ts-api/`, `fastapi-python/` | Web frontend & backend API starter kits |
| `web/docker/` + `Dockerfile`s | Multi-stage `linux/amd64` Dockerfiles & Compose stack (Express, FastAPI, Postgres, Redis) |
| `godot/shaders/` (9 shaders) | 2D & 3D Godot 4 shaders (outline, flash, dissolve, water, CRT, shockwave, cel-toon, hologram, foliage wind) |
| `android-kotlin-cpp/game-audio-physics/` | C++20 2D rigid-body physics + stereo PCM audio mixer with Kotlin JNI bridge |
| `wow/minimap-ldb-addon/`, `wow/ace3-style-modular-addon/` | WoW LibDBIcon minimap button (with standalone fallback) and Ace3-style modular addon with Settings panel |
| `windows-services/dotnet-windows-service-x64/`, `rust-win-tray-x64/`, `win-scheduled-task-x64/` | Windows 11 x64 background services, Rust system tray daemon, and Task Scheduler XML (zero ARM64) |
| `database/sqlite-python/`, `sqlite-cpp/`, `sqlite-rust/`, `sqlite-kotlin-android/` | Embedded SQLite WAL-mode + migration kits across Python, C++20, Rust, and Android Kotlin |
| `cli-tui/powershell-module-x64/`, `rust-ratatui-x64/`, `go-bubbletea-x64/`, `python-cli-tui/`, `csharp-spectre-cli-x64/` | Windows 11 x64 PowerShell 7 module + Pester 5 and Rust/Go/Python/C# CLI & TUI starters (zero ARM64) |
| `userstyle/dark-minimal.user.css`, `compact-dashboard.user.css` | Stylus UserCSS starter templates validated by `validate_userstyle.py` |
| `kotlin/game-utils/` | Original zero-dep Kotlin game utilities (`FixedTimestepLoop`, `ObjectPool`, `EventBus`) |
