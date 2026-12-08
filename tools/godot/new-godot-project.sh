#!/usr/bin/env bash
set -euo pipefail
TEMPLATE="" DIR="" FORCE=0 DRY_RUN=0
usage() {
  cat <<'EOF'
Usage: new-godot-project.sh --template <starter-2d-game|starter-3d-mobile|gdextension-cpp|android-plugin-kotlin> --dir <dest> [--force] [--dry-run]
EOF
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --template) TEMPLATE="${2:?missing}"; shift 2 ;;
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$TEMPLATE" || -z "$DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/godot/$TEMPLATE"
if [[ ! -d "$SRC" ]]; then echo "Unknown template: $TEMPLATE" >&2; exit 2; fi
if [[ -e "$DIR" && $FORCE -ne 1 ]]; then echo "Exists: $DIR" >&2; exit 1; fi
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would copy $SRC -> $DIR"; exit 0; fi
mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
echo "Scaffolded Godot 4 $TEMPLATE at $DIR"
