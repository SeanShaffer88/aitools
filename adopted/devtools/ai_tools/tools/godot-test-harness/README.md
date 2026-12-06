# GodotTestHarness (GTHarness)

Read Godot project settings or run a project's own import, test, startup or export workflow. Each run gives one JSON report, so scripts and local AI tools can check the result without reading a console transcript.

Run from the DevTools checkout with Python 3.10 or later. Inspect without running the project:

```powershell
python -m ai_tools godot-test-harness C:\Game --inspect
```

For other actions, use the Godot binary that matches the project. Pass its executable directly on Windows, not a `.cmd` shim. These commands wait for Godot and run trusted project code with your permissions. They are not a sandbox. Imports change the project's cache; test or startup scripts can also write game data. Use a scratch checkout and a disposable game profile when needed.

```powershell
$godot = 'C:\Godot\Godot.exe'
$common = @('C:\Game', '--godot', $godot, '--allow-project-code')
python -m ai_tools godot-test-harness @common --import
python -m ai_tools godot-test-harness @common --test-script tests/run.gd
python -m ai_tools godot-test-harness @common --test-scene tests/smoke.tscn
python -m ai_tools godot-test-harness @common --smoke-frames 120
python -m ai_tools godot-test-harness @common --export-debug Android C:\EmptyBuild\game.apk
```

- `--inspect` reports the display name, startup scene, declared version and export presets without launching Godot. Settings that aren't ordinary quoted strings are returned as `null`.
- Test scripts and scenes must be inside the project and exit on their own. Use `--user-arg=--seed=42` (repeatable) to pass options supported by that project's script. The harness does not echo the command arguments in its report.
- If a test deliberately triggers and recovers from an engine error, pass `--expect-engine-error 'EXACT_LINE'` once per expected occurrence. A different error, an extra occurrence or a missing expected diagnostic still fails. Do not use this to ignore an unexplained error.
- Use `--json-result` with participating scripts to place their data in the report's `result` field. These scripts finish by printing one line starting with `GODOT_RESULT `, followed by a JSON object. Keep that line within the captured 20,000-character output tail. Missing, duplicate, or invalid data fails the run; the process status and error checks still apply.
- Startup smoke checks stop after the requested number of frames. They do not test gameplay, graphics, audio quality or phone performance.
- Either `--export-debug PRESET OUTPUT` or `--export-release PRESET OUTPUT` needs an existing empty output directory. This leaves room for Godot's extra output files without overwriting other builds. Export needs the project's configured templates, SDK and signing prerequisites; the harness doesn't install anything or publish an artifact.
- `--timeout` accepts 1-3600 seconds (300 by default). The JSON result gives `passed`, child exit status, timeout, the last 20,000 characters of each output stream, up to 100 diagnostics of each kind and, for export, whether a nonempty artifact exists. Output can contain sensitive text emitted by the project. Review it before sharing.
- Shell exit `0` means success; `2` means failure, timeout, engine error, or missing export artifact; `125` means refused/invalid input or process could not start. Argument syntax errors are reported by the command parser. The harness checks error messages even when Godot exits with status zero.

There is no MCP server for launching Godot here. An AI with shell access may call the command on a trusted project. Use the existing project tests; don't pass unreviewed third-party scripts to a local AI client.

## Active local game entry points

Use the project's directory in place of `C:\Game` above.

| Project | First command after import |
| --- | --- |
| Borebit | `--test-script tests/headless/test_phase1.gd`; its README also lists later test scripts |
| SimAntics | `--test-script tools/tests/test_nest_generator.gd` |
| Tidewright | `--test-script tests/test_rules.gd` for progression rules, or `--smoke-frames 120` for startup using a disposable profile |
