#!/usr/bin/env bash
set -euo pipefail
SINCE=""
usage() { echo "Usage: gen-changelog.sh [--since <tag-or-ref>]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --since) SINCE="${2:?missing}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$SINCE" ]]; then
  SINCE="$(git describe --tags --abbrev=0 2>/dev/null || true)"
fi
RANGE="${SINCE:+${SINCE}..}HEAD"
echo "## Changelog (${RANGE})"
git log "$RANGE" --pretty=format:"- %s (%h)"
echo ""
