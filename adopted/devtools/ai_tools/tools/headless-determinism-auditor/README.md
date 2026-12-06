# HeadlessDeterminismAuditor

Run a trusted Godot scene in a local headless process with a fixed global seed, repeat the same probe, and compare compact snapshots across runs or to a stored JSON baseline.

```powershell
$godot = 'C:\Godot\Godot.exe'
python -m ai_tools headless-determinism-auditor C:\Game `
  --godot $godot --scene res://scenes/arena.tscn `
  --seed 42 --frames 120 --repeat 3 --allow-project-code
```

- `--godot` is an explicit local executable; no install or download is attempted. `--scene` must resolve to an in-project `.tscn` or `.scn`.
- `--allow-project-code` is mandatory. Godot executes scene scripts with the caller's permissions; this is not a sandbox. Use a reviewed project copy and a disposable profile.
- The runner calls Godot's global `seed()`, instantiates the scene and waits for `--frames` (1–10,000). `--repeat` is 2–10 runs (default 2); `--timeout` is 1–3,600 seconds per run.
- Snapshots include scene/seed/frame settings, a stable path-sorted list of node classes/transforms, and exposed `RandomNumberGenerator` seed/state properties. Identical repeated snapshots are compared exactly and hashed with canonical JSON.
- `--baseline baseline.json` compares the first successful run with a version-1 JSON baseline. To create one, use `--write-baseline new-baseline.json`; the file must not already exist and its parent directory must exist. A baseline is written only when every requested run succeeds and all snapshots match.

The probe does not observe arbitrary script variables, hidden/global random sources, GPU/device state, wall-clock input, or external services. It cannot guarantee determinism on another engine version or platform. The command does not call a network service or emit telemetry, but acknowledged project code can itself perform arbitrary I/O.
