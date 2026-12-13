# Contributing

## Workflow

1. Branch from `main` using a short task-focused name.
2. Make focused changes; one logical unit per commit.
3. Push and open a PR; fill in Summary + Verification sections.
4. Keep the PR updated as review feedback arrives; merge when green.

## Script conventions (required)

- One tool per file: `tools/<category>/verb-noun.ps1`, plus a `.sh` twin with
  kebab-case flags when the tool makes sense on Linux/macOS/CI.
- PowerShell: `param()` block with `[Parameter(Mandatory)]` + help messages,
  `[CmdletBinding(SupportsShouldProcess)]`, `$ErrorActionPreference = 'Stop'`.
- Bash: `set -euo pipefail`, `while [[ $# -gt 0 ]]` arg loop, `usage()` on
  `--help`, `--dry-run` for anything mutating.
- Exit codes: `0` ok, `1` runtime failure, `2` usage error.
- Idempotent; no secrets; UTF-8 + LF; no inline code comments (use parameter
  help / usage text instead).
- Validate before pushing: `bash tools/ci/run-all-checks.sh`; use the PowerShell
  equivalent on Windows. `tools/ci/check-scripts.sh` is available for script-only checks.

## Docs & templates

- Update the relevant domain guide and template/vendor index when coverage changes.
- Regenerate `tools/manifest.json` and `docs/AI-CATALOG.json` whenever tools or resources change.
- Use `docs/AI-INDEX.md` as the repository-wide agent routing map.
- Templates are snippets to copy into a game project — keep them generic, never
  reference a specific machine path (except the well-known `~/.android` debug
  keystore).
- Docs live in `docs/`; link them from `README.md`.

## Self-hosting rule (required)

- Everything this repo uses must be **hosted in the repo**: scripts in `tools/`,
  snippets in `templates/`, third-party code in `vendor/` (with its license).
- Do **not** add external URLs/references to docs or scripts. The only allowed
  exceptions are items that cannot be created, copied, or stored in git (large
  binaries, installer-managed tools), listed in `docs/RESOURCES.md` →
  "External-only"; their download locations may appear only inside the install
  scripts that fetch them.

## What belongs here

Scripts an AI agent would plausibly run on a dev machine: installs, asset
processing, NDK/CMake builds, Godot export/validation, CI helpers. Do not commit
game content, binaries, keystores, or logs.

For a tool taken from another project, remove fixed workstation paths and replace
private data with synthetic test inputs. Keep the reusable tool here and summarize
its checks without copying chat, logs, credentials, or private project details.
Put project-specific decisions and next steps in the private ProjectHandbook.

Windows support targets Windows 11 x64 only. Game-development resources are
Godot 4 and Kotlin/C++ only; do not add Unreal or Unity content.
