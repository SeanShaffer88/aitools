#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FAILED=0

echo "== bash -n on all .sh =="
while IFS= read -r f; do
  if bash -n "$f"; then echo "OK   $f"; else echo "FAIL $f"; FAILED=1; fi
done < <(find "$REPO_ROOT/tools" -name '*.sh' | sort)

if command -v shellcheck >/dev/null 2>&1; then
  echo "== shellcheck =="
  while IFS= read -r f; do
    if shellcheck -x "$f"; then echo "OK   $f"; else echo "FAIL $f"; FAILED=1; fi
  done < <(find "$REPO_ROOT/tools" -name '*.sh' | sort)
else
  echo "shellcheck not installed; skipping (CI installs it)"
fi

if command -v pwsh >/dev/null 2>&1; then
  echo "== PowerShell parse check =="
  while IFS= read -r f; do
    if pwsh -NoProfile -Command "\$e=\$null; [void][System.Management.Automation.Language.Parser]::ParseFile('$f', [ref]\$null, [ref]\$e); if (\$e.Count -gt 0) { \$e | ForEach-Object { Write-Host \$_.Message }; exit 1 }"; then
      echo "OK   $f"
    else
      echo "FAIL $f"; FAILED=1
    fi
  done < <(find "$REPO_ROOT/tools" -name '*.ps1' | sort)
else
  echo "pwsh not installed; skipping PS parse check (CI runs it)"
fi

if command -v python3 >/dev/null 2>&1; then
  echo "== YAML parse =="
  for f in "$REPO_ROOT"/tools/ci/workflows/*.yml; do
    if python3 -c "import yaml,sys; yaml.safe_load(open('$f'))" 2>/dev/null; then echo "OK   $f"; else echo "FAIL $f"; FAILED=1; fi
  done
fi

if [[ $FAILED -ne 0 ]]; then echo "SCRIPT CHECKS FAILED" >&2; exit 1; fi
echo "All script checks passed."
