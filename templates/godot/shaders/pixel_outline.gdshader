shader_type canvas_item;

uniform vec4 outline_color : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float thickness : hint_range(0.0, 4.0) = 1.0;

void fragment() {
	vec2 px = TEXTURE_PIXEL_SIZE * thickness;
	vec4 base = texture(TEXTURE, UV);
	float alpha = base.a;
	alpha = max(alpha, texture(TEXTURE, UV + vec2(px.x, 0.0)).a);
	alpha = max(alpha, texture(TEXTURE, UV - vec2(px.x, 0.0)).a);
	alpha = max(alpha, texture(TEXTURE, UV + vec2(0.0, px.y)).a);
	alpha = max(alpha, texture(TEXTURE, UV - vec2(0.0, px.y)).a);
	COLOR = mix(outline_color, base, base.a);
	COLOR.a = alpha;
}
