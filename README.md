# aitools

Exhaustive **toolbox** of actual files for AI agents and developers: scripts,
templates, harnesses, fixtures, runnable walkthroughs, vendored libraries, and
assets — Windows 11 x64 multi-language software (12 languages, zero ARM64),
Android Kotlin/C++, Godot 4, World of Warcraft addons, PortableApps.com,
Unreal, Unity, Python, HTML/userstyles.
(The reference/info library lives in the separate DevTools repo — the two do
not overlap; don't copy reference content here.)

**Self-hosted:** everything is stored in this repo. Only large binaries that
cannot be stored are fetched externally by the install scripts — see
[docs/RESOURCES.md](docs/RESOURCES.md).

## For AI agents (read first)

1. [AGENTS.md](AGENTS.md) — entry point and rules
2. [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) — discovery & invocation rules
3. [tools/manifest.json](tools/manifest.json) — machine-readable index of all 132 tools (path, kind, dry-run support)
4. Run tools: `pwsh -NoProfile -File tools/<path>.ps1` or `bash tools/<path>.sh` — always `--help` / `-WhatIf` / `--dry-run` first, check exit codes (0/1/2)

## Map

| Path | Contents |
| --- | --- |
| `AGENTS.md` | AI entry point |
| `tools/manifest.json` | generated index of all 132 tools (`python3 tools/utils/generate-manifest.py`) |
| `tools/<category>/` | 20 categories, 132 scripts: `wow`, `windows`, `godot`, `android-ndk`, `portableapps`, `asset-pipeline`, `unreal`, `unity`, `python`, `web`, `userstyles`, `kotlin`, `cpp`, `localization`, `save-game`, `publishing`, `profiling`, `testing`, `ci`, `utils` |
| `templates/` | copy-into-project starters across WoW addons, 12 Windows 11 x64 languages, Godot 4, Android Kotlin/C++, PortableApps.com, CI, prompts (see `templates/README.md`) |
| `harnesses/` | offline validators & test harnesses for `wow/`, `windows/`, `godot/`, `android/`, `portableapps/` |
| `fixtures/` | machine-readable test fixtures (SavedVariables, CLEU, TOCs, Win11 manifests/MSI/WinGet, Godot input/saves, Android JNI/logcat, PAF 3.8) |
| `tutorials/` | runnable walkthrough kits with `verify.sh` across `wow/`, `windows/`, `godot-android/`, `portableapps/` |
| `vendor/` | third-party permissive open-source code hosted in-repo + licenses (`vendor/wow/`, `vendor/windows/`, `vendor/godot-addons/`, `vendor/stb/`, `vendor/imgui/`, `vendor/spdlog/`, `vendor/flatbuffers/`, `vendor/json/`, `vendor/cpm/`, `vendor/prompts/`) — see `vendor/README.md` |
| `docs/` | 19 guides including `WOW-ADDONS.md`, `WINDOWS-DEV.md`, `PORTABLEAPPS.md`, `KOTLIN-CPP.md`, `ENGINES.md`, `AGENT_GUIDE.md` |

## Quick start (Windows 11 x64, human or agent)

```powershell
pwsh -NoProfile -File .\tools\wow\new-wow-addon.ps1 -Name CombatPulse -Dir .\CombatPulse -Template modular
pwsh -NoProfile -File .\tools\windows\new-win-project.ps1 -Lang rust -Dir .\MyWinApp
pwsh -NoProfile -File .\tools\godot\new-godot-project.ps1 -Template starter-2d-game -Dir .\MyGame
pwsh -NoProfile -File .\tools\portableapps\paf-scaffold.ps1 -Name MyAppPortable -Dir .\MyAppPortable
```

## Conventions

- Windows 11 x64 primary (`.ps1`), `.sh` twin with kebab-case flags; no ARM64 targets
- `verb-noun` file names; one tool per file; idempotent; `-Force`/`--force` to redo
- every tool: `--help` / `Get-Help`, dry-run (`-WhatIf` / `--dry-run`) before mutating
- exit codes: `0` ok, `1` runtime failure, `2` usage error
- no secrets in scripts/commits (`docs/SECURITY.md`); UTF-8 + LF
- validate before pushing: `bash tools/ci/check-scripts.sh` + domain harnesses in `harnesses/`
- regenerate `tools/manifest.json` via `python3 tools/utils/generate-manifest.py`

## License

MIT — see [LICENSE](LICENSE). Vendored code keeps its own permissive license next to it.
