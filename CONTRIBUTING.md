# Contributing

## Workflow

1. Branch from `main`: `vibe/<short-slug>-8fae46`.
2. Make focused changes; one logical unit per commit.
3. Push and open a **draft PR**; fill in Summary + Verification sections.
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
- Validate before pushing: `bash tools/ci/check-scripts.sh` (runs `bash -n`,
  `shellcheck` when available, and a PowerShell parse check when `pwsh` exists).

## Docs & templates

- Update the `README.md` script index whenever a tool is added or renamed.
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
