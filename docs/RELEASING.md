# Releasing checklist (Android / desktop)

Run through this before shipping a build. The repo tools cover most steps.

## 1. Version bump

```powershell
.\tools\godot\bump-version.ps1 -ProjectDir "C:\src\mygame" -Preset "Android" -VersionName "1.2.0" -VersionCode 12
```

```bash
bash tools/godot/bump-version.sh --project . --preset Android --version-name 1.2.0 --version-code 12
```

Also update `package/unique_name` stability (never change it after first Play
Store upload) and the changelog.

## 2. Assets

```powershell
.\tools\asset-pipeline\check-assets.ps1 -Path "C:\src\mygame\assets" -MaxDimension 4096 -Strict
.\tools\asset-pipeline\optimize-images.ps1 -Path "C:\src\mygame\assets" -InPlace
.\tools\asset-pipeline\strip-image-metadata.ps1 -Path "C:\src\mygame\assets" -InPlace
.\tools\asset-pipeline\normalize-audio.ps1 -Path "C:\src\mygame\assets\audio" -Format ogg
```

## 3. Validate + export

```bash
bash tools/godot/lint-gdscript.sh --project .
bash tools/godot/validate-project.sh --project .
bash tools/godot/export-all-presets.sh --project . --out build/exports
```

## 4. Android-specific release steps

- Fill `keystore/release*` in a **local, untracked** copy of the preset (or via
  CI secrets) — see `docs/SECURITY.md`.
- Build an AAB for Play Store (`gradle_build/export_format=1` in the preset) or
  APK for sideloading.
- Test on a real arm64 device:
  ```powershell
  .\tools\android-ndk\adb-helpers.ps1 -Action Install -Apk build\android\game.apk
  .\tools\android-ndk\adb-helpers.ps1 -Action Logcat -Tag godot
  ```
- If it crashes natively: capture logcat, then
  `tools/android-ndk/symbolize-ndk-crash.sh --log crash.log --so-dir <unstripped .so dir>`.
- Strip release `.so`s before packaging if you built them yourself:
  `tools/android-ndk/strip-so.sh --dir android/native/build-android`.

## 5. CI parity

Run `tools/ci/run-ci-locally.sh` so the exact CI steps (validate → export →
artifact) pass before pushing. The GitHub workflows in
`tools/ci/workflows/` then produce the same artifacts on every push/PR.

## 6. Tag

```bash
git tag -a v1.2.0 -m "v1.2.0"
git push origin v1.2.0
```
