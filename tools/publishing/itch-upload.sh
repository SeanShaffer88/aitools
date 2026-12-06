#!/usr/bin/env bash
set -euo pipefail

DIR="" CHANNEL="" USER="" GAME="" BUTLER="${BUTLER:-butler}" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: itch-upload.sh --dir DIR --channel CHANNEL --user USER --game GAME [--butler PATH] [--dry-run]

Pushes a build directory to itch.io with butler.
Install butler: winget install itch.butler   |   brew install butler
Authenticate once with `butler login` (stores credentials locally, never in repo).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --channel) CHANNEL="${2:?--channel needs a value}"; shift 2 ;;
    --user) USER="${2:?--user needs a value}"; shift 2 ;;
    --game) GAME="${2:?--game needs a value}"; shift 2 ;;
    --butler) BUTLER="${2:?--butler needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

for v in DIR CHANNEL USER GAME; do
  if [[ -z "${!v}" ]]; then echo "--$(echo "$v" | tr 'A-Z' 'a-z' | tr '_' '-') is required" >&2; usage; exit 2; fi
done
if [[ ! -d "$DIR" ]]; then echo "No such directory: $DIR" >&2; exit 2; fi
command -v "$BUTLER" >/dev/null 2>&1 || { echo "butler not found; install it or pass --butler" >&2; exit 1; }

CMD=("$BUTLER" push "$DIR" "$USER/$GAME:$CHANNEL")
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Uploaded $DIR -> $USER/$GAME:$CHANNEL"
fi
