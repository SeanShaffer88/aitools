#!/usr/bin/env bash
set -euo pipefail

PROJECT=. GODOT="${GODOT_BIN:-godot}" OUT=build/profiling/benchmark.json DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: profile-godot.sh [--project DIR] [--out FILE.json] [--godot PATH] [--dry-run]

Runs a Godot 4.2+ headless benchmark and writes a JSON report.
Compare reports across commits to catch performance regressions.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --godot) GODOT="${2:?--godot needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v "$GODOT" >/dev/null 2>&1 || { echo "Godot binary '$GODOT' not found; set GODOT_BIN" >&2; exit 1; }
if [[ ! -f "$PROJECT/project.godot" ]]; then echo "No project.godot in $PROJECT" >&2; exit 2; fi
PROJECT="$(cd "$PROJECT" && pwd)"
mkdir -p "$(dirname "$OUT")"

CMD=("$GODOT" --headless --path "$PROJECT" --benchmark --benchmark-file "$OUT")
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Benchmark written to $OUT"
fi
