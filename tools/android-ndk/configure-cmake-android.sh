#!/usr/bin/env bash
set -euo pipefail

PROJECT="" BUILD_DIR="" ABI=arm64-v8a API_LEVEL=24 NDK="${ANDROID_NDK_ROOT:-}" BUILD_TYPE=Release DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: configure-cmake-android.sh --project DIR [--build-dir DIR] [--abi ABI]
                                   [--api-level 24] [--ndk DIR] [--build-type Release] [--dry-run]

Configures a CMake project for Android using the NDK's android.toolchain.cmake.
  --abi         arm64-v8a (default) | armeabi-v7a | x86_64 | x86
  --api-level   Minimum Android API level (default 24, required by Godot 4.3+)
  --ndk         NDK root (default: $ANDROID_NDK_ROOT)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --build-dir) BUILD_DIR="${2:?--build-dir needs a value}"; shift 2 ;;
    --abi) ABI="${2:?--abi needs a value}"; shift 2 ;;
    --api-level) API_LEVEL="${2:?--api-level needs a value}"; shift 2 ;;
    --ndk) NDK="${2:?--ndk needs a value}"; shift 2 ;;
    --build-type) BUILD_TYPE="${2:?--build-type needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PROJECT" ]]; then echo "--project is required" >&2; usage; exit 2; fi
command -v cmake >/dev/null 2>&1 || { echo "cmake not found; install it first" >&2; exit 1; }
if [[ -z "$NDK" ]]; then echo "NDK path unknown: set ANDROID_NDK_ROOT or pass --ndk" >&2; exit 2; fi

SRC="$(cd "$PROJECT" && pwd)"
TOOLCHAIN="$NDK/build/cmake/android.toolchain.cmake"
if [[ ! -f "$TOOLCHAIN" ]]; then echo "android.toolchain.cmake not found at $TOOLCHAIN" >&2; exit 1; fi
BUILD_DIR="${BUILD_DIR:-$SRC/build-android}"
mkdir -p "$BUILD_DIR"

CMD=(cmake -S "$SRC" -B "$BUILD_DIR"
  -DCMAKE_TOOLCHAIN_FILE="$TOOLCHAIN"
  -DANDROID_ABI="$ABI"
  -DANDROID_PLATFORM="android-$API_LEVEL"
  -DANDROID_STL=c++_shared
  -DCMAKE_BUILD_TYPE="$BUILD_TYPE")
if command -v ninja >/dev/null 2>&1; then CMD+=(-G Ninja); fi

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Configured: $BUILD_DIR"
  echo "Build with: tools/android-ndk/build-cmake-android.sh --build-dir '$BUILD_DIR' --build-type $BUILD_TYPE"
fi
