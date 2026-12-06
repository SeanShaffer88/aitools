# NodeLeakSnapshotter

Run a headless scene teardown probe and report original scene nodes whose weak references remain alive after `queue_free()` and two process frames.

```powershell
python -m ai_tools node-leak-snapshotter C:\Game `
  --godot C:\Godot\Godot.exe `
  --scene res://scenes/level_a.tscn `
  --after-scene res://scenes/level_b.tscn `
  --allow-project-code
```

- `--godot` must name a local executable, and `--allow-project-code` is mandatory. Scene scripts execute with the caller's permissions; this is not a sandbox.
- The first scene is instantiated, allowed to settle for `--settle-frames` (1–600; default 2), then queued for deletion. The probe waits two more frames and checks tracked nodes through `WeakRef`.
- `--after-scene` optionally instantiates a second scene after teardown and reports its node count. `--timeout` defaults to 300 seconds (maximum 3,600).
- Surviving original nodes produce `SceneNodesSurvivedTeardown` with their original node path/class. The tool does not modify the project.

This is a scoped node-lifetime probe, not a process memory profiler. It cannot report native allocations, GPU/audio handles, nodes created and freed before the snapshot, objects outside the selected scene tree, or leaks in other transitions. Run in a reviewed project copy; test helpers and project scripts may have side effects.
