#pragma once
#include <cstdint>

namespace aitools {
float lerp_clamped(float a, float b, float t);
int32_t damage_roll(int32_t base_damage, int32_t armor);
}
