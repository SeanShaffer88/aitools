#!/usr/bin/env bash
set -euo pipefail

LANG_ID="" DIR="" FORCE=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: new-win-project.sh --lang <csharp|fsharp|rust|go|cpp|c|python|typescript|java|kotlin|zig|powershell> --dir <dest> [--force] [--dry-run]

Scaffolds a Windows 11 x64 project (no ARM64) from templates/windows-langs/.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --lang) LANG_ID="${2:?--lang needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$LANG_ID" || -z "$DIR" ]]; then echo "--lang and --dir required" >&2; usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/windows-langs/${LANG_ID}-win11-x64"
if [[ ! -d "$SRC" ]]; then echo "Unknown language template: $LANG_ID" >&2; exit 2; fi
if [[ -e "$DIR" && $FORCE -ne 1 ]]; then echo "Destination exists: $DIR (use --force)" >&2; exit 1; fi
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would scaffold $SRC -> $DIR"; exit 0; fi
mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
echo "Scaffolded Windows 11 x64 $LANG_ID project at $DIR"
