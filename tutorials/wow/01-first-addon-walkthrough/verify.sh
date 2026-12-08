#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../../.." && pwd)"
python3 "$ROOT/harnesses/wow/toc_validator.py" "$DIR"
if command -v lua >/dev/null 2>&1; then
  lua "$ROOT/harnesses/wow/test_runner.lua" "$DIR" "$DIR/test_starter.lua" "$DIR/StarterAddon.toc"
else
  echo "lua not installed; TOC validation passed."
fi
