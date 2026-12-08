#!/usr/bin/env bash
set -euo pipefail

DIR="" FLAVOR="_retail_" WOW_ROOT="" SYMLINK=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: deploy-wow-addon.sh --dir <addon-dir> --wow-root <wow-dir> [--flavor _retail_|_classic_|_classic_era_|_ptr_] [--symlink] [--dry-run]

Deploys a WoW addon into <wow-root>/<flavor>/Interface/AddOns/<AddonName>.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --flavor) FLAVOR="${2:?--flavor needs a value}"; shift 2 ;;
    --wow-root) WOW_ROOT="${2:?--wow-root needs a value}"; shift 2 ;;
    --symlink) SYMLINK=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" || -z "$WOW_ROOT" ]]; then
  echo "--dir and --wow-root are required" >&2
  usage
  exit 2
fi

SRC="$(cd "$DIR" && pwd)"
NAME="$(basename "$SRC")"
TARGET="$WOW_ROOT/$FLAVOR/Interface/AddOns/$NAME"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would deploy $SRC -> $TARGET (symlink=$SYMLINK)"
  exit 0
fi

mkdir -p "$(dirname "$TARGET")"
rm -rf "$TARGET"
if [[ $SYMLINK -eq 1 ]]; then
  ln -s "$SRC" "$TARGET"
  echo "Linked $TARGET -> $SRC"
else
  cp -R "$SRC" "$TARGET"
  echo "Copied $SRC -> $TARGET"
fi
