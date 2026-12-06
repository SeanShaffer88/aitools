#!/usr/bin/env bash
set -euo pipefail

PROJECT=. DRY_RUN=0
CMD=()

usage() {
  cat <<'EOF'
Usage: run-with-venv.sh [--project DIR] [--dry-run] -- <command...>

Runs a command with the project venv activated, e.g.:
  run-with-venv.sh --project mytool -- python -m mytool --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --) shift; CMD=("$@"); break ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ ${#CMD[@]} -eq 0 ]]; then echo "No command after --" >&2; usage; exit 2; fi
VENV="$PROJECT/.venv"
if [[ ! -d "$VENV" ]]; then echo "No venv at $VENV; run setup-venv.sh first" >&2; exit 1; fi

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] source $VENV/bin/activate && ${CMD[*]}"
else
  source "$VENV/bin/activate"
  "${CMD[@]}"
fi
