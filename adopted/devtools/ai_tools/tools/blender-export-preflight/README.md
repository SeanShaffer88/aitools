# BlenderExportPreflight

Run a bounded headless preflight on one `.blend` file or a directory of them. Checks mesh object scale/rotation, non-manifold edges, material-slot assignment, generic animation names, scene unit scale, and declared axis conventions.

```powershell
py -3 -m ai_tools blender-export-preflight .\Art\Models `
  --blender 'C:\Program Files\Blender Foundation\Blender 4.7\blender.exe' `
  --target godot --expected-unit-scale 1
```

The scan is read-only by default. To apply object rotation/scale to supported objects and save a new `.blend` copy, add `--cleanup --output-dir <new-directory>`. To also export, explicitly add `--export-format glb` for the Godot profile or `--export-format fbx` for the Unity profile. Exports and cleaned copies are written under `artifacts/` and the source is never overwritten. `--export-format auto` means “no export requested”; it only selects the format reported for the profile. Unit scale is user-declared; the default expected scene scale is 1.0.

The checker compares axes only when the Blender scene declares custom properties `engine_forward_axis` and `engine_up_axis`. The expected conventions used for comparison are Godot `-Z` forward / `Y` up and Unity `Z` forward / `Y` up. Missing custom properties are reported as unverifiable, not assumed correct. Export profiles use the checked-in GLB/FBX operator settings; installed Blender versions and exporters can vary.

`--watch` polls a directory for changed `.blend` files (`--watch-seconds` defaults to 60, `--interval` to 2 seconds). Watch mode is read-only and cannot be combined with cleanup/export.

The bridge refuses inputs over 1 GiB and calls only this repository's checked-in Blender script with `--disable-autoexec`, no shell, and a process timeout. Opening a file in Blender is not a sandbox; Blender and its file parser still run with the caller's permissions. This is not a general repair tool: it does not weld vertices, rebuild UVs, rename arbitrary actions, or guarantee engine import behavior. Exit `0` has no error-severity findings, `2` includes an error/setup failure (argparse syntax errors also exit `2`).
