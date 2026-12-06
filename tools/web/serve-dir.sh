#!/usr/bin/env bash
set -euo pipefail

DIR=. PORT=8000 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: serve-dir.sh [--dir DIR] [--port 8000] [--dry-run]

Serves a directory over HTTP with Python's stdlib server (localhost only).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --port) PORT="${2:?--port needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
ROOT="$(cd "$DIR" && pwd)"
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] python3 -m http.server $PORT --bind 127.0.0.1 --directory $ROOT"
else
  echo "Serving $ROOT at http://127.0.0.1:$PORT (Ctrl+C to stop)"
  python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$ROOT"
fi
