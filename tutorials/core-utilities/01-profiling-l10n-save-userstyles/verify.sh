#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1. Profiling
bash "$ROOT/tools/profiling/bench-cmd.sh" --runs 2 --warmup 0 --json -- python3 -c "print('ok')" >/dev/null
echo "OK   profiling bench-cmd"

# 2. Testing (golden + json fuzzer)
bash "$ROOT/tools/testing/golden-diff.sh" --golden "$TMP/out.txt" --update -- python3 -c "print('hello')"
bash "$ROOT/tools/testing/golden-diff.sh" --golden "$TMP/out.txt" -- python3 -c "print('hello')"
bash "$ROOT/tools/testing/fuzz-json.sh" -- python3 -c "import sys,json
try: json.loads(sys.stdin.read())
except Exception: pass"

# 3. Localization (positive + negative)
bash "$ROOT/tools/localization/l10n-validate.sh" --base "$ROOT/fixtures/localization/en.json" "$ROOT/fixtures/localization/es.json"
if bash "$ROOT/tools/localization/l10n-validate.sh" --base "$ROOT/fixtures/localization/en.json" "$ROOT/fixtures/localization/broken_fr.json" 2>/dev/null; then
  echo "FAIL: broken_fr.json should have failed" >&2; exit 1
fi
echo "OK   localization negative fixture rejected"

# 4. Save-game v1 -> v2 migration + checksum validation
bash "$ROOT/tools/save-game/save-migrate.sh" "$ROOT/fixtures/save/save_v1.json" --out "$TMP/save_v2.json"
bash "$ROOT/tools/save-game/save-validate.sh" "$TMP/save_v2.json"

# 5. Userstyles
bash "$ROOT/tools/userstyles/userstyle-validate.sh" \
  "$ROOT/templates/userstyle/dark-minimal.user.css" \
  "$ROOT/templates/userstyle/compact-dashboard.user.css"

# 6. Publishing bundle verification
mkdir -p "$TMP/dist" "$TMP/src"
echo "hello" > "$TMP/src/app.txt"
bash "$ROOT/tools/windows/package-win-x64.sh" --name demo --version 1.0.0 --dir "$TMP/src" --out "$TMP/dist"
bash "$ROOT/tools/publishing/verify-release-bundle.sh" --dir "$TMP/dist"

echo "Core utilities walkthrough passed."
