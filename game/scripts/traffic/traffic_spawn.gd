class_name TrafficSpawn
extends RefCounted
## Spawning into the ring (`Q219`): the road one roll picks by lane-metres, the
## room a placement leaves the car behind, and the place a car is put down at.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## Wandering cars alive.
static func live_wandering(system: TrafficSystem) -> int:
	var live: int = 0
	for car: TrafficSystem.Car in system.cars:
		if car.live and not car.routed:
			live += 1
	return live


static func _idle_car(system: TrafficSystem, routed: bool) -> TrafficSystem.Car:
	for car: TrafficSystem.Car in system.cars:
		if not car.live and car.routed == routed:
			return car
	return null


## Whether `at` stands in the spawn ring round `here` and `spawn_clear_m` clear
## of every live car.
static func _in_ring_and_clear(system: TrafficSystem, at: Vector3, here: Vector3) -> bool:
	var profile: TrafficProfile = system.profile
	var away: float = RoadGraph.plan_distance(at, here)
	if away < profile.spawn_min_m or away > profile.spawn_max_m:
		return false
	var clear_sq: float = profile.spawn_clear_m * profile.spawn_clear_m
	for other: TrafficSystem.Car in system.cars:
		if other.live and RoadGraph.plan_distance_sq(other.pose.origin, at) < clear_sq:
			return false
	return true


## Whether a vehicle `half_length` long placed on `edge` its `along` way at `s`,
## in `lane`, leaves every live car coming up behind it in that lane — on the
## edge, or turning onto it — room to stop at `brake_mps2` and `gap_m` short.
## Without it a bus placed mid-dwell 12 m ahead of a car at cruise was run into
## at the hardest braking (`Q198`, seed 4 at 40 cars): `_in_ring_and_clear` is a
## point's distance, blind to the placed length and the speed behind.
static func _room_behind(
	system: TrafficSystem, edge: int, along: bool, s: float, half_length: float, lane: float
) -> bool:
	var profile: TrafficProfile = system.profile
	for other: TrafficSystem.Car in system._cars_on(edge):
		if not other.live:
			continue
		var behind: float = INF
		if other.edge == edge and other.along == along and other.s <= s:
			if TrafficShared.same_lane(other.lane, lane):
				behind = s - other.s
		elif other.next_edge == edge and other.next_along == along:
			if TrafficShared.same_lane(other.next_lane, lane):
				behind = other.length_m - other.s + s
		if behind == INF:
			continue
		var stopping: float = other.speed * other.speed / (2.0 * profile.brake_mps2)
		if behind - half_length - other.half_length < stopping + profile.gap_m:
			return false
	return true


## Whether a car comes the other way down `edge`, ahead of a vehicle placed its
## `along` way at `s`, already out over the centre line round a parked vehicle.
## It looked before it went out and found the road empty: one placed in its way
## after stops for it wherever it is, beside the row as readily as short of it
## (`Q360`: CLOUD VIEW ROAD's e267, a queue placed 45 m ahead of a taxi passing
## a minibus at its stop, which drove through two of them).
static func _faces_one_out(system: TrafficSystem, edge: int, along: bool, s: float) -> bool:
	for other: TrafficSystem.Car in system._cars_on(edge):
		if (
			other.live
			and other.over_centre
			and not other.turning
			and other.edge == edge
			and other.along != along
			and other.length_m - other.s > s
		):
			return true
	return false


## Put idle `car` on `edge` its `along` way at `s`, in `lane`, moving at
## `cruise_share` of its cruise. A routed car's route is set before, so that
## `_enter` plans toward its stop.
static func _place(
	system: TrafficSystem,
	car: TrafficSystem.Car,
	edge: int,
	along: bool,
	s: float,
	lane: float,
	cruise_share: float
) -> void:
	car.live = true
	car.lives += 1
	car.edge = edge
	car.along = along
	car.s = s
	car.turning = false
	car.joined_until_m = 0.0
	car.crossed.clear()
	car.lane = lane
	car.steer = 0.0
	car.lanes_moved = 0.0
	car.held_side = 0
	car.fade = 1.0
	car.leaving = false
	car.unseen_s = 0.0
	car.answered = false
	car.answer_age_s = 0.0
	car.waits_on = -1
	TrafficPlan._enter(system, car)
	car.speed = car.cruise_mps * cruise_share
	car.pose = TrafficPose._pose_on_edge(system, car)
	car.pitch = TrafficPose._pitch_on_edge(system, car)
	car.shape.disabled = false
	system.spawned += 1


## How much of the spawn's pick `edge` takes (`Q219`): the lane-metres traffic
## drives on it — its length by its lanes each way by the ways it admits — and
## `spawn_main_weight` times that on a main road. Picked evenly by edge, a short
## back street took as many tries as a long trunk road: a minor lane-metre had
## about twice a main one's. Nothing for a road too short to place on.
static func _spawn_weight(system: TrafficSystem, edge: int) -> float:
	var profile: TrafficProfile = system.profile
	var graph: RoadGraph = system.graph
	var router: RoadRouter = system.router
	var length_m: float = graph.plan_length_of(edge)
	if length_m < profile.spawn_clear_m:
		return 0.0
	var ways: int = int(router.admits_way(edge, true)) + int(router.admits_way(edge, false))
	var lane_m: float = length_m * graph.lanes_each_way(edge) * ways
	return lane_m * (profile.spawn_main_weight if graph.is_main(edge) else 1.0)


## The road a spawn is tried on: one roll, as the even pick was, and the first
## edge whose reach is past it.
static func _pick_spawn_edge(system: TrafficSystem) -> int:
	var rolled: float = system._rng.randf() * system._admitted_reach[-1]
	return system._admitted[mini(
		system._admitted_reach.bsearch(rolled, false), system._admitted.size() - 1
	)]


static func _try_spawn(system: TrafficSystem, car: TrafficSystem.Car, here: Vector3) -> void:
	var profile: TrafficProfile = system.profile
	var graph: RoadGraph = system.graph
	var edge: int = _pick_spawn_edge(system)
	var along: bool = system._rng.randf() < 0.5
	if not system.router.admits_way(edge, along):
		along = not along
	var length_m: float = graph.plan_length_of(edge)
	if length_m < profile.spawn_clear_m:
		return
	var s: float = system._rng.randf_range(profile.spawn_along.x, profile.spawn_along.y) * length_m
	var edge_m: float = s if along else length_m - s
	var at: Vector3 = graph.lane_at(edge, edge_m, along)
	if not _in_ring_and_clear(system, at, here):
		return
	# Never where a red ahead could not be stopped for from the spawn speed.
	var stop: float = system._stop_along_m(edge, along, length_m)
	var cruise: float = TrafficPlan._cruise_of(system, edge)
	var room: float = (
		(cruise * profile.spawn_speed_share) ** 2 / profile.brake_mps2
		+ profile.look_m * profile.spawn_look_share
	)
	if stop >= 0.0 and stop - s < room:
		return
	var lane: float = float(system._rng.randi_range(0, system.lanes_on(edge) - 1))
	if car.lives > 0:
		TrafficKinds._redraw(system, car, car.lives + 1)
	var half_length: float = car.half_length
	if (
		not _room_behind(system, edge, along, s, half_length, lane)
		or _faces_one_out(system, edge, along, s)
	):
		return
	if (
		TrafficParkedIndex._nearest_parked(
			system,
			edge,
			along,
			length_m,
			lane,
			car,
			s - half_length - profile.gap_m,
			s + half_length + room
		)
		< INF
	):
		return
	# Last, after every cheap refusal: it may cast a ray. At the lane the car
	# takes, not the nearside one `at` is in: a car rolled into the offside lane
	# stood clear of the corner that hid `at` (Wan Chai's e307, 71 m from the
	# camera, `Q298`).
	var fade: float = TrafficView.placed_fade(system, graph.lane_at(edge, edge_m, along, lane))
	if fade < 0.0:
		return
	_place(system, car, edge, along, s, lane, 0.5)
	car.fade = fade
	TrafficKinds._wear_licence(system, car)
