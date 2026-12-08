#include "physics_2d.h"
#include <algorithm>
#include <cmath>

namespace aitools::physics {

World2D::World2D(Vec2 gravity) : gravity_(gravity) {}

int32_t World2D::add_body(const Body2D& body) {
    Body2D copy = body;
    copy.id = static_cast<int32_t>(bodies_.size());
    bodies_.push_back(copy);
    return copy.id;
}

bool World2D::aabb_overlap(const Body2D& a, const Body2D& b) {
    return std::fabs(a.pos.x - b.pos.x) < (a.half_w + b.half_w) &&
           std::fabs(a.pos.y - b.pos.y) < (a.half_h + b.half_h);
}

int32_t World2D::step(float dt) {
    for (auto& b : bodies_) {
        if (b.inv_mass <= 0.0f) continue;
        b.vel.x += gravity_.x * dt;
        b.vel.y += gravity_.y * dt;
        b.pos.x += b.vel.x * dt;
        b.pos.y += b.vel.y * dt;
    }

    int32_t collisions = 0;
    for (size_t i = 0; i < bodies_.size(); ++i) {
        for (size_t j = i + 1; j < bodies_.size(); ++j) {
            auto& a = bodies_[i];
            auto& b = bodies_[j];
            if (!aabb_overlap(a, b)) continue;
            ++collisions;
            float inv_sum = a.inv_mass + b.inv_mass;
            if (inv_sum <= 0.0f) continue;
            float dx = b.pos.x - a.pos.x;
            float dy = b.pos.y - a.pos.y;
            float ox = (a.half_w + b.half_w) - std::fabs(dx);
            float oy = (a.half_h + b.half_h) - std::fabs(dy);
            float e = std::min(a.restitution, b.restitution);
            if (oy <= ox) {
                float ny = (dy >= 0.0f) ? 1.0f : -1.0f;
                float rvy = b.vel.y - a.vel.y;
                if (rvy * ny < 0.0f) {
                    float imp = -(1.0f + e) * (rvy * ny) / inv_sum;
                    a.vel.y -= imp * a.inv_mass * ny;
                    b.vel.y += imp * b.inv_mass * ny;
                }
                a.pos.y -= (oy * (a.inv_mass / inv_sum)) * ny;
                b.pos.y += (oy * (b.inv_mass / inv_sum)) * ny;
            } else {
                float nx = (dx >= 0.0f) ? 1.0f : -1.0f;
                float rvx = b.vel.x - a.vel.x;
                if (rvx * nx < 0.0f) {
                    float imp = -(1.0f + e) * (rvx * nx) / inv_sum;
                    a.vel.x -= imp * a.inv_mass * nx;
                    b.vel.x += imp * b.inv_mass * nx;
                }
                a.pos.x -= (ox * (a.inv_mass / inv_sum)) * nx;
                b.pos.x += (ox * (b.inv_mass / inv_sum)) * nx;
            }
        }
    }
    return collisions;
}

} // namespace aitools::physics
