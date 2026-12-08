#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-.}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: find-secrets.sh [dir]"; exit 0; fi
python3 - "$DIR" <<'PY'
import os, re, sys
root = sys.argv[1]
PATTERNS = [
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub PAT", re.compile(r"\bghp_[A-Za-z0-9]{36}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]
hits = []
for dp, _, files in os.walk(root):
    if ".git" in dp.split(os.sep):
        continue
    for f in files:
        if f in ("find-secrets.sh", "find-secrets.ps1"):
            continue
        p = os.path.join(dp, f)
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for label, pat in PATTERNS:
            if pat.search(txt):
                hits.append(f"{p}: matched {label}")
if hits:
    for h in hits:
        print("SECRET HIT:", h, file=sys.stderr)
    sys.exit(1)
print(f"OK   0 secret leaks found in {root}")
PY
