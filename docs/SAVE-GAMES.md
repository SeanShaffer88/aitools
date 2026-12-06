# Save-game tooling

JSON save format with a version field is what `tools/save-game/` validates and
migrates. (Godot can also use binary `.res` saves — keep those out of this
JSON tooling.)

Convention:

```json
{
  "save_version": 3,
  "player": { "name": "...", "hp": 100 },
  "progress": { "level": 1, "flags": [] }
}
```

The schema file (`templates/save/save-schema.example.json`) lists required
top-level keys, their default values, and the current `save_version`.

## Validate a save (CI / pre-launch check)

```powershell
.\tools\save-game\validate-save.ps1 -SaveFile "C:\saves\slot1.json" -Schema "C:\src\mygame\save-schema.json" -Strict
```

Reports missing keys, wrong `save_version`, and unknown keys. `-Strict` exits 1
on any issue.

## Migrate an old save

```powershell
.\tools\save-game\migrate-save.ps1 -SaveFile "C:\saves\slot1.json" -Schema "C:\src\mygame\save-schema.json" -NewVersion 3
```

Bumps `save_version`, fills missing keys with schema defaults, writes
`slot1.json.bak` first.

## Back up saves

```powershell
.\tools\save-game\backup-saves.ps1 -GameDir "$env:APPDATA\..\LocalLow\MyStudio\MyGame" -OutDir "C:\backups\saves"
```

```bash
bash tools/save-game/backup-saves.sh --game-dir ~/.local/share/godot/app_user_data/MyGame --out backups/saves
```

## Rules

- Always write atomically: write temp file, then rename over the old save.
- Never silently drop unknown keys on load — log them (forward compatibility).
- Test loading a save from **every released save_version** you still support.
