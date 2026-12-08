# vendor/ — locally hosted libraries and code

Everything here is **stored in this repository** so agents and builds can use
it offline. Third-party licenses ship next to each package; original aitools
code is under `vendor/aitools-orig/` and uses the repository MIT license.

| Path | What | License |
| --- | --- | --- |
| `vendor/stb/` | stb single-header libraries: `stb_image.h`, `stb_image_write.h`, `stb_truetype.h`, `stb_rect_pack.h`, `stb_vorbis.c`, `stb_ds.h` | Public domain / MIT (`vendor/stb/LICENSE`) |
| `vendor/cpm/CPM.cmake` | CPM.cmake v0.40.2 — CMake package manager, single file | MIT (`vendor/cpm/LICENSE`) |
| `vendor/imgui/` | Dear ImGui core (`imgui.h/.cpp`, draw/widgets/tables/demo) + GLFW & OpenGL3 backends | MIT (`vendor/imgui/LICENSE`) |
| `vendor/spdlog/` | spdlog v1.x headers (header-only logging, bundles fmt) | MIT (`vendor/spdlog/LICENSE`) |
| `vendor/flatbuffers/` | FlatBuffers `flatbuffers/*.h` headers | Apache-2.0 (`vendor/flatbuffers/LICENSE`) |
| `vendor/json/json.hpp` | nlohmann/json single header | MIT (`vendor/json/LICENSE`) |
| `vendor/godot-addons/asset_check/` | Godot-AssetCheck addon (pre-export asset audit; run via `tools/godot/asset-check.sh`) | MIT (LICENSE included) |
| `vendor/godot-addons/brackeys_particle_controls/` | Brackeys particle editor controls addon | MIT (LICENSE included) |
| `vendor/godot-addons/editor_tweaks/` | CreateActor editor addon | MIT (LICENSE included) |
| `vendor/userstyles/feedly-clean-sidebar.user.js` | Example userscript (feedly-clean-sidebar) | MIT (LICENSE included) |
| `vendor/prompts/` | Agent prompt assets: 3dcodeverse 3D-gen system prompts + eval batteries; cyclopsctl handover prompt / skill / config | Apache-2.0 / MIT (licenses included, see `vendor/prompts/README.md`) |
| `vendor/forgestat/` | forgeStat env example (its CI workflows are copied to `templates/ci/rust-*.yml`) | MIT (LICENSE included) |

## Using the vendored code

CMake (works with the NDK toolchain scripts in `tools/android-ndk/`):

```cmake
# path from your game repo's CMakeLists to this repo's vendor dir, e.g.:
include(${CMAKE_CURRENT_SOURCE_DIR}/../aitools/vendor/cpm/CPM.cmake)
```

C/C++ (stb):

```c
#define STB_IMAGE_IMPLEMENTATION
#include "vendor/stb/stb_image.h"
```

## Self-hosting rule

This repo hosts everything it can. The **only** external references allowed are
items that cannot be created, copied, or stored in a git repo — i.e. large
binaries and installer-managed tools. Those are listed in
[docs/RESOURCES.md](../docs/RESOURCES.md) under "External-only" and are fetched
by the scripts in `tools/` at install time. Do not add new external links to
docs or scripts; vendor the content instead.

## Expanded Vendored Libraries & Addons

| Path | What | License |
| --- | --- | --- |
| `vendor/wow/LibStub/` | WoW addon library versioning stub | MIT (`LICENSE`) |
| `vendor/wow/LibSerialize/` | WoW Lua serialization library | MIT (`LICENSE`) |
| `vendor/wow/LibDeflate/` | Pure-Lua deflate/inflate compression for WoW | Zlib (`LICENSE.txt`) |
| `vendor/wow/UTF8/` | UTF-8 string utilities for WoW addons | MIT (`LICENSE`) |
| `vendor/wow/LibSHA1/` | Pure-Lua SHA-1 library for WoW addons | MIT (`LICENSE`) |
| `vendor/wow/LibPubSub-1.0/` | Embeddable pub/sub library for WoW addons | MIT (`license.txt`) |
| `vendor/windows/doctest/` | Single-header C++ unit testing (`doctest.h`) | MIT (`LICENSE`) |
| `vendor/windows/cxxopts/` | Single-header C++ CLI option parser (`cxxopts.hpp`) | MIT (`LICENSE`) |
| `vendor/windows/utest/` | Single-header C/C++ unit testing (`utest.h`) | Unlicense (`LICENSE`) |
| `vendor/windows/ordered-map/` | Header-only C++ ordered hash map/set (`tsl/`) | MIT (`LICENSE`) |
| `vendor/godot-addons/debug_menu/` | Godot 4 FPS/frametime/hardware debug overlay | MIT (`LICENSE`) |
| `vendor/godot-addons/godot_state_charts/` | Godot 4 hierarchical state charts addon | MIT (`LICENSE`) |
| `vendor/godot-addons/gd_yafsm/` | Godot 4 visual finite state machine addon | MIT (`LICENSE`) |
| `vendor/windows/tomlplusplus/` | Single-header C++ TOML parser (`toml.hpp`) | MIT (`LICENSE`) |
| `vendor/windows/magic_enum/` | Header-only C++ enum reflection (`magic_enum.hpp`) | MIT (`LICENSE`) |
| `vendor/windows/cpp-httplib/` | Single-header C++ HTTP/HTTPS library (`httplib.h`) | MIT (`LICENSE`) |
| `vendor/windows/argparse/` | Single-header C++17 CLI parser (`argparse.hpp`) | MIT (`LICENSE`) |
| `vendor/windows/cjson/` | Ultralightweight C JSON parser (`cJSON.c/.h`) | MIT (`LICENSE`) |
| `vendor/windows/logc/` | Tiny C logging library (`log.c/.h`) | MIT (`LICENSE`) |
| `vendor/rust/pico-args/` | Zero-dependency Rust CLI argument parser | MIT (`LICENSE`) |
| `vendor/rust/fastrand/` | Fast zero-dependency Rust random number generator | Apache-2.0 / MIT (`LICENSE-APACHE`, `LICENSE-MIT`) |
| `vendor/go/gjson/` | Single-file Go JSON path parser (`gjson.go`) | MIT (`LICENSE`) |
| `vendor/go/color/` | Go ANSI terminal color package (`color.go`) | MIT (`LICENSE.md`) |
| `vendor/python/bottle/` | Single-file Python WSGI micro web framework (`bottle.py`) | MIT (`LICENSE`) |
| `vendor/python/tomli/` | Pure-Python TOML 1.0 parser (`tomli`) | MIT (`LICENSE`) |
| `vendor/aitools-orig/cpp/` | Original C++20 single-header libs (`aitools_spsc_ring.h`, `aitools_wav.h`, `aitools_math.h`, `aitools_ini.h`) | MIT (`LICENSE`) |
| `vendor/aitools-orig/python/` | Original zero-dep Python modules (`tiny_ecs.py`, `tiny_fsm.py`, `tiny_retry.py`) | MIT (`LICENSE`) |
