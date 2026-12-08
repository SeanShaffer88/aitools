#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/windows/validate_win_installers.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for kind in msix wix4 nsis inno; do
  bash "$ROOT/tools/windows/new-win-installer.sh" --kind "$kind" --dir "$TMP/$kind"
  bash "$ROOT/tools/windows/audit-no-arm64.sh" --dir "$TMP/$kind"
done
echo "Windows 11 x64 installer pipelines walkthrough passed."
