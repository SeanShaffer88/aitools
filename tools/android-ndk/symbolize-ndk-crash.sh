#!/usr/bin/env bash
set -euo pipefail

LOG="" SO_DIR="" NDK="${ANDROID_NDK_ROOT:-}" OUT=crash.symbolized.txt

usage() {
  cat <<'EOF'
Usage: symbolize-ndk-crash.sh --log crash.log [--so-dir DIR] [--ndk DIR] [--out FILE]

Pipes a logcat capture through ndk-stack to symbolize a native Android crash.
Capture first with:  adb logcat -d > crash.log
Point --so-dir at the folder with unstripped .so files (e.g. a debug build's lib dir).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --log) LOG="${2:?--log needs a value}"; shift 2 ;;
    --so-dir) SO_DIR="${2:?--so-dir needs a value}"; shift 2 ;;
    --ndk) NDK="${2:?--ndk needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$LOG" ]]; then echo "--log is required" >&2; usage; exit 2; fi
if [[ -z "$NDK" ]]; then echo "NDK path unknown: set ANDROID_NDK_ROOT or pass --ndk" >&2; exit 2; fi
if [[ ! -x "$NDK/ndk-stack" ]]; then echo "ndk-stack not found at $NDK/ndk-stack" >&2; exit 1; fi
SO_DIR="${SO_DIR:-$NDK}"

"$NDK/ndk-stack" -sym "$SO_DIR" < "$LOG" | tee "$OUT"
echo "Symbolized output written to $OUT"
