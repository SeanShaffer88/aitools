shader_type spatial;

uniform vec4 albedo_color : source_color = vec4(0.85, 0.35, 0.25, 1.0);
uniform float bands : hint_range(2.0, 8.0) = 3.0;
uniform vec4 rim_color : source_color = vec4(1.0, 0.95, 0.85, 1.0);
uniform float rim_power : hint_range(1.0, 8.0) = 3.5;

void fragment() {
    ALBEDO = albedo_color.rgb;
    float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), rim_power);
    EMISSION = rim_color.rgb * fresnel * 0.35;
}

void light() {
    float ndl = max(dot(NORMAL, LIGHT), 0.0);
    float stepped = floor(ndl * bands) / bands;
    DIFFUSE_LIGHT += ALBEDO * LIGHT_COLOR * stepped * ATTENUATION;
}
