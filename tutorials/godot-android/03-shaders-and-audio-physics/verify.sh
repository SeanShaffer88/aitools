#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

python3 "$ROOT/harnesses/godot/validate_godot_project.py" "$ROOT/templates/godot/shaders"
python3 "$ROOT/harnesses/android/validate_android_jni.py" "$ROOT/templates/android-kotlin-cpp/game-audio-physics"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/test_main.cpp" <<'CPP'
#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>
#include "physics_2d.h"
#include "audio_mixer.h"

int main() {
    aitools::physics::World2D world({0.0f, -10.0f});
    world.add_body({0, {0.0f, 0.0f}, {0.0f, 0.0f}, 10.0f, 0.5f, 0.0f, 0.5f}); // static floor
    int ball = world.add_body({0, {0.0f, 1.5f}, {0.0f, 0.0f}, 0.5f, 0.5f, 1.0f, 0.6f});
    int total_hits = 0;
    for (int i = 0; i < 120; ++i) total_hits += world.step(1.0f / 60.0f);
    assert(total_hits > 0);
    assert(world.bodies()[ball].pos.y >= 0.9f);

    aitools::audio::StereoMixer mixer(48000);
    mixer.trigger_tone(440.0f, 0.5f, 0.05f);
    assert(mixer.active_voices() == 1);
    std::vector<float> buf(480 * 2, 0.0f);
    mixer.render_interleaved(buf.data(), 480);
    float peak = 0.0f;
    for (float s : buf) peak = std::max(peak, std::fabs(s));
    assert(peak > 0.4f && peak <= 1.0f);

    std::cout << "OK   C++20 physics_2d (hits=" << total_hits << ") + audio_mixer (peak=" << peak << ")\n";
    return 0;
}
CPP

SRC="$ROOT/templates/android-kotlin-cpp/game-audio-physics/src/main/cpp"
g++ -std=c++20 -O2 -I"$SRC" "$TMP/test_main.cpp" "$SRC/physics_2d.cpp" "$SRC/audio_mixer.cpp" -o "$TMP/test_engine"
"$TMP/test_engine"
echo "Shaders + Kotlin/C++20 audio/physics walkthrough passed."
