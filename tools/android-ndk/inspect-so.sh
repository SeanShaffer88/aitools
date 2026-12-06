#!/usr/bin/env bash
set -euo pipefail

SO_FILE="" DIR="" NDK="${ANDROID_NDK_ROOT:-}" JNI_ONLY=0

usage() {
  cat <<'EOF'
Usage: inspect-so.sh (--so FILE | --dir DIR) [--ndk DIR] [--jni-only]

Lists exported symbols of .so files (llvm-nm -D). Use --jni-only to check
that a Godot/JNI plugin actually exports its Java_* entry points.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --so) SO_FILE="${2:?--so needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --ndk) NDK="${2:?--ndk needs a value}"; shift 2 ;;
    --jni-only) JNI_ONLY=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$SO_FILE" && -z "$DIR" ]]; then echo "Pass --so or --dir" >&2; usage; exit 2; fi
NM=""
if [[ -n "$NDK" ]]; then
  NM="$(find "$NDK/toolchains/llvm/prebuilt" -name llvm-nm -type f 2>/dev/null | head -n 1)"
fi
if [[ -z "$NM" ]]; then NM="$(command -v llvm-nm || true)"; fi
if [[ -z "$NM" ]]; then echo "llvm-nm not found (set ANDROID_NDK_ROOT or install llvm)" >&2; exit 1; fi

FILES=()
if [[ -n "$SO_FILE" ]]; then FILES+=("$SO_FILE"); fi
if [[ -n "$DIR" ]]; then mapfile -t MORE < <(find "$DIR" -type f -name '*.so' | sort); FILES+=("${MORE[@]}"); fi

for f in "${FILES[@]}"; do
  echo "== $f"
  syms="$("$NM" -D --defined-only "$f" 2>/dev/null || true)"
  total="$(printf '%s\n' "$syms" | grep -c ' T ' || true)"
  jni="$(printf '%s\n' "$syms" | grep ' T ' | grep -E 'Java_|JNI_' || true)"
  jni_count="$(printf '%s\n' "$jni" | grep -c . || true)"
  if [[ $JNI_ONLY -eq 1 ]]; then
    echo "  JNI exports ($jni_count):"
    [[ -n "$jni" ]] && printf '%s\n' "$jni" | sed 's/^/    /'
  else
    echo "  Exported text symbols: $total"
    echo "  JNI exports: $jni_count"
    if [[ "$jni_count" -eq 0 ]]; then echo "  (none — if this is a JNI plugin, check extern \"C\" and naming)"; fi
  fi
done
