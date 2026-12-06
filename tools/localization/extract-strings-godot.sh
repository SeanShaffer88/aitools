#!/usr/bin/env bash
set -euo pipefail

PROJECT=. OUT=extracted-strings.csv DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: extract-strings-godot.sh [--project DIR] [--out FILE.csv] [--dry-run]

Scans .gd files for tr("...") / tr(&"...") calls and writes a sorted CSV of
unique source strings (column: string). Feed to translators or diff against
assets/locales CSV to find missing keys.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi

STRINGS="$(grep -rhoE 'tr\((&?")([^"]+)"\)' "$PROJECT" --include='*.gd' 2>/dev/null | sed -E 's/^tr\(&?"//; s/"\)$//' | sort -u || true)"
COUNT="$(printf '%s\n' "$STRINGS" | grep -c . || true)"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would write $COUNT unique strings to $OUT"
else
  { echo "string"; printf '%s\n' "$STRINGS"; } > "$OUT"
  echo "Wrote $COUNT unique strings to $OUT"
fi
