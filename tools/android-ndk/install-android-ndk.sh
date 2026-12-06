#!/usr/bin/env bash
set -euo pipefail

REVISION=r27c
VERSION=27.2.12479018
INSTALL_ROOT="${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}/ndk"
URL=""
SET_ENV=0
DRY_RUN=0
FORCE=0

usage() {
  cat <<'EOF'
Usage: install-android-ndk.sh [--revision r27c] [--version 27.2.12479018]
                               [--install-root DIR] [--url URL] [--set-env] [--force] [--dry-run]

Downloads and unpacks an Android NDK into <install-root>/<version>.
Defaults target NDK r27c (required by Godot 4.4+ export templates).
  --set-env    Persist ANDROID_NDK_ROOT in ~/.bashrc / ~/.zshrc
  --dry-run    Print planned actions without doing them
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --revision) REVISION="${2:?--revision needs a value}"; shift 2 ;;
    --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
    --install-root) INSTALL_ROOT="${2:?--install-root needs a value}"; shift 2 ;;
    --url) URL="${2:?--url needs a value}"; shift 2 ;;
    --set-env) SET_ENV=1; shift ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

case "$(uname -s)" in
  Linux*)  PLATFORM=linux ;;
  Darwin*) PLATFORM=darwin ;;
  *) echo "Unsupported OS: $(uname -s) (use the .ps1 on Windows)" >&2; exit 1 ;;
esac

if [[ -z "$URL" ]]; then URL="https://dl.google.com/android/repository/android-ndk-${REVISION}-${PLATFORM}.zip"; fi
DEST="$INSTALL_ROOT/$VERSION"

if [[ -d "$DEST" && $FORCE -eq 0 ]]; then
  echo "NDK already present: $DEST"
else
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] would download $URL and unpack to $DEST"
  else
    echo "Downloading $URL ..."
    TMP="$(mktemp -d)"
    curl -fL --progress-bar -o "$TMP/ndk.zip" "$URL"
    mkdir -p "$INSTALL_ROOT"
    unzip -q "$TMP/ndk.zip" -d "$TMP"
    INNER="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    rm -rf "$DEST"
    mv "$INNER" "$DEST"
    rm -rf "$TMP"
    echo "Installed NDK to $DEST"
  fi
fi

if [[ $SET_ENV -eq 1 ]]; then
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] would add 'export ANDROID_NDK_ROOT=$DEST' to shell rc"
  else
    RC="$HOME/.bashrc"; [[ -f "$HOME/.zshrc" ]] && RC="$HOME/.zshrc"
    if ! grep -q "ANDROID_NDK_ROOT" "$RC" 2>/dev/null; then
      echo "export ANDROID_NDK_ROOT=$DEST" >> "$RC"
      echo "Added ANDROID_NDK_ROOT=$DEST to $RC (source it or open a new shell)"
    else
      sed -i.bak "s|export ANDROID_NDK_ROOT=.*|export ANDROID_NDK_ROOT=$DEST|" "$RC"
      echo "Updated ANDROID_NDK_ROOT=$DEST in $RC (source it or open a new shell)"
    fi
  fi
fi

echo "NDK ready at: $DEST"
