#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R "$ROOT/templates/portableapps/full-paf-skeleton" "$TMP/DemoPortable"
bash "$ROOT/tools/portableapps/paf-launcher-init.sh" --dir "$TMP/DemoPortable" --name DemoPortable --exe64 "Demo64\\Demo.exe"
bash "$ROOT/tools/portableapps/paf-validate.sh" --dir "$TMP/DemoPortable"
echo "PortableApps walkthrough passed."
