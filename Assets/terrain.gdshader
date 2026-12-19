shader_type spatial;
render_mode diffuse_burley;
uniform sampler2D grass_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D sand_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D snow_tex : source_color, filter_linear_mipmap, repeat_enable;
varying vec4 biome_color;
void vertex() {
    biome_color = COLOR;
}
void fragment() {
    vec3 c = biome_color.rgb;
    vec3 tex = texture(grass_tex, UV).rgb;
    // Blue-grey marks water/ice; pale marks snow; warm marks dry ground.
    if (c.b > c.g * 1.03) {
        tex = c;
    } else if (c.r > 0.72 && c.g > 0.72) {
        tex = texture(snow_tex, UV).rgb;
    } else if (c.r > c.g * 1.02) {
        tex = texture(sand_tex, UV).rgb;
    }
    ALBEDO = tex;
    ROUGHNESS = 1.0;
}
