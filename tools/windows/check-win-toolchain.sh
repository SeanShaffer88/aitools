#!/usr/bin/env bash
set -euo pipefail

JSON=0
usage() {
  cat <<'EOF'
Usage: check-win-toolchain.sh [--json]

Checks availability of multi-language Windows 11 x64 compilers and SDKs.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --json) JSON=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

python3 - "$JSON" <<'PY'
import json, shutil, sys
tools = ["dotnet","rustc","cargo","go","cmake","clang","gcc","python3","node","java","kotlinc","zig","pwsh"]
rows = [{"tool": t, "installed": bool(shutil.which(t)), "path": shutil.which(t)} for t in tools]
if sys.argv[1] == "1":
    print(json.dumps(rows, indent=2))
else:
    for r in rows:
        print(f"{r['tool']:12s} : {'OK ' + r['path'] if r['installed'] else 'missing'}")
PY
