# End-to-end workflows

Copy-paste recipes that chain the tools in this repo. Paths assume a game at
`C:\src\mygame` (Windows) or `./` (Linux/macOS).

## A. Bootstrap a fresh machine

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\tools\download-common-tools.ps1                       # Administrator
.\tools\android-ndk\install-android-ndk.ps1 -SetEnvVar  # NDK r27c + ANDROID_NDK_ROOT
.\tools\android-ndk\sdkmanager-install.ps1              # platform-tools, platforms;android-35, build-tools, cmake
.\tools\android-ndk\create-debug-keystore.ps1           # ~/.android/debug.keystore
# new terminal, then verify with the commands in docs/PREREQUISITES.md
```

```bash
bash tools/download-common-tools.sh
bash tools/android-ndk/install-android-ndk.sh --revision r27c --set-env
bash tools/android-ndk/sdkmanager-install.sh
bash tools/android-ndk/create-debug-keystore.sh
```

## B. Start a new Godot game with Android support

1. Create the project with the Godot 4 editor.
2. Copy the preset: `templates/godot/export-preset-android.cfg` → append to
   `export_presets.cfg`, renumber presets.
3. Set `package/unique_name` (e.g. `com.yourstudio.yourgame`) — it is permanent.
4. Validate + first export:
   ```bash
   bash tools/godot/validate-project.sh --project .
   bash tools/godot/export-android.sh --project . --preset Android --output build/android/game.apk
   ```

## C. Prepare art/audio for shipping

```powershell
.\tools\asset-pipeline\batch-resize-images.ps1 -Path assets\raw -Width 2048 -KeepAspect -OutDir assets\textures
.\tools\asset-pipeline\make-spritesheet.ps1 -Path assets\anim\walk -Columns 8 -TileSize 64 -Output assets\sheets\walk.png -Label
.\tools\asset-pipeline\trim-borders.ps1 -Path assets\sheets -InPlace
.\tools\asset-pipeline\optimize-images.ps1 -Path assets -InPlace
.\tools\asset-pipeline\strip-image-metadata.ps1 -Path assets -InPlace
.\tools\asset-pipeline\normalize-audio.ps1 -Path assets\audio -Format ogg
.\tools\asset-pipeline\convert-video.ps1 -Path assets\video -Format mp4
.\tools\asset-pipeline\check-assets.ps1 -Path assets -MaxDimension 4096 -Strict
```

## D. Add a native Android plugin (C/C++)

1. `tools/android-ndk/configure-cmake-android.ps1 -ProjectDir android\native -Abi arm64-v8a`
2. `tools/android-ndk/build-cmake-android.ps1 -BuildDir android\native\build-android`
3. `tools/android-ndk/strip-so.ps1 -Dir android\native\build-android` (release only)
4. `tools/android-ndk/inspect-so.ps1 -Dir android\native\build-android` — confirm `Java_*` exports
5. Drop the `.so` under `android/plugins/<Name>/` per `templates/android/native-plugin-notes.md`
6. Export and test on device via `adb-helpers.ps1 -Action Install/Logcat`

## E. Cut a release

Follow `docs/RELEASING.md` end to end; CI runs the same steps via
`tools/ci/workflows/godot-android-ci.yml`.
