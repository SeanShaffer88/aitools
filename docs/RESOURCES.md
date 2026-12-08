# Resources and self-hosting policy

This repository contains runnable tools and reusable resources. Store small
code, templates, harnesses, fixtures, and assets here when their license allows.
Keep third-party licenses adjacent to vendored code. See `vendor/README.md` and
the generated `docs/AI-CATALOG.json` for inventories.

## Scope

- Windows desktop target: Windows 11 x64 only; no Windows ARM64 support.
- Game development: Godot 4 and Kotlin/C++ only; no Unreal or Unity resources.
- Android ABI targets are distinct from Windows architecture policy.
- This repo is the toolbox; the separate DevTools library is the reference/info library.

## In-repository resources

- `tools/` and `tools/manifest.json`: runnable automation and exact tool index.
- `templates/`: Windows language/GUI/installer/service kits, Godot/Android,
  WoW, Web, SQLite, CLI/TUI, PortableApps, and other starter files.
- `harnesses/`, `fixtures/`, `tutorials/`: local checks, test data, and examples.
- `vendor/`: third-party code and original `aitools-orig` modules; preserve each license.

## External-only dependencies

Some large engines, SDKs, and installer-managed programs cannot be stored here.
Their installation requirements and the scripts that fetch them are listed in
`docs/PREREQUISITES.md`. Examples include Godot binaries/export templates,
Android SDK/NDK packages, JDK, Node.js, FFmpeg, ImageMagick, steamcmd, and butler.
Optional test/profiling integrations may also require separate installation.

Never add credentials to installers, docs, templates, CI files, logs, or
browser-delivered assets. See `docs/SECURITY.md`.
