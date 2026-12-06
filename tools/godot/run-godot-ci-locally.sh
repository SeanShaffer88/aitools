#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

PROJECT="${PROJECT_DIR:-.}"
PRESET="${PRESET:-Android}"
OUTPUT="${OUTPUT:-build/android/game.apk}"
MODE="${MODE:-Release}"

echo "Running the CI export steps locally..."
echo "  repo:    $REPO_ROOT"
echo "  project: $(cd "$PROJECT" && pwd)"
echo "  preset:  $PRESET ($MODE) -> $OUTPUT"

bash "$REPO_ROOT/tools/godot/validate-project.sh" --project "$PROJECT"
bash "$REPO_ROOT/tools/godot/export-android.sh" --project "$PROJECT" --preset "$PRESET" --output "$OUTPUT" --mode "$MODE"

echo "Local CI run complete. Artifact: $OUTPUT"
