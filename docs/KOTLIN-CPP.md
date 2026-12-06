# Kotlin / C++ development

## Kotlin (JVM + Android)

| Task | Tool |
| --- | --- |
| Scaffold a Gradle Kotlin project (kts DSL) | `tools/kotlin/new-kotlin-project.sh` |
| Compile a single file / run a script with kotlinc | `tools/kotlin/kotlinc-run.sh` |
| Gradle build (assembleRelease / test) for Android or JVM | `tools/kotlin/gradle-build.sh` |

Android Kotlin builds reuse the same SDK/NDK setup as Godot:
`tools/android-ndk/sdkmanager-install.*`, `install-android-ndk.*`.
Templates: `templates/kotlin/build.gradle.kts`, `settings.gradle.kts`.

## C++ (host + Android via NDK)

| Task | Tool |
| --- | --- |
| Configure a host CMake build using vendored CPM | `tools/cpp/cmake-configure-host.(ps1\|sh)` |
| Build a host CMake project | `tools/cpp/cmake-build-host.(ps1\|sh)` |
| Run CTest tests | `tools/cpp/run-ctest.sh` |
| Format check with clang-format (if installed) | `tools/cpp/clang-format-check.sh` |
| Android cross-build | `tools/android-ndk/configure-cmake-android.*` |

Vendored libraries (see `vendor/README.md`) ready to drop into any CMake/C++
project: **stb** (images/fonts/audio), **imgui** (debug UIs/tools), **spdlog**
(header-only logging, bundles fmt), **nlohmann/json** (JSON), **flatbuffers**
(fast serialization — pair with `vendor/cpm/CPM.cmake` for anything else).

Example host CMake using vendored code: `templates/cpp/CMakeLists.host.txt`.
