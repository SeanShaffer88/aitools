#!/usr/bin/env bash
set -euo pipefail

ACTION="" APK="" PACKAGE=com.example.game TAG="" FILE="" REMOTE=/sdcard/ SERIAL="" ADB=adb

usage() {
  cat <<'EOF'
Usage: adb-helpers.sh --action ACTION [options]

Actions:
  devices       List connected devices
  install       --apk FILE            Install (replace) an APK
  uninstall     [--package PKG]       Uninstall app
  logcat        [--tag TAG]           Dump logcat (tag filter, default all)
  clear         [--package PKG]       Clear app data
  push          --file LOCAL --remote DIR   Push file to device
  pull          --file REMOTE --remote LOCAL_OUT   Pull file from device
  screenrecord  [--file out.mp4]      30s screen recording pulled to local
  reboot

Options: --serial SERIAL  --adb PATH
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --action) ACTION="${2:?--action needs a value}"; shift 2 ;;
    --apk) APK="${2:?--apk needs a value}"; shift 2 ;;
    --package) PACKAGE="${2:?--package needs a value}"; shift 2 ;;
    --tag) TAG="${2:?--tag needs a value}"; shift 2 ;;
    --file) FILE="${2:?--file needs a value}"; shift 2 ;;
    --remote) REMOTE="${2:?--remote needs a value}"; shift 2 ;;
    --serial) SERIAL="${2:?--serial needs a value}"; shift 2 ;;
    --adb) ADB="${2:?--adb needs a value}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$ACTION" ]]; then echo "--action is required" >&2; usage; exit 2; fi
command -v "$ADB" >/dev/null 2>&1 || { echo "adb not found; install platform-tools first" >&2; exit 1; }

S=()
if [[ -n "$SERIAL" ]]; then S=(-s "$SERIAL"); fi

case "$ACTION" in
  devices) "$ADB" "${S[@]}" devices -l ;;
  install) [[ -n "$APK" ]] || { echo "--apk required" >&2; exit 2; }; "$ADB" "${S[@]}" install -r "$APK" ;;
  uninstall) "$ADB" "${S[@]}" uninstall "$PACKAGE" ;;
  logcat) if [[ -n "$TAG" ]]; then "$ADB" "${S[@]}" logcat -d "$TAG:V *:S"; else "$ADB" "${S[@]}" logcat -d; fi ;;
  clear) "$ADB" "${S[@]}" shell pm clear "$PACKAGE" ;;
  push) [[ -n "$FILE" ]] || { echo "--file required" >&2; exit 2; }; "$ADB" "${S[@]}" push "$FILE" "$REMOTE" ;;
  pull) [[ -n "$FILE" ]] || { echo "--file (remote source) required" >&2; exit 2; }; "$ADB" "${S[@]}" pull "$FILE" "$REMOTE" ;;
  screenrecord) [[ -n "$FILE" ]] || FILE=recording.mp4; "$ADB" "${S[@]}" shell screenrecord --time-limit 30 "/sdcard/$FILE"; "$ADB" "${S[@]}" pull "/sdcard/$FILE" "$FILE" ;;
  reboot) "$ADB" "${S[@]}" reboot ;;
  *) echo "Unknown action: $ACTION" >&2; usage; exit 2 ;;
esac
