class_name TrafficGiveWay
extends RefCounted
## Giving way at a junction (`Q173`, `Q302`–`Q304`): keep clear, then a car in
## the junction whose path crosses, then a free car coming that ranks first.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## Whether `car` is in the junction as far as giving way goes: turning, its
## tail not yet out of the turn it finished (seeds 4 and 7: a car crossed the
## mouth a car had just joined by), or too near its line to stop for it even
## braking hard (the amber's own judgement).
static func committed(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	return car.turning or _tail_in(car) or _past_stopping(system, car)


## Whether `car`'s tail is still in the junction it last turned through.
static func _tail_in(car: TrafficSystem.Car) -> bool:
	return car.s < car.joined_until_m


## Whether `car` is too near its next line to stop for it even braking hard. A
## car still clearing the last junction is not excused its next line by that:
## on a short link a 7 m minibus is clearing the one for nearly the whole road
## (Causeway Bay's back streets: an 8 m link, and it turned into a merge blind).
static func _past_stopping(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	if car.next_edge < 0:
		return false
	return not TrafficShared.must_stop(
		SignalController.Light.AMBER,
		TrafficShared.to_give_way_m(car),
		car.speed,
		system.profile.brake_max_mps2
	)


## 0 for straight on, 1 a left turn, 2 a right — the turn across the oncoming
## flow in left-hand traffic.
static func turn_rank(side: int) -> int:
	return 0 if side == 0 else (1 if side > 0 else 2)


## Whether, of two cars each at their line with crossing turns, the first goes:
## straight on before a left turn before a right, then the earlier in the fleet.
## A strict order, so no two cars at their lines can each wait for the other.
static func goes_first(side: int, id: int, other_side: int, other_id: int) -> bool:
	var rank: int = turn_rank(side)
	var other_rank: int = turn_rank(other_side)
	return rank < other_rank or (rank == other_rank and id < other_id)


## Whether `car` must stop for its own light now: such a car is going nowhere,
## and a car crossing on green does not give way to it.
static func _stopping_for_light(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	if car.turning:
		return false
	var stop: float = system.stop_travel_m(car)
	if stop < 0.0:
		return false
	return TrafficShared.must_stop(
		system.signals.state_of(car.edge, car.along),
		stop - car.s - car.half_length,
		car.speed,
		system.profile.brake_max_mps2
	)


## Metres `car`'s front may run before it gives way at its line, or INF where
## nothing it must give way to crosses its turn (`Q173`, the user's drive
## 2026-11-04: cars drove through each other at junctions without lights). A
## car within `give_way_look_m` of its line, and still able to stop for it,
## waits for any car whose turn crosses its own that is:
##
## - **in the junction**: turning, or past stopping for its line; or its tail
##   still in the last one (`_tail_in`), by that tail alone. Its next turn it has
##   not begun and may not be able to (`Q304`, the ring on Causeway Bay's e196);
## - **or coming, and goes first** (`_coming_first`): running free toward its
##   own line within `give_way_look_m` — held by nothing, not stopping for a light;
## - **or, whatever crosses, the road it joins has no room past the join** (`_queued_past_join`):
##   it would stand in the junction behind the queue, across everyone else's
##   turn — the box junction's rule (the back streets, seed 7: a queue behind a
##   parked vehicle's pinch backed into junctions and held the cross traffic
##   for a minute).
##
## 🔴 **No two cars wait on each other.** A car in the junction never gives
## way, so a wait on one ends when it is through. A wait for room is on a car
## on the road ahead, which waits only down that road. A car stood for this one
## (`waits_on`) is never given way to across a turn, or the two would stand for
## good (`Q305`). A wait on a car still coming is on one held by nothing — not
## waiting — and among cars at their lines the waits run one way down
## `goes_first`'s strict order. A wait across the road joined (`joins_across`)
## is on a car turning off it or past stopping, neither of which gives way, and
## never one that `waits_back`. Its own approach is the queue's (`_queues_with`,
## `_gap_ahead`).
static func _give_way_gap(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var profile: TrafficProfile = system.profile
	if car.turning or car.next_edge < 0:
		return INF
	var to_line: float = TrafficShared.to_give_way_m(car)
	if to_line > profile.give_way_look_m or _past_stopping(system, car):
		return INF
	var past_join: TrafficSystem.Car = _queued_past_join(system, car)
	if past_join == null:
		past_join = _met_past_join(system, car)
	if past_join != null:
		system._blocker = past_join.id
		return maxf(to_line, 0.0)
	# Two cars each up to `give_way_look_m` short of their lines, the lines a
	# junction's width (at most a `look_m`) apart.
	var near_m: float = profile.give_way_look_m * 2.0 + profile.look_m
	var min_sin: float = sin(deg_to_rad(profile.straight_deg))
	var here: Vector3 = car.pose.origin
	var far_m: float = near_m + TrafficSystem.FAR_SLACK_M
	var near_sq: float = near_m * near_m
	var turn_m: float = -1.0
	for id: int in system._ids_near(here, far_m):
		var other: TrafficSystem.Car = system.cars[id]
		if other == car or not other.live or other.knocked:
			continue
		var there: Vector3 = other.pose.origin
		if absf(here.y - there.y) > TrafficSystem.LEVEL_APART_M:
			continue
		if absf(there.x - here.x) > far_m or absf(there.z - here.z) > far_m:
			continue
		if RoadGraph.plan_distance_sq(here, there) > near_sq:
			continue
		if _queues_with(system, car, other) or _joins_behind(car, other):
			continue
		# It stands for this one already: to wait on it is a ring (`Q305`).
		if other.waits_on == car.id and other.speed < TrafficSystem.STOPPED_MPS:
			continue
		# In the junction by its tail alone, its path is cut to that tail: the
		# turn after it counts only where a car still coming would.
		var turns_now: bool = (
			other.turning or _past_stopping(system, other) or _coming_first(system, car, other)
		)
		# In no junction, or in the last one by its tail alone: on its road, which
		# may lie across this turn (`TrafficPriority`).
		if not turns_now and TrafficPriority.on_another_road(system, car, other):
			if turn_m < 0.0:
				turn_m = TrafficPriority.turn_length(system, car)
			if TrafficPriority.in_the_way(system, car, other, to_line, turn_m):
				system._blocker = id
				return maxf(to_line, 0.0)
		if (
			other.edge == car.next_edge
			and (other.turning or _past_stopping(system, other))
			and not TrafficPriority.waits_back(system, other, car)
		):
			if turn_m < 0.0:
				turn_m = TrafficPriority.turn_length(system, car)
			if TrafficPriority.joins_across(system, car, other, to_line, turn_m):
				system._blocker = id
				return maxf(to_line, 0.0)
		if not turns_now and not _tail_in(other):
			continue
		_turn_path(system, car)
		_turn_path(system, other)
		var touch_m: float = car.half_width + other.half_width
		if TrafficTurns.plans_cross(
			car.plan,
			car.plan_dirs,
			car.plan_bounds,
			other.plan,
			(
				other.plan_dirs
				if turns_now
				else other.plan_dirs.slice(0, TrafficSystem.TAIL_STRETCHES)
			),
			other.plan_bounds,
			touch_m + profile.side_clear_m,
			touch_m,
			min_sin
		):
			system._blocker = id
			return maxf(to_line, 0.0)
	return INF


## Whether `other` is ahead of `car` in its own queue, which `_gap_ahead`
## keeps: on its approach in its lane — a car in the lane beside is passed or
## merged with, not queued behind (Causeway Bay's back streets: two cars side by
## side on a two-lane road went straight on together into a one-lane road and
## stood in each other behind its queue) — and not in the junction on a turn to
## another road (the back streets, seed 7: a car turned into one stopped in its
## turn).
static func _queues_with(
	system: TrafficSystem, car: TrafficSystem.Car, other: TrafficSystem.Car
) -> bool:
	if other.edge != car.edge or other.along != car.along:
		return false
	if not TrafficShared.same_lane(other.lane, car.lane):
		return false
	if not committed(system, other):
		return true
	return other.next_edge == car.next_edge and other.next_along == car.next_along


## Whether `other` is in its turn onto `car`'s own road, its way and its lane,
## joining behind it: it follows `car` and waits on it, so `car` never waits on
## it (`Q303`, the bus on Causeway Bay's e155).
static func _joins_behind(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		other.turning
		and other.next_edge == car.edge
		and other.next_along == car.along
		and TrafficShared.same_lane(other.next_lane, car.lane)
		and other.join_m < car.s
	)


## Whether `other`, not yet in the junction, is coming and goes first: running
## free toward its own line within `give_way_look_m` — held by nothing, not
## stopping for a light — and first in `goes_first`'s order. The light is read
## last: it is the one check that asks the controller.
static func _coming_first(
	system: TrafficSystem, car: TrafficSystem.Car, other: TrafficSystem.Car
) -> bool:
	return (
		other.held == TrafficSystem.Held.NONE
		and other.next_edge >= 0
		and goes_first(other.turn_side, other.id, car.turn_side, car.id)
		and TrafficShared.to_give_way_m(other) <= system.profile.give_way_look_m
		and not _stopping_for_light(system, other)
	)


## The held car on the road `car`'s turn joins, its way and in the lane it
## joins, whose tail stands within the car's length and `gap_m` of the join —
## or held in its own turn into that lane — or null: a car that turned now
## would stop with its tail in the junction (Causeway Bay, seed 4: a car
## followed one stopped part way through its turn and stood in it for 15 s).
static func _queued_past_join(system: TrafficSystem, car: TrafficSystem.Car) -> TrafficSystem.Car:
	var room: float = car.join_m + car.half_length * 2.0 + system.profile.gap_m
	for other: TrafficSystem.Car in system._cars_on(car.next_edge):
		if other == car or not other.live or other.knocked or other.held == TrafficSystem.Held.NONE:
			continue
		# Where it stands or is turning into: the join's road and lane either way.
		var edge: int = other.next_edge if other.turning else other.edge
		var along: bool = other.next_along if other.turning else other.along
		var lane: float = other.next_lane if other.turning else other.lane
		if (
			edge != car.next_edge
			or along != car.next_along
			or not TrafficShared.same_lane(lane, car.next_lane)
		):
			continue
		if other.turning or other.s - other.half_length < room:
			return other
	return null


## The car coming the other way on the road `car`'s turn joins, out over its
## centre line past a parked vehicle, that `car` would have no room to pass in
## the lane it joins — or null. Each stops for one out over the line
## (`_coming_over`), so a car that turned in on it would stand for good, and it
## for the car (`Q305`, Wan Chai's e75).
static func _met_past_join(system: TrafficSystem, car: TrafficSystem.Car) -> TrafficSystem.Car:
	var profile: TrafficProfile = system.profile
	var graph: RoadGraph = system.graph
	for other: TrafficSystem.Car in system._cars_on(car.next_edge):
		if (
			not other.over_centre
			or other == car
			or not other.live
			or other.knocked
			or other.turning
			# `_cars_on` hands the cars bound for the road as well as the cars on
			# it: one behind `car` on its own road, out past the same parked
			# vehicle, read as coming and stood the pair for good (`Q353`).
			or other.edge != car.next_edge
			or other.along == car.next_along
		):
			continue
		# Read to where it is back in its lane and at its farthest out on the
		# way, not as it is: one 77 m off and 0.28 of a lane over, with 50 m of
		# a parked row still to pass at 0.6, met the car that turned in
		# (`Q354`, LOWER ALBERT ROAD's e1).
		if other.length_m - other.s - car.join_m < -other.half_length:
			continue
		var row: Vector2 = TrafficLaneChange.row_ahead(system, other)
		if other.length_m - row.x - car.join_m > profile.pass_look_m:
			continue
		var lane_m: float = RoadGraph.plan_distance(
			graph.lane_at(other.edge, other.s, true, 0.0),
			graph.lane_at(other.edge, other.s, true, 1.0)
		)
		var far: float = float(graph.lane_positions(other.edge) - 1)
		var abreast_m: float = (far - row.y - car.next_lane) * lane_m
		if abreast_m < car.half_width + other.half_width + profile.side_clear_m:
			return other
	return null


## `car`'s turn through the junction in plan points, read once a tick, out to
## its length past the curve's end, where its nose is when its tail joins (a
## road's mouth can lie inside another turn's sweep, seeds 4 and 7): the curve it
## drives from half its length back, where its body still lies; the end of the
## one it finished while its tail is still in the junction; or for a car not
## yet turning the curve it will drive from its turn's lane. A car still
## clearing the last junction within `give_way_look_m` of its next line carries
## the next turn too (Wan Chai, seed 7: a minibus on a short link pulled off on
## green with its tail in the last junction, read as that turn alone, and
## turned across a car turning left from the other side).
static func _turn_path(system: TrafficSystem, car: TrafficSystem.Car) -> PackedVector3Array:
	if car.path_tick == system._tick:
		return car.path
	car.path_tick = system._tick
	var from_u: float = 0.0
	if car.turning and car.turn_len > 0.0:
		from_u = maxf(car.turn_u - car.half_length, 0.0) / car.turn_len
	elif _tail_in(car) and car.turn_len > 0.0:
		# Its tail's way back along the curve, from where it joined.
		var joined_m: float = car.joined_until_m - car.half_length * 2.0
		var behind: float = car.half_length - (car.s - joined_m)
		from_u = clampf(1.0 - behind / car.turn_len, 0.0, 1.0)
	var behind_it: bool = car.turning or _tail_in(car)
	var ahead: bool = (
		not car.turning
		and (
			not behind_it
			or (
				car.next_edge >= 0
				and TrafficShared.to_give_way_m(car) <= system.profile.give_way_look_m
			)
		)
	)
	car.path.resize((TrafficTurns.CURVE_SAMPLES + 2) * (int(behind_it) + int(ahead)))
	var at: int = 0
	if behind_it:
		at = _write_curve(car.path, at, car.curve, from_u, car.half_length)
	if ahead:
		_write_curve(
			car.path, at, TrafficShared._turn_curve(system, car, car.lane_out), 0.0, car.half_length
		)
	car.plan_bounds = TrafficTurns.write_plan(car.path, car.plan, car.plan_dirs)
	return car.path


## The `TrafficTurns.turn_curve` `curve` from `from_u` into `path` from `at`, and
## a point a car's length past its end along the way out; where the next curve
## starts.
static func _write_curve(
	path: PackedVector3Array, at: int, curve: PackedVector3Array, from_u: float, half_length: float
) -> int:
	for index: int in TrafficTurns.CURVE_SAMPLES + 1:
		path[at + index] = TrafficTurns.curve_point(
			curve, lerpf(from_u, 1.0, float(index) / TrafficTurns.CURVE_SAMPLES)
		)
	var end: Vector3 = curve[3]
	var last: Vector3 = path[at + TrafficTurns.CURVE_SAMPLES - 1]
	var out := Vector3(end.x - last.x, 0.0, end.z - last.z)
	path[at + TrafficTurns.CURVE_SAMPLES + 1] = (
		end + out.normalized() * half_length * 2.0 if out.length_squared() > 0.0 else end
	)
	return at + TrafficTurns.CURVE_SAMPLES + 2
