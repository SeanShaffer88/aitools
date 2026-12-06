# Android native notes (Godot 4 + NDK/CMake)

Quick reference for wiring native C/C++ code into a Godot Android build.
Verify exact option names against the docs for your Godot version — plugin
mechanics changed between 4.2 and 4.3.

## 1. Layout for a Godot Android plugin

```
mygame/
├── project.godot
├── export_presets.cfg          ← Android preset (see templates/godot/)
└── android/
    ├── build/                   ← optional custom Gradle files (merged in)
    │   ├── build.gradle
    │   ├── settings.gradle
    │   └── src/main/AndroidManifest.xml
    ├── plugins/
    │   └── MyPlugin/            ← one folder per plugin (Godot 4.2+)
    │       ├── myplugin.aar     ← prebuilt AAR, or
    │       ├── src/...          ← sources built by your own CMake/Gradle step
    │       └── MyPlugin.gd      ← GDScript wrapper exposing the native API
    └── native/                  ← C/C++ sources built with the NDK
        ├── CMakeLists.txt
        └── src/
```

- Drop AARs under `android/plugins/<Name>/`; Godot 4.2+ auto-generates a
  `plugins/<Name>` checkbox in the Android export preset. Enable it there.
- Custom Gradle files in `android/build/` are merged into the generated Gradle
  project — use `build.gradle` for extra dependencies and
  `src/main/AndroidManifest.xml` for manifest entries.
- Register GDExtension/GDExtension-style natives so GDScript can call them;
  keep the public surface in `MyPlugin.gd`.

## 2. Building the native library with the NDK

Use the repo helpers instead of hand-rolling CMake invocations:

```powershell
.\tools\android-ndk\install-android-ndk.ps1                      # once per machine
.\tools\android-ndk\configure-cmake-android.ps1 -ProjectDir android\native -Abi arm64-v8a -ApiLevel 24
.\tools\android-ndk\build-cmake-android.ps1 -BuildDir android\native\build-android
```

```bash
bash tools/android-ndk/install-android-ndk.sh --revision r27c
bash tools/android-ndk/configure-cmake-android.sh --project android/native --abi arm64-v8a --api-level 24
bash tools/android-ndk/build-cmake-android.sh --build-dir android/native/build-android
```

The configure step uses `$ANDROID_NDK_ROOT/build/cmake/android.toolchain.cmake`
with `ANDROID_ABI`, `ANDROID_PLATFORM=android-24`, and `ANDROID_STL=c++_shared`.
Copy the resulting `.so` into `android/plugins/<Name>/` (or reference it from
Gradle) so the export packages it under `lib/<abi>/`.

## 3. ABI guidance

- Ship **arm64-v8a** always (Google Play requirement since Aug 2019 for new
  apps/updates).
- Add **armeabi-v7a** only if you support 32-bit devices.
- x86/x86_64 are for emulators and dev only — exclude from release builds.
- Run `tools/android-ndk/list-android-abis.ps1` for the cheat sheet and the
  Gradle `abiFilters` snippet.

## 4. Debugging native crashes

```powershell
adb logcat -d > crash.log
.\tools\android-ndk\symbolize-ndk-crash.ps1 -LogFile crash.log -SoDir android\native\build-android
```

The script pipes the logcat backtrace through `ndk-stack -sym <dir>`; point
`-SoDir` at the directory containing the unstripped `.so` files (keep a copy of
release `.so`s with symbols — Godot export templates ship unstripped libs in
the debug APK, and `lib/<abi>/*.so` from a debug build works).

## 5. Godot-specific gotchas

- Godot 4 Android requires **min SDK 24** (Android 7.0) as of 4.3.
- The export needs **JDK 17** on PATH (`java`/`keytool`) and a debug keystore
  at `~/.android/debug.keystore` unless the preset points elsewhere.
- Export templates must match the editor version exactly (e.g. editor
  4.4.1-stable needs the 4.4.1-stable `.tpz`).
- For release builds, never commit `keystore/release*` values — inject them
  from CI secrets / a git-ignored local preset override.
