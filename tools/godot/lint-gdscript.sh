#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}"

usage() {
  cat <<'EOF'
Usage: lint-gdscript.sh [--project DIR] [--godot PATH]

Lints GDScript in a Godot project. Prefers gdformat/gdlint when installed,
falls back to a headless Godot import (which surfaces parse errors).
Install the linters:  pip install gdtoolkit   (provides gdlint + gdformat)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi
PROJECT="$(cd "$PROJECT" && pwd)"

STATUS=0
if command -v gdlint >/dev/null 2>&1; then
  echo "Running gdlint..."
  gdlint "$PROJECT" || STATUS=1
else
  echo "gdlint not found (pip install gdtoolkit); skipping"
fi

if command -v gdformat >/dev/null 2>&1; then
  echo "Running gdformat --check..."
  gdformat --check "$PROJECT" || STATUS=1
else
  echo "gdformat not found; skipping"
fi

if [[ $STATUS -eq 0 ]]; then
  echo "Falling back to headless Godot import to catch parse errors..."
  command -v "$GODOT" >/dev/null 2>&1 && "$GODOT" --headless --path "$PROJECT" --import || STATUS=1
fi

if [[ $STATUS -ne 0 ]]; then echo "Lint/import reported problems" >&2; exit 1; fi
echo "Lint OK: $PROJECT"
