#!/usr/bin/env bash
set -euo pipefail

TARGET="" JSON=0 STRICT=0

usage() {
  cat <<'EOF'
Usage: validate-toc.sh --path <addon-dir-or-toc> [--json] [--strict-deprecated]

Validates World of Warcraft .toc metadata, listed files, and deprecated APIs.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --path) TARGET="${2:?--path needs a value}"; shift 2 ;;
    --json) JSON=1; shift ;;
    --strict-deprecated) STRICT=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$TARGET" ]]; then
  echo "--path is required" >&2
  usage
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ARGS=("$REPO_ROOT/harnesses/wow/toc_validator.py" "$TARGET")
[[ $JSON -eq 1 ]] && ARGS+=("--json")
[[ $STRICT -eq 1 ]] && ARGS+=("--strict-deprecated")
python3 "${ARGS[@]}"
