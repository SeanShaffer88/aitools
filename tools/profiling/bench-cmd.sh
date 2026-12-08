#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" || $# -eq 0 ]]; then
  echo "Usage: bench-cmd.sh [--runs N] [--warmup N] [--fail-over-ms MS] [--json] -- <command...>"
  exit 0
fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "$REPO_ROOT/harnesses/profiling/bench_runner.py" "$@"
