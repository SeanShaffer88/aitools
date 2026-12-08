#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-.}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: cpp-check-headers.sh <dir>"; exit 0; fi
python3 - "$DIR" <<'PY'
import os, sys
root = sys.argv[1]
errs, checked = [], 0
for dp, _, files in os.walk(root):
    for f in sorted(files):
        if f.endswith((".h", ".hpp")):
            checked += 1
            p = os.path.join(dp, f)
            txt = open(p, encoding="utf-8", errors="replace").read()
            if "#pragma once" not in txt and "#ifndef " not in txt:
                errs.append(f"{p}: missing #pragma once or #ifndef guard")
for e in errs:
    print("FAIL", e, file=sys.stderr)
if errs:
    sys.exit(1)
print(f"OK   checked {checked} C/C++ headers")
PY
