#!/usr/bin/env bash
set -euo pipefail

NAME="" DIR="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: new-python-project.sh --name mytool [--dir DIR] [--dry-run]

Scaffolds a src-layout Python project using templates/python/pyproject.toml,
then creates the venv via setup-venv.sh.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$NAME" ]]; then echo "--name is required" >&2; usage; exit 2; fi
DIR="${DIR:-$NAME}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would create $DIR/{pyproject.toml,README.md,src/$NAME/__init__.py,tests/,.venv}"
  exit 0
fi

mkdir -p "$DIR/src/$NAME" "$DIR/tests"
sed "s/mytool/$NAME/g" "$REPO_ROOT/templates/python/pyproject.toml" > "$DIR/pyproject.toml"
cat > "$DIR/README.md" <<README
# $NAME

Scaffolded by tools/python/new-python-project.sh
README
touch "$DIR/src/$NAME/__init__.py" "$DIR/tests/__init__.py"
echo ".venv/" > "$DIR/.gitignore"
echo "Created project $DIR"
bash "$REPO_ROOT/tools/python/setup-venv.sh" --project "$DIR" --venv .venv
