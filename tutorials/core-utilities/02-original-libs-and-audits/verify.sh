#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 "$ROOT/harnesses/orig-libs/test_orig_libs.py"
bash "$ROOT/tools/kotlin/kt-lint-check.sh" "$ROOT/templates/kotlin/game-utils"
bash "$ROOT/tools/cpp/cpp-check-headers.sh" "$ROOT/vendor/aitools-orig/cpp"
bash "$ROOT/tools/python/py-audit.sh" "$ROOT/vendor/aitools-orig/python"
bash "$ROOT/tools/utils/find-secrets.sh" "$ROOT"

if command -v g++ >/dev/null 2>&1; then
  cat > "$TMP/test_orig.cpp" <<'CPP'
#include <cassert>
#include <filesystem>
#include <iostream>
#include "aitools_spsc_ring.h"
#include "aitools_wav.h"
#include "aitools_math.h"
#include "aitools_ini.h"

int main() {
    aitools::SpscRingBuffer<int, 8> rb;
    for (int i = 1; i <= 5; ++i) assert(rb.push(i));
    int out = 0;
    assert(rb.pop(out) && out == 1);

    auto samples = aitools::wav::synth_sine(440.0f, 0.05f, 48000, 0.5f);
    assert(samples.size() == 2400);
    std::string wavPath = std::filesystem::temp_directory_path().string() + "/aitools_test.wav";
    assert(aitools::wav::write_pcm16(wavPath, samples, 48000, 1));
    assert(std::filesystem::file_size(wavPath) == 44 + 2400 * 2);
    std::filesystem::remove(wavPath);

    aitools::math::Vec3 a{1, 0, 0}, b{0, 1, 0};
    auto c = a.cross(b);
    assert(c.z > 0.99f);

    auto doc = aitools::ini::parse("[App]\nArch = x64\n");
    assert(doc["App"]["Arch"] == "x64");
    std::cout << "OK   original C++20 headers passed (spsc_ring, wav, math, ini)\n";
    return 0;
}
CPP
  g++ -std=c++20 -O2 -I"$ROOT/vendor/aitools-orig/cpp" "$TMP/test_orig.cpp" -o "$TMP/test_orig"
  "$TMP/test_orig"
fi
echo "Original libraries & audits walkthrough passed."
