# World of Warcraft addon development

Self-hosted addon scripts, templates, harnesses, fixtures, tutorials, and
licensed libraries. The templates target current Retail and listed Classic
interface versions; inspect each TOC before adapting.

- **Tools:** `tools/wow/` — scaffold, validate TOC, lint Lua, run tests, deploy,
  and package ZIP releases.
- **Templates:** `templates/wow/` — minimal, modular, frame UI, SavedVariables,
  LibDataBroker/LibDBIcon minimap button (standalone fallback), and Ace3-style
  modular/options patterns.
- **Harnesses:** `harnesses/wow/` — API mock, test runner, TOC validator, smoke tests.
- **Fixtures:** `fixtures/wow/` — TOCs, interface catalog, combat-log events,
  and SavedVariables examples.
- **Walkthroughs:** `tutorials/wow/` — first addon, events/SavedVariables,
  settings/frame UI, minimap/modular options.
- **Libraries:** `vendor/wow/` — package licenses are beside code.

```bash
bash tools/wow/new-wow-addon.sh --help
python3 harnesses/wow/smoke_test.py
```

For exact flags, inspect `tools/manifest.json` and run the tool's help.
