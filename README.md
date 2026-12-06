# aitools

Local toolbox of scripts, templates, vendored libraries, and adopted tool
suites for AI agents and developers: Windows software, Android game dev,
Godot 4, Unreal, Unity, Kotlin/C++, Python, HTML/userstyles, PortableApps.

**Self-hosted:** everything is stored in this repo. Only large binaries that
cannot be stored are fetched externally by the install scripts — see
[docs/RESOURCES.md](docs/RESOURCES.md).

## For AI agents (read first)

1. [AGENTS.md](AGENTS.md) — entry point and rules
2. [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) — discovery & invocation rules
3. [tools/manifest.json](tools/manifest.json) — machine-readable index of all 95 tools (path, kind, dry-run support)
4. Then run tools: `pwsh -NoProfile -File tools/<path>.ps1` or `bash tools/<path>.sh` — always `--help` / `-WhatIf` / `--dry-run` first, check exit codes (0/1/2)

## Map

| Path | Contents |
| --- | --- |
| `AGENTS.md` | AI entry point |
| `tools/manifest.json` | generated index of every tool (`python3 tools/utils/generate-manifest.py`) |
| `tools/<category>/` | 19 categories, 95 scripts: `asset-pipeline`, `android-ndk`, `godot`, `unreal`, `unity`, `windows`, `python`, `web`, `userstyles`, `portableapps`, `kotlin`, `cpp`, `localization`, `save-game`, `publishing`, `profiling`, `testing`, `ci`, `utils` |
| `tools/download-common-tools.(ps1\|sh)` | installers (winget / brew / apt) |
| `tools/ci/workflows/` | 6 GitHub Actions workflows |
| `templates/` | copy-into-project snippets (see `templates/README.md`) |
| `vendor/` | third-party code hosted in-repo + licenses (see `vendor/README.md`) |
| `adopted/` | content copied from the owner's DevTools/AppWrap repos (see `adopted/NOTICE.md`) |
| `docs/` | 18 guides: PREREQUISITES, AGENT_GUIDE, WORKFLOWS, RELEASING, TROUBLESHOOTING, SECURITY, RESOURCES, ENGINES, LOCALIZATION, SAVE-GAMES, PUBLISHING, PROFILING, TESTING, WINDOWS-DEV, PYTHON, WEB-USERSTYLES, PORTABLEAPPS, KOTLIN-CPP |

## Quick start (Windows, human or agent)

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\tools\download-common-tools.ps1   # admin, once
pwsh -NoProfile -File .\tools\android-ndk\install-android-ndk.ps1 -SetEnvVar
.\tools\godot\export-android.ps1 -ProjectDir "C:\src\mygame" -Preset "Android" -Output "build\android\game.apk"
```

## Conventions

- `.ps1` primary (Windows), `.sh` twin with kebab-case flags for Linux/macOS/CI
- `verb-noun` file names; one tool per file; idempotent; `-Force`/`--force` to redo
- every tool: `--help` / `Get-Help`, dry-run (`-WhatIf` / `--dry-run`) before mutating
- exit codes: `0` ok, `1` runtime failure, `2` usage error
- no secrets in scripts/commits (`docs/SECURITY.md`); UTF-8 + LF; no inline code comments
- validate before pushing: `bash tools/ci/check-scripts.sh`
- add tools with `tools/utils/new-tool.ps1`, then update this README + regenerate `tools/manifest.json`

## Tool index by category

<details><summary>Full index (95 tools — prefer tools/manifest.json for machine use)</summary>

| Category | Tools |
| --- | --- |
| installers/utils | `download-common-tools.(ps1\|sh)`, `utils/set-user-env.ps1`, `utils/ensure-on-path.ps1`, `utils/run-as-admin.ps1`, `utils/new-tool.ps1`, `utils/generate-manifest.py`, `utils/backup-project.sh` |
| asset-pipeline | `batch-resize-images.(ps1\|sh)`, `trim-borders.ps1`, `batch-rename.ps1`, `make-spritesheet.ps1`, `optimize-images.ps1`, `strip-image-metadata.ps1`, `check-assets.ps1`, `normalize-audio.(ps1\|sh)`, `convert-video.(ps1\|sh)`, `extract-frames.sh` |
| android-ndk | `install-android-ndk.(ps1\|sh)`, `list-ndk-versions.ps1`, `sdkmanager-install.(ps1\|sh)`, `create-debug-keystore.(ps1\|sh)`, `configure-cmake-android.(ps1\|sh)`, `build-cmake-android.(ps1\|sh)`, `strip-so.(ps1\|sh)`, `inspect-so.(ps1\|sh)`, `symbolize-ndk-crash.(ps1\|sh)`, `adb-helpers.(ps1\|sh)`, `list-android-abis.ps1` |
| godot | `export-android.(ps1\|sh)`, `export-desktop.sh`, `export-all-presets.sh`, `validate-project.sh`, `lint-gdscript.sh`, `asset-check.sh` (vendored Godot-AssetCheck), `bump-version.(ps1\|sh)`, `run-godot-ci-locally.sh` |
| unreal | `unreal-generate-project.ps1`, `unreal-build.ps1`, `unreal-clean.ps1` |
| unity | `unity-find-install.ps1`, `unity-build.(ps1\|sh)` |
| windows | `list-installed-software.ps1`, `enable-dev-mode.ps1`, `set-console-utf8.ps1`, `dotnet-scaffold.ps1`, `open-in-vscode.ps1` |
| python | `setup-venv.(ps1\|sh)`, `new-python-project.sh`, `lint-python.sh`, `freeze-requirements.sh`, `run-with-venv.sh` |
| web | `html-lint.sh`, `serve-dir.sh`, `minify-html.py` |
| userstyles | `new-userstyle.sh`, `validate-userstyle.sh`, `pack-userstyle.sh` |
| portableapps | `paf-scaffold.sh`, `paf-validate.ps1`, `paf-pack.sh` |
| kotlin | `new-kotlin-project.sh`, `gradle-build.sh`, `kotlinc-run.sh` |
| cpp | `cmake-configure-host.sh`, `cmake-build-host.sh`, `run-ctest.sh`, `clang-format-check.sh` |
| localization | `extract-strings-godot.sh`, `check-locale-coverage.ps1` |
| save-game | `validate-save.ps1`, `migrate-save.ps1`, `backup-saves.sh` |
| publishing | `steam-upload.ps1`, `itch-upload.sh` |
| profiling / testing | `profile-godot.sh`, `run-gdunit.sh` |
| ci | `check-scripts.sh`, `run-ci-locally.sh`, workflows: godot-android-ci, godot-desktop-ci, asset-pipeline-ci, lint-scripts, unity-ci, unreal-ci |
| adopted (DevTools/AppWrap) | `adopted/devtools/` (39 PS1 diagnostics + `ai_tools/` Python suite + `ai-resources/` catalog), `adopted/appwrap/PAF-COMPLIANCE.md` |

</details>

## License

MIT — see [LICENSE](LICENSE). Vendored/adopted code keeps its own license next to it.
