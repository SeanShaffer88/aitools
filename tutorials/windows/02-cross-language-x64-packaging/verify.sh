#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/tools/windows/new-win-project.sh" --lang rust --dir "$TMP/demo-rust"
bash "$ROOT/tools/windows/audit-no-arm64.sh" --dir "$TMP/demo-rust"
bash "$ROOT/tools/windows/package-win-x64.sh" --dir "$TMP/demo-rust" --out "$TMP/dist" --name demo-rust --version 0.1.0
test -f "$TMP/dist/demo-rust-0.1.0-win11-x64.zip.sha256"
echo "Walkthrough 02 passed."
