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
├── docs/
│   ├── PREREQUISITES.md             ← everything to install before using the tools
│   └── AGENT_GUIDE.md               ← how AI agents discover & call the scripts
├── templates/
│   ├── godot/
│   │   └── export-preset-android.cfg   ← Godot 4 Android export preset snippet
│   └── android/
│       └── native-plugin-notes.md      ← Android native plugin / JNI notes
└── tools/
    ├── download-common-tools.ps1    ← winget installs for the usual dependencies (Windows)
    ├── download-common-tools.sh     ← brew/apt equivalent (macOS / Linux)
    ├── asset-pipeline/              ← image / audio / spritesheet batch tools
    ├── android-ndk/                 ← NDK install, CMake configure/build, crash symbolizing
    ├── godot/                       ← headless import/validate/export scripts
    ├── ci/                          ← GitHub Actions workflow + local CI runner
    └── utils/                       ← env var / PATH helpers
```

## Quick start (Windows)

```powershell
# 1. Clone this repo, then install the common dependencies (run as Administrator)
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\download-common-tools.ps1

# 2. Install the Android NDK used by Godot 4 export templates
pwsh -NoProfile -File .\tools\android-ndk\install-android-ndk.ps1

# 3. In your Godot project: import, validate, then export an Android APK headlessly
.\tools\godot\export-android.ps1 -ProjectDir "C:\src\mygame" -Preset "Android" -Output "build\android\mygame.apk"
```

On macOS / Linux, use the `.sh` twins of each script (same flags, kebab-case).

## Script index

| Path | Purpose |
| --- | --- |
| `tools/download-common-tools.ps1` | winget install of Git, Python, Node, Rust, CMake, LLVM, JDK 17, FFmpeg, ImageMagick, Godot, Android Studio, Blender, Audacity |
| `tools/download-common-tools.sh` | Same idea via Homebrew (macOS) or apt (Debian/Ubuntu) |
| `tools/asset-pipeline/batch-resize-images.(ps1\|sh)` | Batch-resize/convert images with ImageMagick |
| `tools/asset-pipeline/normalize-audio.(ps1\|sh)` | Two-pass EBU R128 loudness normalization with FFmpeg |
| `tools/asset-pipeline/strip-image-metadata.ps1` | Remove EXIF/GPS metadata from images |
| `tools/asset-pipeline/make-spritesheet.ps1` | Tile frames into a labeled spritesheet |
| `tools/asset-pipeline/optimize-images.ps1` | Re-compress PNG/JPEG/WebP for shipping |
| `tools/android-ndk/install-android-ndk.(ps1\|sh)` | Download & unpack a specific NDK into the Android SDK |
| `tools/android-ndk/configure-cmake-android.(ps1\|sh)` | Configure a CMake project for Android via `android.toolchain.cmake` |
| `tools/android-ndk/build-cmake-android.(ps1\|sh)` | Build a configured Android CMake project |
| `tools/android-ndk/symbolize-ndk-crash.(ps1\|sh)` | Symbolize a native crash backtrace with `ndk-stack` |
| `tools/android-ndk/list-android-abis.ps1` | ABI cheat sheet + Gradle `abiFilters` snippet |
| `tools/godot/export-android.(ps1\|sh)` | Headless Godot 4 import + Android APK export |
| `tools/godot/export-all-presets.sh` | Export every preset in `export_presets.cfg` |
| `tools/godot/validate-project.sh` | Headless project import/smoke-run to catch script errors |
| `tools/godot/run-godot-ci-locally.sh` | Reproduce the CI export locally |
| `tools/ci/workflows/godot-android-ci.yml` | GitHub Actions: build & export the Android APK on every push |
| `tools/ci/run-ci-locally.sh` | Run the same CI steps on a local machine |
| `tools/utils/set-user-env.ps1` | Persistently set a user environment variable |
| `tools/utils/ensure-on-path.ps1` | Add a directory to the user PATH if missing |

## Conventions

- **Windows-first, cross-platform twins.** PowerShell (`.ps1`) is the primary
  interface; every tool that makes sense on Linux/macOS/CI also has a `.sh` twin
  with the same flags in kebab-case.
- **Discoverable.** Every script supports `--help` (or `Get-Help <script>`) and a
  dry-run mode (`-WhatIf` in PowerShell, `--dry-run` in bash) for anything that
  mutates the system.
- **Idempotent.** Re-running a script never corrupts prior state; installs skip
  what is already present unless `-Force` is passed.
- **No secrets.** Never pass or commit keys, passwords, or tokens. Keystore
  passwords belong in environment variables or a local untracked file.
- **Exit codes.** `0` success, `1` runtime failure, `2` usage/argument error.
- **Encoding.** All text files are UTF-8 with LF line endings.

See [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) for how AI agents should discover
and invoke these scripts, and [docs/PREREQUISITES.md](docs/PREREQUISITES.md) for
the full install list.

## License

MIT — see [LICENSE](LICENSE).
