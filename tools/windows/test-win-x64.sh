#!/usr/bin/env bash
set -euo pipefail

DIR="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: test-win-x64.sh --dir <project-dir> [--dry-run]

Auto-detects project language and runs its test suite.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then echo "--dir required" >&2; usage; exit 2; fi
cd "$DIR"
run() { if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] $*"; else "$@"; fi; }

if ls *.csproj *.fsproj >/dev/null 2>&1; then run dotnet test -r win-x64
elif [[ -f Cargo.toml ]]; then run cargo test
elif [[ -f go.mod ]]; then run go test ./...
elif [[ -f CMakeLists.txt ]]; then run ctest --test-dir build --output-on-failure
elif [[ -f pyproject.toml ]]; then run python3 -m unittest discover -s tests
elif [[ -f package.json ]]; then run npm test
elif [[ -f build.gradle.kts ]]; then run gradle test
elif [[ -f build.zig ]]; then run zig build test
else echo "No recognized test runner in $DIR" >&2; exit 1
fi
