#!/usr/bin/env bash
# run-xunit-console-tests.sh — run a full xUnit test suite with the xUnit
# console runner instead of `dotnet test`.
#
# Why: on some Linux VMs the vstest testhost that `dotnet test` starts
# cannot connect back, so the run times out even though the tests are fine.
# The console runner runs the built test DLL directly and has no testhost.
#
# Two details make or break the run:
#   * The runner files must be copied INTO the test bin folder and run
#     from there. Some tests find the repo root by walking up from the
#     test assembly location; running the runner from its NuGet folder
#     breaks those tests.
#   * Native libraries shipped under the bin folder (for example the
#     SQLite native library in runtimes/<rid>/native) must be on
#     LD_LIBRARY_PATH, or every test that loads them fails.
#
# Usage:
#   run-xunit-console-tests.sh <test-project.csproj | test-assembly.dll> [--configuration Release]
#
# The full suite runs unfiltered. The exit code is the runner's exit code:
# 0 = all tests passed, 1 = test or runtime failure, 2 = usage error.
set -u

CONFIG="Release"
TARGET=""
while [ $# -gt 0 ]; do
  case "$1" in
    --configuration|-c) CONFIG="${2:?--configuration needs a value}"; shift 2 ;;
    --help|-h)
      echo "Usage: run-xunit-console-tests.sh <test-project.csproj | test-assembly.dll> [--configuration Release]"
      echo "Runs the full xUnit suite with the console runner (no vstest testhost)."
      exit 0 ;;
    *) if [ -z "$TARGET" ]; then TARGET="$1"; else echo "Unknown argument: $1" >&2; exit 2; fi; shift ;;
  esac
done
if [ -z "$TARGET" ]; then
  echo "Usage: run-xunit-console-tests.sh <test-project.csproj | test-assembly.dll> [--configuration Release]" >&2
  exit 2
fi

DOTNET="${DOTNET:-dotnet}"
command -v "$DOTNET" >/dev/null 2>&1 || { echo "FAIL: dotnet not found (set DOTNET to its path)" >&2; exit 1; }

# Resolve the test assembly and its bin folder.
if [ -f "$TARGET" ] && [ "${TARGET##*.}" = "dll" ]; then
  ASSEMBLY="$(cd "$(dirname "$TARGET")" && pwd)/$(basename "$TARGET")"
  BIN_DIR="$(dirname "$ASSEMBLY")"
else
  PROJ="$TARGET"
  [ -f "$PROJ" ] || { echo "FAIL: no such project or assembly: $TARGET" >&2; exit 2; }
  echo "Building $PROJ ($CONFIG)..."
  "$DOTNET" build "$PROJ" -c "$CONFIG" || exit 1
  PROJ_DIR="$(cd "$(dirname "$PROJ")" && pwd)"
  NAME="$(basename "$PROJ" .csproj)"
  ASSEMBLY="$(find "$PROJ_DIR/bin/$CONFIG" -name "$NAME.dll" -type f 2>/dev/null | sort | head -1)"
  [ -n "$ASSEMBLY" ] || { echo "FAIL: built assembly $NAME.dll not found under $PROJ_DIR/bin/$CONFIG" >&2; exit 1; }
  BIN_DIR="$(dirname "$ASSEMBLY")"
fi

# Find the newest plain net<N> xUnit console runner in the NuGet cache.
# The netcoreapp and net4x runner folders do not run this recipe correctly;
# the net6.0-style folder is the one that works.
NUGET_ROOT="${NUGET_PACKAGES:-$HOME/.nuget/packages}"
RUNNER_DIR="$(find "$NUGET_ROOT/xunit.runner.console" -type d -regex ".*/tools/net[0-9]+\.[0-9]+" 2>/dev/null | sort -V | tail -1)"
[ -n "$RUNNER_DIR" ] && [ -f "$RUNNER_DIR/xunit.console.dll" ] || {
  echo "FAIL: xunit.runner.console not found in $NUGET_ROOT (restore the test project first)" >&2; exit 1; }

# Copy the runner into the test bin folder and run it from there.
cp -f "$RUNNER_DIR"/* "$BIN_DIR/" || exit 1

export DOTNET_ROLL_FORWARD=LatestMajor
# Put ONLY the host RID's native folder on the library path. Listing every
# RID folder breaks loading: the loader stops at the first file with a
# matching name, and a wrong-architecture copy is a hard failure.
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) RIDS="linux-x64 linux-musl-x64" ;;
  Linux-aarch64) RIDS="linux-arm64 linux-musl-arm64" ;;
  Darwin-arm64) RIDS="osx-arm64" ;;
  Darwin-x86_64) RIDS="osx-x64" ;;
  *) RIDS="" ;;
esac
for rid in $RIDS; do
  if [ -d "$BIN_DIR/runtimes/$rid/native" ]; then
    export LD_LIBRARY_PATH="$BIN_DIR/runtimes/$rid/native${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    break
  fi
done

cd "$BIN_DIR" || exit 1
"$DOTNET" xunit.console.dll "$(basename "$ASSEMBLY")"
exit $?
