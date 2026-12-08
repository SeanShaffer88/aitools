#!/usr/bin/env bash
set -euo pipefail
usage() { echo "Usage: validate-win-installers.sh"; }
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then usage; exit 0; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "$REPO_ROOT/harnesses/windows/validate_win_installers.py"
