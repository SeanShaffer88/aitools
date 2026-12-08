#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
python3 "$ROOT/harnesses/godot/validate_godot_project.py" \
  "$ROOT/templates/godot/starter-2d-game" \
  "$ROOT/templates/godot/starter-3d-mobile" \
  "$ROOT/templates/godot/gdextension-cpp" \
  "$ROOT/templates/godot/shaders"
