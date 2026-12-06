#!/usr/bin/env bash
set -euo pipefail

PROJECT=. OUT=backups DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: backup-project.sh [--project DIR] [--out DIR] [--dry-run]

Archives a Godot project into <out>/<name>-<timestamp>.tar.gz, excluding
.git, .godot, build outputs and secrets.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

PROJECT="$(cd "$PROJECT" && pwd)"
NAME="$(basename "$PROJECT")"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
ARCHIVE="$OUT/${NAME}-${STAMP}.tar.gz"

CMD=(tar -czf "$ARCHIVE"
  --exclude='.git' --exclude='.godot' --exclude='build' --exclude='dist' --exclude='out'
  --exclude='*.apk' --exclude='*.keystore' --exclude='*.jks' --exclude='.env'
  -C "$(dirname "$PROJECT")" "$NAME")

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Backup written: $ARCHIVE ($(du -h "$ARCHIVE" | cut -f1))"
fi
