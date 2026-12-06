#!/usr/bin/env bash
set -euo pipefail

PATH_ARG="" OUT_DIR="" FORMAT=ogg LOUDNESS=-16 TRUE_PEAK=-1.5 SINGLE_PASS=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: normalize-audio.sh --path DIR [--out DIR] [--format wav|mp3|ogg]
                          [--loudness -16] [--true-peak -1.5] [--single-pass] [--dry-run]

Two-pass EBU R128 loudness normalization with FFmpeg (loudnorm).
  --loudness N     Target integrated loudness in LUFS (default -16)
  --true-peak N    Target true peak in dBTP (default -1.5)
  --single-pass    Faster single-pass mode (less accurate)
  --dry-run        Print planned commands without running them
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --path) PATH_ARG="${2:?--path needs a value}"; shift 2 ;;
    --out) OUT_DIR="${2:?--out needs a value}"; shift 2 ;;
    --format) FORMAT="${2:?--format needs a value}"; shift 2 ;;
    --loudness) LOUDNESS="${2:?--loudness needs a value}"; shift 2 ;;
    --true-peak) TRUE_PEAK="${2:?--true-peak needs a value}"; shift 2 ;;
    --single-pass) SINGLE_PASS=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PATH_ARG" ]]; then echo "--path is required" >&2; usage; exit 2; fi
command -v ffmpeg >/dev/null 2>&1 || { echo "ffmpeg not found; install it first" >&2; exit 1; }

ROOT="$(cd "$PATH_ARG" && pwd)"
TARGET="${OUT_DIR:-$ROOT/normalized}"
mkdir -p "$TARGET"

mapfile -t FILES < <(find "$ROOT" -type f \( -iname '*.wav' -o -iname '*.mp3' -o -iname '*.ogg' -o -iname '*.flac' -o -iname '*.m4a' \) | sort)
if [[ ${#FILES[@]} -eq 0 ]]; then echo "No audio files found under $ROOT"; exit 0; fi

LRA=11
for f in "${FILES[@]}"; do
  rel="${f#$ROOT/}"
  out="$TARGET/${rel%.*}.$FORMAT"
  mkdir -p "$(dirname "$out")"
  if [[ $SINGLE_PASS -eq 1 ]]; then
    cmd=(ffmpeg -y -i "$f" -af "loudnorm=I=$LOUDNESS:TP=$TRUE_PEAK:LRA=$LRA" -ar 48000 "$out")
  else
    meas="$(ffmpeg -i "$f" -af "loudnorm=I=$LOUDNESS:TP=$TRUE_PEAK:LRA=$LRA:print_format=json" -f null - 2>&1 || true)"
    get() { printf '%s' "$meas" | grep -o "\"$1\" *: *-\?[0-9.]*" | grep -o -- '-\?[0-9.]*$'; }
    mi="$(get input_i)"; mtp="$(get input_tp)"; mlra="$(get input_lra)"; mth="$(get input_thresh)"; off="$(get target_offset)"
    if [[ -z "$mi" ]]; then echo "Could not parse loudnorm measurement for $f" >&2; exit 1; fi
    af="loudnorm=I=$LOUDNESS:TP=$TRUE_PEAK:LRA=$LRA:measured_I=$mi:measured_TP=$mtp:measured_LRA=$mlra:measured_thresh=$mth:offset=$off:linear=true:print_format=summary"
    cmd=(ffmpeg -y -i "$f" -af "$af" -ar 48000 "$out")
  fi
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] ${cmd[*]}"
  else
    "${cmd[@]}"
    echo "$(basename "$f") -> $out"
  fi
done
