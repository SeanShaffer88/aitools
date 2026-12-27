# MediaStreamSource encoder probe (Windows 11 x64)

A standalone .NET 10 test of Media Foundation media-type negotiation and H.264 encoding. It constructs deterministic, synthetic BGRA8 buffers in memory. It does not capture the screen, open a camera or audio device, read an app profile or external media, or change the machine configuration. No third-party packages are declared. The installed .NET SDK must have Windows targeting support available.

## Build

Use an approved local SDK and package cache (or reviewed package sources if the Windows targeting pack is not cached). Set `DOTNET_GENERATE_ASPNET_CERTIFICATE=false` and keep build/cached dependencies in your own development workspace. No codec or driver changes are needed. From this folder:

```powershell
dotnet restore --source <approved-local-package-cache> --packages <scratch-package-cache> -p:NuGetAudit=false
dotnet build -c Release --no-restore
```

The `global.json` selects .NET 10.0.100 or a later installed .NET 10 feature band. Run only on Windows 11 x64.

## Synthetic matrix

Select a **new** scratch root you own, then run both requested hardware and software modes. Each probe gets a separate new empty folder. Redirect evidence outside the per-case folder so it remains empty before the probe starts.

```powershell
$root = Read-Host 'New absolute scratch directory'
if (Test-Path -LiteralPath $root) { throw 'Choose a new directory' }
New-Item -ItemType Directory -Path $root | Out-Null
$exe = '.\bin\Release\net10.0-windows10.0.19041.0\MediaStreamSourceEncoderProbe.exe'
foreach ($mode in 'hw','sw') {
  foreach ($case in '320x220-10fps','640x360-15fps','640x360-10fps','320x224-10fps') {
    $name = "$mode-$case"
    $dir = New-Item -ItemType Directory -Path (Join-Path $root $name)
    & $exe $mode $case $dir.FullName | Set-Content -LiteralPath (Join-Path $root "$name.json")
    "exit=$LASTEXITCODE" | Set-Content -LiteralPath (Join-Path $root "$name.exit.txt")
  }
}
```

`hw` and `sw` mean the **requested** hardware acceleration setting, not observed transform identity. Cases are 320×220 and 320×224 at 10 fps for 2 seconds, and 640×360 at 10/15 fps for 3 seconds, all packed top-down BGRA8 to H.264 MP4 video-only at 1 Mbps. The positive default stride is set explicitly; four asymmetric colored quadrants and a center brightness marker are deterministic. Each sample owns its bytes. No frame delivery depends on screen capture.

Exit 0 means the probe completed with a nonempty final clip and expected number of supplied samples; independent decode is still required. Exit 1 means runtime rejection/failure, no final clip, and possibly an explicitly named owned partial. Exit 2 means invalid usage. A 30-second cancellation budget bounds prepare/transcode; enforce a separate 45-second process deadline for unattended work. JSON records phase, HRESULT, requested acceleration, counts, expected dimensions/rate/duration, successful output hash, and no personal paths or message contents. Failed attempts may retain an owned partial for inspection.

## Independent decode

Use already approved local FFmpeg and ffprobe binaries. `verify-output.py` checks the probe JSON and only the expected synthetic output file, its hash and H.264 network-disabled decode. For success it requires exact dimensions, decoded frame count, duration within 0.35 seconds, no audio stream, quadrant colors within 38 per channel on every frame, and bright/dark marker states. It reports actual marker transitions. For a reported failure it verifies no final output exists; this is useful negative evidence, not a successful encode.

```powershell
python -B verify-output.py --result (Join-Path $root 'sw-320x220-10fps.json') `
  --case-dir (Join-Path $root 'sw-320x220-10fps') `
  --ffmpeg <approved-ffmpeg-exe> --ffprobe <approved-ffprobe-exe>
python -B test_verify_output.py
```

The validator consumes only the generated fixture files. Use the JSON and clip from the same run. Do not point it at personal or unrelated media. Record exact executable hash, OS build and test configuration locally. Public examples should include only generic, synthetic outcomes, not raw machine logs or private paths.

## Interpretation and limits

- Repeated `hw` failure and `sw` success for a matched tuple points to the acceleration request in the test environment, not necessarily a specific transform or universal hardware defect. A dimension-dependent difference warrants further controlled tests, not silent crop changes.
- Passing both arms does not prove an application records. Frame delivery, WGC, D3D11 surfaces, recorder lifecycle, UI, capture permissions, audio and camera are outside this test.
- This is a synthetic buffer/descriptor/encoder probe; it cannot replace actual native recording, user interaction, installer, portability or release qualification.
