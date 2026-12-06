#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROJECT="${PROJECT_DIR:-.}"

echo "Reproducing tools/ci/workflows/godot-android-ci.yml locally"
echo "Requirements: godot 4.x (GODOT_BIN), JDK 17 (java/keytool), Android SDK (ANDROID_SDK_ROOT), export templates installed."

if ! command -v java >/dev/null 2>&1; then echo "WARN: java not found (needed for keytool/debug keystore)" >&2; fi
if [[ -z "${ANDROID_SDK_ROOT:-}" ]]; then echo "WARN: ANDROID_SDK_ROOT not set" >&2; fi

if [[ ! -f "$HOME/.android/debug.keystore" ]]; then
  mkdir -p "$HOME/.android"
  keytool -genkeypair -keystore "$HOME/.android/debug.keystore" -storepass android -keypass android \
    -alias androiddebugkey -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 10000
  echo "Created debug keystore at $HOME/.android/debug.keystore"
fi

bash "$REPO_ROOT/tools/godot/run-godot-ci-locally.sh"
