# Localization

JSON locale catalogs are used by the validation tools. Keep a complete base
locale (commonly `en.json`) and translation files beside it.

- `tools/localization/l10n-extract.(ps1|sh)`: extract string keys from supported source files.
- `tools/localization/l10n-validate.(ps1|sh)`: check missing/extra keys, empty values, and placeholder parity.
- `tools/localization/extract-strings-godot.sh` and `check-locale-coverage.ps1`: existing Godot-oriented helpers.
- `templates/localization/`: starter locale files.
- `fixtures/localization/`: English/Spanish valid pair and a deliberately invalid French fixture.

Example:

```bash
bash tools/localization/l10n-validate.sh --base fixtures/localization/en.json fixtures/localization/es.json
```

Use stable keys such as `menu.play`; keep translator-facing text in values.
Preserve placeholders such as `{player}` or `%s` exactly across locales.
