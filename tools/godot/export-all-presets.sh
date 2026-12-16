#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}" OUT_ROOT=build/exports MODE=Release DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: export-all-presets.sh [--project DIR] [--out DIR] [--mode Release|Debug] [--godot PATH] [--dry-run]

Exports every preset defined in <project>/export_presets.cfg, writing each to
<out>/<preset-name>.<ext> where ext is apk for Android and exe otherwise.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --out) OUT_ROOT="${2:?--out needs a value}"; shift 2 ;;
    --mode) MODE="${2:?--mode needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN" >&2; exit 1; }
PRESETS_CFG="$PROJECT/export_presets.cfg"
if [[ ! -f "$PRESETS_CFG" ]]; then echo "No export_presets.cfg in $PROJECT" >&2; exit 2; fi

PROJECT="$(cd "$PROJECT" && pwd)"
if [[ "$MODE" == "Debug" ]]; then FLAG=--export-debug; else FLAG=--export-release; fi

mapfile -t PRESETS < <(awk -F'"' '
  /^\[preset\.[0-9]+\]/ { in_preset = 1; name = ""; platform = "" }
  in_preset && /^name=/ { name = $2 }
  in_preset && /^platform=/ { platform = $2; if (name != "") { print name "\t" platform; in_preset = 0 } }
' "$PRESETS_CFG")

if [[ ${#PRESETS[@]} -eq 0 ]]; then echo "No presets found in $PRESETS_CFG" >&2; exit 1; fi

if [[ $DRY_RUN -eq 0 ]]; then
  mkdir -p "$OUT_ROOT"
  echo "Importing project resources..."
  "$GODOT" --headless --path "$PROJECT" --import
fi
FAILED=0
for entry in "${PRESETS[@]}"; do
  name="${entry%%$'\t'*}"
  platform="${entry##*$'\t'}"
  case "$platform" in
    Android) ext=apk ;;
    *) ext=exe ;;
  esac
  out="$OUT_ROOT/${name// /_}.$ext"
  echo "Exporting '$name' ($platform) -> $out"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] $GODOT --headless --path $PROJECT $FLAG \"$name\" $out"
  else
    "$GODOT" --headless --path "$PROJECT" "$FLAG" "$name" "$out" || { echo "FAILED: $name" >&2; FAILED=1; }
  fi
done

exit "$FAILED"
