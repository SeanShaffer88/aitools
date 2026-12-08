#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/database/validate_db_and_services.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/tools/database/new-sqlite-kit.sh" --kit sqlite-python --dir "$TMP/db"
bash "$ROOT/tools/windows/new-win-service.sh" --kind dotnet-windows-service-x64 --dir "$TMP/svc"
bash "$ROOT/tools/windows/audit-no-arm64.sh" --dir "$TMP/svc"
echo "SQLite & Windows 11 x64 services walkthrough passed."
