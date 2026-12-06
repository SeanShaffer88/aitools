# Profiling & performance

## Godot

```bash
# Built-in benchmark (Godot 4.2+): runs the project headless and writes a JSON report
bash tools/profiling/profile-godot.sh --project . --out benchmark.json
```

- Editor: use the built-in Profiler/Debugger monitors; enable "Monitor" in the
  debugger for frame times.
- Tracy: the GodotTracy integration requires a custom engine build and cannot
  be stored in this repo (external-only, see `docs/RESOURCES.md`) — build it
  into a custom Godot binary for deep CPU profiling.

## Android on-device

```bash
# Frame stats via dumpsys; GPU/CPU via simpleperf
adb shell dumpsys gfxinfo com.example.game framestats
adb shell simpleperf record -a -g --duration 30 -o /sdcard/perf.data
adb pull /sdcard/perf.data
```

Use `tools/android-ndk/adb-helpers.sh --action logcat` for runtime logs.

## Unreal

- In-editor: `stat unit`, `stat fps`, Session Frontend for automation.
- Packaged: `t.stat fps`, console vars in `DefaultEngine.ini`.

## Unity

- Profiler window + Frame Debugger; Deep Profile off in production builds.
- `tools/profiling/` is engine-agnostic for artifact collection: keep benchmark
  JSON outputs under `build/profiling/` (git-ignored via `build/`).
