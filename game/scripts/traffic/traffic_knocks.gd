class_name TrafficKnocks
extends RefCounted
## A car the taxi knocks (`Q180`): the push its mass takes, the slide on its
## tyres, the wreck it stands as once still, and its one curve back to its lane.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## What a knocked car's tyres hold across them, in m/s²: `tyre.tres`' `mu` times
## the world's gravity at `pace.tres`' scale — the taxi's own road and tyre.
static func grip_mps2() -> float:
	var tyre := load(TyreProfile.PATH) as TyreProfile
	var pace := load(PaceProfile.PATH) as PaceProfile
	if tyre == null or pace == null:
		return 0.0
	return (
		tyre.mu * float(ProjectSettings.get_setting("physics/3d/default_gravity")) * pace.pace_scale
	)


## `Pushable`: how readily the car behind `body` gives along `normal` at `at`.
static func push_inverse_mass(
	system: TrafficSystem, body: Object, normal: Vector3, at: Vector3
) -> float:
	var car: TrafficSystem.Car = system._by_body.get(body.get_instance_id())
	if car == null or not car.live:
		return 0.0
	return Pushable.box_inverse_mass(
		car.mass_kg, car.half_length, car.half_width, _centre_of(system, car), normal, at
	)


## `Pushable`: the taxi put `impulse` into the car behind `body` at `at`. It is
## knocked off its lane, if it was not already, and takes the impulse as its mass
## and its box answer it.
static func take_push(system: TrafficSystem, body: Object, impulse: Vector3, at: Vector3) -> void:
	var car: TrafficSystem.Car = system._by_body.get(body.get_instance_id())
	if car == null or not car.live:
		return
	# A wreck pushed again slides on, and is measured afresh where it settles.
	_unwreck(system, car)
	if not car.knocked:
		_knock(system, car)
	var push := Vector3(impulse.x, 0.0, impulse.z)
	var middle: Vector3 = _centre_of(system, car)
	car.slide += push / car.mass_kg
	car.spin += (
		Pushable.yaw_moment(Vector3(at.x - middle.x, 0.0, at.z - middle.z), push)
		/ Pushable.yaw_inertia(car.mass_kg, car.half_length, car.half_width)
	)
	car.knocked_s = 0.0
	car.still_s = 0.0
	car.stranded_s = 0.0


## Off its lane at the speed it was driving: from here `_slide` moves it.
static func _knock(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	car.knocked = true
	# Hit part way across the lanes, it slides from the heading it was drawn at.
	# Its pose stays upright: the wreck keeps its drawn pitch, as it stands.
	car.pose = Transform3D(Basis(Vector3.UP, car.steer) * car.pose.basis, car.pose.origin)
	car.steer = 0.0
	var forward: Vector3 = -car.pose.basis.z
	car.slide = Vector3(forward.x, 0.0, forward.z) * car.speed
	car.speed = 0.0
	car.spin = 0.0
	car.turning = false
	car.passing = false
	car.over_centre = false
	car.held = TrafficSystem.Held.NONE
	car.waits_on = -1
	car.kerb_m = INF
	car.kerb_left = 0.0
	TrafficRouted.leave_route(car)
	system.knocks += 1


## The middle of `car`'s box in the world.
static func _centre_of(system: TrafficSystem, car: TrafficSystem.Car) -> Vector3:
	return car.pose * system._extents[car.kind].get_center()


## One tick of a knocked car: across its tyres it scrubs at `_grip_mps2`, along
## them it coasts for `react_s` and then brakes at `brake_max_mps2`, and its spin
## dies on the same grip over its box — a box on four tyres turning about its
## middle feels about `3 μ g L / (L² + W²)` of angular braking. It stops against
## what it meets. Settled, it stands as a parked vehicle for the others to pass,
## and after `recover_after_s` tries to drive on.
##
## True where it has stood `strand_clear_s` with no way on and the camera does
## not see it: the caller retires it.
static func _slide(system: TrafficSystem, car: TrafficSystem.Car, delta: float) -> bool:
	var profile: TrafficProfile = system.profile
	car.knocked_s += delta
	car.braking = true
	var forward: Vector3 = -car.pose.basis.z
	forward = Vector3(forward.x, 0.0, forward.z).normalized()
	var side := Vector3(-forward.z, 0.0, forward.x)
	var along: float = car.slide.dot(forward)
	if car.knocked_s >= profile.react_s:
		along = move_toward(along, 0.0, profile.brake_max_mps2 * delta)
	var across: float = move_toward(car.slide.dot(side), 0.0, system._grip_mps2 * delta)
	car.slide = forward * along + side * across
	var length: float = car.half_length * 2.0
	var width: float = car.half_width * 2.0
	var spin_brake: float = 3.0 * system._grip_mps2 * length / (length * length + width * width)
	car.spin = move_toward(car.spin, 0.0, spin_brake * delta)
	var motion: Vector3 = car.slide * delta
	if motion.length_squared() > 0.0:
		var from: Transform3D = car.pose
		from.origin.y += TrafficSystem.SWEEP_LIFT_M
		if car.body.test_move(from, motion, system._met):
			motion = system._met.get_travel()
			motion.y = 0.0
			var normal: Vector3 = system._met.get_normal()
			normal = Vector3(normal.x, 0.0, normal.z)
			if normal.length_squared() > 0.0:
				normal = normal.normalized()
				var into: float = car.slide.dot(normal)
				if into < 0.0:
					car.slide -= normal * into
	var turned: Basis = (Basis(Vector3.UP, car.spin * delta) * car.pose.basis).orthonormalized()
	var slid: Vector3 = car.pose.origin + motion
	# It slides in plan, so its height is the road's it slid onto: the nearest
	# on its own level, or the one it had where none is within reach.
	if motion.length_squared() > 0.0:
		var under: RoadGraph.Hit = system.graph.nearest_edge(
			slid, Vector3.ZERO, profile.recover_radius_m
		)
		if under.edge_id >= 0 and absf(under.point.y - slid.y) <= RoadGraph.LEVEL_REACH_M:
			slid.y = under.point.y
	car.pose = Transform3D(turned, slid)
	if (
		car.slide.length() >= TrafficSystem.STOPPED_MPS
		or absf(car.spin) >= system.profile.still_spin
	):
		car.still_s = 0.0
		return false
	car.slide = Vector3.ZERO
	car.spin = 0.0
	# Once as it settles and once each time it tries to drive on, not every tick:
	# off any road it may drive it has no footprint to stand.
	if car.still_s == 0.0 and car.wreck_edge < 0:
		_stand_wreck(system, car)
	car.still_s += delta
	car.stranded_s += delta
	if car.still_s < profile.recover_after_s:
		return false
	car.still_s = 0.0
	if _try_recover(system, car):
		return false
	return (
		car.stranded_s >= profile.strand_clear_s
		and system._viewing
		and not TrafficView.seen(system, car.pose.origin, car.half_length)
	)


## A settled knocked car's footprint on the road it stands by, read as a parked
## vehicle's (`_measure_parked`), so the others pass it as they pass one.
static func _stand_wreck(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var graph: RoadGraph = system.graph
	var router: RoadRouter = system.router
	var hit: RoadGraph.Hit = graph.nearest_edge(
		car.pose.origin, Vector3.ZERO, system.profile.recover_radius_m
	)
	if hit.edge_id < 0 or graph.is_stub(hit.edge_id):
		return
	if not router.admits_way(hit.edge_id, true) and not router.admits_way(hit.edge_id, false):
		return
	car.obstacle["transform"] = car.pose
	var parked: TrafficSystem.Parked = TrafficParkedIndex._measure_parked(
		system, hit.edge_id, car.obstacle
	)
	parked.wreck = car
	parked.source = "knocked"
	if not system._parked.has(hit.edge_id):
		system._parked[hit.edge_id] = []
	system._parked[hit.edge_id].append(parked)
	car.wreck_edge = hit.edge_id


## Take `car`'s footprint off the road it stood on.
static func _unwreck(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	if car.wreck_edge < 0:
		return
	var kept: Array = []
	for parked: TrafficSystem.Parked in system._parked.get(car.wreck_edge, TrafficSystem.NO_PARKED):
		if parked.wreck != car:
			kept.append(parked)
	if system._parked.has(car.wreck_edge):
		system._parked[car.wreck_edge] = kept
	car.wreck_edge = -1


## Drive a settled knocked car on, if it can: back into the nearside lane of the
## road it stands by, `recover_ahead_m` down it, in one curve as a turn is driven
## — where that road is within `recover_radius_m`, one traffic drives, a way the
## car faces within `recover_heading_deg` of (it does not reverse), long enough to
## rejoin, with no car under way within `recover_clear_m` of the join or the
## curve's middle, and nothing standing in the curve. False where it stays put.
static func _try_recover(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	var profile: TrafficProfile = system.profile
	var graph: RoadGraph = system.graph
	var forward: Vector3 = -car.pose.basis.z
	forward = Vector3(forward.x, 0.0, forward.z).normalized()
	var hit: RoadGraph.Hit = graph.nearest_edge(car.pose.origin, forward, profile.recover_radius_m)
	if hit.edge_id < 0 or hit.distance > profile.recover_radius_m:
		return false
	var edge: int = hit.edge_id
	var along: bool = hit.along
	if not system._admitted.has(edge) or not system.router.admits_way(edge, along):
		return false
	if forward.dot(hit.forward) < cos(deg_to_rad(profile.recover_heading_deg)):
		return false
	var length_m: float = graph.plan_length_of(edge)
	var here: float = TrafficShared._edge_m(hit.t * length_m, length_m, along)
	var join: float = here + profile.recover_ahead_m
	if join > length_m - car.half_length:
		return false
	var p0: Vector3 = car.pose.origin
	var p2: Vector3 = graph.lane_at(edge, TrafficShared._edge_m(join, length_m, along), along, 0.0)
	var out: Vector3 = TrafficShared._travel_dir(system, edge, join, length_m, along)
	var curve: PackedVector3Array = TrafficTurns.turn_curve(p0, forward, p2, out)
	var middle: Vector3 = TrafficTurns.curve_point(curve, 0.5)
	var recover_sq: float = profile.recover_clear_m * profile.recover_clear_m
	for other: TrafficSystem.Car in system.cars:
		# A car under way is looked for; one standing — queued behind the wreck for
		# it to move, which a look would wait on for ever — is in the sweep below
		# only if it stands in the way.
		if (
			other == car
			or not other.live
			or other.knocked
			or other.speed < TrafficSystem.STOPPED_MPS
		):
			continue
		if (
			RoadGraph.plan_distance_sq(other.pose.origin, p2) < recover_sq
			or RoadGraph.plan_distance_sq(other.pose.origin, middle) < recover_sq
		):
			return false
	var from: Transform3D = car.pose
	from.origin.y += TrafficSystem.SWEEP_LIFT_M
	for piece: int in TrafficSystem.RECOVER_SAMPLES:
		var a: Vector3 = TrafficTurns.curve_point(
			curve, float(piece) / TrafficSystem.RECOVER_SAMPLES
		)
		var b: Vector3 = TrafficTurns.curve_point(
			curve, float(piece + 1) / TrafficSystem.RECOVER_SAMPLES
		)
		from.origin = Vector3(a.x, car.pose.origin.y + TrafficSystem.SWEEP_LIFT_M, a.z)
		if car.body.test_move(from, Vector3(b.x - a.x, 0.0, b.z - a.z)):
			return false
	_unwreck(system, car)
	car.knocked = false
	car.slide = Vector3.ZERO
	car.spin = 0.0
	car.edge = edge
	car.along = along
	car.length_m = length_m
	car.s = here
	car.lane = 0.0
	car.lane_out = 0.0
	car.next_edge = edge
	car.next_along = along
	car.next_lane = 0.0
	car.join_m = join
	car.via.clear()
	car.crossed.clear()
	car.held_side = 0
	car.joined_until_m = 0.0
	var aside: float = (p2 - p0).dot(RoadGraph.left_of(forward))
	car.turn_side = (
		0 if absf(aside) < system.profile.recover_straight_m else (1 if aside > 0.0 else -1)
	)
	car.curve = curve
	car.turn_heights = PackedVector2Array()
	car.turn_len = TrafficTurns.curve_length(curve)
	car.turn_u = 0.0
	car.turning = true
	car.speed = 0.0
	car.cruise_mps = TrafficPlan._cruise_of(system, edge)
	system.recovered += 1
	return true
