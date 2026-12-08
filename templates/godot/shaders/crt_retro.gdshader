shader_type canvas_item;

uniform float scanline_strength : hint_range(0.0, 1.0) = 0.25;
uniform float vignette_strength : hint_range(0.0, 1.0) = 0.35;
uniform float chroma_offset : hint_range(0.0, 0.01) = 0.002;

void fragment() {
    float r = texture(TEXTURE, UV + vec2(chroma_offset, 0.0)).r;
    float g = texture(TEXTURE, UV).g;
    float b = texture(TEXTURE, UV - vec2(chroma_offset, 0.0)).b;
    vec3 col = vec3(r, g, b);
    float scan = sin(UV.y * 720.0) * 0.5 + 0.5;
    col *= 1.0 - scanline_strength * (1.0 - scan);
    vec2 centered = UV * 2.0 - 1.0;
    float vig = clamp(1.0 - dot(centered, centered) * vignette_strength, 0.0, 1.0);
    COLOR = vec4(col * vig, texture(TEXTURE, UV).a);
}
