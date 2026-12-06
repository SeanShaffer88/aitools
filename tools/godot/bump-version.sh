#!/usr/bin/env bash
set -euo pipefail

PROJECT=. PRESET="" VERSION_NAME="" VERSION_CODE=0 DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: bump-version.sh --project DIR --preset NAME [--version-name 1.2.0] [--version-code 12] [--dry-run]

Updates version/name and version/code inside the [preset.N].options block of the
named preset in <project>/export_presets.cfg.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --preset) PRESET="${2:?--preset needs a value}"; shift 2 ;;
    --version-name) VERSION_NAME="${2:?--version-name needs a value}"; shift 2 ;;
    --version-code) VERSION_CODE="${2:?--version-code needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PRESET" ]]; then echo "--preset is required" >&2; usage; exit 2; fi
CFG="$PROJECT/export_presets.cfg"
if [[ ! -f "$CFG" ]]; then echo "No export_presets.cfg in $PROJECT" >&2; exit 2; fi

python3 - "$CFG" "$PRESET" "$VERSION_NAME" "$VERSION_CODE" "$DRY_RUN" <<'PYEOF'
import re, sys
cfg, preset, vname, vcode, dry = sys.argv[1:6]
text = open(cfg, encoding="utf-8").read()
blocks = list(re.finditer(r"\[preset\.\d+\].*?(?=\[preset\.\d+\]|\Z)", text, re.S))
target = None
for b in blocks:
    if re.search(r'^name="' + re.escape(preset) + r'"', b.group(0), re.M):
        target = b
        break
if target is None:
    sys.exit(f"Preset '{preset}' not found in {cfg}")
new_block = target.group(0)
if vname:
    new_block = re.sub(r'(?m)^version/name=.*$', f'version/name="{vname}"', new_block)
if vcode != "0":
    new_block = re.sub(r'(?m)^version/code=.*$', f'version/code={vcode}', new_block)
if dry == "1":
    print("[dry-run] would update block:")
    print(new_block[:400])
else:
    open(cfg, "w", encoding="utf-8").write(text[:target.start()] + new_block + text[target.end():])
    print(f"Updated preset '{preset}' in {cfg}")
PYEOF
