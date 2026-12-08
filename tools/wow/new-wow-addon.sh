#!/usr/bin/env bash
set -euo pipefail

NAME="" DIR="" TEMPLATE="minimal" FORCE=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: new-wow-addon.sh --name MyAddon --dir ./MyAddon [--template minimal|modular|frame-ui|slash-savedvars] [--force] [--dry-run]

Scaffolds a World of Warcraft addon from templates/wow/.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --template) TEMPLATE="${2:?--template needs a value}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$NAME" || -z "$DIR" ]]; then
  echo "--name and --dir are required" >&2
  usage
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
case "$TEMPLATE" in
  minimal) SRC="$REPO_ROOT/templates/wow/minimal-addon" ;;
  modular) SRC="$REPO_ROOT/templates/wow/modular-addon" ;;
  frame-ui) SRC="$REPO_ROOT/templates/wow/frame-ui-addon" ;;
  slash-savedvars) SRC="$REPO_ROOT/templates/wow/slash-savedvars-addon" ;;
  *) echo "Unknown template: $TEMPLATE" >&2; exit 2 ;;
esac

if [[ -e "$DIR" && $FORCE -ne 1 ]]; then
  echo "Destination exists: $DIR (use --force)" >&2
  exit 1
fi

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would scaffold WoW addon '$NAME' into $DIR from $TEMPLATE"
  exit 0
fi

mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
for toc in "$DIR"/*.toc; do
  [[ -f "$toc" ]] || continue
  base="$(basename "$toc")"
  newbase="$(echo "$base" | sed -E "s/^(MyAddon|ModularAddon|FrameDemo|SlashDBAddon)/$NAME/")"
  sed -E "s/(MyAddon|ModularAddon|FrameDemo|SlashDBAddon)/$NAME/g" "$toc" > "$DIR/$newbase.tmp"
  rm -f "$toc"
  mv "$DIR/$newbase.tmp" "$DIR/$newbase"
done
echo "Scaffolded WoW addon '$NAME' at $DIR (template: $TEMPLATE)"
