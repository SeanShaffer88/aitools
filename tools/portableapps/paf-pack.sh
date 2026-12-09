#!/usr/bin/env bash
# DEPRECATED (2026-12-08): this tool uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
set -euo pipefail

DIR="" OUT="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: paf-pack.sh --dir ./MyApp --out ./dist/MyApp.paf.exe [--dry-run]

Step 1 of PAF packaging: 7z-compresses the PAF folder into MyApp.7z.
Step 2 (manual, external-only tool): run the PortableApps.com Installer on the
7z next to App/AppInfo/installer.ini to produce the final .paf.exe.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" || -z "$OUT" ]]; then echo "--dir and --out are required" >&2; usage; exit 2; fi
if [[ ! -f "$DIR/App/AppInfo/appinfo.ini" ]]; then echo "Not a PAF (no App/AppInfo/appinfo.ini): $DIR" >&2; exit 2; fi
command -v 7z >/dev/null 2>&1 || { echo "7z not found (tools/download-common-tools.ps1 installs 7zip.7zip)" >&2; exit 1; }

NAME="$(basename "$DIR")"
SEVENZ="$(dirname "$OUT")/$NAME.7z"
mkdir -p "$(dirname "$OUT")"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] 7z a -t7z $SEVENZ $DIR/*"
  echo "[dry-run] then run PortableApps.com Installer on $SEVENZ -> $OUT"
  exit 0
fi

7z a -t7z "$SEVENZ" "$DIR" >/dev/null
echo "Created $SEVENZ"
echo "Final step (manual): open PortableApps.com Installer, select $SEVENZ, output -> $OUT"
