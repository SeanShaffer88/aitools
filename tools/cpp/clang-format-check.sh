#!/usr/bin/env bash
set -euo pipefail

PROJECT=. DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: clang-format-check.sh [--project DIR] [--dry-run]

Checks C/C++ formatting with clang-format (external-only tool from LLVM, which
download-common-tools installs). Falls back to a warning when not installed.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] clang-format --dry-run --Werror on $PROJECT/**/*.cpp,*.h"
  exit 0
fi

if ! command -v clang-format >/dev/null 2>&1; then
  echo "clang-format not found (LLVM is installed by tools/download-common-tools.ps1); skipping" >&2
  exit 0
fi

mapfile -t FILES < <(find "$PROJECT" \( -name '*.cpp' -o -name '*.h' -o -name '*.hpp' -o -name '*.c' \) -not -path '*/vendor/*' -not -path '*/build/*' | sort)
if [[ ${#FILES[@]} -eq 0 ]]; then echo "No C/C++ files found"; exit 0; fi
clang-format --dry-run --Werror "${FILES[@]}" && echo "clang-format OK" || { echo "clang-format found diffs (run clang-format -i)" >&2; exit 1; }
