# Game Development Engines (Godot 4 & Android Kotlin/C++)

This repository focuses on **Godot 4** and **Kotlin/C++** for game development (Windows 11 x64 and Android). Unreal and Unity support were dropped in v2.0.0.

## Godot 4 (`templates/godot/`, `tools/godot/`, `vendor/godot-addons/`)
- `templates/godot/starter-2d-game/` — 2D game starter (GDScript 4, typed Player + GameState)
- `templates/godot/starter-3d-mobile/` — 3D mobile starter
- `templates/godot/gdextension-cpp/` — C++20 GDExtension (Windows 11 x64 / Linux / Android, zero ARM64 Windows)
- `templates/godot/android-plugin-kotlin/` — Godot 4 Android Kotlin + C++ JNI plugin
- `templates/godot/shaders/` — 2D canvas_item shaders (`pixel_outline`, `hit_flash`, `dissolve_2d`)
- `vendor/godot-addons/` — MIT addons (`debug_menu`, `godot_state_charts`, `gd_yafsm`)
- `templates/ci/release-godot4-win-android.yml` — GitHub Actions export & release workflow

## Standalone Android Kotlin + C++ (`templates/android-kotlin-cpp/`, `tools/android-ndk/`)
- Gradle Kotlin DSL + CMake C++20 JNI bridge validated by `harnesses/android/validate_android_jni.py`
