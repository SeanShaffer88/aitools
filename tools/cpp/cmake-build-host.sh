#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="" BUILD_TYPE=Release DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: cmake-build-host.sh --build-dir DIR [--build-type Release] [--dry-run]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-dir) BUILD_DIR="${2:?--build-dir needs a value}"; shift 2 ;;
    --build-type) BUILD_TYPE="${2:?--build-type needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BUILD_DIR" ]]; then echo "--build-dir is required" >&2; usage; exit 2; fi
command -v cmake >/dev/null 2>&1 || { echo "cmake not found" >&2; exit 1; }
if [[ ! -f "$BUILD_DIR/CMakeCache.txt" ]]; then echo "Not a configured build dir; run cmake-configure-host.sh first" >&2; exit 1; fi

CMD=(cmake --build "$BUILD_DIR" --config "$BUILD_TYPE" --parallel)
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Host build succeeded: $BUILD_DIR"
fi
