#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
FORCE=0

usage() {
  cat <<'EOF'
Usage: download-common-tools.sh [--dry-run] [--force] [--help]

Installs the common game-dev dependencies via Homebrew (macOS) or apt (Debian/Ubuntu).

  --dry-run   Print what would be installed without installing anything.
  --force     Reinstall even if a package is already present.
  --help      Show this help.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

BREW_PACKAGES=(
  git python@3.12 node rust cmake llvm ffmpeg imagemagick
  openjdk@17 android-studio godot blender audacity 7zip
  docker gimp vlc obs epic-games-launcher
)
APT_PACKAGES=(
  git python3 python3-pip python3-venv nodejs npm rustc cargo
  cmake llvm ffmpeg imagemagick p7zip-full unzip
)

install_one() {
  local pkg="$1"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] would install: $pkg"
    return 0
  fi
  echo "installing: $pkg"
  "$@"
}

if command -v brew >/dev/null 2>&1; then
  for pkg in "${BREW_PACKAGES[@]}"; do
    if [[ $FORCE -eq 0 ]] && { brew list --formula "$pkg" >/dev/null 2>&1 || brew list --cask "$pkg" >/dev/null 2>&1; }; then
      echo "already installed: $pkg"
      continue
    fi
    install_one "$pkg" brew install "$pkg" || echo "WARN: failed to install $pkg" >&2
  done
elif command -v apt-get >/dev/null 2>&1; then
  if [[ $DRY_RUN -eq 1 ]]; then
    for pkg in "${APT_PACKAGES[@]}"; do echo "[dry-run] would apt-get install: $pkg"; done
  else
    sudo apt-get update
    sudo apt-get install -y "${APT_PACKAGES[@]}" || echo "WARN: apt-get reported failures (continuing)" >&2
    echo "Note: godot, android-studio, blender and audacity are not in apt; install them from their official sites or use Flatpak/Snap."
  fi
else
  echo "No supported package manager found (need brew on macOS or apt-get on Debian/Ubuntu)." >&2
  exit 1
fi

echo "Done. Verify your setup with the commands in docs/PREREQUISITES.md."
