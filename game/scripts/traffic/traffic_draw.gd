class_name TrafficDraw
extends RefCounted
## How the fleet is drawn (`Q183`, `P3-85`, `Q244`): a car's slot in its kind's
## batch, its instance, wheels and lamp bits, and the frame's cull to the camera.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.

const FarCull = preload("res://scripts/city/far_cull.gd")


## Where `car` is drawn and its body stands: its pose, turned by its steer and
## tilted on its grade.
static func drawn_pose(car: TrafficSystem.Car) -> Transform3D:
	if car.steer == 0.0 and car.pitch == 0.0:
		return car.pose
	return Transform3D(
		Basis(Vector3.UP, car.steer) * car.pose.basis * Basis(Vector3.RIGHT, car.pitch),
		car.pose.origin
	)


## `INSTANCE_CUSTOM.a` above the livery's bit, `vehicle_body.gdshader`'s
## encoding: 2 for a running car, 4 more while it brakes, 8 for the left
## indicator and 16 for the right — `wink` 1 left, -1 right, `HAZARDS` both,
## the stopping parked car's (`P3-3f`). 0 is a switched-off car.
static func lamp_bits(running: bool, braking: bool, wink: int = 0) -> int:
	var bits: int = (
		(VehicleBodyBatch.LAMP_RUNNING if running else 0)
		+ (TrafficSystem.LAMP_BRAKE if running and braking else 0)
	)
	if wink == TrafficSystem.WINK_LEFT or wink == TrafficSystem.HAZARDS:
		bits += TrafficSystem.LAMP_LEFT
	if wink == TrafficSystem.WINK_RIGHT or wink == TrafficSystem.HAZARDS:
		bits += TrafficSystem.LAMP_RIGHT
	return bits


## The indicator `car` shows: its turn's side from `lane_change_m` before the
## mouth until its tail is `wink_hold_m` past the mouth it joined by (left 1,
## right -1) — the next turn's approach first — else the side it is changing
## lane to, else none — never for straight on. A routed vehicle winks the kerb
## (left) from `lane_change_m` short of its stop and while it stands there, and
## the offside (right) for `pull_out_m` as it pulls away, as a bus driver does.
static func _winking(system: TrafficSystem, car: TrafficSystem.Car) -> int:
	if car.knocked:
		return TrafficSystem.HAZARDS
	if car.turning:
		return car.turn_side
	if TrafficSystem.standing(car) or pulling_in(system, car):
		return TrafficSystem.WINK_LEFT
	if approaching_turn(system, car):
		return car.turn_side
	if car.held_side != 0 and car.s < car.held_until_m:
		return car.held_side
	return car.shift


## Whether `car` is within `lane_change_m` of its kerbside stop, or routed and of
## its stop's pole on the stop's own road and way, and not yet past it: it winks
## the kerb.
static func pulling_in(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	var profile: TrafficProfile = system.profile
	if car.kerb_m < INF and not car.turning:
		var to_kerb: float = car.kerb_m - car.s - car.half_length
		if to_kerb > -profile.dwell_reach_m and to_kerb < profile.lane_change_m:
			return true
	if car.goal == null or not TrafficRouted.is_goal_way(car, car.edge, car.along):
		return false
	var to_pole: float = TrafficRouted.to_pole(car, car.route.stops[car.stop_index])
	return to_pole > -profile.dwell_reach_m and to_pole < profile.lane_change_m


## Whether `car` is within `lane_change_m` of a turn's mouth: its indicator is
## that turn's.
static func approaching_turn(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	return (
		car.turn_side != 0
		and car.next_edge >= 0
		and car.leave_m - car.s < system.profile.lane_change_m
	)


static func _write_lamps(system: TrafficSystem, car: TrafficSystem.Car, bits: int) -> void:
	if car.for_hire:
		bits |= TrafficSystem.ROOF_SIGN
	if bits == car.written:
		return
	car.written = bits
	if car.slot >= 0:
		system._batches[car.kind].set_instance_custom_data(car.slot, _datum(car))


## What `car`'s instance carries: its livery, and its lamp bits above it.
static func _datum(car: TrafficSystem.Car) -> Color:
	var data: Color = car.livery
	data.a = car.livery.a + maxi(car.written, 0)
	return data


static func _hide(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	car.shape.disabled = true
	_drop_slot(system, car)
	_write_lamps(system, car, lamp_bits(false, false))


## Draw `car`: the next instance of its kind's batch, at its pose and datum.
static func _take_slot(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var shown: Array = system._shown[car.kind]
	car.slot = shown.size()
	shown.append(car)
	_write_instance(system, car)
	system._batches[car.kind].visible_instance_count = shown.size()


## Stop drawing `car`: the batch's last drawn car moves into its place, so the
## drawn instances stay the batch's first ones.
static func _drop_slot(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	if car.slot < 0:
		return
	var shown: Array = system._shown[car.kind]
	var last: TrafficSystem.Car = shown.back()
	if last != car:
		shown[car.slot] = last
		last.slot = car.slot
		_write_instance(system, last)
	shown.pop_back()
	system._batches[car.kind].visible_instance_count = shown.size()
	car.slot = -1


## Write `car`'s pose and datum into the instance it is drawn from.
static func _write_instance(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var batch: MultiMesh = system._batches[car.kind]
	batch.set_instance_transform(car.slot, drawn_pose(car))
	batch.set_instance_custom_data(car.slot, _datum(car))
	batch.set_instance_color(car.slot, _wheel_colour(car))


## Turn `car`'s wheels by how far it moved along its own nose from where it
## was last drawn to `drawn` (`Q279`) — forward or back, and a knocked car's
## slide too; a sideways shove turns nothing. A step past `ROLL_JUMP_M` is a
## car put down somewhere new, and rolls nothing.
static func _roll(system: TrafficSystem, car: TrafficSystem.Car, drawn: Transform3D) -> void:
	var radius: float = system._wheel_radii[car.kind]
	if radius <= 0.0:
		return
	car.wheel_turn = wheel_turned(car.wheel_turn, car.posed_at, drawn, radius)
	system._batches[car.kind].set_instance_color(car.slot, _wheel_colour(car))


## A wheel of `radius` metres `turn` round, carried from `was` to `now`: on by
## the travel along `now`'s nose over its circumference, 0 to 1.
static func wheel_turned(turn: float, was: Transform3D, now: Transform3D, radius: float) -> float:
	var travel: float = (now.origin - was.origin).dot(-now.basis.z)
	if absf(travel) > TrafficSystem.ROLL_JUMP_M:
		return turn
	return fposmod(turn + travel / (TAU * radius), 1.0)


## The instance colour that carries `car`'s wheel turn: white, its alpha the turn.
static func _wheel_colour(car: TrafficSystem.Car) -> Color:
	return Color(1.0, 1.0, 1.0, car.wheel_turn)


## Whether `car` holds an instance, by the system's own record, in the batch of
## the kind it wears and in no other: headless, the dummy renderer keeps no
## buffer to read back. Whether this frame draws it is `drawn_now`'s.
static func draws(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	for kind: int in system._shown.size():
		if kind != car.kind and system._shown[kind].has(car):
			return false
	var shown: Array = system._shown[car.kind]
	return car.slot >= 0 and car.slot < shown.size() and shown[car.slot] == car


## Whether the frame draws `car`: it holds an instance among the batch's first
## `visible_instance_count`, the cars `cull_to` found in view.
static func drawn_now(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	return draws(system, car) and car.slot < system._batches[car.kind].visible_instance_count


## Draw only the cars `camera` can see, or whose shadow it can (`Q286`): each
## kind's batch draws every instance up to `visible_instance_count` in the main
## pass and every shadow cascade, so it drew every car where a few were in view.
## Run just before a frame is drawn, against the camera as drawn: the batch is
## written on the physics tick, and `look_back` turns the camera round between two.
##
## The cars in view are moved to the front of their batch, swapping only those
## whose answer changed, and the count is cut to them. `_take_slot` and
## `_drop_slot` set it back to every car, so a frame drawn before the next cull
## draws too much, never too little.
static func cull_to(system: TrafficSystem, camera: Camera3D) -> void:
	system._cull_planes = camera.get_frustum()
	system._cull_eye = camera.global_position
	system._cull_reach_m = camera.far
	system._cull_frame = system.global_transform
	_read_sun(system)
	for kind: int in system._shown.size():
		var shown: Array = system._shown[kind]
		var front: int = 0
		var back: int = shown.size() - 1
		while front <= back:
			if _cull_keeps(system, shown[front]):
				front += 1
				continue
			while back > front and not _cull_keeps(system, shown[back]):
				back -= 1
			if back == front:
				break
			var out: TrafficSystem.Car = shown[front]
			_put(system, shown[back], front)
			_put(system, out, back)
			front += 1
			back -= 1
		if system._batches[kind].visible_instance_count != front:
			system._batches[kind].visible_instance_count = front


## Whether `car` is drawn: its box within `cull_margin_m` of the frustum, or its
## shadow — the box swept along the sun to where its roof's shadow lands — both
## in the frustum and within the sun's shadow distance of the eye.
static func _cull_keeps(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	var box: AABB = system._cull_frame * (car.posed_at * system._extents[car.kind])
	if _meets_view(system, box):
		return true
	if system._cull_shadow == Vector3.ZERO:
		return false
	var reach: Vector3 = (system._cull_shadow * box.size.y).limit_length(system._cull_reach_m)
	var swept: AABB = box.merge(AABB(box.position + reach, box.size))
	return (
		not FarCull.beyond(
			system._cull_eye, swept, system._cull_shadow_m + system.profile.cull_margin_m
		)
		and _meets_view(system, swept)
	)


## Whether `box`, grown by `cull_margin_m`, reaches inside every frustum plane
## but the far one: a car past the far plane is retired before it is far enough
## out to matter (`retire_far_margin_m`).
static func _meets_view(system: TrafficSystem, box: AABB) -> bool:
	return not FarCull.outside(system._cull_planes, box, system.profile.cull_margin_m)


## The sun's shadow for this frame's cull: none with no sun throwing one, or
## one at or under the horizon.
static func _read_sun(system: TrafficSystem) -> void:
	system._cull_shadow = Vector3.ZERO
	system._cull_shadow_m = 0.0
	var rig: LightingRig = system._lighting_rig()
	var sun: DirectionalLight3D = rig.sun_light() if is_instance_valid(rig) else null
	if sun == null or not sun.shadow_enabled or not sun.is_visible_in_tree():
		return
	var toward: Vector3 = -sun.global_transform.basis.z
	if toward.y >= 0.0:
		return
	system._cull_shadow = toward / -toward.y
	system._cull_shadow_m = sun.directional_shadow_max_distance


## Stand `car` in instance `slot`, its pose and datum with it.
static func _put(system: TrafficSystem, car: TrafficSystem.Car, slot: int) -> void:
	system._shown[car.kind][slot] = car
	car.slot = slot
	_write_instance(system, car)


## Wear another kind: out of the batch it is drawn from and, if it was drawn,
## into the new kind's.
static func _change_kind(system: TrafficSystem, car: TrafficSystem.Car, kind: int) -> void:
	var drawn: bool = car.slot >= 0
	_drop_slot(system, car)
	car.kind = kind
	if drawn:
		_take_slot(system, car)
