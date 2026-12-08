#!/usr/bin/env bash
set -euo pipefail
DIR="" FORCE=0 DRY_RUN=0
usage() { echo "Usage: new-game-audio-physics.sh --dir <dest> [--force] [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/android-kotlin-cpp/game-audio-physics"
if [[ -e "$DIR" && $FORCE -ne 1 ]]; then echo "Exists: $DIR" >&2; exit 1; fi
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would scaffold $SRC -> $DIR"; exit 0; fi
mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
echo "Scaffolded Kotlin/C++20 game audio + physics kit at $DIR"
