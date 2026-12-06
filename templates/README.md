# Templates

Copy these into a game project; do not edit them in place. Paths use `~` for
the user home directory where relevant.

| Template | Use it for |
| --- | --- |
| `godot/export-preset-android.cfg` | Android APK/AAB export (Godot 4.3+) |
| `godot/export-preset-android-ci.cfg` | Same preset with CI-friendly debug signing |
| `godot/export-preset-windows.cfg` | Windows PC export |
| `godot/export-preset-linux.cfg` | Linux PC export |
| `godot/export-preset-web.cfg` | Web (HTML5) export |
| `android/build.gradle.snippet` | Custom Gradle config merged into the Godot Android build (`android/build/build.gradle`) |
| `android/settings.gradle.snippet` | Gradle settings for custom builds |
| `android/AndroidManifest.snippet.xml` | Manifest entries merged via `android/build/src/main/AndroidManifest.xml` |
| `android/proguard-rules.pro` | R8/ProGuard keep rules for release builds |
| `cmake/CMakeLists.android.txt` | CMake project for a native library consumed by a Godot Android plugin |
| `unreal/build-cook-run.example.txt` | Documented `RunUAT.bat BuildCookRun` invocation for UE5 packaging |
| `unity/EditorBuild.example.cs` | Batch-mode build entry point (`Assets/Editor/EditorBuild.cs`) |
| `localization/en.example.json` | Reference-locale JSON (ICU plural example included) |
| `localization/locales.example.csv` | Godot StringTable-style CSV locale sheet |
| `save/save-schema.example.json` | Save schema used by `tools/save-game/validate-save.ps1` and `migrate-save.ps1` |

After copying a preset into `export_presets.cfg`, renumber the `[preset.N]`
sections so they stay sequential.
