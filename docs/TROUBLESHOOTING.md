# Troubleshooting

Start with the exact tool's help and stderr. Find current tool paths in
`tools/manifest.json`; use `docs/AI-CATALOG.json` to find the matching domain.

| Symptom | Check |
| --- | --- |
| `winget` missing or package installation fails | Install/update App Installer; reopen the terminal; see `docs/PREREQUISITES.md`. |
| Commands not found after installation | Open a new terminal and verify PATH; see `tools/utils/ensure-on-path.ps1`. |
| Godot export templates missing | Match installed export templates to the exact Godot editor version. |
| Android JNI symbols unresolved | Compare Kotlin `external` declarations and native exports with `harnesses/android/validate_android_jni.py`; check `extern "C"` and symbol names. |
| Android app crashes after install | Capture device logs with `tools/android-ndk/adb-helpers.*`; do not commit logs containing user/device data. |
| Windows project unexpectedly targets another architecture | Run `tools/windows/audit-no-arm64.*`; Windows templates target x64. Android ABI options are separate. |
| Web API container unhealthy | Check container logs, `/health`, port mappings, Compose health dependencies, and local env configuration. Never paste credentials into logs. |
| Localization validation fails | Compare missing/extra keys and placeholder tokens against the base locale. |
| Save validation/checksum fails | Preserve the original file, verify its version, then migrate a copy and validate the output. |
| Cross-repo test fails | Run the failing domain harness directly; then rerun `bash tools/ci/run-all-checks.sh`. |

For unresolved failures, record command, platform, exit code, and redacted error
output. Never include secrets, private logs, or signing material.
