#!/usr/bin/env bash
set -euo pipefail

PROJECT="" BUILD_DIR="" BUILD_TYPE=Release DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: cmake-configure-host.sh --project DIR [--build-dir build] [--build-type Release] [--dry-run]

Configures a HOST (non-Android) CMake build. Uses vendored CPM if the project
includes vendor/cpm/CPM.cmake (see templates/cpp/CMakeLists.host.txt).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --build-dir) BUILD_DIR="${2:?--build-dir needs a value}"; shift 2 ;;
    --build-type) BUILD_TYPE="${2:?--build-type needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PROJECT" ]]; then echo "--project is required" >&2; usage; exit 2; fi
command -v cmake >/dev/null 2>&1 || { echo "cmake not found" >&2; exit 1; }
SRC="$(cd "$PROJECT" && pwd)"
BUILD_DIR="${BUILD_DIR:-$SRC/build}"
mkdir -p "$BUILD_DIR"

CMD=(cmake -S "$SRC" -B "$BUILD_DIR" -DCMAKE_BUILD_TYPE="$BUILD_TYPE")
if command -v ninja >/dev/null 2>&1; then CMD+=(-G Ninja); fi
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Configured host build: $BUILD_DIR"
fi
