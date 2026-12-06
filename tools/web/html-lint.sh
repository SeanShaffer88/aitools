#!/usr/bin/env bash
set -euo pipefail

TARGET="" STRICT=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: html-lint.sh --target FILE|DIR [--strict] [--dry-run]

Parse-checks HTML with Python's stdlib html.parser (no dependencies).
Reports unclosed/mismatched tags. --strict exits 1 on findings (CI).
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

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would lint $TARGET"
  exit 0
fi

if [[ -d "$TARGET" ]]; then
  FILES="$(find "$TARGET" -type f -name '*.html' | sort)"
else
  FILES="$TARGET"
fi
if [[ -z "$FILES" ]]; then echo "No HTML files found"; exit 0; fi

STATUS=0
for f in $FILES; do
  python3 - "$f" <<'PYEOF' || STATUS=1
import sys
from html.parser import HTMLParser

VOID = {"area","base","br","col","embed","hr","img","input","link","meta","source","track","wbr"}

class Checker(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append((tag, self.getpos()))
    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack:
            self.errors.append(f"line {self.getpos()[0]}: closing </{tag}> with empty stack")
            return
        if self.stack[-1][0] == tag:
            self.stack.pop()
        else:
            self.errors.append(f"line {self.getpos()[0]}: closing </{tag}> but <{self.stack[-1][0]}> opened at line {self.stack[-1][1][0]} is still open")

path = sys.argv[1]
c = Checker()
c.feed(open(path, encoding="utf-8", errors="replace").read())
c.close()
for tag, pos in c.stack:
    c.errors.append(f"line {pos[0]}: <{tag}> never closed")
if c.errors:
    print(f"{path}:")
    for e in c.errors:
        print(f"  {e}")
    sys.exit(1)
print(f"OK {path}")
PYEOF
done

if [[ $STATUS -ne 0 ]]; then
  echo "HTML lint found problems" >&2
  if [[ $STRICT -eq 1 ]]; then exit 1; fi
else
  echo "HTML lint OK"
fi
