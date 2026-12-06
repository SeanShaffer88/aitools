# Resources — self-hosted policy

**Rule: everything this repo uses is hosted inside the repo.** No doc, script,
or template may reference an external resource unless that resource cannot be
created, copied, or stored in git (i.e. large binaries and installer-managed
tools). Those few exceptions are listed at the bottom of this file and are
fetched only by the install scripts in `tools/`.

**Scope split:** aitools is the exhaustive *toolbox* (actual files: tools,
templates, vendored code, assets). The exhaustive *library of references and
info* lives in the separate DevTools repo — keep the two from overlapping.

## Vendored in this repo (use these — offline, no links)

| Path | What | Used by |
| --- | --- | --- |
| `vendor/stb/` | stb single-header C libs (image, image_write, truetype, rect_pack, vorbis, ds) + LICENSE | native/C++ tools, asset tooling |
| `vendor/cpm/CPM.cmake` | CPM.cmake v0.40.2 + LICENSE | CMake dependency management in `tools/android-ndk/` and `tools/cpp/` projects |
| `vendor/imgui/` | Dear ImGui core + GLFW/OpenGL3 backends + LICENSE | C++ debug UIs and tools |
| `vendor/spdlog/` | spdlog v1.x headers (bundles fmt) + LICENSE | C++ logging |
| `vendor/json/json.hpp` | nlohmann/json single header + LICENSE | C++ JSON (saves, localization) |
| `vendor/flatbuffers/` | FlatBuffers headers + LICENSE | fast C++ serialization |
| `templates/` | Godot export presets (Android/Windows/Linux/Web/CI), Gradle/manifest/proguard, CMakeLists, Unity EditorBuild, PortableApps appinfo/installer.ini, HTML, userstyle, Python pyproject, Kotlin Gradle KTS, host CMake | copy into projects |
| `tools/` | all scripts (installers, asset pipeline, NDK/CMake, Godot, Unreal, Unity, localization, save-game, publishing, profiling, testing, Windows, Python, web, userstyles, PortableApps, Kotlin, C++, CI) | agents run these directly; index in `tools/manifest.json` |
| `vendor/godot-addons/` | Godot editor addons (asset_check, brackeys_particle_controls, editor_tweaks) + licenses | copy `addons/` into a game project |
| `vendor/userstyles/` | example userscript (feedly-clean-sidebar) + license | reference for `tools/userstyles/` |
| `vendor/prompts/` | agent prompt assets copied from reference repos (3dcodeverse 3D-gen prompts + eval batteries, cyclopsctl handover/skill/config) + licenses | drop into agent workflows |
| `vendor/forgestat/` + `templates/ci/rust-*.yml` | forgeStat env example + Rust CI/release workflow templates | `tools/ci/` and Rust projects |

## External-only — cannot be created/copied/stored in this repo

These are binaries or installer-managed tools. They are **not** referenced from
docs prose; the only place their download locations appear is inside the
install scripts/CI workflows that fetch them. Install via:

| Item | Why external | Installed by |
| --- | --- | --- |
| Godot editor / headless binary + export templates (`.tpz`) | large binaries | `tools/download-common-tools.ps1` (winget), CI workflows |
| Android NDK zip | large binary | `tools/android-ndk/install-android-ndk.(ps1\|sh)` |
| Android SDK cmdline-tools & packages | installer-managed | `tools/android-ndk/sdkmanager-install.(ps1\|sh)` |
| JDK 17, Git, Python, Node, FFmpeg, ImageMagick, etc. | installer-managed packages | `tools/download-common-tools.(ps1\|sh)` (winget/brew/apt) |
| Unreal Engine / Unity editors | licensed large binaries | vendor installers; build via `tools/unreal/`, `tools/unity/` |
| steamcmd | Valve-distributed binary | `tools/publishing/steam-upload.ps1` expects it on PATH |
| butler (itch.io) | installer-managed binary | `tools/publishing/itch-upload.sh` expects it on PATH |
| gdUnit4 addon | large addon dropped into a game project | `tools/testing/run-gdunit.sh` detects `addons/gdunit4` in the game |
| Tracy profiler integration | requires custom engine build | `docs/PROFILING.md` |

## Engine/library source code

Full engines and frameworks (Godot, Unreal, Unity, libGDX, raylib, SDL, …) are
far too large to store in this repo and fall under the external-only rule above.
Use their official installers, then drive them with the scripts in `tools/`.
The small, permissively-licensed pieces that *can* be stored (stb, CPM.cmake)
are already vendored under `vendor/` — extend that directory instead of adding
links.
