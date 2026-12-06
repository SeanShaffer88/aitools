#!/usr/bin/env bash
set -euo pipefail

PATH_ARG="" OUT_DIR="" FORMAT=mp4 CRF=23 AUDIO_BITRATE=128k WIDTH=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: convert-video.sh --path FILE|DIR [--out DIR] [--format mp4|webm] [--crf 23]
                        [--audio-bitrate 128k] [--width N] [--dry-run]

Transcode video with FFmpeg. mp4 = H.264+AAC, webm = VP9+Opus.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --path) PATH_ARG="${2:?--path needs a value}"; shift 2 ;;
    --out) OUT_DIR="${2:?--out needs a value}"; shift 2 ;;
    --format) FORMAT="${2:?--format needs a value}"; shift 2 ;;
    --crf) CRF="${2:?--crf needs a value}"; shift 2 ;;
    --audio-bitrate) AUDIO_BITRATE="${2:?--audio-bitrate needs a value}"; shift 2 ;;
    --width) WIDTH="${2:?--width needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PATH_ARG" ]]; then echo "--path is required" >&2; usage; exit 2; fi
command -v ffmpeg >/dev/null 2>&1 || { echo "ffmpeg not found; install it first" >&2; exit 1; }

if [[ -f "$PATH_ARG" ]]; then
  VIDEOS=("$PATH_ARG"); ROOT="$(dirname "$PATH_ARG")"
else
  ROOT="$(cd "$PATH_ARG" && pwd)"
  mapfile -t VIDEOS < <(find "$ROOT" -type f \( -iname '*.mkv' -o -iname '*.mov' -o -iname '*.avi' -o -iname '*.mp4' -o -iname '*.webm' -o -iname '*.m4v' \) | sort)
fi
if [[ ${#VIDEOS[@]} -eq 0 ]]; then echo "No video files found at $PATH_ARG"; exit 0; fi

TARGET="${OUT_DIR:-$ROOT/converted}"
mkdir -p "$TARGET"

VF=()
if [[ "$WIDTH" -gt 0 ]]; then VF=(-vf "scale=$WIDTH:-2"); fi

for v in "${VIDEOS[@]}"; do
  rel="${v#$ROOT/}"; [[ "$rel" == "$v" ]] && rel="$(basename "$v")"
  out="$TARGET/${rel%.*}.$FORMAT"
  mkdir -p "$(dirname "$out")"
  if [[ "$FORMAT" == "mp4" ]]; then
    cmd=(ffmpeg -y -i "$v" ${VF[@]+"${VF[@]}"} -c:v libx264 -crf "$CRF" -preset medium -pix_fmt yuv420p -c:a aac -b:a "$AUDIO_BITRATE" -movflags +faststart "$out")
  else
    cmd=(ffmpeg -y -i "$v" ${VF[@]+"${VF[@]}"} -c:v libvpx-vp9 -crf "$CRF" -b:v 0 -row-mt 1 -c:a libopus -b:a "$AUDIO_BITRATE" "$out")
  fi
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] ${cmd[*]}"
  else
    "${cmd[@]}"
    echo "$(basename "$v") -> $out"
  fi
done
