// The light under a fitting in a bore open at both ends (`Q352`).
//
// `lamp_pool.gdshader`'s cylinder of air and its reason for not being a
// light, with two differences. A bore has no sky over it, so the pool is lit
// by day as by night and `scripts/city/bore_lights.gd` never hides it. And
// ⚠️ **it does not read the frame**: a street lamp adds back a multiple of
// what is on screen, which declares a `hint_screen_texture`, and any drawn
// surface declaring one costs a full-frame colour copy. Street pools are
// hidden by day, so the daylight frame has paid none since `Q248`; a bore's
// pools are in range of half of `central`'s roads. So this one adds its own
// colour alone. The depth read it keeps is `cel_outline.gdshader`'s too.
//
// `cull_front` with the depth test off, `lamp_pool.gdshader`'s reason: the
// pool survives the camera driving through it.
shader_type spatial;
render_mode unshaded, blend_add, cull_front, depth_test_disabled, depth_draw_never,
		shadows_disabled, fog_disabled;

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest, repeat_disable;

group_uniforms pool;
uniform vec3 pool_colour : source_color = vec3(1.0, 0.93, 0.8);
// What the pool adds at the foot of the fitting, whatever stands there.
uniform float pool_strength : hint_range(0.0, 1.0) = 0.12;
// 🔴 The cylinder's own size, read by `lamp_pools.gd` to build the mesh: the
// radius the light reaches on the floor, and how far under the fitting it
// looks for one.
uniform float radius_m : hint_range(1.0, 40.0) = 8.0;
uniform float drop_m : hint_range(1.0, 40.0) = 5.5;

// The fitting, in world space: the top centre of this instance's cylinder.
varying flat vec3 lantern;

void vertex() {
	lantern = (MODEL_MATRIX * vec4(0.0, drop_m * 0.5, 0.0, 1.0)).xyz;
}

void fragment() {
	float raw = texture(depth_texture, SCREEN_UV).r;
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	raw = raw * 2.0 - 1.0;
#endif
	vec4 view = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw, 1.0);
	vec3 world = (INV_VIEW_MATRIX * vec4(view.xyz / view.w, 1.0)).xyz;

	float below = lantern.y - world.y;
	float out_m = length(world.xz - lantern.xz);
	// A cone: nothing above the fitting, the full radius only at the floor.
	float reach = radius_m * clamp(below / (drop_m * 0.75), 0.0, 1.0);
	float lit = 1.0 - clamp(out_m / max(reach, 0.001), 0.0, 1.0);
	lit *= lit * step(0.0, below) * (1.0 - smoothstep(drop_m * 0.9, drop_m, below));
	if (lit <= 0.0) {
		discard;
	}
	ALBEDO = pool_colour * (pool_strength * lit);
}
