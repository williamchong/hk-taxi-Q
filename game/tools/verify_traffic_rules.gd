## `verify_traffic.gd`'s checks of the rules a car drives by. Moved here whole so
## each file can be read in one piece (`Q319`). Not a tool: `verify_traffic.gd`
## extends this and is what runs.
extends "res://tools/verify_traffic_staged.gd"

## The signalled junction a region's routed drive is centred on when it is
## resident alone, where the mean of its junctions serves no stop (`Q347`).
const ROUTED_JUNCTION: Dictionary[String, int] = {"central": 62}


## `Q304`: two lanes of a short link, `first` at its line and `second` behind it
## in the lane beside, its tail still in the last junction and its next turn
## across `first`'s. Off a graph: each car's path is written by hand for the tick.
func _check_tail_in() -> void:
	var system: TrafficSystem = TrafficScript.new()
	system.profile = load(TrafficProfile.PATH) as TrafficProfile
	var first := TrafficSystem.Car.new()
	var second := TrafficSystem.Car.new()
	second.id = 1
	system.cars.assign([first, second])
	for car: TrafficSystem.Car in system.cars:
		car.live = true
		car.edge = 5
		car.leave_m = 20.0
		car.half_length = 2.2
		car.half_width = 0.9
		car.path_tick = system._tick
	first.next_edge = 6
	first.s = 17.5
	first.pose.origin = Vector3(0, 0, -17.5)
	_write_path(first, [Vector3(0, 0, -20), Vector3(0, 0, -40)])
	second.next_edge = 7
	second.lane = 1.0
	second.s = 7.0
	second.joined_until_m = 8.0
	second.pose.origin = Vector3(3, 0, -7)
	second.held = TrafficSystem.Held.CAR
	var tail: Array[Vector3] = [Vector3(3, 0, 10), Vector3(3, 0, -10)]
	var turn: Array[Vector3] = [Vector3(3, 0, -20), Vector3(-10, 0, -30)]
	_write_path(second, tail + turn)
	_expect(
		is_inf(system._give_way_gap(first)),
		"rules",
		"a car held with its tail in the last junction is not given way to for its next turn"
	)
	second.speed = 12.0
	second.s = 14.0
	second.joined_until_m = 15.0
	var past_stopping: bool = is_finite(system._give_way_gap(first))
	var across: Array[Vector3] = [Vector3(-10, 0, -30), Vector3(10, 0, -30)]
	second.speed = 0.0
	second.s = 7.0
	second.joined_until_m = 8.0
	_write_path(second, across + turn)
	_expect(
		past_stopping and is_finite(system._give_way_gap(first)),
		"rules",
		"it is past stopping for that turn, and for its tail across the car's own"
	)
	second.waits_on = first.id
	_expect(
		is_inf(system._give_way_gap(first)), "rules", "a car stood for this one is not given way to"
	)
	system.free()


## `_age_rings` on cars staged by hand: a queue behind a ring of two is not on it,
## the ring ages while it stands, and a car of it moving breaks it.
func _check_rings() -> void:
	var system: TrafficSystem = TrafficScript.new()
	for id: int in 4:
		var car := TrafficSystem.Car.new()
		car.id = id
		car.live = true
		car.waits_on = [1, 2, 1, 0][id]
		# A red on one of them hides nothing (`Q304`'s ring stood through it).
		car.held = TrafficSystem.Held.LIGHT if id == 2 else TrafficSystem.Held.GIVE_WAY
		system.cars.append(car)
	var rings: Dictionary[PackedInt32Array, int] = {}
	_age_rings(system, rings)
	_age_rings(system, rings)
	_expect(
		rings.size() == 1 and rings.get(PackedInt32Array([1, 2]), 0) == 2,
		"rules",
		"two cars waiting on each other are a ring, aged by the tick, and their queue is not"
	)
	system.cars[2].speed = 1.0
	_age_rings(system, rings)
	_expect(rings.is_empty(), "rules", "a ring one car drives out of is gone")
	system.cars[2].speed = 0.0
	system.cars[2].waits_on = -1
	_age_rings(system, rings)
	_expect(rings.is_empty(), "rules", "a queue behind a car waiting on none is no ring")
	system.free()


## `points` in pairs, a straight curve each, into `car`'s path as
## `TrafficGiveWay._turn_path` lays it out: a curve's samples and a point past its end.
static func _write_path(car: TrafficSystem.Car, points: Array[Vector3]) -> void:
	car.path.clear()
	for start: int in range(0, points.size(), 2):
		for index: int in TrafficTurns.CURVE_SAMPLES + 2:
			car.path.append(
				points[start].lerp(
					points[start + 1], float(index) / (TrafficTurns.CURVE_SAMPLES + 1)
				)
			)
	car.plan_bounds = TrafficTurns.write_plan(car.path, car.plan, car.plan_dirs)


## The static rules, off a scene: the amber judgement, the stopping speed and
## the turn's control point.
func _check_rules() -> void:
	# The horn's two bars, each from both sides.
	_expect(TrafficHorns.wants_horn(10.0, 7.0, 0.0, 3.0, 2.0), "rules", "cut up at the bar")
	_expect(not TrafficHorns.wants_horn(10.0, 7.5, 0.0, 3.0, 2.0), "rules", "just under it, not")
	_expect(TrafficHorns.wants_horn(0.0, 0.0, 2.0, 3.0, 2.0), "rules", "stood the wait")
	_expect(not TrafficHorns.wants_horn(0.0, 0.0, 1.9, 3.0, 2.0), "rules", "just short of it, not")
	_check_horn_patterns()
	var red := SignalController.Light.RED
	var amber := SignalController.Light.AMBER
	_expect(TrafficScript.must_stop(red, 100.0, 0.0, 3.0), "rules", "red stops a car")
	_expect(
		TrafficScript.must_stop(SignalController.Light.RED_AMBER, 100.0, 0.0, 3.0),
		"rules",
		"red-and-amber stops a car"
	)
	_expect(
		not TrafficScript.must_stop(SignalController.Light.GREEN, 1.0, 10.0, 3.0),
		"rules",
		"green does not"
	)
	# 10 m/s at 3 m/s² needs 16.7 m.
	_expect(TrafficScript.must_stop(amber, 20.0, 10.0, 3.0), "rules", "amber stops one that can")
	_expect(
		not TrafficScript.must_stop(amber, 10.0, 10.0, 3.0),
		"rules",
		"amber lets one that cannot go"
	)
	_expect(
		is_equal_approx(TrafficScript.stopping_speed(16.0 + 2.0 / 3.0, 3.0), 10.0),
		"rules",
		"the stopping speed inverts the stopping distance"
	)
	# `Q298`: a 5.8 m lane with a bay's reach over its centre, to 0.1 of a
	# lane past it; the kerb is at -0.5 and the car is 0.15 of a lane half wide.
	var bay: Array[Vector2] = [Vector2(-0.6, 0.1)]
	var beside: float = TrafficScript._clear_position(bay, 5.8, -0.35, 0.35, 0.0)
	_expect(
		beside > 0.1 and beside < 0.11,
		"rules",
		"a join lands beside the row, a centimetre past its reach (%.3f)" % beside
	)
	_expect(
		TrafficScript._clear_position(bay, 5.8, -0.35, 0.05, 0.0) < 0.0,
		"rules",
		"and nowhere when the room is past its own way"
	)
	var rows: Array[Vector2] = [Vector2(-0.6, 0.1), Vector2(0.9, 1.6)]
	_expect(
		is_equal_approx(
			TrafficScript._clear_position(rows, 5.8, -0.35, 1.35, 1.0), 0.9 - 0.01 / 5.8
		),
		"rules",
		"between two rows, the side nearer the lane wanted"
	)
	_expect(
		is_equal_approx(TrafficScript._clear_position([], 5.8, -0.35, 0.35, 0.0), -0.35),
		"rules",
		"with nothing parked, the kerb-side bound, nearest of the two"
	)
	# `Q300`: two lanes of one road into one lane of the next. The car behind
	# follows the one ahead in the other lane, and waits at the mouth for it
	# once it turns; in lanes that stay two, it does neither.
	var behind := TrafficSystem.Car.new()
	var ahead := TrafficSystem.Car.new()
	for merger: TrafficSystem.Car in [behind, ahead]:
		merger.edge = 3
		merger.next_edge = 4
	ahead.s = 10.0
	ahead.lane = 1.0
	ahead.lane_out = 1.0
	_expect(
		TrafficScript._on_path(behind, ahead) and not TrafficScript._on_path(ahead, behind),
		"rules",
		"two lanes bound for one file up, the car behind following"
	)
	ahead.turning = true
	_expect(
		TrafficScript._merging(behind, ahead) and not TrafficScript._on_path(behind, ahead),
		"rules",
		"and the one behind waits at the mouth once the other turns"
	)
	ahead.next_lane = 1.0
	var kept_apart: bool = not TrafficScript._merging(behind, ahead)
	ahead.turning = false
	_expect(
		kept_apart and not TrafficScript._on_path(behind, ahead),
		"rules",
		"bound for two lanes they pass abreast"
	)
	# `Q303`: a car in its turn onto another's road behind it follows it, and is
	# never given way to; one joining ahead of it, or the other way, still is.
	var led := TrafficSystem.Car.new()
	var joiner := TrafficSystem.Car.new()
	led.edge = 5
	led.s = 20.0
	joiner.turning = true
	joiner.next_edge = 5
	joiner.join_m = 10.0
	var follows: bool = TrafficScript._joins_behind(led, joiner)
	joiner.join_m = 30.0
	var joins_ahead: bool = TrafficScript._joins_behind(led, joiner)
	joiner.join_m = 10.0
	joiner.next_lane = 1.0
	var beside_it: bool = TrafficScript._joins_behind(led, joiner)
	joiner.next_lane = 0.0
	joiner.next_along = not led.along
	_expect(
		(
			follows
			and not joins_ahead
			and not beside_it
			and not TrafficScript._joins_behind(led, joiner)
		),
		"rules",
		"a car turning in behind another in its lane, its way, is not given way to"
	)
	_check_tail_in()
	_check_rings()
	# A left turn: in heading north (-z) at the origin, out heading west (-x)
	# from (-6, 0, -6); the lines meet at (0, 0, -6), and the cubic is the
	# quadratic bent there.
	var corner: PackedVector3Array = TrafficTurns.turn_curve(
		Vector3.ZERO, Vector3(0, 0, -1), Vector3(-6, 0, -6), Vector3(-1, 0, 0)
	)
	_expect(
		(
			corner[1].is_equal_approx(Vector3(0, 0, -4))
			and corner[2].is_equal_approx(Vector3(-2, 0, -6))
		),
		"rules",
		"a turn bends at the lanes' corner"
	)
	var straight: PackedVector3Array = TrafficTurns.turn_curve(
		Vector3.ZERO, Vector3(0, 0, -1), Vector3(0, 0, -10), Vector3(0, 0, -1)
	)
	_expect(
		TrafficTurns.curve_point(straight, 0.5).is_equal_approx(Vector3(0, 0, -5)),
		"rules",
		"straight on runs the chord"
	)
	# Hysan Avenue's (`Q289`): the road out runs on at 30° from a point just behind
	# the way in's mouth, so the lines meet behind it, not ahead (2 m back: on
	# Hysan they met at the mouth, a boundary rounding could tip either way). The
	# curve still leaves along its road and arrives along the next: no snap.
	var out: Vector3 = Vector3(-0.5, 0, -sqrt(3.0) / 2.0)
	var kink: PackedVector3Array = TrafficTurns.turn_curve(
		Vector3.ZERO, Vector3(0, 0, -1), Vector3(0, 0, 2) + out * 20.0, out
	)
	_expect(
		(
			(kink[1] - kink[0]).normalized().is_equal_approx(Vector3(0, 0, -1))
			and (kink[3] - kink[2]).normalized().is_equal_approx(out)
		),
		"rules",
		"a turn whose roads do not meet ahead leaves along one and arrives along the other"
	)
	# The give-way's order: straight on, then left, then right, then the fleet.
	_expect(
		(
			TrafficScript.goes_first(0, 5, 1, 1)
			and TrafficScript.goes_first(1, 5, -1, 1)
			and TrafficScript.goes_first(-1, 2, -1, 3)
			and not TrafficScript.goes_first(-1, 3, -1, 2)
		),
		"rules",
		"straight on gives way to nobody turning, a left before a right, then the earlier car"
	)
	# Its path test: an X crosses; two ways a lane apart, head to head, do not;
	# the same two nearer than their width do.
	var east := PackedVector3Array([Vector3(0, 0, 0), Vector3(5, 0, 0), Vector3(10, 0, 0)])
	var cross := PackedVector3Array([Vector3(5, 0, -5), Vector3(5, 0, 5)])
	var lane_over := PackedVector3Array([Vector3(10, 0, 3), Vector3(0, 0, 3)])
	var too_near := PackedVector3Array([Vector3(10, 0, 1.5), Vector3(0, 0, 1.5)])
	_expect(
		(
			TrafficTurns.paths_cross(east, cross, 2.3, 2.0, 0.5)
			and not TrafficTurns.paths_cross(east, lane_over, 2.3, 2.0, 0.5)
			and TrafficTurns.paths_cross(east, too_near, 2.3, 2.0, 0.5)
		),
		"rules",
		"turns that cross meet, a lane apart head to head do not, nearer than a car's width do"
	)
	var north := Vector3(0, 0, -1)
	_expect(
		(
			TrafficScript.turn_side(north, Vector3(-1, 0, 0), 30.0) == 1
			and TrafficScript.turn_side(north, Vector3(1, 0, 0), 30.0) == -1
			and TrafficScript.turn_side(north, Vector3(0.2, 0, -1).normalized(), 30.0) == 0
			# Turned back at -179°: the side is where the road out lies.
			and TrafficScript.turn_side(north, Vector3(-0.02, 0, 1), 30.0, Vector3(1, 0, 0)) == -1
			and TrafficScript.turn_side(north, Vector3(0.02, 0, 1), 30.0, Vector3(-1, 0, 0)) == 1
		),
		"rules",
		(
			"north to west is a left turn, to east a right, a 11° bend straight on,"
			+ " and a turn back is to the side the road out lies"
		)
	)


## `centre`, or the junction `ROUTED_JUNCTION` names where `resident` is one region.
func _routed_centre(plan: SignalPlan, centre: Vector3, resident: PackedStringArray) -> Vector3:
	if resident.size() != 1 or not ROUTED_JUNCTION.has(resident[0]):
		return centre
	for junction: SignalPlan.Junction in plan.junctions:
		if junction.region == resident[0] and junction.id == ROUTED_JUNCTION[resident[0]]:
			return junction.position
	return centre


## Two-way roads with one lane each way that traffic drives both ways: where a
## car can only pass a parked vehicle over the centre line.
static func _back_streets(system: TrafficSystem) -> Array[int]:
	var found: Array[int] = []
	for edge: int in system.graph.edge_ids():
		if system.graph.is_one_way(edge) or system.graph.lanes_each_way(edge) != 1:
			continue
		if system.router.admits_way(edge, true) and system.router.admits_way(edge, false):
			found.append(edge)
	return found


## Two cars staged on a back street before the drive: one behind a parked
## vehicle in its only lane, one coming the other way. While the second is in
## reach and out where the first would pass, the first keeps its lane; with the
## second in its own lane and room between them it passes abreast (`Q301`);
## gone, it makes for the centre line; and once the first is out over it, the
## second stops for it.
func _check_give_way(system: TrafficSystem) -> void:
	var passer: TrafficSystem.Car = system.cars[0]
	var coming: TrafficSystem.Car = system.cars[1]
	var staged: bool = false
	for edge: int in _back_streets(system):
		if staged:
			break
		for parked: TrafficSystem.Parked in system.parked_on(edge):
			var length_m: float = system.graph.plan_length_of(edge)
			var span: Vector2 = parked.span(true, length_m)
			if not parked.standing() or span.x < 15.0 or span.y > length_m - 40.0:
				continue
			_stage(system, passer, edge, true, span.x - passer.half_length - 3.0)
			coming.live = false
			var out: float = system._lane_goal(passer)
			if out <= 0.0:
				continue
			_stage(system, coming, edge, false, length_m - span.y - 10.0)
			if system._lane_goal(passer) <= 0.0:
				continue
			staged = true
			# Out where the passer would be, counted from the coming car's own kerb.
			var met: float = float(system.graph.lane_positions(edge) - 1) - out
			coming.lane = met
			coming.lane_out = met
			_expect(
				system._lane_goal(passer) == 0.0,
				"give way",
				"a car behind a parked vehicle on edge %d keeps its lane while one comes" % edge
			)
			coming.lane = 0.0
			coming.lane_out = 0.0
			_expect(
				system._lane_goal(passer) > 0.0,
				"give way",
				"and passes abreast of one that keeps its own lane and leaves it room"
			)
			passer.lane = system._lane_goal(passer)
			passer.over_centre = true
			coming.live = false
			_expect(
				system._lane_goal(passer) > 0.0,
				"give way",
				"and makes for the centre line once the way is clear"
			)
			coming.live = true
			_expect(
				system._gap_ahead(coming) < INF,
				"give way",
				"and the car coming stops for it once it is out"
			)
			_check_turn_in(system, passer, coming, met)
			break
	_expect(staged, "give way", "a back street with a parked vehicle to stage it on")
	passer.live = false
	coming.live = false


## `Q305`: `coming`, now on another road, is to turn in on `passer`, which is out
## over the centre line; in lane `met` it has no room to pass, in its own it has.
func _check_turn_in(
	system: TrafficSystem, passer: TrafficSystem.Car, coming: TrafficSystem.Car, met: float
) -> void:
	coming.next_edge = passer.edge
	coming.next_along = not passer.along
	coming.join_m = coming.s
	coming.edge = passer.next_edge
	coming.leave_m = coming.s + 30.0
	coming.speed = 0.0
	coming.next_lane = met
	_expect(
		system._met_past_join(coming) == passer,
		"give way",
		"a car waits to turn in on one out over the centre line it has no room to pass"
	)
	coming.next_lane = 0.0
	_expect(system._met_past_join(coming) == null, "give way", "and not where it has the room")
	passer.over_centre = false
	passer.lane = 0.0
	coming.next_lane = met
	_expect(
		system._lane_goal(passer) > 0.0,
		"give way",
		"a car goes out before one that can still stop short of turning in"
	)
	coming.s = coming.leave_m - coming.half_length - 1.0
	coming.speed = 10.0
	_expect(
		system._lane_goal(passer) == 0.0, "give way", "and not before one that is too near to stop"
	)


## A honk's pattern (`P3-79`): every draw inside its reason's ranges, a cross
## car's longer than a calm one's, and the same seed the same pattern.
func _check_horn_patterns() -> void:
	var table := load(TrafficProfile.PATH) as TrafficProfile
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	for reason: String in TrafficHorns.HORN_REASONS:
		var count: Vector2i = table.horn_count[reason]
		var press: Vector2 = table.horn_press_s[reason]
		var gap: Vector2 = table.horn_gap_s[reason]
		var inside: bool = true
		var held: Array[float] = [0.0, 0.0]
		var pressed: Array[int] = [0, 0]
		for temper_at: int in 2:
			var temper: float = 0.0 if temper_at == 0 else table.horn_temper_max
			for _draw: int in 200:
				var pattern: PackedFloat32Array = TrafficHorns.horn_pattern(
					table, reason, temper, rng
				)
				var presses: int = ceili(pattern.size() / 2.0)
				inside = inside and pattern.size() % 2 == 1
				inside = inside and presses >= count.x and presses <= count.y
				for at: int in pattern.size():
					var span: Vector2 = press if at % 2 == 0 else gap
					inside = (
						inside and pattern[at] >= span.x - 1e-4 and pattern[at] <= span.y + 1e-4
					)
					if at % 2 == 0:
						held[temper_at] += pattern[at]
						pressed[temper_at] += 1
		_expect(inside, "horn", "every %s pattern stays inside its ranges" % reason)
		_expect(
			held[1] / pressed[1] > held[0] / pressed[0],
			"horn",
			"a cross car leans on each press longer (%s)" % reason
		)
		_expect(pressed[1] >= pressed[0], "horn", "and presses no fewer times (%s)" % reason)
	var one := RandomNumberGenerator.new()
	var two := RandomNumberGenerator.new()
	one.seed = 9
	two.seed = 9
	_expect(
		(
			TrafficHorns.horn_pattern(table, "hit", 0.3, one)
			== TrafficHorns.horn_pattern(table, "hit", 0.3, two)
		),
		"horn",
		"the same seed draws the same pattern"
	)


## The rings standing this tick into `rings`, each by its cars' ids from the least,
## with the ticks it has stood unbroken. A car waits on one other, so a ring is
## walked to from any car held by it; one stood behind a ring is not on it. A jam
## that lasts ends in a ring or at something that is no car.
static func _age_rings(system: TrafficSystem, rings: Dictionary[PackedInt32Array, int]) -> void:
	var now: Dictionary[PackedInt32Array, int] = {}
	# By id, the walk that first came to it: a car is walked through once a tick.
	var walked: Dictionary[int, int] = {}
	for start: TrafficSystem.Car in system.cars:
		var chain: PackedInt32Array = []
		var at: TrafficSystem.Car = start
		while _stands_waiting(at) and not walked.has(at.id):
			walked[at.id] = start.id
			chain.append(at.id)
			at = system.cars[at.waits_on]
		if not _stands_waiting(at) or walked[at.id] != start.id:
			continue
		var ring: PackedInt32Array = chain.slice(chain.find(at.id))
		ring.sort()
		now[ring] = rings.get(ring, 0) + 1
	rings.assign(now)


static func _stands_waiting(car: TrafficSystem.Car) -> bool:
	return (
		car.live and not car.knocked and car.waits_on >= 0 and car.speed < TrafficSystem.STOPPED_MPS
	)
