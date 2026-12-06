# aitools

A local toolbox of scripts, templates, and CI helpers that AI agents (and humans)
use to build, package, and ship PC and Android games — with a focus on Godot 4
workflows, Android NDK/CMake native builds, and asset pipelines.

Clone this repo onto any dev machine and point your agents at it. Every script is
self-contained, idempotent, and safe to re-run.

## Repository layout

```
aitools/
├── README.md                        ← you are here: overview & conventions
├── CONTRIBUTING.md                  ← how to add new tools (branching, style, checks)
├── vendor/                          ← third-party code hosted IN this repo (stb, CPM.cmake) + licenses
├── docs/
│   ├── PREREQUISITES.md             ← everything to install before using the tools
│   ├── AGENT_GUIDE.md               ← how AI agents discover & call the scripts
│   ├── WORKFLOWS.md                 ← end-to-end recipes (bootstrap, release, plugins)
│   ├── RELEASING.md                 ← release checklist (version bump → export → tag)
│   ├── TROUBLESHOOTING.md           ← common failures and exact fixes
│   ├── SECURITY.md                  ← secrets/keystore policy
│   ├── RESOURCES.md                 ← curated list of useful gamedev repos
│   ├── ENGINES.md                   ← Unreal & Unity alongside Godot
│   ├── LOCALIZATION.md              ← locale workflow (JSON/CSV)
│   ├── SAVE-GAMES.md                ← save schema, validate, migrate, backup
│   ├── PUBLISHING.md                ← Steam (steamcmd) & itch.io (butler)
│   ├── PROFILING.md                 ← benchmarks, Tracy, on-device tools
│   └── TESTING.md                   ← gdUnit4 + native tests
├── templates/
│   ├── README.md                    ← template index
│   ├── godot/                       ← Android (dev + CI), Windows, Linux, Web export presets
│   ├── android/                     ← Gradle/manifest/proguard snippets + native plugin notes
│   └── cmake/                       ← CMakeLists for a Godot Android native library
└── tools/
    ├── download-common-tools.ps1    ← winget installs for the usual dependencies (Windows)
    ├── download-common-tools.sh     ← brew/apt equivalent (macOS / Linux)
    ├── asset-pipeline/              ← image / audio / video / spritesheet batch tools
    ├── android-ndk/                 ← NDK, SDK, adb, keystore, CMake, .so strip/inspect/symbolize
    ├── godot/                       ← headless import/validate/lint/export/version-bump
    ├── unreal/                      ← UE5: generate project files, UAT build/cook/package, clean
    ├── unity/                       ← Unity batch-mode builds + editor detection
    ├── windows/                     ← installed-software list, dev mode, UTF-8 console, dotnet scaffold
    ├── python/                      ← venv setup, project scaffold, lint, freeze, run-with-venv
    ├── web/                         ← HTML lint/minify, local static server
    ├── userstyles/                  ← Stylus userstyle scaffold/validate/pack
    ├── portableapps/                ← PortableApps.com Format scaffold/validate/pack
    ├── kotlin/                      ← Kotlin project scaffold, gradle wrapper, kotlinc-run
    ├── cpp/                         ← host CMake configure/build, ctest, clang-format check
    ├── localization/                ← extract tr() strings, check locale key coverage
    ├── save-game/                   ← validate/migrate JSON saves, backup save dirs
    ├── publishing/                  ← Steam (steamcmd VDF) & itch.io (butler) uploads
    ├── profiling/                   ← Godot benchmark runner
    ├── testing/                     ← gdUnit4 headless test runner
    ├── ci/                          ← GitHub Actions workflows + local runners + script lint
    └── utils/                       ← env/PATH/admin/scaffold/backup helpers
```

## Quick start (Windows)

```powershell
# 1. Clone this repo, then install the common dependencies (run as Administrator)
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\download-common-tools.ps1

# 2. Install the Android NDK + SDK packages + debug keystore
pwsh -NoProfile -File .\tools\android-ndk\install-android-ndk.ps1 -SetEnvVar
pwsh -NoProfile -File .\tools\android-ndk\sdkmanager-install.ps1
pwsh -NoProfile -File .\tools\android-ndk\create-debug-keystore.ps1

# 3. In your Godot project: import, validate, then export an Android APK headlessly
.\tools\godot\export-android.ps1 -ProjectDir "C:\src\mygame" -Preset "Android" -Output "build\android\mygame.apk"
```

On macOS / Linux, use the `.sh` twins of each script (same flags, kebab-case).
See [docs/WORKFLOWS.md](docs/WORKFLOWS.md) for full end-to-end recipes.

## Script index

### Installers & utils
| Path | Purpose |
| --- | --- |
| `tools/download-common-tools.ps1` / `.sh` | winget / brew / apt install of the standard game-dev toolchain |
| `tools/utils/set-user-env.ps1` | Persistently set a user environment variable |
| `tools/utils/ensure-on-path.ps1` | Add a directory to the user PATH if missing |
| `tools/utils/run-as-admin.ps1` | Re-run a script elevated (UAC) |
| `tools/utils/new-tool.ps1` | Scaffold a new `verb-noun.ps1` (+ `.sh` twin) in a category |
| `tools/utils/backup-project.sh` | tar.gz a Godot project excluding build artifacts & secrets |

### Asset pipeline
| Path | Purpose |
| --- | --- |
| `tools/asset-pipeline/batch-resize-images.(ps1\|sh)` | Batch-resize/convert images with ImageMagick |
| `tools/asset-pipeline/trim-borders.ps1` | Auto-trim uniform borders from sprites |
| `tools/asset-pipeline/batch-rename.ps1` | Sequential zero-padded renaming (frames → `walk_0001.png`) |
| `tools/asset-pipeline/make-spritesheet.ps1` | Tile frames into a labeled spritesheet |
| `tools/asset-pipeline/optimize-images.ps1` | Re-compress PNG/JPEG/WebP for shipping |
| `tools/asset-pipeline/strip-image-metadata.ps1` | Remove EXIF/GPS metadata |
| `tools/asset-pipeline/check-assets.ps1` | Audit assets (oversized images, audio formats) for CI |
| `tools/asset-pipeline/normalize-audio.(ps1\|sh)` | Two-pass EBU R128 loudness normalization with FFmpeg |
| `tools/asset-pipeline/convert-video.(ps1\|sh)` | Transcode video to MP4 (H.264) or WebM (VP9) |
| `tools/asset-pipeline/extract-frames.sh` | Video → PNG frames for animation sheets |

### Android NDK / SDK / device
| Path | Purpose |
| --- | --- |
| `tools/android-ndk/install-android-ndk.(ps1\|sh)` | Download & unpack a specific NDK into the Android SDK |
| `tools/android-ndk/list-ndk-versions.ps1` | Known NDK revisions ↔ version dirs ↔ Godot compatibility |
| `tools/android-ndk/sdkmanager-install.(ps1\|sh)` | Install platform-tools / platforms / build-tools / cmake / NDK |
| `tools/android-ndk/create-debug-keystore.(ps1\|sh)` | Create `~/.android/debug.keystore` for export signing |
| `tools/android-ndk/configure-cmake-android.(ps1\|sh)` | Configure CMake for Android via `android.toolchain.cmake` |
| `tools/android-ndk/build-cmake-android.(ps1\|sh)` | Build a configured Android CMake project |
| `tools/android-ndk/strip-so.(ps1\|sh)` | Strip release `.so` files with NDK `llvm-strip` |
| `tools/android-ndk/inspect-so.(ps1\|sh)` | List exported symbols / verify JNI `Java_*` exports |
| `tools/android-ndk/symbolize-ndk-crash.(ps1\|sh)` | Symbolize a native crash backtrace with `ndk-stack` |
| `tools/android-ndk/adb-helpers.(ps1\|sh)` | devices / install / logcat / push / pull / screenrecord |
| `tools/android-ndk/list-android-abis.ps1` | ABI cheat sheet + Gradle `abiFilters` snippet |

### Godot
| Path | Purpose |
| --- | --- |
| `tools/godot/export-android.(ps1\|sh)` | Headless Godot 4 import + Android APK export |
| `tools/godot/export-desktop.sh` | Export all non-Android presets (Windows/Linux/Web) |
| `tools/godot/export-all-presets.sh` | Export every preset in `export_presets.cfg` |
| `tools/godot/validate-project.sh` | Headless import + smoke-run to catch script errors |
| `tools/godot/lint-gdscript.sh` | gdlint/gdformat when available, Godot import fallback |
| `tools/godot/bump-version.(ps1\|sh)` | Update `version/name` + `version/code` for a preset |
| `tools/godot/run-godot-ci-locally.sh` | Reproduce the CI export locally |

### CI
| Path | Purpose |
| --- | --- |
| `tools/ci/workflows/godot-android-ci.yml` | Android APK: JDK 17, SDK, Godot headless, validate + export + artifact |
| `tools/ci/workflows/godot-desktop-ci.yml` | Windows + Linux desktop exports on push/PR |
| `tools/ci/workflows/asset-pipeline-ci.yml` | Audit assets on change (`check-assets.ps1 -Strict`) |
| `tools/ci/workflows/lint-scripts.yml` | bash -n + shellcheck + PS parse + YAML parse |
| `tools/ci/check-scripts.sh` | The same checks locally |
| `tools/ci/run-ci-locally.sh` | Run the CI steps on a local machine |

### Unreal / Unity
| Path | Purpose |
| --- | --- |
| `tools/unreal/unreal-generate-project.ps1` | Run UE `GenerateProjectFiles.bat` for a `.uproject` |
| `tools/unreal/unreal-build.ps1` | `RunUAT.bat BuildCookRun` — cook/stage/package for any platform |
| `tools/unreal/unreal-clean.ps1` | Delete Binaries/Intermediate/Saved/DerivedDataCache/Build |
| `tools/unity/unity-find-install.ps1` | Detect installed Unity editors (Hub locations) |
| `tools/unity/unity-build.(ps1\|sh)` | Batch-mode Unity build (`-executeMethod EditorBuild.Build`) |

### Localization
| Path | Purpose |
| --- | --- |
| `tools/localization/extract-strings-godot.sh` | Extract unique `tr("...")` strings from `.gd` files to CSV |
| `tools/localization/check-locale-coverage.ps1` | Compare JSON locale key coverage vs reference locale (`-Strict` for CI) |

### Save games
| Path | Purpose |
| --- | --- |
| `tools/save-game/validate-save.ps1` | Validate a JSON save against the schema (`-Strict`) |
| `tools/save-game/migrate-save.ps1` | Bump `save_version`, fill missing keys from schema defaults (keeps `.bak`) |
| `tools/save-game/backup-saves.sh` | Timestamped backup of a game's save directory |

### Publishing / profiling / testing
| Path | Purpose |
| --- | --- |
| `tools/publishing/steam-upload.ps1` | Generate appbuild VDF + `steamcmd run_appbuild` upload |
| `tools/publishing/itch-upload.sh` | `butler push` to itch.io channels |
| `tools/profiling/profile-godot.sh` | Headless Godot `--benchmark` JSON report |
| `tools/testing/run-gdunit.sh` | Headless gdUnit4 run (falls back to project validation) |

### Windows / Python / Web / userstyles / PortableApps / Kotlin / C++
| Path | Purpose |
| --- | --- |
| `tools/windows/list-installed-software.ps1` | winget + MSI registry software inventory |
| `tools/windows/enable-dev-mode.ps1` | Enable Windows Developer Mode (registry) |
| `tools/windows/set-console-utf8.ps1` | UTF-8 console for the session |
| `tools/windows/dotnet-scaffold.ps1` | `dotnet new` scaffold (console/wpf/winforms/classlib/web) |
| `tools/windows/open-in-vscode.ps1` | Open a directory in VS Code |
| `tools/python/setup-venv.(ps1\|sh)` | Create venv + install requirements.txt |
| `tools/python/new-python-project.sh` | src-layout project scaffold from `templates/python/` |
| `tools/python/lint-python.sh` | ruff (venv) or py_compile fallback, `--strict` for CI |
| `tools/python/freeze-requirements.sh` | `pip freeze` to requirements.txt |
| `tools/python/run-with-venv.sh` | Run a command inside the project venv |
| `tools/web/html-lint.sh` | stdlib HTML parse check |
| `tools/web/serve-dir.sh` | Localhost static server (python http.server) |
| `tools/web/minify-html.py` | Strip comments/blank lines from HTML |
| `tools/userstyles/new-userstyle.sh` | Scaffold a Stylus `.user.css` |
| `tools/userstyles/validate-userstyle.sh` | Meta block + brace-balance check (`--strict`) |
| `tools/userstyles/pack-userstyle.sh` | Zip a userstyle folder for sharing |
| `tools/portableapps/paf-scaffold.sh` | PAF folder skeleton from `templates/portableapps/` |
| `tools/portableapps/paf-validate.ps1` | appinfo.ini required-key validation (`-Strict`) |
| `tools/portableapps/paf-pack.sh` | 7z the PAF (final .paf.exe via PortableApps.com Installer) |
| `tools/kotlin/new-kotlin-project.sh` | Gradle Kotlin DSL scaffold |
| `tools/kotlin/gradle-build.sh` | gradlew task runner (build/test/assembleRelease) |
| `tools/kotlin/kotlinc-run.sh` | Compile+run a single .kt file |
| `tools/cpp/cmake-configure-host.sh` / `cmake-build-host.sh` | Host CMake configure/build (vendored CPM) |
| `tools/cpp/run-ctest.sh` | CTest runner |
| `tools/cpp/clang-format-check.sh` | clang-format `--dry-run --Werror` |

See [docs/RESOURCES.md](docs/RESOURCES.md) for the self-hosting policy:
everything is stored in this repo (`tools/`, `templates/`, `vendor/`); only
large binaries/installer tools that cannot be stored are fetched externally by
the install scripts.

## Conventions

- **Windows-first, cross-platform twins.** PowerShell (`.ps1`) is the primary
  interface; every tool that makes sense on Linux/macOS/CI also has a `.sh` twin
  with the same flags in kebab-case.
- **Discoverable.** Every script supports `--help` (or `Get-Help <script>`) and a
  dry-run mode (`-WhatIf` in PowerShell, `--dry-run` in bash) for anything that
  mutates the system.
- **Idempotent.** Re-running a script never corrupts prior state; installs skip
  what is already present unless `-Force` is passed.
- **Self-hosted.** Everything the repo uses is stored inside the repo — no
  external references except unavoidable binaries (see
  [docs/RESOURCES.md](docs/RESOURCES.md)).
- **No secrets.** Never pass or commit keys, passwords, or tokens — see
  [docs/SECURITY.md](docs/SECURITY.md).
- **Exit codes.** `0` success, `1` runtime failure, `2` usage/argument error.
- **Encoding.** All text files are UTF-8 with LF line endings.
- **Checks.** Run `bash tools/ci/check-scripts.sh` before pushing new scripts.

See [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) for how AI agents should discover
and invoke these scripts, and [docs/PREREQUISITES.md](docs/PREREQUISITES.md) for
the full install list.

## License

MIT — see [LICENSE](LICENSE).
