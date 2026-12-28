class_name TrafficLaneChange
extends RefCounted
## Moving between lanes on a road (`Q301`, `Q303`): the lane a car makes for, the
## edge out past a parked row, and whether a car beside or coming holds the move.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## Move a car `metres` worth of the way toward its turn's lane, one lane per
## `lane_change_m` travelled, and only while no car in the lane it moves into
## stands beside it. A car blocked with too little road left to get across
## re-picks, once, among moves its own lane suits — a missed turn, never a
## turn across the car beside it. A short road with nobody beside is changed
## across as far as it goes, and the turn starts from where the car is.
static func _change_lane(system: TrafficSystem, car: TrafficSystem.Car, metres: float) -> void:
	var profile: TrafficProfile = system.profile
	if car.turning:
		car.shift = 0
		return
	var goal: float = _lane_goal(system, car)
	car.passing = goal != car.lane_out
	car.shift = 0 if is_equal_approx(car.lane, goal) else (1 if goal < car.lane else -1)
	car.over_centre = (
		not system.graph.is_one_way(car.edge)
		and car.lane > float(system.lanes_on(car.edge) - 1) + 0.01
	)
	if is_equal_approx(car.lane, goal):
		return
	var toward: float = move_toward(car.lane, goal, metres / profile.lane_change_m)
	if not _lane_blocked(system, car, toward):
		car.lanes_moved += toward - car.lane
		car.lane = toward
		return
	if goal != car.lane_out:
		return
	var needed: float = absf(car.lane_out - car.lane) * profile.lane_change_m
	if not car.replanned and car.leave_m - car.s < needed:
		car.replanned = true
		TrafficPlan._replan_for_lane(system, car)


## The lane `car` makes for: its turn's, unless a parked vehicle stands in
## that lane within `pass_look_m` ahead — then the clear lane nearest it, to
## pass and come back (`P3-3f`). With no clear lane, the turn's: it waits.
static func _lane_goal(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	if not system._parked.has(car.edge) or not _parked_ahead(system, car, car.lane_out):
		return car.lane_out
	var best: float = -1.0
	var nearest: float = INF
	for lane: int in system.lanes_on(car.edge):
		var off: float = absf(float(lane) - car.lane_out)
		if off < nearest and not _parked_ahead(system, car, float(lane)):
			nearest = off
			best = float(lane)
	if best >= 0.0:
		return best
	var out: float = _edge_out(system, car)
	return out if out >= 0.0 else car.lane_out


## No whole lane clear: the lane position nearest the turn's lane that keeps
## `side_clear_m` from every parked vehicle in the way and the flank inside the
## kerbs — between two rows, against the near kerb, or across the centre line
## on a two-way road, which a car starts only while nothing comes the other way
## that it has no room to pass (`parked.py`'s back street, "parked on one side
## and passed in the lane left"). -1 where there is none.
static func _edge_out(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var profile: TrafficProfile = system.profile
	var graph: RoadGraph = system.graph
	var blocks: Array[Vector2] = []
	var lane_m: float = 0.0
	var until_m: float = car.s
	for parked: TrafficSystem.Parked in TrafficParkedIndex.parked_on(system, car.edge):
		var span: Vector2 = parked.span(car.along, car.length_m)
		if (
			not parked.standing()
			or span.y <= car.s - car.half_length - profile.gap_m
			or span.x >= car.s + car.half_length + profile.pass_look_m
		):
			continue
		var across: Vector2 = parked.across_along if car.along else parked.across_against
		var room: float = (
			(TrafficParkedIndex._reach_past(car, parked) + profile.side_clear_m) / parked.lane_m
		)
		blocks.append(Vector2(across.x - room, across.y + room))
		lane_m = parked.lane_m
		until_m = maxf(until_m, span.y)
	if lane_m <= 0.0:
		return -1.0
	# The flank may reach either kerb: the published width runs kerb to kerb,
	# and the room is kept from the parked vehicles, not from a kerb face.
	var low: float = -0.5 + car.half_width / lane_m
	var high: float = float(graph.lane_positions(car.edge)) - 0.5 - car.half_width / lane_m
	var out: float = TrafficPlan._clear_position(blocks, lane_m, low, high, car.lane_out)
	if out < 0.0:
		return -1.0
	var lanes: int = system.lanes_on(car.edge)
	var crosses: bool = not graph.is_one_way(car.edge) and out > float(lanes - 1)
	if crosses and not car.over_centre and not _oncoming_clear(system, car, until_m, out, lane_m):
		return -1.0
	return out


## The parked row `car` is out over the centre line for, read to its end: `x`
## how far along its road it is back in its own way's lanes, `y` the lane
## position farthest out it takes on the way. `_edge_out` reads `pass_look_m`
## ahead, and a vehicle that comes into that look before the car's tail clears
## the one before keeps it out, farther out where that one stands wider: so
## the row is followed vehicle to vehicle, and the position cleared of them all.
static func row_ahead(system: TrafficSystem, car: TrafficSystem.Car) -> Vector2:
	var profile: TrafficProfile = system.profile
	var parked_here: Array = TrafficParkedIndex.parked_on(system, car.edge)
	var clear_m: float = car.half_length + profile.gap_m
	var until_m: float = car.s
	var lane_m: float = 0.0
	var blocks: Array[Vector2] = []
	var taken: PackedByteArray = []
	taken.resize(parked_here.size())
	var grew: bool = true
	while grew:
		grew = false
		var seen_m: float = until_m + clear_m + car.half_length + profile.pass_look_m
		for index: int in parked_here.size():
			if taken[index] != 0:
				continue
			var parked: TrafficSystem.Parked = parked_here[index]
			var span: Vector2 = parked.span(car.along, car.length_m)
			if not parked.standing() or span.y <= car.s - clear_m or span.x >= seen_m:
				continue
			taken[index] = 1
			grew = true
			var across: Vector2 = parked.across_along if car.along else parked.across_against
			var room: float = (
				(TrafficParkedIndex._reach_past(car, parked) + profile.side_clear_m) / parked.lane_m
			)
			blocks.append(Vector2(across.x - room, across.y + room))
			lane_m = parked.lane_m
			until_m = maxf(until_m, span.y)
	var out: float = car.lane
	if lane_m > 0.0:
		var low: float = -0.5 + car.half_width / lane_m
		var high: float = (
			float(system.graph.lane_positions(car.edge)) - 0.5 - car.half_width / lane_m
		)
		var cleared: float = TrafficPlan._clear_position(blocks, lane_m, low, high, car.lane_out)
		out = maxf(out, cleared if cleared >= 0.0 else high)
	var over: float = maxf(out - float(system.lanes_on(car.edge) - 1), 0.0)
	return Vector2(until_m + clear_m + over * profile.lane_change_m, out)


## Whether no car coming the other way on `car`'s road is between `car` and
## `pass_look_m` past `until_m` and in its way at lane position `out` — nor one
## turning into it that way, or too near its mouth to stop (one that can stop
## waits, `_met_past_join`). One keeping its own lane `side_clear_m` clear of
## that is passed abreast (`Q301`: a bus stood a whole drive beside a bay on
## Causeway Bay's e7, 10 m wide, for a queue it cleared by 0.43 m). Two cars
## each waiting at a parked vehicle for the other: the earlier in the fleet
## goes.
static func _oncoming_clear(
	system: TrafficSystem, car: TrafficSystem.Car, until_m: float, out: float, lane_m: float
) -> bool:
	var profile: TrafficProfile = system.profile
	var far: float = float(system.graph.lane_positions(car.edge) - 1)
	for other: TrafficSystem.Car in system._cars_on(car.edge):
		if other == car or not other.live or other.knocked:
			continue
		var at: float
		var theirs: float
		if not other.turning and other.edge == car.edge and other.along != car.along:
			at = car.length_m - other.s
			theirs = maxf(other.lane, other.lane_out)
		elif (
			other.next_edge == car.edge
			and other.next_along != car.along
			and (other.turning or TrafficGiveWay._past_stopping(system, other))
		):
			at = car.length_m - other.join_m
			theirs = other.next_lane
		else:
			continue
		if at < car.s - car.half_length - other.half_length or at > until_m + profile.pass_look_m:
			continue
		# Its lane or the one it makes for, whichever is nearer the centre line;
		# one passing a parked vehicle itself has no lane to be read by.
		var abreast_m: float = (far - theirs - out) * lane_m
		if (
			not other.passing
			and abreast_m >= car.half_width + other.half_width + profile.side_clear_m
		):
			continue
		if (
			car.held == TrafficSystem.Held.PARKED
			and other.held == TrafficSystem.Held.PARKED
			and other.speed < TrafficSystem.STOPPED_MPS
			and car.id < other.id
		):
			continue
		return false
	return true


## Whether a parked vehicle stands in lane `lane` from `car`'s tail to
## `pass_look_m` past its nose.
static func _parked_ahead(system: TrafficSystem, car: TrafficSystem.Car, lane: float) -> bool:
	var profile: TrafficProfile = system.profile
	return (
		TrafficParkedIndex._nearest_parked(
			system,
			car.edge,
			car.along,
			car.length_m,
			lane,
			car,
			car.s - car.half_length - profile.gap_m,
			car.s + car.half_length + profile.pass_look_m
		)
		< INF
	)


## Whether a car on `car`'s road, its way, stands beside it in the lane
## position `toward`, or a parked vehicle beside it does on the side it moves to.
static func _lane_blocked(system: TrafficSystem, car: TrafficSystem.Car, toward: float) -> bool:
	var profile: TrafficProfile = system.profile
	for parked: TrafficSystem.Parked in system._parked.get(car.edge, TrafficSystem.NO_PARKED):
		var span: Vector2 = parked.span(car.along, car.length_m)
		if span.x >= car.s + car.half_length or span.y <= car.s - car.half_length - profile.gap_m:
			continue
		var reach: float = TrafficParkedIndex._reach_past(car, parked)
		if not parked.in_lane(car.along, toward, reach, profile.side_clear_m):
			continue
		if not parked.standing():
			continue
		# Beside it: only a move AWAY from its side is free.
		var across: Vector2 = parked.across_along if car.along else parked.across_against
		var side: float = (across.x + across.y) * 0.5 - car.lane
		if side * (toward - car.lane) > 0.0:
			return true
	for other: TrafficSystem.Car in system._cars_on(car.edge):
		if other == car or not other.live or other.knocked:
			continue
		# Coming out of its turn beside this one: it stands at its join in the lane it
		# joins, and a change across it ended up inside it (seed 4). One stood in
		# its turn into this car's own lane is behind it, never beside (`Q301`);
		# one still under way lands where this car would be (two buses on
		# Causeway Bay's e158, seed 2).
		if other.turning:
			if (
				other.next_edge == car.edge
				and other.next_along == car.along
				and (
					absf(other.join_m - car.s) < car.half_length + other.half_length + profile.gap_m
				)
				and absf(other.next_lane - toward) < 1.0
				and not (
					TrafficShared.same_lane(other.next_lane, car.lane)
					and other.speed < TrafficSystem.STOPPED_MPS
				)
			):
				return true
			continue
		if (
			other.edge != car.edge
			or other.along != car.along
			or is_equal_approx(other.lane, car.lane)
		):
			continue
		# Beside it, or near enough that whichever is behind could not stop at
		# the planned rate from the speed it closes at: a change onto a queue's
		# tail arrived at 7 m/s with 3 m to stop in, and one out in front of a
		# car at cruise was run into (`Q219`, Causeway Bay seed 4).
		var ahead_m: float = other.s - car.s
		var closing: float = car.speed - other.speed if ahead_m > 0.0 else other.speed - car.speed
		var room: float = car.half_length + other.half_length + profile.gap_m
		if closing > 0.0:
			room += closing * closing / (2.0 * profile.brake_mps2)
		if absf(ahead_m) < room and absf(other.lane - toward) < 1.0:
			return true
	return false
