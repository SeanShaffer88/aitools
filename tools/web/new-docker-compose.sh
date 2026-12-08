#!/usr/bin/env bash
set -euo pipefail
DIR="" DRY_RUN=0
usage() { echo "Usage: new-docker-compose.sh --dir <dest> [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" ]]; then usage; exit 2; fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/templates/web/docker"
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would copy $SRC -> $DIR"; exit 0; fi
mkdir -p "$DIR"
cp -R "$SRC"/. "$DIR"/
echo "Copied Docker Compose stack to $DIR"
