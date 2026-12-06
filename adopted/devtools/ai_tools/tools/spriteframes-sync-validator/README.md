# SpriteFramesSyncValidator

Check generated Godot `SpriteFrames` resources, consuming `AnimatedSprite2D`/`AnimatedSprite3D` scenes, literal `AnimationPlayer` tracks, and direct `play("name")` calls in attached scripts.

```powershell
python -m ai_tools spriteframes-sync-validator C:\Game `
  --contract C:\Game\tools\animation-contract.json
```

- Finds `SpriteFrames` `.tres` resources and embedded scene subresources. Use repeatable `--resource res://...tres` and `--scene res://...tscn` to narrow the scan.
- Checks scene default animation names, literal animation names in AnimationPlayer tracks targeting `:animation`, and direct literal `play`, `play_backwards`, or `play_forward` calls in scripts attached to animated-sprite nodes.
- Scene files do not authoritatively define expected frame counts or FPS. Supply a version-1 JSON contract to check those values:

```json
{
  "schemaVersion": 1,
  "animations": {
    "idle": {"frames": 8, "fps": 12.0},
    "run": {"frames": 6, "fps": 15.0, "fpsTolerance": 0.1}
  }
}
```

`fpsTolerance` defaults to 0.01. A global contract is checked against every scanned SpriteFrames resource. `--max-files` defaults to 20,000 (maximum 50,000).

Dynamic script-generated animation names, indirect method calls, inheritance, AnimationPlayer animation content created at runtime, and code-generated SpriteFrames remain unverified. Frame/FPS values are only compared to the explicit contract; the scene itself usually stores names, not authorial counts/speeds. This read-only check does not launch Godot.
