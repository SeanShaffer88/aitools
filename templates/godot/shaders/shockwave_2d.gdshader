shader_type canvas_item;

uniform vec2 center = vec2(0.5, 0.5);
uniform float radius : hint_range(0.0, 1.5) = 0.35;
uniform float thickness : hint_range(0.01, 0.3) = 0.08;
uniform float force : hint_range(0.0, 0.2) = 0.04;

void fragment() {
    vec2 dir = UV - center;
    float dist = length(dir);
    float ring = smoothstep(radius - thickness, radius, dist) - smoothstep(radius, radius + thickness, dist);
    vec2 displaced = UV - normalize(dir + vec2(0.0001)) * ring * force;
    COLOR = texture(TEXTURE, displaced);
}
