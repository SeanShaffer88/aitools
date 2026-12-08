#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -eq 0 ]]; then
  echo "Usage: mem-profile.sh <command...>"
  exit 0
fi
python3 - "$@" <<'PY'
import json, resource, subprocess, sys, time
t0 = time.perf_counter()
proc = subprocess.run(sys.argv[1:])
elapsed = round((time.perf_counter() - t0) * 1000.0, 3)
rss_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
print(json.dumps({"exit_code": proc.returncode, "elapsed_ms": elapsed, "child_max_rss_kb": rss_kb}, indent=2))
sys.exit(proc.returncode)
PY
