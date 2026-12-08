#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-.}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: kt-lint-check.sh <dir>"; exit 0; fi
python3 - "$DIR" <<'PY'
import os, sys
root = sys.argv[1]
errs, checked = [], 0
for dp, _, files in os.walk(root):
    for f in sorted(files):
        if f.endswith(".kt"):
            checked += 1
            p = os.path.join(dp, f)
            txt = open(p, encoding="utf-8").read()
            if "package " not in txt:
                errs.append(f"{p}: missing package declaration")
            if txt.count("{") != txt.count("}"):
                errs.append(f"{p}: unbalanced braces")
for e in errs:
    print("FAIL", e, file=sys.stderr)
if errs:
    sys.exit(1)
print(f"OK   checked {checked} Kotlin files")
PY
