#!/usr/bin/env bash
set -euo pipefail
DIR="" JSON=0
usage() { echo "Usage: paf-validate.sh --dir <paf-dir> [--json]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --json) JSON=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ARGS=("$REPO_ROOT/harnesses/portableapps/paf_validator.py" "$DIR")
[[ $JSON -eq 1 ]] && ARGS+=("--json")
python3 "${ARGS[@]}"
