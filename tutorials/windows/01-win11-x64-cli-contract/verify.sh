#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/windows/cli_contract_harness.py" \
  --contract "$ROOT/fixtures/windows/cli-contracts/sample_contract.json" \
  --cmd "python3 $ROOT/templates/windows-langs/python-win11-x64/src/winapp/cli.py"
