# Changelog

All notable changes to this repo. The current version is in [`VERSION`](VERSION) and
in `toolkit.json` (`version`); both read **0.4.0**.

## [Unreleased]

- Added 111 GitHub references to the Godot guide so developers can find tools for making assets, building levels, and testing Android games without starting from scratch. The list includes Rune for standalone interfaces, Scrapling for permitted web research, and Construct for editable 3D props and scenes.
- Added `ai_tools/manifest.json`: a machine-readable index of all 36 `ai_tools`
  dispatcher commands (command, module, guide, purpose) plus the shared report
  envelope and exit-code contract, generated from the `ai_tools/__main__.py`
  registry.
- Added `tests/test_toolkit_contract.py`: cross-platform drift guards tying
  `toolkit.json` helper paths to the root `*.ps1` files present, `VERSION` to
  `toolkit.json`, `ai_tools/manifest.json` and `toolkit.json` `aiUtilities`
  to the dispatcher registry, and the `schemas/*.example.json` files to any
  sibling schema's required fields. Its first run exposed pre-existing drift,
  since fixed in `toolkit.json`: the five root helpers
  (`Get-PolicyDiagnostics.ps1`, `Get-SandboxReport.ps1`,
  `Manage-CrashSymbolVault.ps1`, `New-SandboxJob.ps1`,
  `Register-SandboxInboxTask.ps1`) are now listed in `helpers[]` with
  parameters, write scopes and exit codes taken from each script's own help;
  the three dispatcher commands missing from `aiUtilities`
  (`toolchain-lock`, `userscript-metadata-checker`, `wow-addon-packager`) are
  now listed there too, `aiUtilities.fixtureCoverage` reads 36, and
  `requires.powerShellByHelper` records the `>=7.4` minimum of the three
  sandbox scripts. `Get-SandboxReport.ps1` and
  `Register-SandboxInboxTask.ps1` emit no schema-1 JSON result, so their
  entries carry no `resultSchemaVersion`. The contract suite is green.
- `docs/EXIT-CODES.md` now documents the Python tools convention as a third
  named convention (`0` pass, `1` invalid input/runtime/IO error, `2`
  error-severity finding or policy/drift failure; legacy Python utilities keep
  `0`/`2`/`125`, some also `3` and `124`), matching `AGENT_GUIDE.md`.
- Split the README: per-helper reference moved to `docs/HELPERS.md`, exit codes to
  `docs/EXIT-CODES.md`, and all trust/security warnings consolidated into
  `docs/THREAT-MODEL.md`. The README is now the quickstart only.
- Made every example path non-personal: one canonical `$tools` opener
  (`$env:DEVTOOLS`, falling back to the repo root) replaces the maintainer's
  hardcoded paths.
- Added a "Which file do I read first?" decision table and a "What this repo is NOT"
  section to the README.
- Added `LICENSE` (MIT) and `VERSION` (0.4.0, matching `toolkit.json`).
- Added a PowerShell/.NET version matrix (`docs/HELPERS.md`) and a "What runs what"
  runtime table (PowerShell core, two optional Python suites).
- Documented CI: GitHub Actions already runs on `windows-latest`; added
  `.github/workflows/toolkit-tests.yml`, which runs
  `tests/Test-DevTools.ps1 -WorkRoot $env:RUNNER_TEMP`.
- `tests/Test-DevTools.ps1`: the default `-WorkRoot` is now
  `$env:TEMP\DevTools-tests` instead of a maintainer-specific path. The script
  already created a unique fixture folder under it; fixtures are still retained.
- Added `tools/prune-runs.ps1`: previews, then — only with `-Force` — deletes
  `runs/*` and `work/*` entries older than `-Days` (default 30). Nothing is deleted
  without the explicit switch.
- Corrected the domain-merge history below: the merged source repos were archived
  on 2026-11-18 and deleted on 2026-11-23; the copies in this repo are the only
  copies. (Earlier README text said both "remain on GitHub untouched" and
  "archived" in different paragraphs.)
- Glossed "Ruflo" where the validation notes used it as evidence (see the
  2026-11 validation note in `docs/HELPERS.md`): Ruflo is the maintainer's local
  read-only probe/review tooling; the claim is that fresh read-only probes and
  independent quality reviews passed, not that any external service certified this repo.

## [0.4.0] — Quality Helpers

- Windows UI: `Test-WindowsUi.ps1` (owned process, explicit `-AllowActions` for
  actions) and `Compare-UiSnapshot.ps1` (matching DPI/theme/locale contexts). Live
  WPF was tested; these checks do not certify accessibility. The UIA sidecar uses
  installed Windows PowerShell 5.1; public helpers require PowerShell 7.
- Memory/data: `Invoke-NativeMemoryTest.ps1`, `Test-DataMigration.ps1`,
  `Invoke-ParserFuzz.ps1`.
- Managed/privacy: `Compare-ManagedApi.ps1`, `Find-PrivateData.ps1`.
- Performance: `Invoke-WindowsPerformance.ps1`.
- Games: `Test-GameAssets.ps1`, `Invoke-GameplayReplay.ps1`.
- Android lifecycle: `Invoke-AndroidLifecycle.ps1`.
- WoW diagnostics: `New-WowDiagnosticsAddon.ps1`.
- Quality resources under `resources/quality/v1`, searched via
  `Get-DevReference.ps1 -Resources`; `resources/Test-MediaAttribution.ps1`.
- Repeatable suites: `tests/Test-QualityFoundations.ps1`,
  `tests/Test-QualityNative.ps1`, `tests/Test-QualityGames.ps1`.

## 2026-11-23 — Resource audit additions

- A full audit of every owned repo on 2026-11-23 added the final two resource
  collections: `av-scrub-index/` and `prompt-architect/`. Their source repos were
  archived on GitHub on 2026-11-23 and deleted afterwards; this repo is the live home.

## 2026-11-18 — Knowledge-library merges

- Merged into this repo as self-contained domains, each with its own
  `manifest.json`, `AGENTS.md` and `ai-bundle.md`: PortableApps.com packaging
  (`portableapps/`, from PafDev), WoW addon development (`wow-addons/`, from
  WowDev), Kotlin Android (`kotlin/`, from KotlinDev), Godot for Android
  (`godot/`, from GodotDevTools, including its nine editor addons as an openable
  project in `godot/toolbox/`), the ai-knowledge-vault resource index
  (`ai-resources/`), ForAI (`forai/`) and WinDevKit (`windevkit/`).
- The seven source repos were archived on GitHub on 2026-11-18, and deleted on
  2026-11-23. The copies in this repo are now the only copies.
