#!/usr/bin/env bash
set -euo pipefail
FRAMEWORK="" DIR="" FORCE=0 DRY_RUN=0
usage() { echo "Usage: new-win-gui.sh --framework <winui3|avalonia|tauri|wpf> --dir <dest> [--force] [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --framework) FRAMEWORK="${2:?missing}"; shift 2 ;;
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$FRAMEWORK" || -z "$DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/windows-gui/${FRAMEWORK}-win11-x64"
if [[ ! -d "$SRC" ]]; then echo "Unknown framework: $FRAMEWORK" >&2; exit 2; fi
if [[ -e "$DIR" && $FORCE -ne 1 ]]; then echo "Exists: $DIR" >&2; exit 1; fi
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would scaffold $SRC -> $DIR"; exit 0; fi
mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
echo "Scaffolded Windows 11 x64 $FRAMEWORK GUI app at $DIR"
