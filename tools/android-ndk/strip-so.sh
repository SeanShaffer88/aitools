#!/usr/bin/env bash
set -euo pipefail

DIR="" NDK="${ANDROID_NDK_ROOT:-}" KEEP_ORIGINAL=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: strip-so.sh --dir DIR [--ndk DIR] [--keep-original] [--dry-run]

Strips debug symbols from .so files with the NDK's llvm-strip.
Use before packaging release builds; keep an unstripped copy for crash symbolizing.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --ndk) NDK="${2:?--ndk needs a value}"; shift 2 ;;
    --keep-original) KEEP_ORIGINAL=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then echo "--dir is required" >&2; usage; exit 2; fi
LLVM_STRIP=""
if [[ -n "$NDK" ]]; then
  LLVM_STRIP="$(find "$NDK/toolchains/llvm/prebuilt" -name llvm-strip -type f 2>/dev/null | head -n 1)"
fi
if [[ -z "$LLVM_STRIP" ]]; then LLVM_STRIP="$(command -v llvm-strip || true)"; fi
if [[ -z "$LLVM_STRIP" ]]; then echo "llvm-strip not found (set ANDROID_NDK_ROOT or install llvm)" >&2; exit 1; fi

mapfile -t SOS < <(find "$DIR" -type f -name '*.so' | sort)
if [[ ${#SOS[@]} -eq 0 ]]; then echo "No .so files under $DIR"; exit 0; fi

for so in "${SOS[@]}"; do
  if [[ $KEEP_ORIGINAL -eq 1 ]]; then
    target="${so%.so}.stripped.so"
    cp "$so" "$target"
    so="$target"
  fi
  before=$(stat -c%s "$so")
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] $LLVM_STRIP --strip-unneeded $so"
  else
    "$LLVM_STRIP" --strip-unneeded "$so"
    after=$(stat -c%s "$so")
    echo "$(basename "$so"): $before -> $after bytes"
  fi
done
