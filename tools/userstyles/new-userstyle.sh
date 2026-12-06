#!/usr/bin/env bash
set -euo pipefail

NAME="" DIR="." DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: new-userstyle.sh --name "My Site Tweaks" [--dir DIR] [--match URL] [--dry-run]

Scaffolds a Stylus userstyle file from templates/userstyle/style.user.css.
EOF
}

MATCH=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --match) MATCH="${2:?--match needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$NAME" ]]; then echo "--name is required" >&2; usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SLUG="$(printf '%s' "$NAME" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-|-$//g')"
OUT="$DIR/$SLUG.user.css"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would write $OUT"
  exit 0
fi

sed -e "s/@name         My Site Tweaks/@name         $NAME/" \
    -e "s|@match        https://example.com/\*|@match        ${MATCH:-https://example.com/*}|" \
    "$REPO_ROOT/templates/userstyle/style.user.css" > "$OUT"
echo "Created $OUT"
