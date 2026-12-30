class_name TrafficParkedIndex
extends RefCounted
## The parked vehicles a car drives past (`P3-3f`): each `ParkedLayer` read into
## `TrafficSystem.Parked` footprints by road, and the nearest one ahead in a lane.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.

const ParkedLayer = preload("res://scripts/city/parked_layer.gd")


## Index every parked vehicle in `layers` by the merged edge it was published
## on, its footprint measured along the edge and across each way's lanes. Read
## once; whether one stands is asked each tick.
static func read_parked(system: TrafficSystem, layers: Array[Node]) -> void:
	_queue_parked(system, layers)
	_read_parked_some(system, 1 << 30)


## Start reading `layers` afresh: what `_read_parked_some` works through.
static func _queue_parked(system: TrafficSystem, layers: Array[Node]) -> void:
	system._parked_read = true
	system._parked.clear()
	for car: TrafficSystem.Car in system.cars:
		car.wreck_edge = -1  # its footprint went with the rest; it stands again on settling
	system.parked_report.clear()
	system._parked_layers = layers
	system._parked_next = Vector2i.ZERO


## Read up to `budget` more placements: a footprint is a few dozen projections,
## and the whole roster in one tick was a 43 ms hitch at the start of a drive.
static func _read_parked_some(system: TrafficSystem, budget: int) -> void:
	var read: int = 0
	while system._parked_next.x < system._parked_layers.size() and read < budget:
		var layer: ParkedLayer = system._parked_layers[system._parked_next.x]
		if system._parked_next.y >= layer.entry_count():
			system._parked_next = Vector2i(system._parked_next.x + 1, 0)
			continue
		_read_one_parked(system, layer, system._parked_next.y)
		system._parked_next.y += 1
		read += 1


static func _read_one_parked(system: TrafficSystem, layer: ParkedLayer, index: int) -> void:
	var router: RoadRouter = system.router
	var local: int = layer.edge_of(index)
	if local < 0:
		return
	var edge: int = system.graph.edge_id_in(layer.resolved_region(), local)
	if edge < 0 or not router.admits_way(edge, true) and not router.admits_way(edge, false):
		return
	var parked: TrafficSystem.Parked = _measure_parked(system, edge, layer.obstacle_of(index))
	parked.layer = layer
	parked.index = index
	parked.source = layer.source_of(index)
	if not system._parked.has(edge):
		system._parked[edge] = []
	system._parked[edge].append(parked)
	var typical: float = system._extents[0].size.x * 0.5
	var row: Vector4i = system.parked_report.get(parked.source, Vector4i.ZERO)
	var near: bool = false
	var far: bool = false
	var waits: bool = false
	for along: bool in [true, false]:
		if not router.admits_way(edge, along):
			continue
		var lanes: int = system.lanes_on(edge)
		for lane: int in lanes:
			if parked.in_lane(along, lane, typical, system.profile.side_clear_m):
				near = near or lane == 0
				far = far or lane > 0
				waits = waits or lanes == 1
	if near:
		row.x += 1
	elif far:
		row.y += 1
	else:
		row.z += 1
	if waits:
		row.w += 1
	system.parked_report[parked.source] = row


## A parked vehicle's footprint, its `obstacle` corners projected on `edge`.
static func _measure_parked(
	system: TrafficSystem, edge: int, obstacle: Dictionary
) -> TrafficSystem.Parked:
	var graph: RoadGraph = system.graph
	var at: Transform3D = obstacle["transform"]
	var extent: AABB = obstacle["extent"]
	var corners: Array[Vector3] = []
	for corner: int in 4:
		var local := Vector3(
			extent.position.x + (extent.size.x if corner & 1 else 0.0),
			0.0,
			extent.position.z + (extent.size.z if corner & 2 else 0.0)
		)
		corners.append(at * local)
	var middle: Vector3 = at * extent.get_center()
	var s: float = graph.distance_along(edge, middle)
	var parked := TrafficSystem.Parked.new()
	parked.lane_m = RoadGraph.plan_distance(
		graph.lane_at(edge, s, true, 0.0), graph.lane_at(edge, s, true, 1.0)
	)
	parked.s_from = INF
	parked.s_to = -INF
	parked.across_along = Vector2(INF, -INF)
	parked.across_against = Vector2(INF, -INF)
	for corner: Vector3 in corners:
		var here: float = graph.distance_along(edge, corner)
		parked.s_from = minf(parked.s_from, here)
		parked.s_to = maxf(parked.s_to, here)
		for along: bool in [true, false]:
			var lane0: Vector3 = graph.lane_at(edge, here, along, 0.0)
			var across := Vector3(graph.lane_at(edge, here, along, 1.0) - lane0)
			across.y = 0.0
			var off := Vector3(corner.x - lane0.x, 0.0, corner.z - lane0.z)
			var lanes: float = off.dot(across) / across.length_squared()
			if along:
				parked.across_along = Vector2(
					minf(parked.across_along.x, lanes), maxf(parked.across_along.y, lanes)
				)
			else:
				parked.across_against = Vector2(
					minf(parked.across_against.x, lanes), maxf(parked.across_against.y, lanes)
				)
	var length_m: float = graph.plan_length_of(edge)
	var middle_dir: Vector3 = TrafficShared._travel_dir(system, edge, s, length_m, true)
	for extent_of_kind: AABB in system._extents:
		var half_m: float = extent_of_kind.size.z * 0.5
		var first: Vector3 = TrafficShared._travel_dir(
			system, edge, maxf(parked.s_from - half_m, 0.0), length_m, true
		)
		var last: Vector3 = TrafficShared._travel_dir(
			system, edge, minf(parked.s_to + half_m, length_m), length_m, true
		)
		var turned: float = maxf(
			maxf(first.angle_to(last), first.angle_to(middle_dir)), middle_dir.angle_to(last)
		)
		parked.swing_m.append(half_m * sin(minf(turned, PI * 0.5)))
	return parked


## Half the width `car` takes as it passes `parked`.
static func _reach_past(car: TrafficSystem.Car, parked: TrafficSystem.Parked) -> float:
	return car.half_width + parked.swing_m[car.kind]


## Every parked vehicle published on `edge`, standing or not.
static func parked_on(system: TrafficSystem, edge: int) -> Array:
	return system._parked.get(edge, TrafficSystem.NO_PARKED)


## The near end, in travel metres, of the nearest parked vehicle standing on
## `edge` in lane position `lane` of `car` driving `along` it, among those whose
## footprint reaches past `from_m` and starts before `to_m`; INF for none. The
## window is tested first and nothing is allocated: every car asks this every
## tick.
static func _nearest_parked(
	system: TrafficSystem,
	edge: int,
	along: bool,
	length_m: float,
	lane: float,
	car: TrafficSystem.Car,
	from_m: float,
	to_m: float
) -> float:
	var nearest: float = INF
	for parked: TrafficSystem.Parked in system._parked.get(edge, TrafficSystem.NO_PARKED):
		var span: Vector2 = parked.span(along, length_m)
		if span.y <= from_m or span.x >= to_m or span.x >= nearest:
			continue
		var reach: float = _reach_past(car, parked)
		if parked.in_lane(along, lane, reach, system.profile.side_clear_m) and parked.standing():
			nearest = span.x
	return nearest


## Bumper to the nearest parked vehicle standing in `car`'s lane ahead within
## `look_m`, on its edge or the one its turn joins, or INF. On the next edge it
## is measured as if the turn were straight: never longer than the road.
static func _parked_gap(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var profile: TrafficProfile = system.profile
	var best: float = INF
	var front: float = car.s + car.half_length
	if not car.turning:
		var near: float = _nearest_parked(
			system,
			car.edge,
			car.along,
			car.length_m,
			car.lane,
			car,
			car.s - car.half_length,
			front + profile.look_m
		)
		if near < INF:
			best = maxf(near - front, 0.0)
	if car.next_edge < 0:
		return best
	var to_join: float = car.turn_len - car.turn_u if car.turning else car.leave_m - front
	if to_join > profile.look_m:
		return best
	var past: float = _nearest_past_join(system, car, car.next_lane, car.join_m + profile.look_m)
	if past < INF:
		# Negative where it reaches back past the join: the car stops short of
		# the turn rather than turning into it.
		best = minf(best, maxf(to_join + past - car.join_m, 0.0))
	return best


## `_nearest_parked` on the road `car`'s turn joins, past the join, before
## `to_m`. The turn arrives along the road (`Q289`), so past the join the car's
## box lies along its lane: no more reach for the turn than the road's own bend.
static func _nearest_past_join(
	system: TrafficSystem, car: TrafficSystem.Car, lane: float, to_m: float
) -> float:
	var nearest: float = INF
	var next_length: float = system.graph.plan_length_of(car.next_edge)
	for parked: TrafficSystem.Parked in system._parked.get(car.next_edge, TrafficSystem.NO_PARKED):
		var span: Vector2 = parked.span(car.next_along, next_length)
		if span.y <= car.join_m or span.x >= to_m or span.x >= nearest:
			continue
		var reach: float = _reach_past(car, parked)
		if (
			parked.in_lane(car.next_along, lane, reach, system.profile.side_clear_m)
			and parked.standing()
		):
			nearest = span.x
	return nearest


## Whether a vehicle standing on `car`'s road lies across the car's own length
## `ahead_m` on, for a car whose road has no way on (`Q359`; a car with no
## move planned yet is not one). `_nearest_parked` reads a
## vehicle by its span along the road, and a cul-de-sac's lanes curl back at its
## head over a kerb the car has already passed: a vehicle behind by its span
## and in the car's path by the plan. Asked of the car's nose, middle and tail
## against the vehicle's box grown by the car's half width: a car passing one
## with `side_clear_m` to spare is not stopped.
static func shuts_the_end(system: TrafficSystem, car: TrafficSystem.Car, ahead_m: float) -> bool:
	var standing: Array = system._parked.get(car.edge, TrafficSystem.NO_PARKED)
	if standing.is_empty() or not system.router.moves_from(car.edge, car.along).is_empty():
		return false
	var travel_m: float = minf(car.s + ahead_m, car.length_m)
	var at: Vector3 = system.graph.lane_at(
		car.edge, TrafficShared._edge_m(travel_m, car.length_m, car.along), car.along, car.lane
	)
	var reach: Vector3 = (
		TrafficShared._travel_dir(system, car.edge, travel_m, car.length_m, car.along)
		* car.half_length
	)
	var grow: float = car.half_width
	for parked: TrafficSystem.Parked in standing:
		# A knocked car's wreck has no layer: `_parked_gap` stops the car for it.
		if parked.wreck != null or not parked.standing():
			continue
		var obstacle: Dictionary = parked.layer.obstacle_of(parked.index)
		var box: AABB = obstacle["extent"]
		var frame: Transform3D = (obstacle["transform"] as Transform3D).affine_inverse()
		for point: Vector3 in [at + reach, at, at - reach]:
			var local: Vector3 = frame * point
			if (
				absf(local.x - box.get_center().x) < box.size.x * 0.5 + grow
				and absf(local.z - box.get_center().z) < box.size.z * 0.5 + grow
			):
				return true
	return false
