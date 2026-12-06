#!/usr/bin/env bash
set -euo pipefail

PATH_ARG="" WIDTH=0 HEIGHT=0 KEEP_ASPECT=0 OUT_DIR="" FORMAT="" QUALITY=90 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: batch-resize-images.sh --path DIR [--width N] [--height N] [--keep-aspect]
                              [--out DIR] [--format png|jpg|webp] [--quality 1-100] [--dry-run]

Recursively batch-resize/convert images with ImageMagick. Directory structure is preserved.
  --width N       Target width (0 = keep source width)
  --height N      Target height (0 = keep source height)
  --keep-aspect   Fit inside width x height, preserving aspect ratio
  --out DIR       Output directory (default: <path>/resized)
  --format FMT    Convert outputs to this format
  --quality N     JPEG/WebP quality 1-100 (default 90)
  --dry-run       Print planned operations without running them
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --path) PATH_ARG="${2:?--path needs a value}"; shift 2 ;;
    --width) WIDTH="${2:?--width needs a value}"; shift 2 ;;
    --height) HEIGHT="${2:?--height needs a value}"; shift 2 ;;
    --keep-aspect) KEEP_ASPECT=1; shift ;;
    --out) OUT_DIR="${2:?--out needs a value}"; shift 2 ;;
    --format) FORMAT="${2:?--format needs a value}"; shift 2 ;;
    --quality) QUALITY="${2:?--quality needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PATH_ARG" ]]; then echo "--path is required" >&2; usage; exit 2; fi
if [[ "$WIDTH" -le 0 && "$HEIGHT" -le 0 ]]; then echo "Specify --width and/or --height" >&2; exit 2; fi
command -v magick >/dev/null 2>&1 || { echo "magick not found; install ImageMagick first" >&2; exit 1; }

ROOT="$(cd "$PATH_ARG" && pwd)"
TARGET="${OUT_DIR:-$ROOT/resized}"

if [[ "$KEEP_ASPECT" -eq 1 ]]; then
  GEOMETRY="${WIDTH}x${HEIGHT}>"
elif [[ "$WIDTH" -gt 0 && "$HEIGHT" -gt 0 ]]; then
  GEOMETRY="${WIDTH}x${HEIGHT}!"
elif [[ "$WIDTH" -gt 0 ]]; then
  GEOMETRY="${WIDTH}x"
else
  GEOMETRY="x${HEIGHT}"
fi

mapfile -t IMAGES < <(find "$ROOT" -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \) | sort)
if [[ ${#IMAGES[@]} -eq 0 ]]; then echo "No images found under $ROOT"; exit 0; fi

mkdir -p "$TARGET"
for img in "${IMAGES[@]}"; do
  rel="${img#$ROOT/}"
  out="$TARGET/$rel"
  if [[ -n "$FORMAT" ]]; then out="${out%.*}.$FORMAT"; fi
  mkdir -p "$(dirname "$out")"
  cmd=(magick "$img" -resize "$GEOMETRY" -strip)
  case "${out##*.}" in jpg|jpeg|webp) cmd+=(-quality "$QUALITY") ;; esac
  cmd+=("$out")
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] ${cmd[*]}"
  else
    "${cmd[@]}"
    echo "$(basename "$img") -> $out"
  fi
done
