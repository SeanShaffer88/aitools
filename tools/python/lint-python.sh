#!/usr/bin/env bash
set -euo pipefail

PROJECT=. STRICT=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: lint-python.sh [--project DIR] [--strict] [--dry-run]

Lints Python sources: ruff when available (install into the venv:
.venv/bin/pip install ruff), otherwise falls back to py_compile on every .py.
--strict exits 1 on any finding (for CI).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --strict) STRICT=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would lint $PROJECT"
  exit 0
fi

STATUS=0
RUFF=""
for candidate in "$PROJECT/.venv/bin/ruff" ruff; do
  if command -v "$candidate" >/dev/null 2>&1; then RUFF="$candidate"; break; fi
done

if [[ -n "$RUFF" ]]; then
  echo "Running ruff check + format --check..."
  "$RUFF" check "$PROJECT" || STATUS=1
  "$RUFF" format --check "$PROJECT" || STATUS=1
else
  echo "ruff not found; falling back to py_compile..."
  while IFS= read -r f; do
    python3 -m py_compile "$f" || STATUS=1
  done < <(find "$PROJECT" -name '*.py' -not -path '*/.venv/*' | sort)
fi

if [[ $STATUS -ne 0 && $STRICT -eq 1 ]]; then echo "Lint failed (strict)" >&2; exit 1; fi
if [[ $STATUS -ne 0 ]]; then echo "Lint reported findings" >&2; else echo "Lint OK: $PROJECT"; fi
exit 0
