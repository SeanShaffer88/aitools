#!/usr/bin/env bash
set -euo pipefail

PROJECT=. VENV=.venv PYTHON=python3 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: setup-venv.sh [--project DIR] [--venv .venv] [--python python3] [--dry-run]

Creates a venv and installs requirements.txt if present.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --venv) VENV="${2:?--venv needs a value}"; shift 2 ;;
    --python) PYTHON="${2:?--python needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$PYTHON" >/dev/null 2>&1 || { echo "$PYTHON not found; install Python first" >&2; exit 1; }
ROOT="$(cd "$PROJECT" && pwd)"
VENV_PATH="$ROOT/$VENV"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] $PYTHON -m venv $VENV_PATH"
  [[ -f "$ROOT/requirements.txt" ]] && echo "[dry-run] $VENV_PATH/bin/pip install -r $ROOT/requirements.txt"
  exit 0
fi

if [[ ! -d "$VENV_PATH" ]]; then
  "$PYTHON" -m venv "$VENV_PATH"
  echo "Created venv: $VENV_PATH"
else
  echo "Venv already exists: $VENV_PATH"
fi
if [[ -f "$ROOT/requirements.txt" ]]; then
  "$VENV_PATH/bin/pip" install -r "$ROOT/requirements.txt"
  echo "Installed requirements.txt"
fi
echo "Activate with: source $VENV_PATH/bin/activate"
