#!/usr/bin/env bash
set -euo pipefail

PROJECT=. PRESET=Android OUTPUT=build/android/game.apk MODE=Release GODOT="${GODOT_BIN:-godot}" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: export-android.sh [--project DIR] [--preset NAME] [--output FILE] [--mode Release|Debug]
                         [--godot PATH] [--dry-run]

Headless Godot 4 workflow: import project resources, then export the given preset.
Requires a Godot 4.x binary (GODOT_BIN env or godot on PATH) and matching export templates.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --preset) PRESET="${2:?--preset needs a value}"; shift 2 ;;
    --output) OUTPUT="${2:?--output needs a value}"; shift 2 ;;
    --mode) MODE="${2:?--mode needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN or install Godot 4.x" >&2; exit 1; }
if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi

mkdir -p "$(dirname "$OUTPUT")"
PROJECT="$(cd "$PROJECT" && pwd)"

if [[ "$MODE" == "Debug" ]]; then FLAG=--export-debug; else FLAG=--export-release; fi

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] $GODOT --headless --path $PROJECT --import"
  echo "[dry-run] $GODOT --headless --path $PROJECT $FLAG $PRESET $OUTPUT"
  exit 0
fi

echo "Importing project resources..."
"$GODOT" --headless --path "$PROJECT" --import
echo "Exporting preset '$PRESET' ($MODE)..."
"$GODOT" --headless --path "$PROJECT" "$FLAG" "$PRESET" "$OUTPUT"
if [[ ! -f "$OUTPUT" ]]; then echo "Export reported success but $OUTPUT was not created" >&2; exit 1; fi
echo "Exported $OUTPUT ($(du -h "$OUTPUT" | cut -f1))"
