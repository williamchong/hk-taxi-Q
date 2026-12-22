class_name TrafficPose
extends RefCounted
## Where a car is (`Q244`, `Q258`, `Q289`): carried along its edge and through
## its turn's curve, its pose and pitch on each, and the steer a lane change is
## drawn with.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## Move a car `metres` along its path, through as many turns and edges as that
## takes.
static func _advance(system: TrafficSystem, car: TrafficSystem.Car, metres: float) -> void:
	var left: float = metres
	for _step: int in TrafficSystem.ADVANCE_STEPS:
		if left <= 0.0 or not car.live:
			break
		if car.turning:
			var to_join: float = car.turn_len - car.turn_u
			if left < to_join:
				car.turn_u += left
				left = 0.0
				break
			left -= to_join
			car.edge = car.next_edge
			car.along = car.next_along
			car.s = car.join_m
			car.turning = false
			car.crossed = car.via.duplicate()
			car.lane = car.next_lane
			car.held_side = car.turn_side
			car.held_until_m = car.join_m + car.half_length + system.profile.wink_hold_m
			car.joined_until_m = car.join_m + car.half_length * 2.0
			TrafficPlan._enter(system, car)
			continue
		var room: float = car.leave_m - car.s
		TrafficLaneChange._change_lane(system, car, minf(left, room))
		if left < room:
			car.s += left
			left = 0.0
			break
		car.s = car.leave_m
		left -= room
		if car.next_edge < 0:
			# A dead end — the city's edge. In view it fades out where it stands
			# (`Q214`), and `_step_view` retires it once gone.
			if car.leaving or TrafficView.seen(system, car.pose.origin, car.half_length):
				car.leaving = true
			else:
				system._retire(car)
			return
		_start_turn(system, car)
	if car.live:
		car.pose = _pose_on_turn(car) if car.turning else _pose_on_edge(system, car)
		# The grade moves only with the car along; a lane change keeps it.
		if metres > 0.0:
			car.pitch = _pitch_on_turn(car) if car.turning else _pitch_on_edge(system, car)
		_steer(system, car, metres)


## Turn the car's drawn heading toward the way it moved this tick (`Q244`): the
## lanes it crossed in `metres` along, the angle its path makes with the road —
## steeper for a car pulling out from behind a parked one, which crosses at the
## turning pace whatever it drove. The heading follows the path over
## `lane_steer_m` of travel, as a car's body lags its front wheels, and
## straightens the same way once the lane is held. A car that did not move
## along keeps the angle it has.
static func _steer(system: TrafficSystem, car: TrafficSystem.Car, metres: float) -> void:
	var lanes: float = car.lanes_moved
	car.lanes_moved = 0.0
	if metres <= 0.0:
		return
	var goal: float = 0.0
	if not car.turning and not is_zero_approx(lanes):
		# On its edge the pose stands at its own lane: one `lane_at` gives the step.
		var lane_step: Vector3 = (
			system.graph.lane_at(
				car.edge, _edge_m(car.s, car.length_m, car.along), car.along, car.lane + 1.0
			)
			- car.pose.origin
		)
		var forward: Vector3 = -car.pose.basis.z
		var path := Vector3(
			forward.x * metres + lane_step.x * lanes, 0.0, forward.z * metres + lane_step.z * lanes
		)
		goal = Vector3(forward.x, 0.0, forward.z).signed_angle_to(path, Vector3.UP)
	if car.steer == goal:
		return
	car.steer = lerpf(car.steer, goal, 1.0 - exp(-metres / system.profile.lane_steer_m))
	if absf(car.steer - goal) < TrafficSystem.STEER_SETTLED_RAD:
		car.steer = goal


static func _start_turn(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	car.curve = _turn_curve(system, car, car.lane)
	car.turn_len = TrafficTurns.curve_length(car.curve)
	car.turn_heights = _turn_heights(system, car)
	car.turn_u = 0.0
	car.turning = true


## The road's own heights under `car`'s next turn, `(share of the way, height)`
## from its mouth through the junction's inside roads to its join. The curve
## carries only its two ends' heights, and a turn across a stub runs tens of
## metres: from Leighton Road over node 172's crest to edge 203 it drew a car
## 0.65 m under the road (2026-12-22).
static func _turn_heights(system: TrafficSystem, car: TrafficSystem.Car) -> PackedVector2Array:
	var graph: RoadGraph = system.graph
	var heights := PackedVector2Array([Vector2(0.0, car.curve[0].y)])
	var walked: float = _add_heights(
		heights, graph, car.edge, car.along, car.leave_m, car.length_m, 0.0
	)
	for move: Vector2i in car.via:
		walked = _add_heights(
			heights, graph, move.x, move.y == 1, 0.0, graph.plan_length_of(move.x), walked
		)
	walked = _add_heights(heights, graph, car.next_edge, car.next_along, 0.0, car.join_m, walked)
	if walked <= 0.0:
		return PackedVector2Array()
	for index: int in heights.size():
		heights[index] = Vector2(heights[index].x / walked, heights[index].y)
	# The join is the curve's own end, in its lane.
	heights[heights.size() - 1] = Vector2(1.0, car.curve[3].y)
	return heights


## Add `edge`'s heights from `from_m` to `to_m` of travel to `heights`, each at
## its metres past `walked`, and return the metres walked with them.
static func _add_heights(
	heights: PackedVector2Array,
	graph: RoadGraph,
	edge: int,
	along: bool,
	from_m: float,
	to_m: float,
	walked: float
) -> float:
	var span_m: float = to_m - from_m
	var length_m: float = graph.plan_length_of(edge)
	if span_m <= 0.0 or length_m <= 0.0:
		return walked
	var steps: int = ceili(span_m / TrafficSystem.TURN_HEIGHT_STEP_M)
	for step: int in range(1, steps + 1):
		var past_m: float = span_m * float(step) / steps
		heights.append(
			Vector2(
				walked + past_m,
				graph.point_at(edge, _edge_m(from_m + past_m, length_m, along) / length_m).y
			)
		)
	return walked + span_m


## The point `u` of the way along `car`'s turn: its curve in plan, at the road's
## height where the turn carries one (`_turn_heights`), else the curve's.
static func _turn_point(car: TrafficSystem.Car, u: float) -> Vector3:
	var point: Vector3 = TrafficTurns.curve_point(car.curve, u)
	var heights: PackedVector2Array = car.turn_heights
	if heights.is_empty():
		return point
	var index: int = 1
	while index < heights.size() - 1 and heights[index].x < u:
		index += 1
	var a: Vector2 = heights[index - 1]
	var b: Vector2 = heights[index]
	point.y = lerpf(a.y, b.y, clampf(inverse_lerp(a.x, b.x, u), 0.0, 1.0)) if b.x > a.x else b.y
	return point


## The `TrafficTurns.turn_curve` `car`'s next move drives, leaving its road at
## lane position `lane` — where it is as the turn starts, or the turn's lane
## when read ahead of it — and joining the next in its join lane.
static func _turn_curve(
	system: TrafficSystem, car: TrafficSystem.Car, lane: float
) -> PackedVector3Array:
	var graph: RoadGraph = system.graph
	var next_length: float = graph.plan_length_of(car.next_edge)
	var p0: Vector3 = graph.lane_at(
		car.edge, _edge_m(car.leave_m, car.length_m, car.along), car.along, lane
	)
	var p2: Vector3 = graph.lane_at(
		car.next_edge,
		_edge_m(car.join_m, next_length, car.next_along),
		car.next_along,
		car.next_lane
	)
	var into: Vector3 = _travel_dir(system, car.edge, car.leave_m, car.length_m, car.along)
	var out: Vector3 = _travel_dir(system, car.next_edge, car.join_m, next_length, car.next_along)
	return TrafficTurns.turn_curve(p0, into, p2, out)


static func _edge_m(travel_m: float, length_m: float, along: bool) -> float:
	return travel_m if along else length_m - travel_m


static func _travel_dir(
	system: TrafficSystem, edge: int, travel_m: float, length_m: float, along: bool
) -> Vector3:
	var graph: RoadGraph = system.graph
	var a: Vector3 = graph.point_at(
		edge, _edge_m(maxf(travel_m - 0.5, 0.0), length_m, along) / length_m
	)
	var b: Vector3 = graph.point_at(
		edge, _edge_m(minf(travel_m + 0.5, length_m), length_m, along) / length_m
	)
	var dir := Vector3(b.x - a.x, 0.0, b.z - a.z)
	return dir.normalized() if dir.length_squared() > 0.0 else Vector3.FORWARD


static func _pose_on_edge(system: TrafficSystem, car: TrafficSystem.Car) -> Transform3D:
	var at: Vector3 = system.graph.lane_at(
		car.edge, _edge_m(car.s, car.length_m, car.along), car.along, car.lane
	)
	return Transform3D(_facing(_travel_dir(system, car.edge, car.s, car.length_m, car.along)), at)


## The grade under `car` on its edge, nose-up positive: the rise between its
## axles' stations on the road, so it noses over a crest rather than snapping.
static func _pitch_on_edge(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var graph: RoadGraph = system.graph
	var behind: Vector3 = graph.point_at(
		car.edge,
		_edge_m(maxf(car.s - car.half_length, 0.0), car.length_m, car.along) / car.length_m
	)
	var ahead: Vector3 = graph.point_at(
		car.edge,
		_edge_m(minf(car.s + car.half_length, car.length_m), car.length_m, car.along) / car.length_m
	)
	return _grade(ahead - behind)


## The grade under `car` on its turn's curve, nose-up positive.
static func _pitch_on_turn(car: TrafficSystem.Car) -> float:
	var u: float = clampf(car.turn_u / car.turn_len, 0.0, 1.0) if car.turn_len > 0.0 else 1.0
	var ahead: Vector3 = _turn_point(car, minf(u + 0.05, 1.0))
	var behind: Vector3 = _turn_point(car, maxf(u - 0.05, 0.0))
	return _grade(ahead - behind)


static func _grade(rise: Vector3) -> float:
	var run: float = Vector2(rise.x, rise.z).length()
	return atan2(rise.y, run) if run > 0.0 else 0.0


static func _pose_on_turn(car: TrafficSystem.Car) -> Transform3D:
	var u: float = clampf(car.turn_u / car.turn_len, 0.0, 1.0) if car.turn_len > 0.0 else 1.0
	var at: Vector3 = _turn_point(car, u)
	var ahead: Vector3 = TrafficTurns.curve_point(car.curve, minf(u + 0.05, 1.0))
	var behind: Vector3 = TrafficTurns.curve_point(car.curve, maxf(u - 0.05, 0.0))
	var dir := Vector3(ahead.x - behind.x, 0.0, ahead.z - behind.z)
	return Transform3D(
		_facing(dir.normalized() if dir.length_squared() > 0.0 else -car.pose.basis.z), at
	)


## A basis whose -z is `forward` in plan, upright.
static func _facing(forward: Vector3) -> Basis:
	var back := Vector3(-forward.x, 0.0, -forward.z).normalized()
	return Basis(Vector3.UP.cross(back), Vector3.UP, back)
