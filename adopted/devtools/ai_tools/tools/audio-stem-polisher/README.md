# AudioStemPolisher

Trim leading/trailing low-level PCM, normalize stems, add short fades, and optionally make a loop by crossfading the end into the beginning. It writes ready-to-import WAV/OGG files and `audio-manifest.json`; engine loop/import flags remain project-side settings.

Built-in, dependency-free WAV workflow:

```powershell
py -3 -m ai_tools audio-stem-polisher .\RawAudio `
  --output-dir .\PolishedAudio --format wav --target-rms-dbfs -18 `
  --trim-threshold-db -58 --fade-ms 8 --loop --loop-crossfade-ms 45
```

The standard-library processor accepts uncompressed PCM WAV (8/16/24/32-bit input, 1–8 channels, up to 192 kHz) and writes 16- or 24-bit PCM. The input/output work is bounded to 128 MiB per file and 8 million decoded samples. The built-in loudness value is an **unweighted RMS dBFS estimate**, not EBU R128 LUFS. `--target-rms-dbfs` defaults to -18 dBFS; `--peak-limit-dbfs` defaults to -1 dBFS. Fades and silence thresholds are explicit local choices, not universal mastering settings.

For OGG, non-WAV input, or EBU loudnorm, pass the path to an already installed ffmpeg executable:

```powershell
py -3 -m ai_tools audio-stem-polisher .\RawAudio `
  --output-dir .\PolishedAudio --format both --ffmpeg 'C:\Tools\ffmpeg.exe' `
  --target-lufs -16 --peak-limit-dbfs -1.5
```

ffmpeg/sox are not bundled or installed by this repo. `--target-lufs` uses ffmpeg's `loudnorm` filter; it is the only mode that requests LUFS processing. Audio decoding/encoding is done by the explicitly selected child process with `shell=False` and a per-invocation timeout; codecs can have their own vulnerabilities. The tool does not write loop metadata into Godot/Unity project files.

Outputs use the source-relative filename plus `.polished.wav`/`.polished.ogg` under `audio/`; source files are never replaced. `audio-manifest.json` records hashes, trim counts, RMS/peak estimates, gain, fades, loop crossfade, output format, and optional ffmpeg loudnorm measurements. `--format ogg` and `both` require `--ffmpeg`. Exit `0` completes all files; `2` reports setup/file-processing errors or argparse syntax errors. Listen-check ambience/loop points before shipping.
