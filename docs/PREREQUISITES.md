# Prerequisites

What to install on a Windows 11 x64 dev machine before using the tools in this
repo. Some Bash workflows also run on Linux/WSL; check the individual tool.

**Self-hosting note:** everything this repo needs that can be stored in git is
already in the repo (`tools/`, `templates/`, `vendor/`). The only external items
are the large binaries / installer-managed tools listed in
[docs/RESOURCES.md](RESOURCES.md) → "External-only" — the scripts below fetch
those at install time.

The fastest path on Windows is `tools/download-common-tools.ps1` (run as
Administrator); it winget-installs most of the rows below automatically.

## 1. Core (all platforms)

| Tool | Why | Windows (winget id) | macOS / Linux |
| --- | --- | --- | --- |
| Windows 11 x64 + App Installer | `winget` package manager | built in | n/a |
| PowerShell 7 (`pwsh`) | Windows tools and CI runner | `Microsoft.PowerShell` | `brew install powershell` / distro package |
| Git 2.0+ | catalog validation, changelog generation, CI | `Git.Git` | `brew install git` / `apt install git` |
| Python 3.12+ | helper scripts, tooling, repository checks | `Python.Python.3.12` | `brew install python@3.12` / `apt install python3` |
| Node.js LTS | JS-based asset/CI helpers | `OpenJS.NodeJS.LTS` | `brew install node` / `apt install nodejs npm` |
| CMake | native (NDK) builds | `CMake.CMake` | `brew install cmake` / `apt install cmake` |
| LLVM/Clang | symbolizing, alternative toolchains | `LLVM.LLVM` | `brew install llvm` / `apt install llvm clang` |
| 7-Zip | archive handling | `7zip.7zip` | `brew install sevenzip` / `apt install p7zip-full` |

## 2. Game engine — Godot 4

| Tool | Notes |
| --- | --- |
| Godot 4.x editor (or headless binary) | winget `GodotEngine.GodotEngine`. CI downloads the headless Linux binary instead. |
| Export templates matching the editor version | Download `godot_export_templates.tpz` from the same GitHub release and place it in the editor's export-templates dir (Godot finds it automatically on first export, or put it under `%APPDATA%\Godot\export_templates\<version>\` on Windows, `~/.local/share/godot/export_templates/<version>/` on Linux). |

## 3. Android development

| Component | Version / source |
| --- | --- |
| JDK 17 | winget `Oracle.JDK.17` (or any JDK 17; Godot 4 and AGP 8 require it). Set `JAVA_HOME`. |
| Android Studio (or just SDK cmdline-tools) | winget `Google.AndroidStudio`. CI installs only cmdline-tools via `android-actions/setup-android`. |
| Android SDK packages | `platform-tools`, `platforms;android-35`, `build-tools;35.0.0`, `cmake;3.22.1`, `ndk;27.2.12479018` (install via `sdkmanager`, or let `tools/android-ndk/install-android-ndk.ps1` fetch the NDK directly). |
| Android NDK r27c (dir `27.2.12479018`) | Required by Godot 4.4+ export templates. `tools/android-ndk/install-android-ndk.ps1` downloads it from `dl.google.com` and sets `ANDROID_NDK_ROOT`. |
| Godot Android export preset | Copy `templates/godot/export-preset-android.cfg` into your project's `export_presets.cfg`. |
| Debug keystore | `keytool -genkeypair -keystore ~/.android/debug.keystore -storepass android -keypass android -alias androiddebugkey -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 10000` (CI generates this automatically). |

## 4. Asset pipeline (images / audio)

| Tool | winget id | Purpose |
| --- | --- | --- |
| FFmpeg | `Gyan.FFmpeg` | audio normalization, video, spritesheet frames |
| ImageMagick 7 | `ImageMagick.ImageMagick` | resize, strip metadata, montage, optimize (`magick`) |
| Blender (optional) | `BlenderFoundation.Blender` | 3D asset prep |
| Audacity (optional) | `Audacity.Audacity` | manual audio editing |

## 5. CI

- A GitHub repository with Actions enabled (see `tools/ci/workflows/godot-android-ci.yml`).
- Locally: any Linux/macOS machine or WSL with bash, `curl`, `unzip`, and the
  Godot headless binary — `tools/ci/run-ci-locally.sh` ties it together.

## 6. Repository cross-repo suite

The suite runners run `tools/ci/check-prerequisites.py` before any tests. The
checker reports all missing or outdated requirements together and exits before
the suite starts. The required versions are:

| Runner | Required | Optional / fallback |
| --- | --- | --- |
| Linux (`bash tools/ci/run-all-checks.sh`) | Bash 3.2+, Python 3.12+, Git 2.0+, Cargo and rustc (Rust edition 2021; no minimum version is pinned) | g++ 10+ enables native C++20 smoke checks; without it, static validators run |
| Windows (`pwsh -NoProfile -File tools/ci/run-all-checks.ps1`) | PowerShell 7+, Python 3.12+, Git 2.0+, Cargo and rustc (Rust edition 2021; no minimum version is pinned) | None |

Cargo may download the locked BLAKE3 harness dependencies on its first build.
The CI runners use the same preflight and validation scripts.

## Verify your setup

The root `docs/AI-CATALOG.json` lists which starter kits, harnesses, fixtures,
and walkthroughs use each prerequisite. Windows ARM64 is not supported.

```powershell
winget --version
pwsh --version
python --version
node --version
cmake --version
magick --version
ffmpeg -version
java -version
adb version                      # after Android SDK platform-tools
godot --version                  # or godot4 --version
$env:ANDROID_NDK_ROOT            # should point at ...\ndk\27.2.12479018
```

```bash
brew --version || apt-get --version
python3 --version && node --version && cmake --version
magick --version && ffmpeg -version && java -version
adb version
godot --version || godot4 --version
echo "$ANDROID_NDK_ROOT"
```
