# MaterialDefaultAuditor

Compare serialized Godot material parameters with a project-authored JSON map. Optionally write corrected standalone `.tres` copies to a new directory.

```powershell
python -m ai_tools material-default-auditor C:\Game `
  --map C:\Game\tools\material-map.json `
  --strict-coverage `
  --write-overrides C:\Game\_generated\material-overrides
```

Map format (top-level `.tres` resources use their path; embedded material subresources append `::SubResourceId`):

```json
{
  "schemaVersion": 1,
  "materials": {
    "res://materials/hero.tres": {
      "type": "StandardMaterial3D",
      "parameters": {
        "albedo_color": "Color(1, 0.8, 0.6, 1)",
        "metallic": 0.0,
        "roughness": 0.75
      }
    }
  }
}
```

- Scans text `.tres` and `.tscn` material resources. JSON booleans/numbers/strings/arrays/objects are supported; common Godot constructors such as `Color(...)`, `Vector2(...)`, `Transform3D(...)` and `StringName(...)` are accepted only as a restricted literal expression.
- Deviations or missing mapped properties produce `MaterialDefaultMismatch`. A map entry with the wrong resource type or a stale path is reported. Unmapped materials are informational unless `--strict-coverage` is used.
- `--write-overrides` must name a new directory outside the project tree. Only materials with deviations are written. Each output is a standalone resource copy with the mapped parameters applied and declared external/subresource dependencies preserved; it is not an inheritance link to the source. The directory includes `material-overrides-manifest.json`.
- `--max-files` defaults to 20,000 (maximum 50,000). No project resources are changed.

Binary imported caches and runtime-created materials are not decoded. Generated resources should be opened/imported in the target Godot version and checked before replacing references. Map values are restricted to literal data; arbitrary expressions are not evaluated.
