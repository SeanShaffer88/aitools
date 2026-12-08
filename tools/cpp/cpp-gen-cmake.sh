#!/usr/bin/env bash
set -euo pipefail
NAME="" DIR="." DRY_RUN=0
usage() { echo "Usage: cpp-gen-cmake.sh --name <project> [--dir <path>] [--dry-run]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?missing}"; shift 2 ;;
    --dir) DIR="${2:?missing}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done
if [[ -z "$NAME" ]]; then usage; exit 2; fi
OUT="$DIR/CMakeLists.txt"
if [[ $DRY_RUN -eq 1 ]]; then echo "[dry-run] would write $OUT"; exit 0; fi
mkdir -p "$DIR"
cat > "$OUT" <<EOF
cmake_minimum_required(VERSION 3.22)
project(${NAME} LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(MSVC)
  add_compile_options(/W4 /permissive- /utf-8)
else()
  add_compile_options(-Wall -Wextra)
endif()
add_executable(${NAME} src/main.cpp)
EOF
echo "Wrote $OUT"
