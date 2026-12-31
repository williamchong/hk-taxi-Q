class_name TrafficPlan
extends RefCounted
## A car's next move (`Q173`, `Q289`, `Q298`): the legal arc it picks on joining
## a road, the mouths it leaves and joins at, and the lanes the turn is made from
## and into.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.

## Metres of its turn between the boxes `_turn_clips` tries.
const CLIP_STEP_M: float = 0.5


## Fill a car's per-edge state on entering `car.edge`: its length, cruise, the
## next move and where the straight run ends.
static func _enter(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	car.length_m = system.graph.plan_length_of(car.edge)
	car.cruise_mps = _cruise_of(system, car.edge)
	car.replanned = false
	car.passing = false
	car.shift = 0
	car.over_centre = false
	_plan_move(system, car)
	system.kerbside.pick(car)


static func _cruise_of(system: TrafficSystem, edge: int) -> float:
	return system.graph.speed_limit_of(edge) / 3.6 * system.profile.cruise_of_limit


## Pick the car's next move, through the junction's inside roads, and where and
## in which lane it leaves for it — another where parked vehicles block every
## lane of the road it would join at the mouth, up to `REPLAN_TRIES`.
static func _plan_move(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	for _try: int in TrafficSystem.REPLAN_TRIES:
		_plan_one_move(system, car)
		# A routed vehicle's move is its search's: another try picks the same one.
		if car.next_edge < 0 or car.join_clear or car.route != null:
			return


static func _plan_one_move(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	car.via.clear()
	car.join_clear = true
	car.turn_side = 0
	car.lane_out = car.lane
	var move: Vector2i = _pick_move(system, car, car.edge, car.along)
	# Through the junction's inside roads to the road out, a bounded walk.
	while (
		move.x >= 0
		and system.graph.is_stub(move.x)
		and car.via.size() < TrafficSystem.ADVANCE_STEPS
	):
		car.via.append(move)
		move = _pick_move(system, car, move.x, move.y == 1, car.via)
	if move.x < 0:
		car.next_edge = -1
		car.leave_m = car.length_m
		if car.route != null:
			# Its stop is on this road: in to the kerb's lane for it.
			car.lane_out = 0.0
		return
	car.next_edge = move.x
	car.next_along = move.y == 1
	var back: float = _mouth_m(system, car.edge, car.along, false)
	var stop: float = system.stop_travel_m(car)
	if stop >= 0.0:
		back = minf(back, car.length_m - stop)
	car.leave_m = maxf(car.length_m - back, car.s)
	car.join_m = _mouth_m(system, car.next_edge, car.next_along, true)
	_pick_lanes(system, car)


## One of the legal moves off a way at random, or `(-1, 0)` at a dead end. A
## routed vehicle takes its goal's move instead, and `(-1, 0)` on the way its stop
## stands on or while it stands at one; off its route it wanders from here.
##
## Round a junction's ring of inside roads once: a roll onto a move in `crossed`
## takes the first move not in it, with no roll more. Causeway Bay's ring of six
## stubs (e66 … e70) was circled past `ADVANCE_STEPS` and a car left on e67
## drove along it (seed 7, `Q295`).
static func _pick_move(
	system: TrafficSystem,
	car: TrafficSystem.Car,
	edge: int,
	along: bool,
	crossed: Array[Vector2i] = []
) -> Vector2i:
	var router: RoadRouter = system.router
	if car.route != null:
		if car.goal == null:
			return Vector2i(-1, 0)
		var toward: Vector2i = router.next_toward(car.goal, edge, along)
		if toward.x >= 0 or TrafficRouted.is_goal_way(car, edge, along):
			return toward
		system.stops_unreachable += 1
		TrafficRouted.leave_route(car)
	var moves: Array[Vector2i] = router.moves_from(edge, along)
	if moves.is_empty():
		return Vector2i(-1, 0)
	var pick: Vector2i = moves[system._rng.randi_range(0, moves.size() - 1)]
	if crossed.has(pick):
		for move: Vector2i in moves:
			if not crossed.has(move):
				return move
	return pick


## Travel metres from a way's mouth at its entry end (`entry`) or its exit end
## to that end: the published `trim_m`, or `turn_span_m` where none is, never
## past `mouth_share_max` of the edge.
static func _mouth_m(system: TrafficSystem, edge: int, along: bool, entry: bool) -> float:
	var graph: RoadGraph = system.graph
	var trim: Vector2 = graph.trim_of(edge)
	var at_start: bool = along == entry
	var mouth: float = trim.x if at_start else trim.y
	if mouth <= 0.0:
		mouth = system.profile.turn_span_m
	return minf(mouth, graph.plan_length_of(edge) * system.profile.mouth_share_max)


## The lane the car must reach by the mouth and the one it joins the next road
## in, by which way the move turns (left-hand traffic: left is nearside).
static func _pick_lanes(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var graph: RoadGraph = system.graph
	var into: Vector3 = TrafficShared._travel_dir(
		system, car.edge, car.leave_m, car.length_m, car.along
	)
	var next_length: float = graph.plan_length_of(car.next_edge)
	var out: Vector3 = TrafficShared._travel_dir(
		system, car.next_edge, car.join_m, next_length, car.next_along
	)
	var here: int = system.lanes_on(car.edge)
	var there: int = system.lanes_on(car.next_edge)
	var mouth: Vector3 = graph.lane_at(
		car.edge, TrafficShared._edge_m(car.leave_m, car.length_m, car.along), car.along
	)
	var landing: Vector3 = graph.lane_at(
		car.next_edge,
		TrafficShared._edge_m(car.join_m, next_length, car.next_along),
		car.next_along
	)
	var side: int = turn_side(into, out, system.profile.straight_deg, landing - mouth)
	car.turn_side = side
	if side > 0:
		car.lane_out = 0.0
		car.next_lane = 0.0
	elif side < 0:
		car.lane_out = float(here - 1)
		car.next_lane = float(there - 1)
	else:
		car.lane_out = minf(car.lane, float(here - 1))
		car.next_lane = minf(car.lane_out, float(there - 1))
	var join: float = _join_lane(system, car, there)
	if join < 0.0 and side == 0:
		# Straight on into a mouth blocked in this lane: across to one that is
		# clear before the junction. No whole lane clear, the half-lane between
		# two (`Q290`): a wide road with a row on each kerb leaves its middle
		# clear and no lane centre — Causeway Bay's e30, 9.9 m in two lanes with
		# bays on both kerbs, held every car on e31 for the whole drive.
		var lanes: int = mini(here, there)
		for at: int in lanes * 2 - 1:
			# The whole lanes first, then the halves between them.
			var lane: float = float(at) if at < lanes else float(at - lanes) + 0.5
			if not _join_blocked(system, car, lane, lane):
				car.lane_out = lane
				join = lane
				break
	if join < 0.0:
		# No lane's centre clear, and room beside one (`Q298`): a wide lane
		# with a bay down its kerb is driven beside the bay, not down its middle.
		join = _join_out(system, car)
		if join >= 0.0 and side == 0 and _keeps_its_side(system, car, join, here):
			car.lane_out = join
	car.join_clear = join >= 0.0
	car.next_lane = join if car.join_clear else car.next_lane
	if car.join_clear and _turn_clips(system, car):
		car.join_clear = false


## Whether `car`'s box, driven round its turn, crosses a parked vehicle standing
## within its length past the join. The lane it lands in is clear of it
## (`_join_lane`, `_join_out`) and the curve arrives along the road, but a
## vehicle longer than its turn has its nose past the join while it still
## heads across the road: a minibus off ORMSBY STREET, 7 m long on a 5.5 m
## turn, put a corner 0.36 m into a bay 0.4 m past SCHOOL STREET's mouth
## (`Q354`). Its own box on its own curve and no margin: the swing `Q295` took
## out held every turn by half a length times the turn's sine. A knocked car
## standing there has no layer to read a box off and is left to the rules
## that stop for it.
static func _turn_clips(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	var next_length: float = system.graph.plan_length_of(car.next_edge)
	var reach_m: float = car.join_m + car.half_length * 2.0
	var standing: Array[Dictionary] = []
	for parked: TrafficSystem.Parked in TrafficParkedIndex.parked_on(system, car.next_edge):
		if (
			parked.wreck == null
			and parked.span(car.next_along, next_length).x < reach_m
			and parked.standing()
		):
			standing.append(parked.layer.obstacle_of(parked.index))
	if standing.is_empty():
		return false
	var extent: AABB = system.extent_of(car)
	var curve: PackedVector3Array = TrafficShared._turn_curve(system, car, car.lane_out)
	var steps: int = maxi(ceili(TrafficTurns.curve_length(curve) / CLIP_STEP_M), 1)
	for step: int in steps + 1:
		var u: float = float(step) / float(steps)
		var ahead: Vector3 = TrafficTurns.curve_point(curve, minf(u + 0.05, 1.0))
		var behind: Vector3 = TrafficTurns.curve_point(curve, maxf(u - 0.05, 0.0))
		var dir := Vector3(ahead.x - behind.x, 0.0, ahead.z - behind.z)
		if dir.length_squared() <= 0.0:
			continue
		var pose := Transform3D(
			TrafficPose._facing(dir.normalized()), TrafficTurns.curve_point(curve, u)
		)
		for obstacle: Dictionary in standing:
			if TrafficTurns.boxes_overlap(pose, extent, obstacle["transform"], obstacle["extent"]):
				return true
	return false


## The lane nearest `car.next_lane` the next road has clear of parked vehicles
## from the turn's lane across to it, for `lane_change_m` past the join, or -1
## where none is.
static func _join_lane(system: TrafficSystem, car: TrafficSystem.Car, lanes: int) -> float:
	var best: float = -1.0
	var nearest: float = INF
	for lane: int in lanes:
		var off: float = absf(float(lane) - car.next_lane)
		if off < nearest and not _join_blocked(system, car, car.lane_out, float(lane)):
			nearest = off
			best = float(lane)
	return best


## Whether a parked vehicle stands within `lane_change_m` past the join
## anywhere between lane positions `from` and `to` of the next road: a turn
## moving across lanes passes every position between, half a lane at a time.
static func _join_blocked(
	system: TrafficSystem, car: TrafficSystem.Car, from: float, to: float
) -> bool:
	var steps: int = ceili(absf(to - from) * 2.0)
	for at: int in steps + 1:
		var lane: float = lerpf(from, to, float(at) / maxf(float(steps), 1.0))
		if (
			TrafficParkedIndex._nearest_past_join(
				system, car, lane, car.join_m + system.profile.lane_change_m
			)
			< INF
		):
			return true
	return false


## The lane position nearest the turn's own on the road it joins that keeps
## `side_clear_m` from every parked vehicle within `lane_change_m` past the
## join, the flank inside the kerb and the car on its own way's lanes, never
## over a two-way road's centre line; -1 where there is none. A position
## kerbward of the nearside lane's centre reads as none, as `_lane_goal` reads
## `_edge_out`'s. `_edge_out`'s
## answer for the road ahead, asked of the road the turn lands on (`Q298`):
## Causeway Bay's e128 is one lane 5.8 m wide with bays down one kerb, 3.86 m
## clear beside them and its lane's centre 0.15 of a lane inside their reach.
static func _join_out(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var profile: TrafficProfile = system.profile
	var next_length: float = system.graph.plan_length_of(car.next_edge)
	var blocks: Array[Vector2] = []
	var lane_m: float = 0.0
	for parked: TrafficSystem.Parked in TrafficParkedIndex.parked_on(system, car.next_edge):
		var span: Vector2 = parked.span(car.next_along, next_length)
		if (
			not parked.standing()
			or span.y <= car.join_m
			or span.x >= car.join_m + profile.lane_change_m
		):
			continue
		var across: Vector2 = parked.across_along if car.next_along else parked.across_against
		var room: float = (
			(TrafficParkedIndex._reach_past(car, parked) + profile.side_clear_m) / parked.lane_m
		)
		blocks.append(Vector2(across.x - room, across.y + room))
		lane_m = parked.lane_m
	if lane_m <= 0.0:
		return -1.0
	var low: float = -0.5 + car.half_width / lane_m
	var high: float = float(system.lanes_on(car.next_edge)) - 0.5 - car.half_width / lane_m
	return _clear_position(blocks, lane_m, low, high, car.next_lane)


## Whether `car` at lane position `lane` of the road it is on keeps its flank
## off a two-way road's centre line or a one-way's shut lane (`TrafficLanes`),
## `lanes` its way's lanes there. `_join_out`
## answers for the road joined, whose lane may be the wider: its position is
## taken before the junction only where it is this road's too (`Q360`: TIN HAU
## TEMPLE ROAD's e11, 7.3 m both ways, was driven half a metre over its middle
## for a bay past its far end, with no look at what came).
static func _keeps_its_side(
	system: TrafficSystem, car: TrafficSystem.Car, lane: float, lanes: int
) -> bool:
	var graph: RoadGraph = system.graph
	# A one-way road is the car's from kerb to kerb, but for a lane shut on it.
	if graph.is_one_way(car.edge) and not system.lanes_shut().has(car.edge):
		return true
	var at_m: float = TrafficShared._edge_m(car.leave_m, car.length_m, car.along)
	var lane_m: float = RoadGraph.plan_distance(
		graph.lane_at(car.edge, at_m, car.along, 0.0), graph.lane_at(car.edge, at_m, car.along, 1.0)
	)
	return lane_m > 0.0 and lane <= float(lanes) - 0.5 - car.half_width / lane_m


## The position in `low`..`high` nearest `wanted` outside every one of
## `blocks`, lane positions each; -1 where there is none.
static func _clear_position(
	blocks: Array[Vector2], lane_m: float, low: float, high: float, wanted: float
) -> float:
	var candidates: Array[float] = [low, high]
	for block: Vector2 in blocks:
		# A centimetre past each: exactly on a block's edge reads as inside it.
		candidates.append(block.x - 0.01 / lane_m)
		candidates.append(block.y + 0.01 / lane_m)
	var out: float = -1.0
	var nearest: float = INF
	for at: float in candidates:
		if at < low or at > high or absf(at - wanted) >= nearest:
			continue
		var clear: bool = true
		for block: Vector2 in blocks:
			if block.x < at and at < block.y:
				clear = false
				break
		if clear:
			nearest = absf(at - wanted)
			out = at
	return out


## Up to `REPLAN_TRIES` other moves, the first whose lane the car is already in
## kept; where none is, the one whose lane is nearest the car's, the first plan
## on a tie. A car stopped part way across is in no lane, so only straight on
## from where it stands is kept: under `SAME_LANE` a quarter-lane short of a
## left turn's lane counted as in it, and the turn swung its tail into the car
## beside (seed 7, Wan Chai's e72). The first plan stood whatever the others
## were until `Q350`: a taxi two lanes off its left turn on FLEMING ROAD e434
## turned across the car beside it, where a move one lane off was drawn.
static func _replan_for_lane(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var kept: Array = _move_of(car)
	var off: float = absf(car.lane - car.lane_out)
	for _try: int in TrafficSystem.REPLAN_TRIES:
		_plan_move(system, car)
		if car.next_edge < 0:
			continue
		if is_equal_approx(car.lane, car.lane_out):
			return
		if absf(car.lane - car.lane_out) < off - 0.01:
			off = absf(car.lane - car.lane_out)
			kept = _move_of(car)
	car.next_edge = kept[0]
	car.next_along = kept[1]
	car.via.assign(kept[2])
	car.leave_m = kept[3]
	car.join_m = kept[4]
	car.lane_out = kept[5]
	car.next_lane = kept[6]
	car.turn_side = kept[7]
	car.join_clear = kept[8]


## `car`'s planned move, as `_replan_for_lane` puts it back.
static func _move_of(car: TrafficSystem.Car) -> Array:
	return [
		car.next_edge,
		car.next_along,
		car.via.duplicate(),
		car.leave_m,
		car.join_m,
		car.lane_out,
		car.next_lane,
		car.turn_side,
		car.join_clear
	]


## 1 for a left turn, -1 for a right, 0 for straight on within `straight_deg`.
## Within `straight_deg` of turning back the angle's sign is noise (−179° and
## 179° are one turn), so there the side is where the road out lies, `toward`
## from the mouth to the join: Causeway Bay's e99 turns back through a stub at
## −179°, read as a left from the nearside lane, and swept across the offside
## one into the car standing in it (seed 7, `Q295`).
static func turn_side(
	into: Vector3, out: Vector3, straight_deg: float, toward: Vector3 = Vector3.ZERO
) -> int:
	var flat := Vector2(into.x, into.z)
	var angle: float = rad_to_deg(flat.angle_to(Vector2(out.x, out.z)))
	if absf(angle) < straight_deg:
		return 0
	if absf(angle) > 180.0 - straight_deg and toward.length_squared() > 0.0:
		angle = rad_to_deg(flat.angle_to(Vector2(toward.x, toward.z)))
	# Plan x right, z toward the camera: a negative angle turns to the left.
	return 1 if angle < 0.0 else -1
