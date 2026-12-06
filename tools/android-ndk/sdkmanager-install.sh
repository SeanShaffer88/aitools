#!/usr/bin/env bash
set -euo pipefail

PACKAGES=(
  "platform-tools"
  "platforms;android-35"
  "build-tools;35.0.0"
  "cmake;3.22.1"
  "ndk;27.2.12479018"
)
SDKMANAGER=""
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: sdkmanager-install.sh [--sdkmanager PATH] [--package PKG ...] [--dry-run]

Installs the standard Android SDK packages via sdkmanager.
Default sdkmanager: $ANDROID_SDK_ROOT/cmdline-tools/latest/bin/sdkmanager
EOF
}

EXTRA=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sdkmanager) SDKMANAGER="${2:?--sdkmanager needs a value}"; shift 2 ;;
    --package) EXTRA+=("${2:?--package needs a value}"); shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "${ANDROID_SDK_ROOT:-}" ]]; then echo "ANDROID_SDK_ROOT is not set" >&2; exit 2; fi
if [[ -z "$SDKMANAGER" ]]; then SDKMANAGER="$ANDROID_SDK_ROOT/cmdline-tools/latest/bin/sdkmanager"; fi
if [[ ! -x "$SDKMANAGER" ]]; then echo "sdkmanager not found at $SDKMANAGER" >&2; exit 1; fi

ALL=("${PACKAGES[@]}" ${EXTRA[@]+"${EXTRA[@]}"})
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] $SDKMANAGER --sdk_root=$ANDROID_SDK_ROOT ${ALL[*]}"
else
  yes | "$SDKMANAGER" --licenses --sdk_root="$ANDROID_SDK_ROOT" >/dev/null || true
  "$SDKMANAGER" --sdk_root="$ANDROID_SDK_ROOT" "${ALL[@]}"
  echo "Installed ${#ALL[@]} package(s)"
fi
