#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/android/validate_android_jni.py" \
  "$ROOT/templates/android-kotlin-cpp" \
  "$ROOT/templates/godot/android-plugin-kotlin"
