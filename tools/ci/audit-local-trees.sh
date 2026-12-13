#!/usr/bin/env bash
# audit-local-trees.sh — audit local git trees against their live remotes.
#
# For every git tree directly under a root folder, prints its remote,
# local HEAD, and one status:
#   OK       remote exists and the live branch head matches local HEAD
#   STALE    remote exists but the live head differs — refresh before building
#   MISSING  the remote repo or branch cannot be reached (deleted? renamed?)
#   DIRTY    working tree has uncommitted changes (shown alongside the rest)
#
# Why: a local tree proves nothing. Work was once done in trees whose
# GitHub repos no longer existed. Run this before building on any tree
# that has sat idle.
#
# Usage: audit-local-trees.sh [--root DIR] [--branch main]
# Exit: 0 = every tree OK, 1 = at least one tree needs attention, 2 = usage error.
set -u

ROOT="$HOME/workspace"
BRANCH="main"
while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT="${2:?--root needs a value}"; shift 2 ;;
    --branch) BRANCH="${2:?--branch needs a value}"; shift 2 ;;
    --help|-h)
      echo "Usage: audit-local-trees.sh [--root DIR] [--branch main]"
      echo "Checks each git tree under DIR against its live remote head."
      exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -d "$ROOT" ] || { echo "FAIL: no such folder: $ROOT" >&2; exit 2; }

PROBLEMS=0
for dir in "$ROOT"/*/; do
  [ -d "$dir/.git" ] || continue
  name="$(basename "$dir")"
  remote="$(git -C "$dir" remote get-url origin 2>/dev/null || echo "")"
  local_head="$(git -C "$dir" rev-parse --short HEAD 2>/dev/null || echo "?")"
  dirty=""
  if [ -n "$(git -C "$dir" status --porcelain 2>/dev/null)" ]; then dirty=" DIRTY"; fi
  if [ -z "$remote" ]; then
    echo "$name: NO REMOTE (head $local_head)$dirty"
    PROBLEMS=1
    continue
  fi
  live="$(git ls-remote "$remote" "refs/heads/$BRANCH" 2>/dev/null | cut -f1)"
  if [ -z "$live" ]; then
    echo "$name: MISSING remote $remote (head $local_head)$dirty"
    PROBLEMS=1
    continue
  fi
  full="$(git -C "$dir" rev-parse HEAD 2>/dev/null)"
  if [ "$live" = "$full" ]; then
    echo "$name: OK ($local_head)$dirty"
  else
    echo "$name: STALE local $local_head != live $(echo "$live" | cut -c1-7)$dirty"
    PROBLEMS=1
  fi
done
exit $PROBLEMS
