#!/usr/bin/env bash
set -euo pipefail

DIR=""
usage() {
  cat <<'EOF'
Usage: audit-no-arm64.sh --dir <directory>

Audits a project directory to ensure zero ARM64/aarch64 build targets remain (Windows 11 x64 policy).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then echo "--dir required" >&2; usage; exit 2; fi
if grep -rnEi '\b(arm64|aarch64|win-arm64)\b' "$DIR" --exclude-dir=.git; then
  echo "FAIL: ARM64 references found in $DIR" >&2
  exit 1
fi
echo "OK: zero ARM64 targets found in $DIR"
