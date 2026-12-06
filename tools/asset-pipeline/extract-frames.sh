#!/usr/bin/env bash
set -euo pipefail

VIDEO="" OUT_DIR="" FPS=0 PATTERN='frame_%04d.png' DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: extract-frames.sh --video FILE --out DIR [--fps N] [--pattern frame_%04d.png] [--dry-run]

Extract frames from a video with FFmpeg. --fps 0 keeps every source frame.
Pair with make-spritesheet / batch-rename to build animation sheets.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --video) VIDEO="${2:?--video needs a value}"; shift 2 ;;
    --out) OUT_DIR="${2:?--out needs a value}"; shift 2 ;;
    --fps) FPS="${2:?--fps needs a value}"; shift 2 ;;
    --pattern) PATTERN="${2:?--pattern needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$VIDEO" || -z "$OUT_DIR" ]]; then echo "--video and --out are required" >&2; usage; exit 2; fi
command -v ffmpeg >/dev/null 2>&1 || { echo "ffmpeg not found; install it first" >&2; exit 1; }
if [[ ! -f "$VIDEO" ]]; then echo "No such file: $VIDEO" >&2; exit 2; fi

mkdir -p "$OUT_DIR"
CMD=(ffmpeg -y -i "$VIDEO")
if [[ "$FPS" -gt 0 ]]; then CMD+=(-vf "fps=$FPS"); fi
CMD+=("$OUT_DIR/$PATTERN")

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Frames written to $OUT_DIR ($(find "$OUT_DIR" -type f | wc -l) files)"
fi
