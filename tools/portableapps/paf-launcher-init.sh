#!/usr/bin/env bash
# DEPRECATED (2026-12-08): this tool uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
set -euo pipefail
DIR="" NAME="" EXE64="" DRY_RUN=0
usage() { echo "Usage: paf-launcher-init.sh --dir <paf-dir> --name <AppPortable> --exe64 <Sub\\App.exe> [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --name) NAME="${2:?missing}"; shift 2 ;;
    --exe64) EXE64="${2:?missing}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" || -z "$NAME" || -z "$EXE64" ]]; then usage; exit 2; fi
OUT="$DIR/App/AppInfo/Launcher/${NAME}.ini"
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would write $OUT"; exit 0; fi
mkdir -p "$(dirname "$OUT")"
cat > "$OUT" <<EOF
[Launch]
ProgramExecutable64=$EXE64
DirectoryMoveOK=yes
SupportsUNC=yes

[Environment]
PORTABLE_DATA_DIR=%PAL:DataDir%\settings
EOF
echo "Wrote $OUT"
