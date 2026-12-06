#!/usr/bin/env bash
set -euo pipefail

FILE="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: kotlinc-run.sh --file Main.kt [--dry-run]

Compiles and runs a single Kotlin file with kotlinc (JVM). kotlinc is an
external-only tool (installed with the Kotlin SDK / IntelliJ).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file) FILE="${2:?--file needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$FILE" ]]; then echo "--file is required" >&2; usage; exit 2; fi
command -v kotlinc >/dev/null 2>&1 || { echo "kotlinc not found; install the Kotlin compiler (external-only)" >&2; exit 1; }
OUT="$(mktemp -d)"
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] kotlinc $FILE -d $OUT && kotlin -cp $OUT <MainClass>"
else
  kotlinc "$FILE" -d "$OUT"
  CLASS="$(basename "${FILE%.kt}")Kt"
  kotlin -cp "$OUT" "$CLASS"
  rm -rf "$OUT"
fi
