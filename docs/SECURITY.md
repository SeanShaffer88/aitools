# Security & secrets policy

This repo is meant to be cloned onto many machines and read by AI agents. Keep it
safe to share publicly.

Use `tools/utils/find-secrets.(ps1|sh)` as a local heuristic scan before sharing
new fixtures or archives. It does not replace secret scanning or review.

## Never commit

- Keystores (`.keystore`, `.jks`), release signing passwords, or `.pem` files
- API keys, tokens, OAuth clients, webhook URLs
- `.env` files with real values (only `.env.example` with placeholders)
- Logcat captures or crash logs that may embed user data (`crash.log`, `*.log`)
- `local.properties` (contains machine-specific SDK paths)

The checked-in `.gitignore` already excludes all of the above. If a secret ever
lands in a commit, rotate it immediately — removing the file in a later commit
does not un-leak it.

## Signing Android releases

- Debug builds: `~/.android/debug.keystore` with the well-known `android`/`android`
  credentials — safe to generate anywhere, never use for release.
- Release builds: a real keystore whose path and passwords come from **CI
  secrets** or a local untracked file. Never hard-code them in
  `export_presets.cfg`. The template ships with empty `keystore/release*` fields
  on purpose.

## Agent rules

- Agents must read credentials from environment variables, never write them to
  files or echo them into logs.
- Never add real credentials to `.env.example`; use conspicuous placeholders.
- Preserve the Windows 11 x64-only target policy and do not commit proprietary,
  copyrighted, or unlicensed assets.
- Prefer `-WhatIf` / `--dry-run` before any command that touches credentials.
- `tools/android-ndk/symbolize-ndk-crash.*` output goes to a local
  `crash.symbolized.txt` (git-ignored via `*.log`-style rules) — do not commit it
  if it contains device data.
