#!/usr/bin/env bash
set -euo pipefail

PROJECT="" EDITOR="" METHOD=EditorBuild.Build TARGET=Android LOG=unity-build.log OUTPUT="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: unity-build.sh --project DIR [--editor PATH] [--method EditorBuild.Build]
                      [--build-target Android] [--log FILE] [--output PATH] [--dry-run]

Batch-mode Unity build. Requires templates/unity/EditorBuild.example.cs in Assets/Editor.
Default editor: newest under /Applications/Unity/Hub/Editor or ~/Unity/Hub/Editor.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --editor) EDITOR="${2:?--editor needs a value}"; shift 2 ;;
    --method) METHOD="${2:?--method needs a value}"; shift 2 ;;
    --build-target) TARGET="${2:?--build-target needs a value}"; shift 2 ;;
    --log) LOG="${2:?--log needs a value}"; shift 2 ;;
    --output) OUTPUT="${2:?--output needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$PROJECT" ]]; then echo "--project is required" >&2; usage; exit 2; fi
if [[ ! -d "$PROJECT/ProjectSettings" ]]; then echo "Not a Unity project (no ProjectSettings): $PROJECT" >&2; exit 2; fi
if [[ -z "$EDITOR" ]]; then
  for root in /Applications/Unity/Hub/Editor "$HOME/Unity/Hub/Editor" /opt/unity/editor; do
    if [[ -d "$root" ]]; then
      EDITOR="$(find "$root" -maxdepth 3 -name Unity -type f 2>/dev/null | sort -r | head -n 1)"
      [[ -n "$EDITOR" ]] && break
    fi
  done
fi
if [[ -z "$EDITOR" || ! -x "$EDITOR" ]]; then echo "Unity editor not found; pass --editor" >&2; exit 1; fi

export BUILD_OUTPUT="$OUTPUT"
CMD=("$EDITOR" -batchmode -quit -projectPath "$PROJECT" -executeMethod "$METHOD" -buildTarget "$TARGET" -logFile "$LOG")
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Unity build succeeded ($TARGET). Log: $LOG"
fi
