# AGENTS.md — required entry point for AI agents

**aitools** is a toolbox of runnable scripts, starter templates, harnesses,
fixtures, tutorials, and vendored code. It is not a reference library. Reference
articles belong in the separate DevTools library; do not duplicate them here.

## Read in this order

1. `README.md` — scope, quick start, top-level map.
2. `docs/AI-INDEX.md` — task routing for agents.
3. `docs/AI-CATALOG.json` — generated domain map and exact resource paths.
4. `docs/AGENT_GUIDE.md` — tool safety and invocation.
5. `tools/manifest.json` — authoritative list of runnable tools.
6. `docs/PREREQUISITES.md` and `docs/RESOURCES.md` when installation or external binaries matter.

## Hard constraints

- Windows support targets Windows 11 x64 only; do not add Windows ARM64 targets.
- Game development support is Godot 4 and Kotlin/C++ only. Do not add Unreal or Unity.
- Prefer local files. Third-party vendored code must retain its license.
- Do not put secrets in source, docs, logs, fixtures, or browser-delivered content.
- This repository is public. Publish generic inputs and sanitized test results. Keep private project handoffs in ProjectHandbook; keep raw logs and personal or machine-specific data out of Git.
- Do not add reference-library content that overlaps DevTools.

## Safe tool use

- Find tools in `tools/manifest.json`; do not guess names or flags.
- Read `--help` or `Get-Help` before running a tool.
- Dry-run mutations first (`--dry-run` / `-WhatIf`) when supported.
- Check exit codes: `0` success, `1` runtime failure, `2` usage error.
- Prefer PowerShell on Windows and Bash for cross-platform/CI workflows.

## Keep the indexes current

After changing tools or resources, regenerate both indexes:

```bash
python3 tools/utils/generate-manifest.py
python3 tools/utils/generate-ai-catalog.py
```

Update the relevant domain guide, `templates/README.md` or `vendor/README.md`
when their coverage changes. Run `bash tools/ci/run-all-checks.sh` before
publishing.
