// A batched car's wheels, turned as it rolls (`Q279`). The wheels are baked into
// the body, so the one `MultiMesh` instance draws them: each rolling vertex
// carries its axle in `CUSTOM0` — `(hub y, hub z, 1, radius)`, 0 on the rest —
// written by `generated_scene_import.gd`, and the instance carries how far
// round the wheels are in its colour's alpha, 0 to 1 a turn
// (`TrafficSystem._roll`). `COLOR.a` is that alpha times the vertex's, which
// the import door sets to 1 on a wheel.
// ⚠️ **The colour's alpha because no other channel is free.** `INSTANCE_CUSTOM`
// is the livery and the lamp bits, and the Compatibility renderer stores it in
// half floats, whole numbers exact only to 2048; the instance colour is white
// everywhere and its alpha read nowhere. Half floats there too: 1/2048 of a
// turn, under a fifth of a degree.
// A parked vehicle or a tram writes alpha 1, a whole turn, so it stands still.
// Shared by `vehicle_body.gdshader` and `vehicle_outline.gdshader`, so a wheel's
// line turns with the wheel.

// `vertex` and `normal` turned about the axle in `hub` by `turn`, forward
// rolling: the top of the wheel moves toward -Z, the body's front.
void roll_wheel(inout vec3 vertex, inout vec3 normal, vec4 hub, float turn) {
	if (hub.z < 0.5) {
		return;
	}
	float angle = -TAU * turn;
	float c = cos(angle);
	float s = sin(angle);
	vec2 off = vertex.yz - hub.xy;
	vertex.yz = hub.xy + vec2(c * off.x - s * off.y, s * off.x + c * off.y);
	normal.yz = vec2(c * normal.y - s * normal.z, s * normal.y + c * normal.z);
}
