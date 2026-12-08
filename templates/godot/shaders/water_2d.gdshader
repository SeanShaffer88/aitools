shader_type canvas_item;

uniform vec4 water_tint : source_color = vec4(0.15, 0.55, 0.85, 0.85);
uniform float wave_speed : hint_range(0.1, 8.0) = 2.0;
uniform float wave_strength : hint_range(0.0, 0.05) = 0.012;
uniform float wave_freq : hint_range(1.0, 40.0) = 14.0;

void fragment() {
    vec2 uv = UV;
    uv.x += sin(uv.y * wave_freq + TIME * wave_speed) * wave_strength;
    uv.y += cos(uv.x * wave_freq + TIME * wave_speed * 0.8) * wave_strength;
    vec4 tex = texture(TEXTURE, uv);
    COLOR = mix(tex, water_tint, 0.45);
}
