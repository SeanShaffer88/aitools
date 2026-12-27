# Android interruption replay

Use this Godot 4 fixture to test a game’s touch ownership and save handling
before an emulator or phone check. The fixture is original and reads no game
saves. The adapter runs a trusted project in a subprocess, not a sandbox.

From the aitools root, use absolute adapter and engine paths:

```powershell
$runner = 'C:\Tools\DevTools\Invoke-GameplayReplay.ps1'
$godot = 'C:\Tools\Godot\Godot.exe'
$python = (Get-Command python).Source
$adapter = Join-Path $PWD 'tools/testing/android-interruption-replay.py'
$dest = Join-Path $env:TEMP ('interruption-' + [guid]::NewGuid())
& $runner -AdapterPath $python -ArgumentList @($adapter, '--godot', $godot) `
  -ScenarioPath fixtures/testing/android-interruption/scenario.json `
  -Destination $dest -ExecuteTrusted -TimeoutSeconds 20 -Json
```

The [DevTools runner](https://github.com/SeanShaffer88/DevTools/blob/main/Invoke-GameplayReplay.ps1)
checks the named assertions, four checkpoint hashes, and save/reopen equality
across two runs. The Python adapter hands a schema-1 request to Godot in a
temporary folder and prints only schema-1 JSON after a successful engine run.
An engine `ERROR:` or `SCRIPT ERROR:` diagnostic at the start of a line in
**either stdout or stderr** (including ANSI-colored prefixes) fails the adapter
with exit 1 even when Godot exits 0 and writes valid JSON. Warnings and ordinary
messages do not fail the gate. The adapter reports a bounded offending line
and emits no response JSON on failure. The prior stderr `SCRIPT ERROR:`
substring rejection is retained. The 12-second child timeout is real
elapsed time; a Godot simulation timer is not evidence of wall-clock pause or
teardown behavior. Supply the exact trusted Godot executable required by your
project and record its version separately; the adapter does not pin or install
an engine. For your project, supply
`--project` with an absolute path to a trusted test project with a
`res://replay.gd` entry point. Receive input and output files after Godot's
argument separator. Route events into the game's own handlers; do not copy the
fixture assertions unchanged if your game uses different rules.

The fixture uses Godot touch and drag objects. It checks that a second finger
lifting does not clear the first, a canceled touch cannot keep dragging, a
simulated application pause clears ownership, and a reconstructed node can
read saved progress from disk. It uses synthetic notifications and direct
handler calls, not Android's input dispatcher, Home button, OS process
termination, or real app storage. Run those separately on an approved test
device before claiming native behavior.

Run the engine-free fake-subprocess checks on Linux or Windows:

```bash
python harnesses/testing/test_android_interruption_replay.py --diagnostics-only
```

For the fixture's positive and negative checks, including two real-engine
injections which write valid JSON and exit 0 despite a diagnostic, run
`python harnesses/testing/test_android_interruption_replay.py <absolute-godot-exe>`.
These tests do not verify Android device dispatch, process teardown, or timing
across focus loss; those remain separate native acceptance checks.
