#pragma once
#include <cstdint>
#include <vector>

namespace aitools::physics {

struct Vec2 {
    float x = 0.0f;
    float y = 0.0f;
};

struct Body2D {
    int32_t id = 0;
    Vec2 pos{};
    Vec2 vel{};
    float half_w = 0.5f;
    float half_h = 0.5f;
    float inv_mass = 1.0f; // 0 = static
    float restitution = 0.5f;
};

class World2D {
public:
    explicit World2D(Vec2 gravity = {0.0f, -9.81f});
    int32_t add_body(const Body2D& body);
    int32_t step(float dt);
    const std::vector<Body2D>& bodies() const { return bodies_; }
    static bool aabb_overlap(const Body2D& a, const Body2D& b);

private:
    Vec2 gravity_;
    std::vector<Body2D> bodies_;
};

} // namespace aitools::physics
