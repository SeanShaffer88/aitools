#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -eq 0 ]]; then echo "Usage: sqlite-inspect.sh <db-path>"; exit 0; fi
python3 - "$1" <<'PY'
import json, sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
info = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
print(json.dumps({"db": sys.argv[1], "journal_mode": mode, "tables": info}, indent=2))
PY
