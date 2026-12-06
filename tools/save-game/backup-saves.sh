#!/usr/bin/env bash
set -euo pipefail

GAME_DIR="" OUT=backups/saves DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: backup-saves.sh --game-dir DIR [--out DIR] [--dry-run]

Copies save files from a game's user-data dir (Godot: ~/.local/share/godot/app_user_data/<Game>;
Unity/Standalone: %APPDATA%/../LocalLow/<Company>/<Game>) into a timestamped backup dir.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --game-dir) GAME_DIR="${2:?--game-dir needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$GAME_DIR" ]]; then echo "--game-dir is required" >&2; usage; exit 2; fi
if [[ ! -d "$GAME_DIR" ]]; then echo "No such directory: $GAME_DIR" >&2; exit 2; fi

STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$OUT/$STAMP"
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would copy $GAME_DIR -> $DEST"
else
  mkdir -p "$DEST"
  cp -r "$GAME_DIR/." "$DEST/"
  echo "Backed up $GAME_DIR -> $DEST ($(find "$DEST" -type f | wc -l) files)"
fi
