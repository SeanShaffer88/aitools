#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-vendor}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: license-audit.sh [vendor-dir]"; exit 0; fi
python3 - "$DIR" <<'PY'
import os, sys
root = sys.argv[1]
missing = []
checked = 0
for entry in sorted(os.listdir(root)):
    p = os.path.join(root, entry)
    if not os.path.isdir(p):
        continue
    # Check either this dir has a LICENSE or its immediate subdirs each have one
    has_lic = any(f.lower().startswith("license") or f.lower().startswith("copying") for f in os.listdir(p))
    if has_lic:
        checked += 1
        continue
    subs = [os.path.join(p, s) for s in sorted(os.listdir(p)) if os.path.isdir(os.path.join(p, s))]
    if not subs:
        missing.append(p)
        continue
    for sp in subs:
        checked += 1
        if not any(f.lower().startswith("license") or f.lower().startswith("copying") for f in os.listdir(sp)):
            missing.append(sp)
if missing:
    for m in missing:
        print("FAIL missing LICENSE in:", m, file=sys.stderr)
    sys.exit(1)
print(f"OK   all {checked} vendored packages include LICENSE files")
PY
