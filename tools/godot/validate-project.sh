#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}" FRAMES=2 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: validate-project.sh [--project DIR] [--frames N] [--godot PATH] [--dry-run]

Headless smoke check for a Godot 4 project: imports all resources, then runs the
main scene for N frames and quits. Exits non-zero if Godot reports errors.
Use in CI before exporting to catch broken scripts early.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --frames) FRAMES="${2:?--frames needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN" >&2; exit 1; }
if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi
PROJECT="$(cd "$PROJECT" && pwd)"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] $GODOT --headless --path $PROJECT --import"
  echo "[dry-run] $GODOT --headless --path $PROJECT --quit-after $FRAMES"
  exit 0
fi

echo "Importing resources..."
"$GODOT" --headless --path "$PROJECT" --import
echo "Running project for $FRAMES frame(s)..."
"$GODOT" --headless --path "$PROJECT" --quit-after "$FRAMES"
echo "Validation OK: $PROJECT"
