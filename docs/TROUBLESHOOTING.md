# Troubleshooting

Common failures when using this toolbox, with the exact fix.

## Installers

| Symptom | Cause | Fix |
| --- | --- | --- |
| `winget was not found` | App Installer not installed / old Windows | Install "App Installer" from the Microsoft Store, then re-run `tools/download-common-tools.ps1` |
| `winget exited with code ...` for one package | Package id changed or requires elevation | Run the script from an Administrator terminal; install that one package manually |
| `command not found` right after install | New PATH not loaded | Open a **new** terminal, then verify per `docs/PREREQUISITES.md` |

## Godot

| Symptom | Cause | Fix |
| --- | --- | --- |
| `No export templates found` / export fails instantly | Templates version ≠ editor version | Download the `.tpz` matching your exact Godot version into the editor's export-templates dir |
| Export fails with keystore errors | Missing/incorrect debug keystore | `tools/android-ndk/create-debug-keystore.ps1` (or the keytool one-liner in PREREQUISITES) |
| `ClassDB` / script errors on `--import` | Broken GDScript | Run `tools/godot/lint-gdscript.sh` / `validate-project.sh` to get the first error |
| APK installs but crashes at launch | Missing permission or arm64-only mismatch | Check `adb logcat` via `tools/android-ndk/adb-helpers.ps1 -Action Logcat`; ensure `architectures/arm64-v8a=true` |
| Export path ignored | Preset `export_path` wins in the editor UI; CLI arg must be passed correctly | Pass `--output` explicitly to `tools/godot/export-android.sh` |

## Android NDK / CMake

| Symptom | Cause | Fix |
| --- | --- | --- |
| `android.toolchain.cmake not found` | `ANDROID_NDK_ROOT` unset or wrong | `tools/android-ndk/install-android-ndk.ps1 -SetEnvVar`, new terminal, re-run configure |
| `No CMAKE_CXX_COMPILER could be found` | NDK version too old for the CMake in use | Use NDK r27c+ and CMake 3.22+ (both in PREREQUISITES) |
| Undefined `Java_*` symbols at runtime | Wrong JNI function naming / missing `extern "C"` | Inspect with `tools/android-ndk/inspect-so.ps1 -SoFile x.so` |
| Crash logs show only addresses | Stripped `.so` | Symbolize with `tools/android-ndk/symbolize-ndk-crash.ps1 -SoDir <unstripped dir>` |

## Asset pipeline

| Symptom | Cause | Fix |
| --- | --- | --- |
| `magick` / `ffmpeg` not found | Not installed or PATH stale | `tools/download-common-tools.ps1`, new terminal |
| Huge PNGs after optimize | Source is photographic | Use JPEG/WebP for photos; PNG only for pixel art/UI (`tools/asset-pipeline/optimize-images.ps1`) |
| Audio still clipping after normalize | True peak setting too high | Lower `-TruePeak` to `-2.0` or below |

## CI

| Symptom | Cause | Fix |
| --- | --- | --- |
| Workflow not triggering | `paths:` filter doesn't match changed files | Adjust the `paths:` list in `tools/ci/workflows/*.yml` |
| `sdkmanager: command not found` in Actions | setup-android didn't expose it | Use `android-actions/setup-android@v3` then call `sdkmanager` from `$ANDROID_SDK_ROOT/cmdline-tools/latest/bin` |
| Artifact missing | Export wrote to a different path | Check `APK_PATH` env matches `--output` in the workflow |
