# AI ingestion and resource index

Use this file to route a task to the right local resources. It is a curated map;
the generated JSON catalog and tool manifest are the authoritative inventories.

For a Toolbox task in ChatGPT, use the
[quick start and tool chooser](CHATGPT-QUICKSTART.md).

## Fast discovery

1. Read `AGENTS.md` for constraints and the required read order.
2. Search the [compact tool catalog](AI-CATALOG.min.json) first for a tool.
   Use `docs/AI-CATALOG.json` for domains, templates, fixtures, and other files.
3. Search `tools/manifest.json` for runnable tools; it records path, category,
   language, help support, and dry-run support.
4. Read the relevant domain guide and `--help` / `Get-Help` before invoking a tool.
5. Use the nearest template, harness, fixture, and tutorial as a complete example.
6. Run `bash tools/ci/run-all-checks.sh` before proposing a repository change.

## Domain routing

| Need | Start here | Main resources |
| --- | --- | --- |
| Windows 11 x64 languages, desktop GUI, installers, background services | `docs/WINDOWS-DEV.md` | `templates/windows-langs/`, `templates/windows-gui/`, `templates/windows-installers/`, `templates/windows-services/`, `tools/windows/`, `harnesses/windows/` |
| Reduce pinned UI Automation observations (no provider invocation or native qualification) | [UIA observation reducer](../harnesses/windows/uia-observation-reducer/README.md) | `harnesses/windows/uia-observation-reducer/` |
| Compare two bounded adapter observations (synthetic data only) | [Stable adapter observations](../harnesses/windows/qualification/STABLE-ADAPTER-OBSERVATIONS.md) | `harnesses/windows/qualification/stable_adapter_observations.py` |
| Bounded offscreen GPU workload fixture (explicit native test only) | [D3D11 synthetic workload](../harnesses/windows/d3d11-bounded-fixture/README.md) | `harnesses/windows/d3d11-bounded-fixture/` |
| Godot 4 games and Android Kotlin/C++ | `docs/ENGINES.md`, `docs/KOTLIN-CPP.md` | `templates/godot/`, `templates/android-kotlin-cpp/`, `tools/godot/`, `tools/android-ndk/`, `vendor/godot-addons/` |
| World of Warcraft addons | `docs/WOW-ADDONS.md` | `templates/wow/`, `tools/wow/`, `harnesses/wow/`, `fixtures/wow/`, `vendor/wow/` |
| Web frontends, APIs and Docker Compose | `docs/WEB-USERSTYLES.md` | `templates/web/`, `tools/web/`, `harnesses/web/`, `templates/ci/` |
| SQLite persistence | `docs/AI-CATALOG.json` (`embedded-databases`) | `templates/database/`, `tools/database/`, `harnesses/database/`, `tutorials/database/` |
| Terminal apps and PowerShell modules | `docs/AI-CATALOG.json` (`cli-tui-and-powershell-modules`) | `templates/cli-tui/`, `tools/cli-tui/`, `harnesses/cli-tui/` |
| Draft English prose with project-approved replacements | [STE drafting](STE-DRAFTING.md) | `tools/writing/ste-draft.py`, `harnesses/writing/` |
| Format reviewed claims and citations as source-only Markdown/LaTeX | [Cited report source export](../harnesses/writing/cited-report-source/README.md) | `harnesses/writing/cited-report-source/` |
| Localization | `docs/LOCALIZATION.md` | `tools/localization/`, `templates/localization/`, `fixtures/localization/` |
| Save files | `docs/SAVE-GAMES.md` | `tools/save-game/`, `templates/save/`, `fixtures/save/` |
| Tests, benchmarks and releases | `docs/TESTING.md`, `docs/PROFILING.md`, `docs/PUBLISHING.md`, [build/release tool review](BUILD-RELEASE-TOOL-REVIEW.md) | `tools/testing/`, `tools/profiling/`, `tools/publishing/`, `harnesses/` |
| Check for a stable app update, without downloading it | [Publishing: update checks](PUBLISHING.md#check-for-a-stable-update) | `tools/publishing/check-update.py`, `fixtures/publishing/` |
| Assets | `docs/WORKFLOWS.md` | `tools/asset-pipeline/` |
| Userstyles | `docs/WEB-USERSTYLES.md` | `tools/userstyles/`, `templates/userstyle/`, `harnesses/userstyles/` |
| Offline third-party and original code | `vendor/README.md` | `vendor/`, each package's adjacent license |

## Coverage snapshot

The generated catalog includes the full tracked resource-file inventory for
documentation, templates, harnesses, fixtures, tutorials, and vendored code.
The manifest is generated from `tools/` and is the single source of truth for
tool counts. Do not hard-code totals in docs; regenerate indexes after adding
or removing tools or resources.

## Scope and exclusions

- Windows support means Windows 11 x64; Android `arm64-v8a` references are
  Android ABI targets, not Windows ARM64 support.
- Game-development resources target Godot 4 and Kotlin/C++; Unreal and Unity
  resources are intentionally excluded.
- This repo contains runnable resources, not reference articles. Keep reference
  material in the separate DevTools library.
- Vendored third-party code must include its original license. Original
  `vendor/aitools-orig/` code uses the repository's MIT license.

## Generated indexes

- `tools/manifest.json`: runnable tool metadata.
- `docs/AI-CATALOG.json`: domain routing plus exact resource paths and sizes.
- `README.md`: human-readable quick start and repository map.
- `templates/README.md` and `vendor/README.md`: focused resource indexes.

Use the [Local Toolbox CLI](LOCAL-TOOLBOX.md) to find installed paths and preview reviewed local gates.

Use [ctxslice, ctxroute and ctxstats](CTXSLICE.md) for bounded local context, read-only routing, and size estimates.

For reproducible synthetic file inputs, select [FileTypeTestPack](FILETYPE-TEST-PACK.md): planned exact fixture IDs, byte manifests and independent parser receipts. Do not execute samples.
