#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}" TEST_DIR=test DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: run-gdunit.sh [--project DIR] [--test-dir DIR] [--godot PATH] [--dry-run]

Runs gdUnit4 tests headless. Requires the gdUnit4 addon at <project>/addons/gdunit4.
Falls back to tools/godot/validate-project.sh when the addon is missing.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --test-dir) TEST_DIR="${2:?--test-dir needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN" >&2; exit 1; }
if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi
PROJECT="$(cd "$PROJECT" && pwd)"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ -d "$PROJECT/addons/gdunit4" ]]; then
  CMD=("$GODOT" --headless --path "$PROJECT" -s "res://addons/gdunit4/bin/GdUnitCmdTool.gd" -- --gdir "res://$TEST_DIR" --exit-code)
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] ${CMD[*]}"
  else
    "${CMD[@]}"
  fi
else
  echo "gdUnit4 addon not found at $PROJECT/addons/gdunit4 — falling back to import smoke check."
  echo "Install the gdUnit4 addon into the game project (external-only, see docs/RESOURCES.md and docs/TESTING.md)"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] bash $REPO_ROOT/tools/godot/validate-project.sh --project $PROJECT"
  else
    bash "$REPO_ROOT/tools/godot/validate-project.sh" --project "$PROJECT"
  fi
fi
