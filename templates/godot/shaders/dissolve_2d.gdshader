shader_type canvas_item;

uniform sampler2D noise_tex;
uniform float progress : hint_range(0.0, 1.0) = 0.0;
uniform vec4 edge_color : source_color = vec4(1.0, 0.45, 0.1, 1.0);

void fragment() {
	vec4 tex = texture(TEXTURE, UV);
	float n = texture(noise_tex, UV).r;
	if (n < progress) { discard; }
	float edge = smoothstep(progress, progress + 0.08, n);
	COLOR = vec4(mix(edge_color.rgb, tex.rgb, edge), tex.a);
}
