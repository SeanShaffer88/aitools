#include "fast_math.h"
#include <algorithm>

namespace aitools {
float lerp_clamped(float a, float b, float t) {
    float c = std::clamp(t, 0.0f, 1.0f);
    return a + (b - a) * c;
}
int32_t damage_roll(int32_t base_damage, int32_t armor) {
    int32_t reduced = base_damage - std::max<int32_t>(0, armor / 2);
    return std::max<int32_t>(1, reduced);
}
}
