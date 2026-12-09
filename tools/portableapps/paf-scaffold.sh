#!/usr/bin/env bash
# DEPRECATED (2026-12-08): this tool uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
set -euo pipefail

NAME="" DIR="" EXE="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: paf-scaffold.sh --name MyApp --dir ./MyApp --exe MyApp.exe [--dry-run]

Scaffolds a PortableApps.com Format folder: App/AppInfo/{appinfo.ini,installer.ini},
App/<exe placeholder note>, Data/, Other/.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --exe) EXE="${2:?--exe needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

for v in NAME DIR EXE; do
  if [[ -z "${!v}" ]]; then echo "--$(echo "$v" | tr 'A-Z' 'a-z') is required" >&2; usage; exit 2; fi
done
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would scaffold $DIR with App/AppInfo from templates/portableapps"
  exit 0
fi

mkdir -p "$DIR/App/AppInfo" "$DIR/Data" "$DIR/Other"
sed -e "s/MyApp/$NAME/g" "$REPO_ROOT/templates/portableapps/appinfo.ini" > "$DIR/App/AppInfo/appinfo.ini"
sed -e "s/MyApp/$NAME/g" "$REPO_ROOT/templates/portableapps/installer.ini" > "$DIR/App/AppInfo/installer.ini"
cat > "$DIR/App/$EXE.readme.txt" <<NOTE
Place the real $EXE binary here ($DIR/App/$EXE).
The appinfo.ini [Control] Start entry expects the portable launcher;
adjust Start= in appinfo.ini to match your launcher name.
NOTE
echo "Scaffolded PAF at $DIR"
echo "Next: put your binary in $DIR/App/, edit appinfo.ini, then paf-validate.ps1 and paf-pack.sh."
