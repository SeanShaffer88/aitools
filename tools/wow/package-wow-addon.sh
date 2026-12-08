#!/usr/bin/env bash
set -euo pipefail

DIR="" OUT="" VERSION="1.0.0" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: package-wow-addon.sh --dir <addon-dir> --out <dist-dir> [--version 1.0.0] [--dry-run]

Packages a World of Warcraft addon into a release zip with SHA256 checksum.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" || -z "$OUT" ]]; then
  echo "--dir and --out are required" >&2
  usage
  exit 2
fi

SRC="$(cd "$DIR" && pwd)"
ADDON_NAME="$(basename "$SRC")"
ZIP_PATH="$OUT/${ADDON_NAME}-${VERSION}.zip"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would package $SRC into $ZIP_PATH"
  exit 0
fi

mkdir -p "$OUT"
python3 - "$SRC" "$ZIP_PATH" "$ADDON_NAME" "$VERSION" <<'PY'
import hashlib, os, sys, zipfile
src, zip_path, addon_name, version = sys.argv[1:5]
SKIP_DIRS = {".git", ".github", "tests", "__pycache__"}
SKIP_FILES = {".luacheckrc", ".luarc.json", ".pkgmeta"}
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for dp, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in sorted(files):
            if f in SKIP_FILES:
                continue
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, src).replace(os.sep, "/")
            arc = f"{addon_name}/{rel}"
            if f.endswith(".toc"):
                data = open(full, encoding="utf-8").read().replace("@project-version@", version)
                zf.writestr(arc, data.encode("utf-8"))
            else:
                zf.write(full, arc)
h = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
with open(zip_path + ".sha256", "w", encoding="utf-8") as sf:
    sf.write(f"{h}  {os.path.basename(zip_path)}\n")
print(f"Packaged {zip_path} (sha256: {h})")
PY
