#!/usr/bin/env bash
set -euo pipefail

DIR="" OUT="" NAME="" VERSION="1.0.0" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: package-win-x64.sh --dir <src-dir> --out <dist-dir> --name <pkg> [--version 1.0.0] [--dry-run]

Packages Windows 11 x64 build outputs into <name>-<version>-win11-x64.zip + .sha256.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" || -z "$OUT" || -z "$NAME" ]]; then echo "--dir, --out, --name required" >&2; usage; exit 2; fi
ZIP="$OUT/${NAME}-${VERSION}-win11-x64.zip"
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would package $DIR -> $ZIP"; exit 0; fi
mkdir -p "$OUT"
python3 - "$DIR" "$ZIP" <<'PY'
import hashlib, os, sys, zipfile
src, zp = sys.argv[1:3]
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
    for dp, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in sorted(files):
            full = os.path.join(dp, f)
            zf.write(full, os.path.relpath(full, src).replace(os.sep, "/"))
h = hashlib.sha256(open(zp, "rb").read()).hexdigest()
open(zp + ".sha256", "w", encoding="utf-8").write(f"{h}  {os.path.basename(zp)}\n")
print(f"Packaged {zp} (sha256: {h})")
PY
