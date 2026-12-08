# Save files and persistence

This repository has two related but distinct tracks:

- `tools/save-game/` supports project save backups and schema validation plus
  a separate JSON v1-to-v2 migration/checksum example.
- `templates/database/` contains SQLite WAL/migration starters for Python,
  C++20, Rust, and Android Kotlin.
- `fixtures/save/` contains test saves; `harnesses/save-game/` validates and
  migrates the versioned JSON example.

## Versioned JSON example

```bash
bash tools/save-game/save-migrate.sh fixtures/save/save_v1.json --out /tmp/save-v2.json
bash tools/save-game/save-validate.sh /tmp/save-v2.json
```

The validator checks schema version, required payload fields, and SHA-256
integrity. Keep compatibility tests for every save version the game still
supports. Write saves atomically and back up before destructive migration.

## SQLite

Use `tools/database/new-sqlite-kit.(ps1|sh)` to copy a language-specific
starter, then inspect or back up an existing database with `sqlite-inspect` and
`sqlite-backup`. Read each script's help before use.
