#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-.}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: py-audit.sh <dir>"; exit 0; fi
python3 - "$DIR" <<'PY'
import ast, os, sys
root = sys.argv[1]
errs, checked = [], 0
for dp, _, files in os.walk(root):
    if ".git" in dp or "__pycache__" in dp:
        continue
    for f in sorted(files):
        if f.endswith(".py"):
            checked += 1
            p = os.path.join(dp, f)
            try:
                ast.parse(open(p, encoding="utf-8").read(), filename=p)
            except SyntaxError as exc:
                errs.append(f"{p}:{exc.lineno}: {exc.msg}")
for e in errs:
    print("FAIL", e, file=sys.stderr)
if errs:
    sys.exit(1)
print(f"OK   AST-verified {checked} Python files")
PY
