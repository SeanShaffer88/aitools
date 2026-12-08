#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -lt 2 ]]; then echo "Usage: sqlite-backup.sh <src.db> <dst.db>"; exit 0; fi
python3 - "$1" "$2" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
print(f"OK   backed up {sys.argv[1]} -> {sys.argv[2]}")
PY
