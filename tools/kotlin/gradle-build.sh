#!/usr/bin/env bash
set -euo pipefail

PROJECT=. TASK=build GRADLEW= DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: gradle-build.sh [--project DIR] [--task build|test|assembleRelease|clean] [--gradlew PATH] [--dry-run]

Runs a Gradle task via the project's wrapper (gradlew) or a gradlew you pass.
For Android projects use --task assembleRelease (needs the SDK/NDK setup from
tools/android-ndk/).
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="${2:?--project needs a value}"; shift 2 ;;
    --task) TASK="${2:?--task needs a value}"; shift 2 ;;
    --gradlew) GRADLEW="${2:?--gradlew needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

PROJECT="$(cd "$PROJECT" && pwd)"
if [[ -z "$GRADLEW" ]]; then
  if [[ -x "$PROJECT/gradlew" ]]; then GRADLEW="$PROJECT/gradlew"
  elif command -v gradle >/dev/null 2>&1; then GRADLEW=gradle
  else echo "No gradlew in $PROJECT and no gradle on PATH" >&2; exit 1; fi
fi

CMD=("$GRADLEW" "-p" "$PROJECT" "$TASK")
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] ${CMD[*]}"
else
  "${CMD[@]}"
  echo "Gradle task '$TASK' done for $PROJECT"
fi
