#!/usr/bin/env bash
set -euo pipefail

DIR="" CONFIG="Release" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: build-win-x64.sh --dir <project-dir> [--config Release|Debug] [--dry-run]

Auto-detects language and builds for Windows 11 x64 (no ARM64).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --config) CONFIG="${2:?--config needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$DIR" ]]; then echo "--dir required" >&2; usage; exit 2; fi
cd "$DIR"

run() {
  if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] $*"; else "$@"; fi
}

if ls *.csproj *.fsproj >/dev/null 2>&1; then
  run dotnet build -c "$CONFIG" -r win-x64
elif [[ -f Cargo.toml ]]; then
  run cargo build --release --target x86_64-pc-windows-msvc
elif [[ -f go.mod ]]; then
  if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] GOOS=windows GOARCH=amd64 go build ./..."; else GOOS=windows GOARCH=amd64 go build ./...; fi
elif [[ -f CMakeLists.txt ]]; then
  run cmake -B build -DCMAKE_BUILD_TYPE="$CONFIG"
  run cmake --build build
elif [[ -f build.zig ]]; then
  run zig build -Dtarget=x86_64-windows-gnu
elif [[ -f package.json ]]; then
  run npm run build
elif [[ -f build.gradle.kts ]]; then
  run gradle build
elif [[ -f pyproject.toml ]]; then
  run python3 -m compileall src
else
  echo "Unsupported project type in $DIR" >&2; exit 1
fi
