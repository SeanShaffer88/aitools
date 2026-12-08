#!/usr/bin/env bash
set -euo pipefail
WORKFLOW="" REPO_DIR="" DRY_RUN=0
usage() { echo "Usage: new-release-workflow.sh --workflow <release-win11-x64|release-godot4-win-android|release-wow-addon|release-paf-win11-x64> --repo-dir <path> [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --workflow) WORKFLOW="${2:?missing}"; shift 2 ;;
    --repo-dir) REPO_DIR="${2:?missing}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$WORKFLOW" || -z "$REPO_DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/ci/${WORKFLOW}.yml"
DEST="$REPO_DIR/.github/workflows/${WORKFLOW}.yml"
if [[ ! -f "$SRC" ]]; then echo "Unknown workflow: $WORKFLOW" >&2; exit 2; fi
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would copy $SRC -> $DEST"; exit 0; fi
mkdir -p "$(dirname "$DEST")"
cp "$SRC" "$DEST"
echo "Installed $DEST"
