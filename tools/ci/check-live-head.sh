#!/usr/bin/env bash
# check-live-head.sh <local-repo-dir> <owner/repo> [branch]
# Compares local HEAD to the live GitHub branch head. Exit 1 + STALE warning on mismatch.
# Born from the 2026-12-01 ArenaDesktop stale-clone failure (4 phases built on a pre-v0.22 tree).
set -u
if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
  echo "Usage: check-live-head.sh <local-repo-dir> <owner/repo> [branch]"
  echo "Compares local HEAD to the live GitHub branch head."
  echo "Exit: 0 = match, 1 = STALE (refresh before building), 2 = check failed."
  exit 0
fi
if [ $# -lt 2 ]; then echo "Usage: check-live-head.sh <local-repo-dir> <owner/repo> [branch]" >&2; exit 2; fi
DIR="$1"; REPO="$2"; BRANCH="${3:-main}"
LOCAL=$(git -C "$DIR" rev-parse HEAD 2>/dev/null) || { echo "NO LOCAL GIT: $DIR"; exit 2; }
REMOTE=$(curl -s "https://api.github.com/repos/$REPO/branches/$BRANCH" | python3 -c "import json,sys; print(json.load(sys.stdin)['commit']['sha'])" 2>/dev/null)
if [ -z "$REMOTE" ]; then echo "LIVE CHECK FAILED (api/rate-limit?) for $REPO@$BRANCH — do not build until verified"; exit 2; fi
if [ "$LOCAL" = "$REMOTE" ]; then echo "OK $REPO@$BRANCH == local $LOCAL"; exit 0; fi
echo "STALE: local $LOCAL != live $REMOTE ($REPO@$BRANCH) — refresh the tree before building"; exit 1
