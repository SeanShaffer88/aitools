#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: run-ctest.sh --build-dir DIR [--dry-run]

Runs CTest in a configured CMake build dir.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-dir) BUILD_DIR="${2:?--build-dir needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BUILD_DIR" ]]; then echo "--build-dir is required" >&2; usage; exit 2; fi
command -v ctest >/dev/null 2>&1 || { echo "ctest not found" >&2; exit 1; }

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ctest --test-dir $BUILD_DIR --output-on-failure"
else
  ctest --test-dir "$BUILD_DIR" --output-on-failure
fi
