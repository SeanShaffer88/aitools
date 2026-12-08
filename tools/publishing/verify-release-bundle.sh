#!/usr/bin/env bash
set -euo pipefail
DIR=""
usage() { echo "Usage: verify-release-bundle.sh --dir <dist-dir>"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$DIR" ]]; then usage; exit 2; fi
python3 - "$DIR" <<'PY'
import hashlib, os, sys, zipfile

d = sys.argv[1]
zips = sorted(f for f in os.listdir(d) if f.endswith(".zip"))
if not zips:
    print(f"FAIL: no .zip archives in {d}", file=sys.stderr)
    sys.exit(1)
forbidden = (".env", ".pem", ".pfx", ".p12", ".key")
for z in zips:
    zp = os.path.join(d, z)
    sp = zp + ".sha256"
    if not os.path.isfile(sp):
        print(f"FAIL: missing sidecar {sp}", file=sys.stderr)
        sys.exit(1)
    actual = hashlib.sha256(open(zp, "rb").read()).hexdigest()
    expected = open(sp, encoding="utf-8").read().strip().split()[0].lower()
    if actual != expected:
        print(f"FAIL: checksum mismatch for {z}", file=sys.stderr)
        sys.exit(1)
    with zipfile.ZipFile(zp) as zf:
        for name in zf.namelist():
            if any(name.lower().endswith(ext) for ext in forbidden):
                print(f"FAIL: forbidden secret file inside {z}: {name}", file=sys.stderr)
                sys.exit(1)
    print(f"OK   verified {z} (sha256 match, 0 secret files)")
PY
