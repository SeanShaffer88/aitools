# Kotlin and C++ development

## Kotlin and Android

- `tools/kotlin/`: Gradle/kotlinc helpers, Kotlin lint, and JSON-to-data-class generation.
- `templates/kotlin/`: Gradle starter plus original game utilities in `game-utils/`.
- `templates/android-kotlin-cpp/`: standalone Android Kotlin + C++ JNI app and game audio/physics kit.
- `tools/android-ndk/`: SDK/NDK installation, CMake Android builds, JNI inspection, and device helpers.
- `harnesses/android/validate_android_jni.py`: checks Kotlin external declarations against native JNI exports.

## C++

- `tools/cpp/`: host CMake configure/build, CTest, formatting, header checks, and CMake generation.
- `templates/cpp/`: host CMake starter wired to local vendored dependencies.
- `vendor/aitools-orig/cpp/`: original MIT C++20 SPSC ring, WAV writer/sine generator, Vec2/Vec3 math, and INI parser.
- `vendor/windows/`: permissively licensed C/C++ utility libraries; see `vendor/README.md`.

## Game audio and physics

`templates/android-kotlin-cpp/game-audio-physics/` has a C++20 2D AABB physics
world, stereo PCM tone mixer, CMake build, and Kotlin JNI bridge. Its runnable
C++ test is `tutorials/godot-android/03-shaders-and-audio-physics/verify.sh`.

Run `bash tools/ci/run-all-checks.sh` for current cross-repo checks.
