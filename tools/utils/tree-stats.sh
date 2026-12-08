#!/usr/bin/env bash
set -euo pipefail
DIR="${1:-.}"
if [[ "$DIR" == "--help" || "$DIR" == "-h" ]]; then echo "Usage: tree-stats.sh [dir]"; exit 0; fi
python3 - "$DIR" <<'PY'
import collections, json, os, sys
root = sys.argv[1]
ext_counts = collections.Counter()
total = 0
for dp, _, files in os.walk(root):
    if ".git" in dp.split(os.sep):
        continue
    for f in files:
        total += 1
        ext = os.path.splitext(f)[1].lower() or "(no-ext)"
        ext_counts[ext] += 1
print(json.dumps({"total_files": total, "top_extensions": ext_counts.most_common(12)}, indent=2))
PY
