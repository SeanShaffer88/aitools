# AudioBusContractChecker

Validate serialized Godot audio bus sends and AudioStreamPlayer routes against a project manifest. Optionally measure local source audio with ffmpeg's EBU R128 `loudnorm` filter for integrated loudness and true-peak headroom.

```powershell
python -m ai_tools audio-bus-contract-checker C:\Game `
  --manifest C:\Game\audio-contract.json `
  --ffmpeg C:\Tools\ffmpeg.exe
```

Manifest format (bus assignment keys are `res://scene.tscn::NodePath`):

```json
{
  "schemaVersion": 1,
  "assignments": {
    "res://scenes/level.tscn::MusicPlayer": "Music"
  },
  "loudness": {
    "res://audio/theme.ogg": {
      "targetLufs": -16.0,
      "toleranceLufs": 1.0,
      "maxTruePeakDbtp": -1.0
    }
  }
}
```

- All scanned serialized AudioStreamPlayer, AudioStreamPlayer2D and AudioStreamPlayer3D nodes need a manifest assignment. Missing/stale contracts, unknown buses, bus sends to missing buses, and literal script bus references are reported.
- With no custom layout configured, the only bus is `Master`. A configured `audio/default_bus_layout` is read from its local text resource.
- Loudness checks need an explicit regular local `--ffmpeg` path; no executable search/download occurs. ffmpeg input is limited to the local `file` protocol; it measures and writes no audio output. Tolerance defaults to 1 LU, and `maxTruePeakDbtp` is the highest allowed peak (for example, `-1.0` dBTP).
- `--timeout` is 1–3,600 seconds per measurement (default 300); `--max-files` defaults to 20,000 (maximum 50,000).

No network service or telemetry is used. Static scans cannot bind runtime-created players, script-generated buses, or instanced scene descendants to exact node-level manifest entries. Loudness is a measurement, not normalization; source files are never modified. Results contain local paths and should be reviewed before sharing.
