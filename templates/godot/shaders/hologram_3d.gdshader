shader_type spatial;
render_mode blend_add, unshaded, cull_disabled;

uniform vec4 holo_color : source_color = vec4(0.1, 0.85, 1.0, 1.0);
uniform float scan_speed : hint_range(0.5, 10.0) = 3.0;
uniform float fresnel_power : hint_range(1.0, 6.0) = 2.5;

void fragment() {
    float fresnel = pow(1.0 - abs(dot(NORMAL, VIEW)), fresnel_power);
    float lines = sin(VERTEX.y * 40.0 + TIME * scan_speed) * 0.5 + 0.5;
    ALBEDO = holo_color.rgb;
    ALPHA = clamp(fresnel * 0.8 + lines * 0.25, 0.0, 1.0);
}
