#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/wow/toc_validator.py" \
  "$ROOT/templates/wow/minimap-ldb-addon/MinimapDemo.toc" \
  "$ROOT/templates/wow/ace3-style-modular-addon/AceStyleDemo.toc"
echo "WoW minimap & Ace3-style modular addon walkthrough passed."
