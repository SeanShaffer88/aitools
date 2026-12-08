#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/windows/validate_win_gui.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for fw in winui3 avalonia tauri wpf; do
  bash "$ROOT/tools/windows/new-win-gui.sh" --framework "$fw" --dir "$TMP/$fw"
  bash "$ROOT/tools/windows/audit-no-arm64.sh" --dir "$TMP/$fw"
done
echo "Windows 11 x64 GUI walkthrough passed."
