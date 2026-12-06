#!/usr/bin/env bash
set -euo pipefail

DIR="" OUT="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: pack-userstyle.sh --dir styles/mysite --out dist/mysite-userstyle.zip [--dry-run]

Packs a userstyle folder into a zip for sharing/import (Stylus accepts a
single .user.css; a zip is for distributing a folder of assets alongside).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" || -z "$OUT" ]]; then echo "--dir and --out are required" >&2; usage; exit 2; fi
if [[ ! -d "$DIR" ]]; then echo "No such directory: $DIR" >&2; exit 2; fi
command -v 7z >/dev/null 2>&1 || command -v zip >/dev/null 2>&1 || { echo "need 7z or zip" >&2; exit 1; }
mkdir -p "$(dirname "$OUT")"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would zip $DIR -> $OUT"
  exit 0
fi

if command -v 7z >/dev/null 2>&1; then
  (cd "$DIR" && 7z a -tzip "$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")" . >/dev/null)
else
  (cd "$DIR" && zip -r "$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")" . >/dev/null)
fi
echo "Packed $DIR -> $OUT"
