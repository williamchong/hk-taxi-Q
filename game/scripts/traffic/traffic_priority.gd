class_name TrafficPriority
extends RefCounted
## Who goes first where two roads share a patch of asphalt and no node (`Q347`).
##
## The graph draws a large junction as several nodes, and a road beside it as a
## lane through it; the give-way (`TrafficGiveWay`) and the queue
## (`TrafficFollow`) each know a car only by the node or the road it shares.
## These are the Road Users' Code's rules for the space between. One answer a
## pair, so no two cars wait on each other:
##
## 1. **A turn is not begun across a vehicle** on another road, standing or
##    arriving while the turn is driven (`in_the_way`), the box junction's.
## 2. **Two lanes turn in file where their turns touch** (`turns_brush`): the
##    one behind follows the one ahead through it.
## 3. **A queue at a merge waits behind where the other stream comes alongside**
##    (`merge_holds`): two approaches on two stages bound for one road, the line
##    of one inside the other's turn.
## 4. **No wait closes a circle** (`waits_back`): a car stood behind this one's
##    own queue is driven round as before, never waited on.
## 5. **A turn is not begun across the lane a vehicle leaving the road joined
##    turns into** (`joins_across`, `Q353`): rule 1 at a hairpin, whose two legs
##    share a node.
## 6. **Of two stood abreast before a merge, the nearer its mouth goes**
##    (`leads_abreast`, `Q354`): two roads coming together at a shallow angle,
##    each car in the other's cone before either turns.
##
## Not here: a lane held back from the path left of a turn across it, the
## roundabout's rule from the road's side. Built and cut: with rules 1 to 4
## no gate needs it, and it stood Wan Chai's flyover queues over each other.
##
## Static, handed the system, keeping no state and rolling nothing on `_rng`.

## Metres between the points another car's lane ahead is read at (`in_the_way`).
const WAY_STEP_M: float = 4.0
## Points read past a turn's join, a vehicle's half length apart (`_through`).
const PAST_JOIN: int = 4
## Metres of margin on a road's drawn width, for a car a part-lane out of it
## (`in_the_way`).
const LANE_SLACK_M: float = 4.0
## Roads inside a junction walked from an approach to the road its move joins.
const STUB_STEPS: int = 6
## Waits followed from a car before it is taken to end somewhere else.
const CHAIN_STEPS: int = 8


## Whether the cars `other` stands waiting on lead back to `car`, within
## `CHAIN_STEPS`: to wait on it would stand the whole chain for good (Causeway
## Bay's e196: a car gave way to a bus that queued behind the car behind it).
static func waits_back(
	system: TrafficSystem, other: TrafficSystem.Car, car: TrafficSystem.Car
) -> bool:
	var at: TrafficSystem.Car = other
	for _step: int in CHAIN_STEPS:
		if at.waits_on < 0 or at.speed >= TrafficSystem.STOPPED_MPS:
			return false
		if at.waits_on == car.id:
			return true
		at = system.cars[at.waits_on]
	return false


## Whether `car` need not follow `other` in its cone: `other` is beside it, the
## two lengths overlapping, on another road bound for `car`'s next, stood
## waiting on `car` (down a chain, `waits_back`), and `car` is the nearer its
## mouth, the lower id on a tie. Two roads that come together 13 degrees apart
## put each car in the other's cone, and neither has turned for `_merging` to
## rank them (Wan Chai's CANAL ROAD FLYOVER e337 and e306 into e304: a taxi and
## a car stood 51 s, `Q354`). One with road between the two is still followed.
static func leads_abreast(
	system: TrafficSystem, car: TrafficSystem.Car, other: TrafficSystem.Car
) -> bool:
	if (
		car.turning
		or other.turning
		or car.next_edge < 0
		or (other.edge == car.edge and other.along == car.along)
		or other.next_edge != car.next_edge
		or other.next_along != car.next_along
	):
		return false
	var mine: float = car.leave_m - car.s
	var theirs: float = other.leave_m - other.s
	if mine > theirs or (mine == theirs and car.id > other.id):
		return false
	var forward: Vector3 = -car.pose.basis.z
	var to_other: Vector3 = other.pose.origin - car.pose.origin
	if to_other.x * forward.x + to_other.z * forward.z > car.half_length + other.half_length:
		return false
	return waits_back(system, other, car)


## Whether `other` is on a road `in_the_way` is asked of: not `car`'s, not the
## one it turns into, and not stood waiting on `car` down a chain.
static func on_another_road(
	system: TrafficSystem, car: TrafficSystem.Car, other: TrafficSystem.Car
) -> bool:
	return (
		other.edge != car.edge
		and other.edge != car.next_edge
		and not waits_back(system, other, car)
	)


## What `car`'s turn ahead is made of, as one number: the roads, where it
## leaves and joins, and the lanes.
static func _turn_key(car: TrafficSystem.Car) -> int:
	return hash(
		[
			car.edge,
			car.next_edge,
			car.next_along,
			car.leave_m,
			car.join_m,
			car.lane_out,
			car.next_lane
		]
	)


## The length of `car`'s turn in metres, its path made for the tick first
## (`in_the_way` reads its plan), measured once for a turn and kept on the car.
## A turn with no curve to measure is as long as the junction is looked across.
static func turn_length(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	TrafficGiveWay._turn_path(system, car)
	var of: int = _turn_key(car)
	if of != car.turn_ahead_of or car.turn_ahead_m <= 0.0:
		var turn_m: float = TrafficTurns.curve_length(
			TrafficShared._turn_curve(system, car, car.lane_out)
		)
		car.turn_ahead_m = turn_m if is_finite(turn_m) else system.profile.look_m
		car.turn_ahead_of = of
	return car.turn_ahead_m


## Whether `other`, on another road (`on_another_road`) and not in its turn nor
## about to be, lies across `car`'s turn of `turn_m` (`turn_length`) or will
## while `car` drives it: its body, and the lane ahead of it as far as it runs
## in the time `car` takes to clear the turn, never past its own line. The box
## junction's rule read the other way: a turn is not begun across a vehicle.
## Roads drawn through a junction they have no node in put a lane, or a line's
## waiting vehicle, inside another road's turn (`central`'s LOWER ALBERT ROAD
## e213 past node 158, COTTON TREE DRIVE's e409, `Q346`).
static func in_the_way(
	system: TrafficSystem,
	car: TrafficSystem.Car,
	other: TrafficSystem.Car,
	to_line: float,
	turn_m: float
) -> bool:
	var profile: TrafficProfile = system.profile
	var touch_m: float = car.half_width + other.half_width
	var within_m: float = (
		system.road_reach(other.edge) * 2.0 + LANE_SLACK_M + touch_m + profile.side_clear_m
	)
	# A road nowhere near the turn's box has no lane across it.
	if not car.plan_bounds.grow(within_m).intersects(system.road_box(other.edge)):
		return false
	var clear_s: float = (maxf(to_line, 0.0) + turn_m + car.half_length * 2.0) / profile.turn_mps
	var from_m: float = other.s - other.half_length
	var end_m: float = other.leave_m if other.next_edge >= 0 else other.length_m
	var to_m: float = maxf(minf(other.s + other.half_length + other.speed * clear_s, end_m), from_m)
	# Its lane that far is no farther from it than the metres run and the road's
	# width: outside that of the turn's box, nothing is read.
	var reach_m: float = to_m - from_m + within_m
	var there: Vector3 = other.pose.origin
	if not car.plan_bounds.grow(reach_m).has_point(Vector2(there.x, there.z)):
		return false
	_lane_way(system, other, from_m, to_m)
	return TrafficTurns.plans_cross(
		car.plan,
		car.plan_dirs,
		car.plan_bounds,
		other.lane_way,
		other.lane_way_dirs,
		other.lane_way_bounds,
		touch_m + profile.side_clear_m,
		touch_m,
		sin(deg_to_rad(profile.straight_deg))
	)


## Whether `other`, leaving the road `car` joins — in its turn off it or past
## stopping for it — runs the lane of the road it joins across `car`'s turn of
## `turn_m` while `car` drives it: `in_the_way` for a vehicle whose road is the
## one past its own turn. A hairpin's two legs share its node and lie side by
## side (`central`'s LOWER ALBERT ROAD e213 into e214): a turn onto the first
## was begun as a car left it for the second, and met it 16 m down, each in its
## road's offside lane (`Q353`). The give-way asks it only of a car on the road
## joined: asked of every committed car near, it moved Causeway Bay's drives
## onto a meeting on e46.
static func joins_across(
	system: TrafficSystem,
	car: TrafficSystem.Car,
	other: TrafficSystem.Car,
	to_line: float,
	turn_m: float
) -> bool:
	if other.next_edge < 0 or other.next_edge == car.edge:
		return false
	var profile: TrafficProfile = system.profile
	var touch_m: float = car.half_width + other.half_width
	var within_m: float = (
		system.road_reach(other.next_edge) * 2.0 + LANE_SLACK_M + touch_m + profile.side_clear_m
	)
	if not car.plan_bounds.grow(within_m).intersects(system.road_box(other.next_edge)):
		return false
	var clear_s: float = (maxf(to_line, 0.0) + turn_m + car.half_length * 2.0) / profile.turn_mps
	var length_m: float = system.graph.plan_length_of(other.next_edge)
	# From its join, its own way there not taken off the run: errs long.
	var from_m: float = minf(other.join_m, length_m)
	var to_m: float = minf(
		from_m + other.half_length * 2.0 + maxf(other.speed, profile.turn_mps) * clear_s, length_m
	)
	var way: PackedVector2Array = _lane_points(
		system, other.next_edge, length_m, other.next_along, other.next_lane, from_m, to_m
	)
	return TrafficTurns.plans_cross(
		car.plan,
		car.plan_dirs,
		car.plan_bounds,
		way,
		TrafficTurns.plan_dirs(way),
		TrafficTurns.plan_bounds(way),
		touch_m + profile.side_clear_m,
		touch_m,
		sin(deg_to_rad(profile.straight_deg))
	)


## Reads `car`'s lane from `from_m` to `to_m` into its `lane_way`, in plan points
## at most `WAY_STEP_M` apart: kept while it is asked for the same stretch, as a
## stood car's is by every car at the line, every tick.
static func _lane_way(
	system: TrafficSystem, car: TrafficSystem.Car, from_m: float, to_m: float
) -> void:
	var of: int = hash([car.edge, car.along, car.lane, from_m, to_m])
	if of == car.lane_way_of and not car.lane_way.is_empty():
		return
	var way: PackedVector2Array = _lane_points(
		system, car.edge, car.length_m, car.along, car.lane, from_m, to_m
	)
	car.lane_way = way
	car.lane_way_dirs = TrafficTurns.plan_dirs(way)
	car.lane_way_bounds = TrafficTurns.plan_bounds(way)
	car.lane_way_of = of


## A lane of `edge`, `length_m` long, from `from_m` to `to_m` of its travel, in
## plan points at most `WAY_STEP_M` apart.
static func _lane_points(
	system: TrafficSystem,
	edge: int,
	length_m: float,
	along: bool,
	lane: float,
	from_m: float,
	to_m: float
) -> PackedVector2Array:
	var pieces: int = maxi(ceili((to_m - from_m) / WAY_STEP_M), 1)
	var way: PackedVector2Array = []
	way.resize(pieces + 1)
	for index: int in pieces + 1:
		var at: Vector3 = system.graph.lane_at(
			edge,
			TrafficShared._edge_m(lerpf(from_m, to_m, float(index) / pieces), length_m, along),
			along,
			lane
		)
		way[index] = Vector2(at.x, at.z)
	return way


## Whether `other`, ahead of `car` on its road in another lane, turns beside it
## on a way the two bodies cannot drive abreast: the one behind follows it
## through. Into the same road, on a curve that brings their corners together,
## as two lanes bound for one do (`Q300`).
## Each lane's curve is its own cubic, and through a bend that winds the two
## close (`central`'s e102 into LOWER ALBERT ROAD e145, a bend one way and back
## in 8 m: two cars abreast on a green met for 8 ticks, `Q347`).
## Bound for two roads, only where its way crosses this car's or the two lanes
## leave the road nearer than the bodies are wide (`Q360`): a road that forks
## with both arms straight on keeps each car its lane, and the nearside car
## bound for the offside arm drove through the one beside it (`central`'s
## HARCOURT ROAD e258 into e631 and e851, 46 car-ticks); GARDEN ROAD's e773 is
## two lanes 1.65 m apart at its mouth, and a car turning out of one stood in
## the taxi beside it (10). Two ways that only come close past the mouth are
## left: following through them all stood a ring 35 s on JOHNSTON ROAD.
static func turns_brush(
	system: TrafficSystem, car: TrafficSystem.Car, other: TrafficSystem.Car
) -> bool:
	if (
		car.turning
		or car.next_edge < 0
		or other.next_edge < 0
		or other.edge != car.edge
		or other.along != car.along
		or other.s <= car.s
		or TrafficShared.to_give_way_m(car) > system.profile.give_way_look_m
	):
		return false
	var parting: bool = other.next_edge != car.next_edge or other.next_along != car.next_along
	# One begun on its turn into this car's road is `TrafficFollow._on_path`'s.
	if other.turning and not parting:
		return false
	if (
		TrafficShared.same_lane(car.lane_out, other.lane_out)
		if parting
		else TrafficShared.same_lane(car.next_lane, other.next_lane)
	):
		return false
	var mine: PackedVector2Array = _through(system, car)
	var theirs: PackedVector2Array = _through(system, other)
	if parting:
		return (
			mine[0].distance_to(theirs[0]) < car.half_width + other.half_width
			or _cross(mine, theirs)
		)
	# A body is a box, its axis the stretch either side of its point: a corner
	# reaches the half width times the square root of two from the axis' end.
	var within: float = (car.half_width + other.half_width) * sqrt(2.0)
	# Abreast, and with the one ahead a stretch on: where the bend turns it first.
	for index: int in range(1, mine.size() - 1):
		for ahead: int in range(index, mini(index + 2, theirs.size() - 1)):
			if (
				TrafficTurns.segment_gap(
					mine[index - 1], mine[index + 1], theirs[ahead - 1], theirs[ahead + 1]
				)
				< within
			):
				return true
	return false


## Whether two ways in plan cross.
static func _cross(one: PackedVector2Array, two: PackedVector2Array) -> bool:
	for a: int in one.size() - 1:
		for b: int in two.size() - 1:
			if (
				Geometry2D.segment_intersects_segment(one[a], one[a + 1], two[b], two[b + 1])
				!= null
			):
				return true
	return false


## `car`'s way through its next turn in plan: its curve, then its lane of the
## road it joins for its own length past the join, where a bend in that road
## still turns the one ahead across the one beside it.
static func _through(system: TrafficSystem, car: TrafficSystem.Car) -> PackedVector2Array:
	var of: int = hash([_turn_key(car), car.half_length])
	if of == car.through_of and not car.through.is_empty():
		return car.through
	var curve: PackedVector3Array = TrafficShared._turn_curve(system, car, car.lane_out)
	var next_length: float = system.graph.plan_length_of(car.next_edge)
	var way: PackedVector2Array = []
	way.resize(TrafficTurns.CURVE_SAMPLES + 1 + PAST_JOIN)
	for index: int in TrafficTurns.CURVE_SAMPLES + 1:
		var point: Vector3 = TrafficTurns.curve_point(
			curve, float(index) / TrafficTurns.CURVE_SAMPLES
		)
		way[index] = Vector2(point.x, point.z)
	for index: int in PAST_JOIN:
		var at: Vector3 = system.graph.lane_at(
			car.next_edge,
			TrafficShared._edge_m(
				minf(car.join_m + car.half_length * (index + 1), next_length),
				next_length,
				car.next_along
			),
			car.next_along,
			car.next_lane
		)
		way[TrafficTurns.CURVE_SAMPLES + 1 + index] = Vector2(at.x, at.z)
	car.through = way
	car.through_of = of
	return way


## Where each signalled approach stops short of its line, in travel metres by
## `SignalPlan.key`: an approach bound for a road another stage's approach of its
## junction joins too, whose queue would stand within `apart_m` of that stream's
## turn. It is moved back a metre at a time until a vehicle `length_m` long
## stands clear in every lane, and kept at its line where no place on its road
## does. A waiting car is in the way before any car can give way to it
## (`central`'s e409, its line 4 m short of where COTTON TREE DRIVE's e30
## merges in beside it on the other stage, `Q347`).
static func merge_holds(
	system: TrafficSystem, apart_m: float, length_m: float
) -> Dictionary[int, float]:
	var holds: Dictionary[int, float] = {}
	if system.signals == null:
		return holds
	for junction: SignalPlan.Junction in system.signals.plan.junctions:
		var joins: Array[Array] = []
		for approach: SignalPlan.Approach in junction.approaches:
			joins.append(_joined_from(system, approach.edge, approach.along))
		for index: int in junction.approaches.size():
			var mine: SignalPlan.Approach = junction.approaches[index]
			var turns: Array[PackedVector2Array] = []
			for other_index: int in junction.approaches.size():
				var other: SignalPlan.Approach = junction.approaches[other_index]
				if other_index == index or other.stage == mine.stage:
					continue
				for join: Vector2i in joins[other_index]:
					if joins[index].has(join):
						turns.append_array(_turns_into(system, other, join))
			if turns.is_empty():
				continue
			var length: float = system.graph.plan_length_of(mine.edge)
			var stop: float = mine.stop_m if mine.along else length - mine.stop_m
			var back: float = 0.0
			while stop - back - length_m >= 0.0:
				if _stands_clear(system, mine, stop - back, length_m, turns, apart_m):
					break
				back += 1.0
			if back > 0.0 and stop - back - length_m >= 0.0:
				holds[SignalPlan.key(mine.edge, mine.along)] = stop - back
	return holds


## The roads a way's moves join, through the junction's inside roads: `(edge,
## along)` each.
static func _joined_from(system: TrafficSystem, edge: int, along: bool) -> Array[Vector2i]:
	var joined: Array[Vector2i] = []
	var walk: Array[Vector2i] = [Vector2i(edge, int(along))]
	for _step: int in STUB_STEPS:
		var next: Array[Vector2i] = []
		for way: Vector2i in walk:
			for move: Vector2i in system.router.moves_from(way.x, way.y == 1):
				if system.graph.is_stub(move.x):
					next.append(move)
				elif not joined.has(move):
					joined.append(move)
		walk = next
	return joined


## The turns `approach` drives into `join` in plan, one from each of its lanes
## to each of the joined road's.
static func _turns_into(
	system: TrafficSystem, approach: SignalPlan.Approach, join: Vector2i
) -> Array[PackedVector2Array]:
	var graph: RoadGraph = system.graph
	var length: float = graph.plan_length_of(approach.edge)
	var stop: float = approach.stop_m if approach.along else length - approach.stop_m
	var leave: float = (
		length
		- minf(TrafficPlan._mouth_m(system, approach.edge, approach.along, false), length - stop)
	)
	var next_along: bool = join.y == 1
	var next_length: float = graph.plan_length_of(join.x)
	var join_m: float = TrafficPlan._mouth_m(system, join.x, next_along, true)
	var into: Vector3 = TrafficShared._travel_dir(
		system, approach.edge, leave, length, approach.along
	)
	var out: Vector3 = TrafficShared._travel_dir(system, join.x, join_m, next_length, next_along)
	var turns: Array[PackedVector2Array] = []
	for lane: int in system.lanes_on(approach.edge):
		var from: Vector3 = graph.lane_at(
			approach.edge,
			TrafficShared._edge_m(leave, length, approach.along),
			approach.along,
			float(lane)
		)
		for next_lane: int in system.lanes_on(join.x):
			var to: Vector3 = graph.lane_at(
				join.x,
				TrafficShared._edge_m(join_m, next_length, next_along),
				next_along,
				float(next_lane)
			)
			var curve: PackedVector3Array = TrafficTurns.turn_curve(from, into, to, out)
			var turn: PackedVector2Array = []
			turn.resize(TrafficTurns.CURVE_SAMPLES + 1)
			for index: int in TrafficTurns.CURVE_SAMPLES + 1:
				var point: Vector3 = TrafficTurns.curve_point(
					curve, float(index) / TrafficTurns.CURVE_SAMPLES
				)
				turn[index] = Vector2(point.x, point.z)
			turns.append(turn)
	return turns


## Whether a vehicle `length_m` long with its nose at travel metre `nose_m` of
## `approach` stands `apart_m` clear of every one of `turns`, in each lane.
static func _stands_clear(
	system: TrafficSystem,
	approach: SignalPlan.Approach,
	nose_m: float,
	length_m: float,
	turns: Array[PackedVector2Array],
	apart_m: float
) -> bool:
	var length: float = system.graph.plan_length_of(approach.edge)
	for lane: int in system.lanes_on(approach.edge):
		var ends: PackedVector2Array = []
		for at_m: float in [nose_m, nose_m - length_m]:
			var at: Vector3 = system.graph.lane_at(
				approach.edge,
				TrafficShared._edge_m(at_m, length, approach.along),
				approach.along,
				float(lane)
			)
			ends.append(Vector2(at.x, at.z))
		for turn: PackedVector2Array in turns:
			if TrafficLanes._gap(ends, turn) < apart_m:
				return false
	return true


## The holds as `verify_traffic` prints them: each approach and the metres its
## queue stops short of its line.
static func holds_line(system: TrafficSystem) -> String:
	var names: PackedStringArray = []
	for key: int in system._holds:
		@warning_ignore("integer_division")
		var edge: int = key / 2
		var line: float = system.signals.plan.approach_on(edge, key % 2 == 1).stop_m
		if key % 2 == 0:
			line = system.graph.plan_length_of(edge) - line
		names.append("e%d %.0f m" % [edge, line - system._holds[key]])
	return (
		"  holds: %d signalled approaches stop short of their line at a merge (%s)"
		% [names.size(), ", ".join(names)]
	)
