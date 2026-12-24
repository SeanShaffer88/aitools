# Game development: Godot 4 and Kotlin/C++

Game-development support in this repo is intentionally limited to Godot 4 and
Kotlin/C++. Unreal and Unity are not supported. Windows builds target Windows
11 x64; Android ABI targets are handled separately.

## Godot 4

- `templates/godot/starter-2d-game/` and `starter-3d-mobile/`: project starters.
- `templates/godot/gdextension-cpp/`: C++ GDExtension starter.
- `templates/godot/android-plugin-kotlin/`: Kotlin/C++ Android plugin starter.
- `templates/godot/shaders/`: 9 reusable 2D/3D shaders.
- `tools/godot/`: scaffold, validate, export, packaging, and project helpers.
- `harnesses/godot/` and `tutorials/godot-android/`: offline validation and runnable examples.
- `vendor/godot-addons/`: permissively licensed addons; each package carries its license.

- [Gamegate](GAMEGATE.md): non-interactive static scene lint, bounded synthetic
  combat fixture, and artifact SHA-256 integrity checks. No Godot execution.

## Android Kotlin/C++

- `templates/android-kotlin-cpp/`: standalone JNI starter and game audio/physics kit.
- `tools/android-ndk/`: SDK/NDK setup, CMake, JNI, device, and crash helpers.
- `templates/kotlin/game-utils/`: fixed timestep, object pool, and event bus.
- `docs/KOTLIN-CPP.md`: language and native build workflows.

## Validate

Run `bash tools/ci/run-all-checks.sh`. The Godot/JNI validators and the native
C++20 audio/physics tests run in its Godot/Android suite.
