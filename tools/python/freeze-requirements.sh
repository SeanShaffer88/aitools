#!/usr/bin/env bash
set -euo pipefail

PROJECT=. OUT=requirements.txt DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: freeze-requirements.sh [--project DIR] [--out requirements.txt] [--dry-run]

Freezes the project venv to requirements.txt (pip freeze).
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

PIP="$PROJECT/.venv/bin/pip"
if [[ ! -x "$PIP" ]]; then echo "No venv pip at $PIP; run setup-venv.sh first" >&2; exit 1; fi
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] $PIP freeze > $PROJECT/$OUT"
else
  "$PIP" freeze > "$PROJECT/$OUT"
  echo "Wrote $PROJECT/$OUT ($(wc -l < "$PROJECT/$OUT") packages)"
fi
