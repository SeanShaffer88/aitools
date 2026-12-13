#!/usr/bin/env bash
# verify-release-assets.sh — verify a published GitHub release end to end.
#
# Downloads every asset of a release into a fresh folder, then checks:
#   * the asset set matches the expected names exactly (no missing, no extra);
#   * no forbidden asset is present (for example a plain .zip portable,
#     when the release shape is Setup.exe + .paf.exe + SHA256SUMS.txt);
#   * every file listed in SHA256SUMS.txt matches its recorded hash.
#
# This is the read-back step of a tag-only release: a release page that
# exists is not proof the right files landed intact.
#
# Usage:
#   verify-release-assets.sh --repo OWNER/REPO --tag v1.2.3 \
#       --expect "App-v1.2.3-x64-Setup.exe,AppPortable_1.2.3.0.paf.exe,SHA256SUMS.txt" \
#       [--forbid "*.zip"] [--keep DIR]
#
# Needs the GitHub CLI (`gh`) signed in, or a public repo.
# Exit: 0 = verified, 1 = verification failed, 2 = usage error.
set -u

REPO="" TAG="" EXPECT="" FORBID="" KEEP=""
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) REPO="${2:?--repo needs a value}"; shift 2 ;;
    --tag) TAG="${2:?--tag needs a value}"; shift 2 ;;
    --expect) EXPECT="${2:?--expect needs a value}"; shift 2 ;;
    --forbid) FORBID="${2:?--forbid needs a value}"; shift 2 ;;
    --keep) KEEP="${2:?--keep needs a value}"; shift 2 ;;
    --help|-h)
      echo "Usage: verify-release-assets.sh --repo OWNER/REPO --tag vX.Y.Z --expect \"name1,name2,SHA256SUMS.txt\" [--forbid \"*.zip\"] [--keep DIR]"
      echo "Downloads the release assets and checks the set plus SHA256SUMS.txt hashes."
      exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [ -z "$REPO" ] || [ -z "$TAG" ] || [ -z "$EXPECT" ]; then
  echo "Usage: verify-release-assets.sh --repo OWNER/REPO --tag vX.Y.Z --expect <comma-names> [--forbid <glob>] [--keep DIR]" >&2
  exit 2
fi
command -v gh >/dev/null 2>&1 || { echo "FAIL: gh (GitHub CLI) not found" >&2; exit 1; }

WORK="${KEEP:-$(mktemp -d)}"
mkdir -p "$WORK" || exit 1
echo "Downloading $REPO@$TAG assets to $WORK ..."
gh release download "$TAG" --repo "$REPO" --dir "$WORK" || { echo "FAIL: download failed" >&2; exit 1; }

python3 - "$WORK" "$EXPECT" "$FORBID" <<'PY'
import fnmatch, hashlib, os, sys

d, expect_csv, forbid = sys.argv[1], sys.argv[2], sys.argv[3]
expected = sorted(n.strip() for n in expect_csv.split(",") if n.strip())
actual = sorted(f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f)))

fail = []
if actual != expected:
    fail.append(f"asset set mismatch: expected {expected}, got {actual}")
if forbid:
    for f in actual:
        if fnmatch.fnmatch(f.lower(), forbid.lower()):
            fail.append(f"forbidden asset present: {f}")

sums = os.path.join(d, "SHA256SUMS.txt")
if "SHA256SUMS.txt" not in actual:
    fail.append("SHA256SUMS.txt missing from the release")
else:
    listed = {}
    for line in open(sums, encoding="utf-8"):
        parts = line.split()
        if len(parts) >= 2:
            listed[parts[1].lstrip("*")] = parts[0].lower()
    for name, want in listed.items():
        p = os.path.join(d, name)
        if not os.path.isfile(p):
            fail.append(f"listed in SHA256SUMS.txt but not downloaded: {name}")
            continue
        got = hashlib.sha256(open(p, "rb").read()).hexdigest()
        if got != want:
            fail.append(f"hash mismatch: {name}")
    for f in actual:
        if f != "SHA256SUMS.txt" and f not in listed:
            fail.append(f"downloaded but not listed in SHA256SUMS.txt: {f}")

if fail:
    for msg in fail:
        print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)
print(f"OK   verified {len(actual)} assets in {d}: set matches, all hashes match")
PY
STATUS=$?
if [ -z "$KEEP" ] && [ $STATUS -eq 0 ]; then rm -rf "$WORK"; fi
exit $STATUS
