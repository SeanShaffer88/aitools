# AGENTS.md — machine entry point for AI agents

Repo: **aitools** — the exhaustive **toolbox**: actual files only (scripts,
templates, vendored libraries, assets) for software and game development
(Windows, Android, Godot 4, Unreal, Unity, Kotlin/C++, Python,
HTML/userstyles, PortableApps). The **reference/info library** is the separate
DevTools repo — the two must not overlap; never copy reference content here.

## Read first, in this order

1. `README.md` — layout, conventions, quick start
2. `docs/AGENT_GUIDE.md` — how to discover and call tools (naming, dry-run, exit codes)
3. `tools/manifest.json` — machine-readable index of every tool (path, kind, dry-run support)
4. `docs/PREREQUISITES.md` — what to install (only external binaries are fetched; everything else is in-repo)

## Rules

- Self-hosted: use what's in `tools/`, `templates/`, `vendor/` — never invent external references. External-only binaries are listed in `docs/RESOURCES.md`.
- Every tool: read its `--help` / `Get-Help` first, dry-run (`--dry-run` / `-WhatIf`) before mutating, check exit codes (0/1/2).
- Windows-first `.ps1` with `.sh` twins; invoke with `pwsh -NoProfile -File <path>` or `bash <path>`.
- No secrets in scripts, logs, or commits (`docs/SECURITY.md`).
- Add new tools via `tools/utils/new-tool.ps1`, then regenerate the index: `python3 tools/utils/generate-manifest.py` and update `README.md`.
