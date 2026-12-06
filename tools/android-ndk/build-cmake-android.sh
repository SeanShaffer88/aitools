#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="" BUILD_TYPE=Release JOBS=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: build-cmake-android.sh --build-dir DIR [--build-type Release] [--jobs N] [--dry-run]

Builds a CMake build dir previously created by configure-cmake-android.sh.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-dir) BUILD_DIR="${2:?--build-dir needs a value}"; shift 2 ;;
    --build-type) BUILD_TYPE="${2:?--build-type needs a value}"; shift 2 ;;
    --jobs) JOBS="${2:?--jobs needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BUILD_DIR" ]]; then echo "--build-dir is required" >&2; usage; exit 2; fi
command -v cmake >/dev/null 2>&1 || { echo "cmake not found; install it first" >&2; exit 1; }
if [[ ! -f "$BUILD_DIR/CMakeCache.txt" ]]; then echo "$BUILD_DIR is not a configured CMake build dir; run configure-cmake-android.sh first" >&2; exit 1; fi

CMD=(cmake --build "$BUILD_DIR" --config "$BUILD_TYPE")
if [[ "$JOBS" -gt 0 ]]; then CMD+=(--parallel "$JOBS"); else CMD+=(--parallel); fi

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Build succeeded: $BUILD_DIR"
  find "$BUILD_DIR" -name '*.so' -type f -exec ls -lh {} \;
fi
