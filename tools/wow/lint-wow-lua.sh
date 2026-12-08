#!/usr/bin/env bash
set -euo pipefail

DIR=""

usage() {
  cat <<'EOF'
Usage: lint-wow-lua.sh --dir <addon-dir>

Lints WoW addon Lua files via luacheck, falling back to Python TOC + deprecated API checks.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then
  echo "--dir is required" >&2
  usage
  exit 2
fi

if command -v luacheck >/dev/null 2>&1; then
  luacheck "$DIR"
  exit $?
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
echo "luacheck not found; running Python TOC + deprecated API check."
python3 "$REPO_ROOT/harnesses/wow/toc_validator.py" "$DIR" --strict-deprecated
