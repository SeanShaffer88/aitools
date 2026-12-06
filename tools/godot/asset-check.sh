#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}" ADDON_DIR="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: asset-check.sh --project DIR [--addon-dir PATH] [--godot PATH] [--dry-run]

Runs the vendored Godot-AssetCheck addon CLI headless against a project:
missing textures, bad imports, oversized assets, broken scene refs.
The addon lives at vendor/godot-addons/asset_check (copy its addons/ folder
into the game project, or pass --addon-dir with an already-installed copy).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --addon-dir) ADDON_DIR="${2:?--addon-dir needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$ADDON_DIR" ]]; then
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  SRC="$REPO_ROOT/vendor/godot-addons/asset_check"
  if [[ ! -d "$PROJECT/addons/asset_check" ]]; then
    cp -r "$SRC" "$PROJECT/addons/asset_check"
    echo "Installed vendored asset_check addon into $PROJECT/addons/"
  fi
  ADDON_DIR="$PROJECT/addons/asset_check"
fi
command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN" >&2; exit 1; }
if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi
PROJECT="$(cd "$PROJECT" && pwd)"

CMD=("$GODOT" --headless --path "$PROJECT" -s "res://addons/asset_check/cli/ac_cli.gd" -- --project "$PROJECT")
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
fi
