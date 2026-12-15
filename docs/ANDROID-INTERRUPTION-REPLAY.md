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
temporary folder and prints only schema-1 JSON. For your project, supply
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

For the fixture's positive and negative checks, run
`python harnesses/testing/test_android_interruption_replay.py <absolute-godot-exe>`.
