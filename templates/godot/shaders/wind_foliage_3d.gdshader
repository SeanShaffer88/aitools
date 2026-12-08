shader_type spatial;
render_mode cull_disabled;

uniform vec4 leaf_color : source_color = vec4(0.22, 0.58, 0.24, 1.0);
uniform float sway_speed : hint_range(0.2, 6.0) = 1.8;
uniform float sway_amount : hint_range(0.0, 0.5) = 0.12;

void vertex() {
    float weight = clamp(VERTEX.y, 0.0, 1.0);
    VERTEX.x += sin(TIME * sway_speed + VERTEX.z * 2.0) * sway_amount * weight;
}

void fragment() {
    ALBEDO = leaf_color.rgb;
    ROUGHNESS = 0.75;
}
