# BuildArtifactSizeReporter

Attribute exported directory or Godot PCK sizes by file/resource type, folder and serialized scene. Apply reusable byte budgets with a JSON file.

```powershell
python -m ai_tools build-artifact-size-reporter C:\Build\windows `
  --budget C:\Budgets\windows.json --largest 30

python -m ai_tools build-artifact-size-reporter C:\Build\game.pck
```

- Directory mode scans regular files (skips symlinks and common cache folders), totals bytes by extension category/folder, lists `.tscn`/`.scn` sizes, and shows the largest files.
- Standalone `.pck` mode reads Godot pack index formats v2–v4 and attributes indexed resource entry sizes without extracting or executing payloads. Unknown, encrypted or malformed directories are reported as opaque and fall back to whole-container size.
- A single non-PCK file is reported as one opaque file. `--max-files` defaults to 20,000 (maximum 50,000); `--largest` accepts 1–500.
- Optional budget JSON uses `schemaVersion: 1`, with `maxTotalBytes`, `byType`, and `byFolder` maps. Add a `platforms` object for per-platform profiles and select one with `--platform`, e.g. `--platform windows-x64`:

```json
{
  "schemaVersion": 1,
  "maxTotalBytes": 150000000,
  "byType": {"textures": 60000000, "audio": 20000000},
  "platforms": {
    "windows-x64": {"maxTotalBytes": 120000000},
    "linux-x64": {"byType": {"textures": 50000000}}
  }
}
```

The PCK total includes index/header/container overhead, reported as `containerOverheadBytes`; indexed entry sizes are reported as `attributedBytes`. PCK encryption/compression is not decoded. Directory attribution counts an exported file once by extension/path; it does not distribute shared-resource bytes among scenes. A platform profile overrides the base limits for that platform; base type/folder maps are merged with profile maps. You can also use separate budget files per target build.
