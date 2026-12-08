#!/usr/bin/env bash
set -euo pipefail
DIR="" OUT=""
usage() { echo "Usage: l10n-extract.sh --dir <src-dir> [--out <keys.json>]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --out) OUT="${2:?missing}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" ]]; then usage; exit 2; fi
python3 - "$DIR" "$OUT" <<'PY'
import json, os, re, sys
root, out = sys.argv[1], sys.argv[2]
pat = re.compile(r'(?:\btr|\bt)\(\s*["\']([^"\']+)["\']\s*\)|\bL\[\s*["\']([^"\']+)["\']\s*\]')
keys = {}
for dp, _, files in os.walk(root):
    for f in sorted(files):
        if f.endswith((".gd", ".kt", ".cpp", ".lua", ".ts", ".js", ".py")):
            txt = open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
            for m in pat.finditer(txt):
                k = m.group(1) or m.group(2)
                keys.setdefault(k, k)
text = json.dumps(dict(sorted(keys.items())), indent=2) + "\n"
if out:
    open(out, "w", encoding="utf-8", newline="\n").write(text)
else:
    print(text, end="")
PY
