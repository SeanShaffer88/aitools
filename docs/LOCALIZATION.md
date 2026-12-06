# Localization workflow

JSON-per-locale is the format the repo tooling understands (Godot's own `.csv`
StringTable imports can be converted, or keep CSV for Godot and JSON for
engines — `tools/localization/` works on JSON).

Layout convention:

```
assets/locales/en.json      ← reference locale (all keys must exist here)
assets/locales/de.json
assets/locales/ja.json
```

## Extract translatable strings (Godot)

```bash
bash tools/localization/extract-strings-godot.sh --project . --out extracted.csv
```

Scans `.gd` files for `tr("...")` / `tr(&"...")` and writes a sorted CSV of
unique source strings.

## Check coverage before shipping

```powershell
.\tools\localization\check-locale-coverage.ps1 -Dir "C:\src\mygame\assets\locales" -Reference en -Strict
```

Exits 1 (with `-Strict`) when any locale is missing keys present in the
reference locale, or contains stale keys the reference no longer has.
CI runs this via `tools/ci/workflows/asset-pipeline-ci.yml`-style checks — add it
to your game's workflow.

## Conventions

- Keys are dot-paths or plain IDs (`"menu.play"`), never full sentences as keys
  in code — the *value* in `en.json` is the source string.
- Pluralization: use ICU-style `{count, plural, ...}` values or separate keys
  (`"apple.one"`, `"apple.other"`); document which you use.
- Keep `en.json` authoritative; translators edit other locales only.
- See `templates/localization/` for starter files.
