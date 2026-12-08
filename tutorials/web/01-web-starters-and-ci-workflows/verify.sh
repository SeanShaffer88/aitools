#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/web/validate_web_and_ci.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for tpl in static-html-css-js vite-ts-tailwind express-ts-api fastapi-python; do
  bash "$ROOT/tools/web/new-web-starter.sh" --template "$tpl" --dir "$TMP/$tpl"
done
for wf in release-win11-x64 release-godot4-win-android release-wow-addon release-paf-win11-x64; do
  bash "$ROOT/tools/ci/new-release-workflow.sh" --workflow "$wf" --repo-dir "$TMP/repo"
done
echo "Web starters and CI workflows walkthrough passed."
