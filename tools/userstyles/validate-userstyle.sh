#!/usr/bin/env bash
set -euo pipefail

TARGET="" STRICT=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: validate-userstyle.sh --target FILE.css|DIR [--strict] [--dry-run]

Sanity-checks userstyle/userscript CSS/JS with Python stdlib: required
==UserStyle== (or ==UserScript==) meta block (@name, @namespace, @version,
@match/@include) and balanced braces.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="${2:?--target needs a value}"; shift 2 ;;
    --strict) STRICT=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$TARGET" ]]; then echo "--target is required" >&2; usage; exit 2; fi
command -v python3 >/dev/null 2>&1 || { echo "python3 not found" >&2; exit 1; }
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would validate $TARGET"; exit 0; fi

if [[ -d "$TARGET" ]]; then
  FILES="$(find "$TARGET" -type f \( -name '*.css' -o -name '*.user.css' \) | sort)"
else
  FILES="$TARGET"
fi
if [[ -z "$FILES" ]]; then echo "No CSS files found"; exit 0; fi

STATUS=0
for f in $FILES; do
  python3 - "$f" <<'PYEOF' || STATUS=1
import re
import sys

path = sys.argv[1]
text = open(path, encoding="utf-8", errors="replace").read()
errors = []

meta = re.search(r"/\*\s*==(UserStyle|UserScript)==(.*?)==/\1==\s*\*/", text, re.S)
if not meta:
    errors.append("missing ==UserStyle==/==UserScript== meta block")
else:
    block = meta.group(1)
    for key in ("@name", "@namespace", "@version"):
        if not re.search(rf"^\s*{re.escape(key)}\s+\S+", block, re.M):
            errors.append(f"meta block missing {key}")
    if not re.search(r"^\s*@(match|include)\s+\S+", block, re.M):
        errors.append("meta block missing @match or @include")

css = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
if css.count("{") != css.count("}"):
    errors.append(f"unbalanced braces: {css.count('{')} open vs {css.count('}')} close")

if errors:
    print(f"{path}:")
    for e in errors:
        print(f"  {e}")
    sys.exit(1)
print(f"OK {path}")
PYEOF
done

if [[ $STATUS -ne 0 ]]; then
  echo "Userstyle validation found problems" >&2
  if [[ $STRICT -eq 1 ]]; then exit 1; fi
else
  echo "Userstyle validation OK"
fi
