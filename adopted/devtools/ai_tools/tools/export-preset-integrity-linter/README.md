# ExportPresetIntegrityLinter

Statically inspect Godot `export_presets.cfg` for preset/filter mistakes, excluded startup/autoload resources and selected Android/iOS identifier settings. It never runs an export or signs a build.

```powershell
python -m ai_tools export-preset-integrity-linter C:\Game
```

- Reads project presets, main scene, autoloads and text `res://` references reachable from those entry points.
- Checks unmatched include globs and whether an exclude glob matches a reachable main-scene/autoload dependency. Preset filters are comma/semicolon-separated filename globs relative to project root.
- Android presets are checked for a dotted package identifier. iOS presets are checked for a dotted bundle identifier and a ten-character Apple team ID when those settings are present under recognized option keys.
- `--max-files` defaults to 20,000 (maximum 50,000). Output identifies each preset, platform, filters and reachable resources.

Godot export plugins, platform SDKs, engine default exclusions, dynamic resource paths, editor plugins and template/signing prerequisites are not executed. A static reachability report cannot guarantee an exported build contains every runtime-loaded resource. Review settings in the target Godot version before release.
