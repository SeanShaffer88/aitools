#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/cli-tui/validate_cli_tui.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/tools/cli-tui/new-cli-tui.sh" --kit powershell-module-x64 --dir "$TMP/psmod"
bash "$ROOT/tools/windows/audit-no-arm64.sh" --dir "$TMP/psmod"
echo "CLI/TUI/PowerShell module walkthrough passed."
