#!/usr/bin/env bash
set -euo pipefail

KEYSTORE="$HOME/.android/debug.keystore"
PASSWORD=android
ALIAS=androiddebugkey
FORCE=0
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: create-debug-keystore.sh [--keystore PATH] [--password android] [--alias androiddebugkey] [--force] [--dry-run]

Creates the standard Android debug keystore at ~/.android/debug.keystore
(used by Godot export presets and CI). Never use this for release signing.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --keystore) KEYSTORE="${2:?--keystore needs a value}"; shift 2 ;;
    --password) PASSWORD="${2:?--password needs a value}"; shift 2 ;;
    --alias) ALIAS="${2:?--alias needs a value}"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

command -v keytool >/dev/null 2>&1 || { echo "keytool not found; install a JDK 17 first" >&2; exit 1; }

if [[ -f "$KEYSTORE" && $FORCE -eq 0 ]]; then
  echo "Debug keystore already exists: $KEYSTORE"
  exit 0
fi

mkdir -p "$(dirname "$KEYSTORE")"
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] keytool -genkeypair -keystore $KEYSTORE -storepass *** -keypass *** -alias $ALIAS -dname CN=Android Debug,O=Android,C=US -keyalg RSA -keysize 2048 -validity 10000"
else
  keytool -genkeypair -keystore "$KEYSTORE" -storepass "$PASSWORD" -keypass "$PASSWORD" \
    -alias "$ALIAS" -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 10000
  echo "Created debug keystore: $KEYSTORE"
fi
