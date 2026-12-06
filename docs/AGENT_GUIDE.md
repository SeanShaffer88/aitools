# Agent Guide — how AI agents should use this repo

This repo is a **toolbox**, not a library. Agents are expected to discover a
script, read its help, run it in dry-run mode first when it mutates anything,
then run it for real. Follow the rules below so agents stay predictable.

## 1. Discovering tools

1. Start at the repo root `README.md` — the "Script index" table lists every
   tool and what it does.
2. Browse the tree under `tools/<category>/`. Categories:
   `asset-pipeline/`, `android-ndk/`, `godot/`, `unreal/`, `unity/`,
   `localization/`, `save-game/`, `publishing/`, `profiling/`, `testing/`,
   `windows/`, `python/`, `web/`, `userstyles/`, `portableapps/`, `kotlin/`,
   `cpp/`, `ci/`, `utils/`, plus the top-level `download-common-tools.*`
   installers. Third-party code hosted in-repo lives in `vendor/`; the
   machine-readable tool index is `tools/manifest.json` (regenerate:
   `python3 tools/utils/generate-manifest.py`). Note: aitools is the toolbox
   of actual files — reference/info content belongs to the DevTools repo, so
   don't copy it here.
3. Naming convention: `verb-noun.ps1` / `verb-noun.sh`. The `.ps1` is the
   Windows/primary version; the `.sh` is the macOS/Linux/CI twin with the same
   flags in kebab-case.
4. Templates live in `templates/` — copy them into a project, don't edit them
   in place.
5. **Self-hosted rule:** everything this repo uses is stored in the repo
   (`tools/`, `templates/`, `vendor/`). Never add external links to docs or
   scripts — vendor storable content under `vendor/` instead. The only permitted
   external items are large binaries/installer tools listed in
   `docs/RESOURCES.md` → "External-only", fetched by the install scripts.

## 2. Reading a script's interface before calling it

Never guess parameters. Do one of:

```powershell
Get-Help .\tools\godot\export-android.ps1 -Full          # PowerShell
pwsh -NoProfile -File .\tools\godot\export-android.ps1 -WhatIf   # dry run
```

```bash
bash tools/godot/export-android.sh --help               # bash
bash tools/godot/export-android.sh --dry-run ...        # dry run
```

Every script documents its parameters via PowerShell parameter help or a
`--help` usage text. Mutating scripts support `-WhatIf` (ps1) / `--dry-run` (sh).

## 3. Calling scripts

PowerShell (Windows agents):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\android-ndk\install-android-ndk.ps1 `
    -NdkRevision r27c -InstallRoot "$env:LOCALAPPDATA\Android\Sdk\ndk"

pwsh -NoProfile -File .\tools\godot\export-android.ps1 `
    -ProjectDir "C:\src\mygame" -Preset "Android" -Output "build/android/game.apk"
```

Bash (Linux/macOS/CI agents):

```bash
bash tools/download-common-tools.sh
bash tools/android-ndk/install-android-ndk.sh --revision r27c
bash tools/android-ndk/configure-cmake-android.sh --project native/ --abi arm64-v8a
bash tools/godot/export-android.sh --project . --preset Android --output build/android/game.apk
bash tools/asset-pipeline/batch-resize-images.sh --path assets/raw --width 512 --keep-aspect
```

Rules of engagement:

- **Prefer dry-run first** for anything that downloads, installs, writes outside
  the project, or deletes files.
- **Check the exit code.** `0` = success, `1` = runtime failure (read stderr),
  `2` = bad arguments. Never ignore a non-zero exit.
- **Pass paths explicitly.** Don't rely on the agent's CWD; use absolute paths
  for `-ProjectDir` / `--project` / `-Path`.
- **Chain logically:** prerequisites → NDK/CMake → asset pipeline → Godot
  validate → Godot export → (optionally) CI.

## 4. Conventions agents must preserve when adding tools

- One tool per file, named `verb-noun.ps1` (+ `.sh` twin when cross-platform).
- PowerShell: `param()` block with `[Parameter(Mandatory)]` and help messages,
  `[CmdletBinding(SupportsShouldProcess)]`, `$ErrorActionPreference = 'Stop'`,
  PascalCase parameters. Bash: kebab-case flags parsed in a `while [[ $# -gt 0 ]]`
  loop, `set -euo pipefail`, a `usage()` function.
- No secrets in scripts, logs, or commits. Read credentials from env vars.
- Idempotent: skip work that is already done; `-Force` / `--force` to redo.
- UTF-8, LF line endings, no trailing whitespace.
- Update the `README.md` script index when adding a tool.
- Prefer existing dependencies (PowerShell, bash, winget, magick, ffmpeg,
  cmake, godot) over new ones.

## 5. Typical workflows

**Bootstrap a new Windows dev machine**

```powershell
.\tools\download-common-tools.ps1                 # admin, once
.\tools\android-ndk\install-android-ndk.ps1      # sets ANDROID_NDK_ROOT
# open a NEW terminal so PATH/env changes apply, then verify per PREREQUISITES.md
```

**Prepare assets for a Godot project**

```powershell
.\tools\asset-pipeline\batch-resize-images.ps1 -Path "C:\src\game\assets\raw" -Width 1024 -KeepAspect -OutDir "C:\src\game\assets\icons"
.\tools\asset-pipeline\normalize-audio.ps1 -Path "C:\src\game\assets\audio" -Format ogg
.\tools\asset-pipeline\strip-image-metadata.ps1 -Path "C:\src\game\assets" -InPlace
.\tools\asset-pipeline\make-spritesheet.ps1 -Path "C:\src\game\assets\anim" -Columns 8 -TileSize 64 -Output "C:\src\game\assets\sheet.png"
```

**Build a native Android library for a Godot plugin**

```powershell
.\tools\android-ndk\configure-cmake-android.ps1 -ProjectDir "C:\src\game\android\native" -Abi arm64-v8a
.\tools\android-ndk\build-cmake-android.ps1 -BuildDir "C:\src\game\android\native\build-android"
# on crash: capture logcat, then
.\tools\android-ndk\symbolize-ndk-crash.ps1 -LogFile crash.log -SoDir "C:\src\game\android\native\build-android\outputs"
```

**Ship a Godot Android build**

```bash
bash tools/godot/validate-project.sh --project .
bash tools/godot/export-android.sh --project . --preset Android --output build/android/game.apk
# CI equivalent: tools/ci/workflows/godot-android-ci.yml, locally via tools/ci/run-ci-locally.sh
```
