# World of Warcraft Addon Development

Self-hosted scripts, templates, offline test harnesses, fixtures, runnable
walkthroughs, and permissive vendored libraries for World of Warcraft addon
development (Retail, Classic Era, Cataclysm Classic, MoP Classic) on Windows 11 x64.

## Tools (`tools/wow/`)

- `new-wow-addon.(ps1|sh)` — scaffold an addon (`minimal`, `modular`, `frame-ui`, `slash-savedvars`)
- `validate-toc.(ps1|sh)` — validate `.toc` metadata, file references, and deprecated APIs
- `lint-wow-lua.(ps1|sh)` — lint with `luacheck` or Python fallback
- `run-wow-tests.(ps1|sh)` — execute offline unit tests via `harnesses/wow/test_runner.lua`
- `deploy-wow-addon.(ps1|sh)` — copy or junction/symlink into `_retail_`/`_classic_`/`_classic_era_`/`_ptr_`
- `package-wow-addon.(ps1|sh)` — build release `.zip` + `.sha256` with `@project-version@` substitution

## Templates, Harnesses, Fixtures, Walkthroughs, Vendor

- `templates/wow/` — `minimal-addon`, `modular-addon`, `frame-ui-addon`, `slash-savedvars-addon`, `ci/wow-addon-ci.yml`
- `harnesses/wow/` — `wow_api_mock.lua`, `test_runner.lua`, `toc_validator.py`, `smoke_test.py`
- `fixtures/wow/` — SavedVariables v1/v2, CLEU JSON events, positive/negative `.toc` fixtures, interface version catalog, Luacheck globals
- `tutorials/wow/` — runnable walkthroughs (`01-first-addon-walkthrough`, `02-events-and-savedvars`, `03-settings-and-ui-frame`)
- `vendor/wow/` — permissive open-source libraries with licenses (`LibStub`, `LibSerialize`, `LibDeflate`, `UTF8`, `LibSHA1`, `LibPubSub-1.0`)

## Quick workflow

```bash
bash tools/wow/new-wow-addon.sh --name CombatPulse --dir ./CombatPulse --template modular
bash tools/wow/validate-toc.sh --path ./CombatPulse
bash tools/wow/package-wow-addon.sh --dir ./CombatPulse --out ./dist --version 1.0.0
```

## UI, Minimap (LibDBIcon) & Ace3-Style Modular Patterns

- `templates/wow/minimap-ldb-addon/` — LibDataBroker + LibDBIcon minimap launcher with automatic standalone draggable fallback
- `templates/wow/ace3-style-modular-addon/` — Ace3-style module lifecycle (`NewModule`, `OnInitialize`, `OnEnable`), profile DB defaults/reset, slash command, and Retail `Settings.RegisterCanvasLayoutCategory` options panel
