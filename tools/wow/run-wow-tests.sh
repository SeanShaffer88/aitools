#!/usr/bin/env bash
set -euo pipefail

DIR="" SPEC="" TOC=""

usage() {
  cat <<'EOF'
Usage: run-wow-tests.sh --dir <addon-dir> [--spec <test.lua>] [--toc <addon.toc>]

Runs offline WoW addon tests using harnesses/wow/test_runner.lua (or TOC validation if lua is absent).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --spec) SPEC="${2:?--spec needs a value}"; shift 2 ;;
    --toc) TOC="${2:?--toc needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then
  echo "--dir is required" >&2
  usage
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LUA_BIN="$(command -v lua || command -v luajit || true)"
if [[ -n "$LUA_BIN" && -n "$SPEC" ]]; then
  if [[ -n "$TOC" ]]; then
    "$LUA_BIN" "$REPO_ROOT/harnesses/wow/test_runner.lua" "$DIR" "$SPEC" "$TOC"
  else
    "$LUA_BIN" "$REPO_ROOT/harnesses/wow/test_runner.lua" "$DIR" "$SPEC"
  fi
else
  echo "lua/luajit not found or --spec omitted; running TOC validator."
  python3 "$REPO_ROOT/harnesses/wow/toc_validator.py" "$DIR"
fi
