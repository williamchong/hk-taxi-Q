## The traffic (`P3-3c`, `Q173`), headless: the fleet driven for `RUN_S` with
## no player, the ring centred on the signalled junctions, every tick checked —
## three seeds there, then the first again centred on the back streets, where
## the parked vehicles stand in a road's only lane.
##
## - 🔴 **No car crosses its stop point on red or red-and-amber.** The front
##   bumper's travel past the stop is watched tick by tick; a crossing while
##   the light shows either fails by name. Amber may be crossed: a car that
##   could not stop goes through.
## - 🔴 **Every move is a legal arc**: each change of edge is one of
##   `RoadRouter.moves_from` from the edge left, and every way driven is one the
##   legal profile admits. A turn that crossed a road inside the junction
##   (`RoadGraph.is_stub`) is that chain of arcs, each legal.
## - 🔴 **The graph alone agrees** (`P4-4`): every way driven and every arc in
##   that chain is read again off `RoadGraph` with no router — a one-way its
##   signed way, the node shared, no U-turn, no published turn ban — so a rule
##   `RoadRouter` dropped cannot pass because the check asked the router too.
##   The `levels:` line says how much of it was off grade; round the signals
##   some car must drive a ramp between levels where the router routes a deck.
## - 🔴 **No car drives along a road inside a junction**: a stub is crossed in
##   the turn's curve, never stood on (the user's drive, 2026-10-29).
## - **No car runs into the one ahead in its own lane**: two cars on one edge,
##   one way, in one lane (`TrafficSystem.same_lane`), off the turn, never
##   stand closer than their half-lengths.
## - 🔴 **No car stands inside a parked vehicle** (`P3-3f`, the user's drive
##   2026-10-29: cars drove through them). Each region's `ParkedLayer` is
##   resident at its clock's first hour, and every live car's plan box is
##   tested against every standing vehicle on its road and the road it joins.
##   Some car must have moved out to pass one.
##   The `parked:` table is what the roster puts in the lanes, by source.
## - **No two cars meet head on**: a car edging out over the centre line round a
##   parked vehicle waits for the way to clear or for room to pass abreast
##   (`Q301`), and one coming stops for it, so
##   two cars on one road, opposite ways, off the turn, never overlap in plan.
##   The free drive need not meet that case (Wan Chai's alone never does), so
##   `give way:` stages it: two cars on a back street, the rule held each way.
## - 🔴 **A car winks before every turn and never straight on** (`P3-3f`): at
##   the last tick of a car's straight run its lamp bits carry the turn's side
##   and not the other, and a straight-on move carries neither as it starts;
##   as a turn joins its road the car still winks its side (`wink_hold_m`).
## - 🔴 **A car gives way at its line** (`Q173`, the user's drive 2026-11-04: cars
##   drove through each other at junctions without lights): some car is held
##   by it, and no two cars meet in a signalled junction. The `crossing:` lines
##   count two cars in one another with one at least in its turn, by whether
##   either turns off a signalled approach; the unsignalled line is printed,
##   not gated — seed 4 meets one pair where two roads cross with no node.
## - 🔴 **A knocked car slides, stands and drives on** (`Q180`), staged by hand
##   on a two-lane one-way road with nothing parked: every moving kind carries a
##   mass; a car pushed square across its lane slides into the next one, on its
##   hazards, as far as the road tyre's grip at the pace's gravity takes it
##   (`v² / 2 μ g`), without turning, and settles; a car coming in that lane stops
##   for it there — where its own lane says it is in the other — and never runs
##   into it; then the knocked car rejoins its nearside lane on its road, a way it
##   may drive. One pushed off its middle turns; one turned round stands.
## - 🔴 **A taxi wears the licence its spawn region draws** (`Q183`): each region's
##   `taxi_licences` is printed, every mesh it names is in the library, and a
##   staged fleet of taxis on a mix of red and green in the frame and blue in its
##   neighbour wears, at every spawn, a licence its spawn road's region names, in
##   that licence's slot, with the green and the lit roof signs near their
##   shares, and the lit ones writing the roof sign's bit.
## - 🔴 **The traffic follows the census's hours** (`Q186`): each checked hour
##   runs its share of `cars` and draws each kind near its weight; driven at
##   20:00 and then 04:00, no car is placed into a full fleet, the fleet thins,
##   and a respawn drawn as another kind stands in that kind's slot at its size.
##   The seeds drive at `PEAK_HOUR`, the whole fleet.
## - 🔴 **A bus keeps to its route and stands at its stops** (`P3-78`, `Q182`):
##   the three seeds above drive the wandering fleet alone, as they were measured;
##   a fourth drive adds the routed fleet at 08:00, holds every check above but the
##   signalled meeting — printed, since seeds 1, 2 and 8 of the wandering fleet
##   alone already meet at two merges (e114 / e216 into e333, e618's fork) — and
##   holds that a routed vehicle's planned move is always its stop's search's,
##   that it stands still and at its stop's pole while it dwells, that some
##   stop was served, and that a routed minibus wears green and a wandering one red.
##   A dwelling vehicle shows its brake lamps and its left indicator alone, and
##   one pulling away from its stop its right — a bus driver's signals — and a
##   minibus or taxi at a kerbside stop the same; some kerbside stop was stood at.
## - No car runs over its cruise.
## - `RoadGraph.lane_at` puts a car where `Hit.lane_centre` would, both ways,
##   at the middle of every edge the query resolves to itself.
## - **Something happened**: cars spawned and moved, and at least one was held
##   by a light and one by a car — a run in which nothing ever stopped would
##   pass every check above.
##
##     godot --headless --path game --script res://tools/verify_traffic.gd
##
## `-- --part=<part>` runs one of `PARTS` alone, so `check.sh` can run them side
## by side: the whole tool was ~240 s a region, 80% of a `check.sh` run. Every
## part builds its own fleets from its own seed, so a part's lines are the whole
## run's, bar the `parked:` roster line each part repeats. No `--part=` runs all.
extends "res://tools/verify_tool.gd"

const TrafficScript = preload("res://scripts/traffic/traffic_system.gd")
const PlanScript = preload("res://scripts/traffic/signal_plan.gd")
const FareSystemScript = preload("res://scripts/fares/fare_system.gd")
const ParkedLayerScript = preload("res://scripts/city/parked_layer.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const CommandLine = preload("res://scripts/core/cmdline.gd")

const TICK_S: float = 1.0 / 60.0
const RUN_S: float = 90.0
const SPEED_SLACK_MPS: float = 1e-3
## Three fleets, each its own rolls. 4 is the seed that found the car creeping
## over the line at amber behind a slow leader (2026-10-29); 7 and 23 two more.
const SEEDS: Array[int] = [7, 4, 23]
## A car this far into a parked vehicle's box is inside it. Not zero: a car's
## heading snaps at a polyline vertex, and on one right-angle corner at a
## junction mouth (Wan Chai's edge 904, Causeway Bay's 110: one road) its box
## swings 0.086 / 0.13 m into a parked car's that the lanes say it clears
## (2026-10-30) — a box that is itself the mesh's bound, not its shape.
const INSIDE_M: float = 0.15
## How long the drive runs on for a car to stage the horn on.
const HORN_SEARCH_S: float = 30.0
## The knock (`Q180`): the road at least this long, the car this far down it and the
## one coming this far behind, and how long it has to slide, stand and drive on.
const KNOCK_ROAD_M: float = 100.0
const KNOCK_AT_M: float = 40.0
const KNOCK_BEHIND_M: float = 25.0
const KNOCK_CLOSE_M: float = 12.0
const KNOCK_AGAIN_MPS: float = 4.0
const KNOCK_RUN_S: float = 40.0
## The hour the routed fleet is driven at: the morning peak, TD's busiest.
const ROUTED_HOUR: float = 8.0
## How many `RUN_S` the routed drive runs.
const ROUTED_RUNS: float = 3.0
## The routed drive's `pinch:` lines name each car stood this long behind
## parking at its end (`Q295`).
const PINCH_STOOD_S: float = 30.0
## The hour the wandering seeds are driven at (`Q186`, `Q198`): the busiest, the
## evening rush, at which the whole of `cars` is out — the fleet the seeds were
## measured on.
const PEAK_HOUR: float = 18.0
## The lane looks' staging (`_check_lane_looks`): the bumper gap a part-lane car
## stands at and its lane position, the room past `gap_m` the lane changer is
## given, and one tick's step across.
const LOOK_GAP_M: float = 0.3
const LOOK_PART_LANE: float = 0.7
const LOOK_ROOM_M: float = 3.0
const LOOK_STEP: float = 0.02
## The steer's staging (`_check_steer`): where the car starts across, one tick's
## travel, and how near its path's angle its drawn turn must come.
const STEER_FROM_M: float = 10.0
const STEER_STEP_M: float = 0.25
const STEER_WITHIN_DEG: float = 0.5
## The camera's height over the fleet's centre, in the camera's checks (`Q214`)
## and the thinned drive (`Q219`).
const VIEW_EYE_M: float = 3.0
## The hours the fleet and the mix are checked at (`Q186`): the shift's opening,
## midday, the evening rush, the night's taxis, and a small hour, where few run.
const CHECK_HOURS: Array[int] = [7, 12, 18, 20, 4]
## How far a kind's share over `KIND_DRAWS` draws may sit from its weight.
const KIND_DRAWS: int = 4000
const KIND_SLACK: float = 0.03
## Where the hours drive moves its ring at the switch: past `retire_m` and the
## spawn ring both, so every evening car retires.
const FAR_M: float = 600.0
## The kind whose colour is its licence (`Q167`): green on a route, red off one.
const MINIBUS: String = "minibus"
## A dwelling vehicle's front this much past `dwell_reach_m` from its pole is not
## at its stop: a tick's travel at the turning pace.
const DWELL_SLACK_M: float = 0.15
## The slices `--part=` picks: each seeded drive by its index in `_run`'s loop,
## the census's hours, and the other staged checks. Longest first, measured in
## Wan Chai (s): drive4 58, hours 49, drive3 30, drive2 25, drive0 25, drive1 24,
## drive5 18, checks 11 — `check.sh` feeds its pool in this order.
const PARTS: Array[String] = [
	"drive4", "hours", "drive3", "drive2", "drive0", "drive1", "drive5", "checks"
]
const PART_ARG: String = "--part="
## `-- --routed-seed=<n>` drives the routed fleet on another seed than the
## third: a measurement over seeds (`Q295`, `Q296`), never `check.sh`'s run.
const ROUTED_SEED_ARG: String = "--routed-seed="
## The holds a car waits its turn in, as `_tally_junctions` reads them.
const WAITS: Array[TrafficSystem.Held] = [
	TrafficSystem.Held.LIGHT, TrafficSystem.Held.CAR, TrafficSystem.Held.GIVE_WAY
]

## Mid-road meetings a drive may have (`_count_crossings`). Two carriageways drawn
## over each other gave 14 of Wan Chai's 18 routed seeds more, up to 15 (`Q306`);
## 2 is the most since, long vehicles straightening out of a turn.
const MID_ROAD_MEETINGS: int = 3

## A ring of stood cars, each waiting on the next (`Car.waits_on`), as old as this
## is a jam nothing on it can end.
const RING_S: float = 20.0

## The camera the last drive runs under (`Q219`), or null.
var _camera: Camera3D = null


func _init() -> void:
	_run.call_deferred()
	_start_watchdog.call_deferred("verify_traffic", 900.0)


func _run() -> void:
	var part: String = CommandLine.value(PART_ARG)
	if part != "" and not PARTS.has(part):
		_fail("part", "%s%s is none of %s" % [PART_ARG, part, ", ".join(PARTS)])
		_finish("verify_traffic")
		return
	# A seed added to `SEEDS` adds a drive that no part would run under check.sh.
	if PARTS.size() != 2 + SEEDS.size() + 3:
		_fail("part", "PARTS names %d slices for %d drives" % [PARTS.size(), SEEDS.size() + 3])
	var checks: bool = part == "" or part == "checks"
	if checks:
		_check_rules()
	var table := load(TrafficProfile.PATH) as TrafficProfile
	_expect(table != null, "table", "%s loads" % TrafficProfile.PATH)
	if table == null:
		_finish("verify_traffic")
		return
	var graph: RoadGraph = RoadGraph.shared()
	if graph.is_empty():
		print("  no road graph resident; nothing to drive")
		_finish("verify_traffic")
		return
	if checks:
		_check_lane(graph)
		_check_arcs(graph)
	var layers: Array[Node] = _stand_parked(graph)
	if checks:
		_check_knock(graph, table, layers)
		_check_licences(graph, table)
	if part == "" or part == "hours":
		_check_hours(graph, table)
	if checks:
		_check_spawn_pick(graph, table)
		_check_view(graph, table)
		_check_cull(graph, table)
	# The three fleets round the signals, then the first again on the back
	# streets, where a car can only pass a parked one over the centre line.
	# Last, the first fleet again under a camera (`Q219`): the cars far from it
	# and out of its view read their rules every `thin_every`th tick, and are
	# held to every gate the others are.
	for run: int in SEEDS.size() + 3:
		if part != "" and part != "drive%d" % run:
			continue
		var viewed: bool = run == SEEDS.size() + 2
		var back_street: bool = run == SEEDS.size()
		var routed: bool = run == SEEDS.size() + 1
		var seed: int = SEEDS[run % SEEDS.size()]
		if viewed:
			seed = SEEDS[0]
		elif routed:
			# The third: a kerbside stop is a rare thing, and the second fleet
			# pulled up at none in Wan Chai once the spawn was weighted (`Q219`).
			seed = SEEDS[2]
			var asked: String = CommandLine.value(ROUTED_SEED_ARG)
			if asked.is_valid_int():
				seed = int(asked)
		var system: TrafficSystem = TrafficScript.new()
		if routed:
			system.hour_override = ROUTED_HOUR
		else:
			system.hour_override = PEAK_HOUR
			# The wandering fleet alone, what the seeds were measured on: an empty
			# set, since `setup` reads the resident routes only into a null one.
			system.bus_routes = BusRoutes.new()
		if not system.setup(graph, table, seed):
			_fail("setup", "the shipped table and city carry no traffic")
			system.free()
			break
		root.add_child(system)
		if system.signals == null or system.signals.plan.is_empty():
			_fail("setup", "no signal plan resident; the stop check would read nothing")
			system.queue_free()
			break
		if routed and system.bus_routes.is_empty():
			print("  no bus route resident; the routed fleet is not driven")
			system.queue_free()
			break
		print(
			(
				"  seed %d%s:"
				% [
					seed,
					(
						" on the back streets"
						if back_street
						else (
							" with the routed fleet at %02d:00" % ROUTED_HOUR
							if routed
							else (" under a camera, the far cars thinned" if viewed else "")
						)
					)
				]
			)
		)
		system.read_parked(layers)
		if run == 0:
			_print_parked(system)
		system.centre = (
			_back_street_centre(system) if back_street else _signal_centre(system.signals.plan)
		)
		if back_street:
			_check_give_way(system)
		if viewed:
			_camera = Camera3D.new()
			root.add_child(_camera)
			var eye: Vector3 = system.centre + Vector3.UP * VIEW_EYE_M
			_camera.look_at_from_position(eye, eye + Vector3.RIGHT)
			_camera.make_current()
		_drive(system, not back_street, routed)
		if viewed:
			var driven: int = roundi(RUN_S / TICK_S) * system.cars.size()
			_expect(
				table.thin_every > 1 and system.thinned * 4 > driven,
				"thin",
				"the far cars drove on a kept answer (%d car-ticks)" % system.thinned
			)
			print(
				(
					"  thin: %d of at most %d car-ticks on a kept answer, every %d ticks past %.0f m"
					% [system.thinned, driven, table.thin_every, table.thin_beyond_m]
				)
			)
		else:
			_expect(system.thinned == 0, "thin", "with no camera every car reads every rule")
		system.queue_free()
	_finish("verify_traffic")


## A car knocked by hand (`Q180`) on a long two-lane one-way road with nothing
## parked on it: across into the offside lane, then three more knocks. Two cars:
## the one knocked and one coming in the offside lane.
func _check_knock(graph: RoadGraph, table: TrafficProfile, layers: Array[Node]) -> void:
	var system: TrafficSystem = TrafficScript.new()
	if not system.setup(graph, table, SEEDS[0]):
		_fail("knock", "the shipped table and city carry no traffic")
		system.free()
		return
	root.add_child(system)
	system.read_parked(layers)
	var masses: Dictionary[String, float] = (load(ParkedProfile.PATH) as ParkedProfile).masses_kg
	for kind: String in table.kinds:
		_expect(masses.get(kind, 0.0) > 0.0, "knock", "%s carries a kerb mass" % kind)
	var grip: float = TrafficScript.grip_mps2()
	_expect(grip > 0.0, "knock", "a knocked car has the road tyre's grip (%.1f m/s²)" % grip)
	var found: Vector2i = _knock_road(system)
	_expect(found.x >= 0, "knock", "a long two-lane one-way road with nothing parked")
	if found.x < 0 or grip <= 0.0:
		_drop(system)
		return
	var edge: int = found.x
	var along: bool = found.y == 1
	var struck: TrafficSystem.Car = system.cars[0]
	var coming: TrafficSystem.Car = system.cars[1]
	system.cars.resize(2)
	_stage(system, struck, edge, along, KNOCK_AT_M)
	_check_lane_looks(system, struck, coming)
	_stage(system, coming, edge, along, KNOCK_AT_M - KNOCK_BEHIND_M)
	coming.lane = 1.0
	system._enter(coming)
	coming.pose = system._pose_on_edge(coming)
	struck.speed = 0.0
	coming.speed = coming.cruise_mps * 0.5
	system.centre = struck.pose.origin
	_expect(
		struck.body.has_meta(Pushable.OWNER_META), "knock", "a car's body is the taxi's to push"
	)
	# Square across into the offside lane's middle: v² = 2 a d.
	var forward: Vector3 = -struck.pose.basis.z
	var offside: Vector3 = -RoadGraph.left_of(forward)
	var at_m: float = TrafficScript._edge_m(KNOCK_AT_M, struck.length_m, along)
	var lane_m: float = (
		(
			system.graph.lane_at(edge, at_m, along, 1.0)
			- system.graph.lane_at(edge, at_m, along, 0.0)
		)
		. length()
	)
	var across_mps: float = sqrt(2.0 * grip * lane_m)
	var start: Vector3 = struck.pose.origin
	system.take_push(struck.body, offside * struck.mass_kg * across_mps, system._centre_of(struck))
	_expect(struck.knocked and system.knocks == 1, "knock", "a push knocks it off its lane")
	_expect(is_zero_approx(struck.spin), "knock", "pushed through its middle it does not turn")
	_expect(system._winking(struck) == TrafficSystem.HAZARDS, "knock", "it stands on its hazards")
	var deepest: float = 0.0
	var held: bool = false
	var settled_s: float = INF
	var recovered_s: float = INF
	# Where it set out to rejoin, `(edge, along, lane)`, read as it drives on.
	var rejoins := Vector3(-1.0, 0.0, -1.0)
	var t: float = 0.0
	while t < KNOCK_RUN_S and is_inf(recovered_s):
		system.step(TICK_S)
		t += TICK_S
		if struck.knocked and struck.slide == Vector3.ZERO and is_inf(settled_s):
			settled_s = t
			var moved: Vector3 = struck.pose.origin - start
			var expected: float = across_mps * across_mps / (2.0 * grip)
			_expect(
				absf(moved.dot(offside) - expected) < across_mps * TICK_S * 2.0,
				"knock",
				(
					"it slides %.2f m across, as the grip takes it (%.2f m), in %.2f s"
					% [moved.dot(offside), expected, t]
				)
			)
			_expect(absf(moved.dot(forward)) < 0.01, "knock", "and not along")
		held = held or coming.held == TrafficSystem.Held.CAR
		if struck.knocked:
			deepest = maxf(
				deepest,
				_overlap(
					_plan_box(struck.pose, system.extent_of(struck)),
					_plan_box(coming.pose, system.extent_of(coming))
				)
			)
		elif rejoins.x < 0.0:
			rejoins = Vector3(struck.next_edge, 1.0 if struck.next_along else 0.0, struck.next_lane)
		if not struck.knocked and not struck.turning:
			recovered_s = t
	_expect(not is_inf(settled_s), "knock", "it comes to rest")
	_expect(held, "knock", "the car coming in that lane stops for it")
	_expect(deepest <= INSIDE_M, "knock", "and never runs into it (%.2f m)" % deepest)
	_expect(
		not is_inf(recovered_s) and system.recovered == 1,
		"knock",
		"it drives on again (%.1f s after it settled)" % (recovered_s - settled_s)
	)
	_expect(
		rejoins == Vector3(edge, 1.0 if along else 0.0, 0.0),
		"knock",
		"for its nearside lane, on its road, the way it was going"
	)
	_expect(
		struck.edge == edge and TrafficSystem.same_lane(struck.lane, 0.0),
		"knock",
		"and is in it as its way back ends"
	)
	# Knocked across the offside lane and still moving — its own lane still says the
	# nearside, its heading is no queue's and it has not settled to stand as parked —
	# it is in the way of a car coming in that lane.
	_stage(system, struck, edge, along, KNOCK_AT_M)
	_stage(system, coming, edge, along, KNOCK_AT_M - KNOCK_CLOSE_M)
	coming.lane = 1.0
	system._enter(coming)
	coming.pose = system._pose_on_edge(coming)
	var offside_lane: Vector3 = system.graph.lane_at(edge, at_m, along, 1.0)
	struck.pose = Transform3D(
		struck.pose.basis.rotated(Vector3.UP, PI * 0.5),
		Vector3(offside_lane.x, struck.pose.origin.y, offside_lane.z)
	)
	system.take_push(struck.body, -struck.pose.basis.z * struck.mass_kg, system._centre_of(struck))
	_expect(
		system._gap_ahead(coming) < INF,
		"knock",
		"knocked across the lane of a car coming, still moving, it is in that car's way"
	)
	# Pushed square across at its front corner, it turns.
	_stage(system, struck, edge, along, KNOCK_AT_M)
	coming.live = false
	var front: Vector3 = system._centre_of(struck) + forward * struck.half_length
	system.take_push(struck.body, offside * struck.mass_kg * across_mps, front)
	_expect(
		struck.spin * Pushable.yaw_moment(forward, offside) > 0.0,
		"knock",
		"pushed at its front corner it turns, nose first (%.2f rad/s)" % struck.spin
	)
	_step_for(system, KNOCK_RUN_S * 0.25)
	# Turned round on a one-way road it does not reverse: it stands.
	_stage(system, struck, edge, along, KNOCK_AT_M)
	struck.pose.basis = struck.pose.basis.rotated(Vector3.UP, PI)
	system.take_push(struck.body, offside * struck.mass_kg, system._centre_of(struck))
	var before: int = system.recovered
	_step_for(system, table.recover_after_s * 4.0)
	_expect(
		struck.knocked and system.recovered == before,
		"knock",
		"turned round on a one-way road, it stands"
	)
	# Pushed again where it stands, it slides on and stands where it settles.
	var was: Vector2 = _wreck_span(system, struck, edge)
	system.take_push(
		struck.body,
		-struck.pose.basis.z * struck.mass_kg * KNOCK_AGAIN_MPS,
		system._centre_of(struck)
	)
	_step_for(system, table.react_s + KNOCK_RUN_S * 0.25)
	var now: Vector2 = _wreck_span(system, struck, edge)
	_expect(
		(
			was.x >= 0.0
			and now.x >= 0.0
			and absf(now.x - was.x) > KNOCK_AGAIN_MPS * table.react_s * 0.5
		),
		"knock",
		(
			"pushed again, it stands where it settles, not where it stood (%.1f → %.1f m)"
			% [was.x, now.x]
		)
	)
	print(
		(
			"  knock:    %d knocks, %d drove on, settled at %.2f s, on its way %.1f s later"
			% [system.knocks, system.recovered, settled_s, recovered_s - settled_s]
		)
	)
	_drop(system)


## Where `car`'s one footprint stands on `edge`, as its near end and its count, or
## `x` -1 where it has none or more than one.
static func _wreck_span(system: TrafficSystem, car: TrafficSystem.Car, edge: int) -> Vector2:
	var found: Array[float] = []
	for parked: TrafficSystem.Parked in system.parked_on(edge):
		if parked.wreck == car:
			found.append(parked.s_from)
	return Vector2(found[0], 1.0) if found.size() == 1 else Vector2(-1.0, found.size())


## The licences (`Q183`): the shipped mixes, then a fleet of taxis on a staged
## mix, every spawn's licence and roof sign read off its batches.
func _check_licences(graph: RoadGraph, table: TrafficProfile) -> void:
	var shipped: TrafficSystem = TrafficScript.new()
	if not shipped.setup(graph, table, SEEDS[0]):
		_fail("licence", "the shipped table and city carry no traffic")
		shipped.free()
		return
	for region: String in graph.resident_regions():
		var mix: Dictionary = shipped.fleet_mix.licence_mixes.get(region, {})
		print("  licence: %s %s" % [region, str(mix) if not mix.is_empty() else "none (red)"])
		for mesh: String in mix:
			_expect(
				shipped._licence_kinds.has(mesh),
				"licence",
				"%s's %s is in the library" % [region, mesh]
			)
	shipped.free()

	var regions: PackedStringArray = graph.resident_regions()
	var staged_table := table.duplicate() as TrafficProfile
	var always := PackedFloat32Array()
	always.resize(TrafficProfile.HOURS)
	always.fill(1.0)
	staged_table.kinds = {table.taxi_kind: always}
	var system: TrafficSystem = TrafficScript.new()
	system.fleet_mix.licence_mixes[regions[0]] = {"taxi": 0.5, "taxi_nt": 0.5}
	if regions.size() > 1:
		system.fleet_mix.licence_mixes[regions[1]] = {"taxi_lantau": 1.0}
	if not system.setup(graph, staged_table, SEEDS[0]):
		_fail("licence", "a fleet of taxis does not set up")
		system.free()
		return
	root.add_child(system)
	_expect(
		system._licence_kinds.size() == system.fleet_mix.licence_mixes.size() + 1,
		"licence",
		"every staged licence is a drawn kind (%d)" % system._licence_kinds.size()
	)
	system.centre = _signal_centre(system.signals.plan)
	var lives: Dictionary[int, int] = {}
	var worn: Dictionary[String, int] = {}
	var spawns: int = 0
	var lit: int = 0
	var wrong: int = 0
	var shown_wrong: int = 0
	var bit_wrong: int = 0
	var in_frame: int = 0
	var green_in_frame: int = 0
	# Car-ticks of a taxi wearing another licence's mesh that a kerb rule refused.
	var licensed: int = 0
	var licensed_refused: int = 0
	# Ticks whose beams were not one per live car (`Q213`): no camera here, so none is out of reach.
	var beams_wrong: int = 0
	for _tick: int in roundi(RUN_S / TICK_S):
		system.step(TICK_S)
		var live: int = 0
		for car: TrafficSystem.Car in system.cars:
			if car.live:
				live += 1
			# A retired car left in a batch is a ghost standing where it died.
			if car.live != system.draws(car):
				shown_wrong += 1
			if car.live and not car.routed and system.kind_name(car) != table.taxi_kind:
				licensed += 1
				if not (
					system.kerbside.stops_at_kerb(car) and system.kerbside.may_stop_unlawfully(car)
				):
					licensed_refused += 1
			if not car.live or car.routed or lives.get(car.id, 0) == car.lives:
				continue
			lives[car.id] = car.lives
			spawns += 1
			var region: String = graph.region_of(car.edge)
			var mesh: String = system.kind_name(car)
			worn[mesh] = worn.get(mesh, 0) + 1
			if not (system.fleet_mix.licence_mixes.get(region, {}) as Dictionary).has(mesh):
				wrong += 1
			if region == regions[0]:
				in_frame += 1
				if mesh == "taxi_nt":
					green_in_frame += 1
			if ((car.written & TrafficSystem.ROOF_SIGN) != 0) != car.for_hire:
				bit_wrong += 1
			if car.for_hire:
				lit += 1
		if system.beams == null or system.beams.shown() != live:
			beams_wrong += 1
	print("  licence: %d spawns of a fleet of taxis wore %s, %d lit for hire" % [spawns, worn, lit])
	_expect(
		beams_wrong == 0,
		"beams",
		"every live car throws one beam, every tick (%d off)" % beams_wrong
	)
	_expect(spawns >= 24, "licence", "the fleet spawned at least once each (%d)" % spawns)
	_expect(wrong == 0, "licence", "no taxi wears a licence its spawn region does not name")
	_expect(
		in_frame > 0 and absf(float(green_in_frame) / maxf(in_frame, 1) - 0.5) < 0.2,
		"licence",
		"the frame's staged half green wears green (%d of %d)" % [green_in_frame, in_frame]
	)
	_expect(
		shown_wrong == 0,
		"licence",
		"every live car is drawn from its own kind's batch, and no other car is drawn"
	)
	# A rule reads the family, never the mesh (the review, 2026-11-06): a green or
	# a Lantau taxi stops at the kerb, and on a line, as a red one does.
	_expect(
		licensed > 0 and licensed_refused == 0,
		"licence",
		(
			"a taxi wearing another licence is a kerb stopper (%d of %d car-ticks refused)"
			% [licensed_refused, licensed]
		)
	)
	_expect(bit_wrong == 0, "licence", "a lit roof sign writes the bit, a dark one not")
	_expect(
		absf(float(lit) / maxf(spawns, 1) - table.taxi_for_hire) < 0.2,
		"licence",
		"the lit roof signs are near their share (%d of %d)" % [lit, spawns]
	)
	# The draw itself, over a thousand ids: near each share.
	var green: int = 0
	for id: int in 1000:
		if system.fleet_mix.licence_of(regions[0], id, 1) == "taxi_nt":
			green += 1
	_expect(
		absf(green / 1000.0 - 0.5) < 0.05,
		"licence",
		"the staged half green draws %d of 1000 green" % green
	)
	_expect(
		system.fleet_mix.licence_of("nowhere", 3, 1) == table.taxi_kind,
		"licence",
		"a region with no mix wears the red urban taxi"
	)
	_drop(system)


## The spawn's pick (`Q219`): a road is tried by its lane-metres, a main road's
## counted `spawn_main_weight` times — over `KIND_DRAWS` rolls the main roads
## take their share of that, which is not their share of the edges. The
## lane-metres are worked out here, off the graph and the router: read off
## `_spawn_weight` the check would agree with whatever that returned.
func _check_spawn_pick(graph: RoadGraph, table: TrafficProfile) -> void:
	var system: TrafficSystem = TrafficScript.new()
	if not system.setup(graph, table, SEEDS[0]):
		_fail("spawn", "the shipped table and city carry no traffic")
		system.free()
		return
	var total: float = 0.0
	var main: float = 0.0
	var main_edges: int = 0
	var placeable: Dictionary[int, bool] = {}
	for edge: int in system._admitted:
		var length_m: float = graph.plan_length_of(edge)
		if length_m < table.spawn_clear_m:
			continue
		placeable[edge] = true
		var ways: int = (
			int(system.router.admits_way(edge, true)) + int(system.router.admits_way(edge, false))
		)
		var weight: float = length_m * graph.lanes_each_way(edge) * ways
		var is_main: bool = graph.is_main(edge)
		if is_main:
			weight *= table.spawn_main_weight
			main += weight
			main_edges += 1
		total += weight
	var picked: int = 0
	var unplaceable: int = 0
	for _draw: int in KIND_DRAWS:
		var edge: int = system._pick_spawn_edge()
		picked += int(graph.is_main(edge))
		unplaceable += int(not placeable.has(edge))
	var share: float = main / total
	var by_edge: float = float(main_edges) / maxi(placeable.size(), 1)
	var drawn: float = float(picked) / KIND_DRAWS
	_expect(unplaceable == 0, "spawn", "no road too short to place on is picked")
	_expect(
		absf(drawn - share) < KIND_SLACK,
		"spawn",
		"the main roads are picked by their lane-metres, not their count"
	)
	print(
		(
			"  spawn: main roads %.1f%% of the weighted lane-metres, %.1f%% of %d picks, %.1f%% of the edges"
			% [share * 100.0, drawn * 100.0, KIND_DRAWS, by_edge * 100.0]
		)
	)
	system.free()


## The census's hours (`Q186`): the fleet each hour stands at, the kinds each
## hour draws, a respawn drawn afresh into its own slot at its own size, and a
## fleet that thins when the hour does — no car placed while the fleet is full.
func _check_hours(graph: RoadGraph, table: TrafficProfile) -> void:
	var peak: int = 0
	for hour: int in TrafficProfile.HOURS:
		if table.fleet_by_hour[hour] > table.fleet_by_hour[peak]:
			peak = hour
	_expect(
		is_equal_approx(table.fleet_by_hour[peak], 1.0) and peak == int(PEAK_HOUR),
		"hours",
		"the fleet is whole at its busiest hour, %02d:00, the seeds' own" % peak
	)
	for hour: int in CHECK_HOURS:
		var system: TrafficSystem = TrafficScript.new()
		system.hour_override = hour
		if not system.setup(graph, table, SEEDS[0]):
			_fail("hours", "the shipped table and city carry no traffic")
			system.free()
			return
		var wanted: int = roundi(table.cars * table.fleet_by_hour[hour])
		_expect(
			system.fleet_mix.fleet_now() == wanted,
			"hours",
			(
				"%02d:00 runs %d of %d cars (%d)"
				% [hour, wanted, table.cars, system.fleet_mix.fleet_now()]
			)
		)
		var drawn: Dictionary[String, int] = {}
		for draw: int in KIND_DRAWS:
			var kind: String = system._kinds[system.fleet_mix.kind_for(
				draw % 97, floori(draw / 97.0) + 1
			)]
			drawn[kind] = drawn.get(kind, 0) + 1
		var total: float = 0.0
		for kind: String in table.kinds:
			total += table.kinds[kind][hour]
		var worst: float = 0.0
		var shares: PackedStringArray = []
		for kind: String in table.kinds:
			var share: float = float(drawn.get(kind, 0)) / KIND_DRAWS
			worst = maxf(worst, absf(share - table.kinds[kind][hour] / total))
			shares.append("%s %.2f" % [kind, share])
		print(
			"  hours: %02d:00 %d cars, %s" % [hour, system.fleet_mix.fleet_now(), ", ".join(shares)]
		)
		_expect(
			worst < KIND_SLACK,
			"hours",
			"%02d:00 draws each kind near its weight (worst %.3f)" % [hour, worst]
		)
		system.free()

	# A drive at the evening's hour, then the small hours: every respawn in its
	# own kind's slot at its own size, and no car placed into a full fleet.
	var drive: TrafficSystem = TrafficScript.new()
	drive.hour_override = 20
	drive.bus_routes = BusRoutes.new()
	if not drive.setup(graph, table, SEEDS[1]):
		_fail("hours", "the shipped table and city carry no traffic")
		drive.free()
		return
	root.add_child(drive)
	drive.centre = _signal_centre(drive.signals.plan)
	var lives: Dictionary[int, int] = {}
	var first: Dictionary[int, int] = {}
	var respawns: int = 0
	var redrawn: int = 0
	var misworn: int = 0
	var over: int = 0
	var most: int = 0
	var thinned_to: int = 0
	var ticks: int = roundi(RUN_S / TICK_S)
	for tick: int in ticks * 2:
		if tick == ticks:
			# The small hours, and the ring moved off: the evening's cars retire
			# as they would driving away, and only the hour's few are placed.
			drive.hour_override = 4
			drive.centre = _far_centre(drive)
		var spawned_before: int = drive.spawned
		drive.step(TICK_S)
		var live: int = drive.live_wandering()
		# A car may be placed on the tick another retired: over its hour's size after
		# a placing, it was placed into a full fleet.
		if live > drive.fleet_mix.fleet_now() and drive.spawned > spawned_before:
			over += 1
		if tick < ticks:
			most = maxi(most, live)
		else:
			thinned_to = live
		for car: TrafficSystem.Car in drive.cars:
			if not car.live or lives.get(car.id, 0) == car.lives:
				continue
			if not first.has(car.id):
				first[car.id] = car.kind
			elif car.lives > 1:
				respawns += 1
				if car.kind != first[car.id]:
					redrawn += 1
			lives[car.id] = car.lives
			var extent: AABB = drive.extent_of(car)
			if not drive.draws(car) or not is_equal_approx(car.half_length, extent.size.z * 0.5):
				misworn += 1
	print(
		(
			(
				"  hours: 20:00 drive, at most %d of %d live, %d respawns, %d in another kind;"
				+ " 04:00 thinned it to %d of %d"
			)
			% [
				most,
				roundi(table.cars * table.fleet_by_hour[20]),
				respawns,
				redrawn,
				thinned_to,
				roundi(table.cars * table.fleet_by_hour[4])
			]
		)
	)
	_expect(over == 0, "hours", "no car is placed into a full fleet")
	_expect(
		thinned_to == roundi(table.cars * table.fleet_by_hour[4]),
		"hours",
		"the small hours' fleet stands at its size (%d)" % thinned_to
	)
	_expect(
		most <= roundi(table.cars * table.fleet_by_hour[20]),
		"hours",
		"the evening fleet never runs over its hour's size (%d)" % most
	)
	_expect(
		respawns > 0 and redrawn > 0,
		"hours",
		"a respawn is drawn afresh (%d of %d)" % [redrawn, respawns]
	)
	_expect(misworn == 0, "hours", "every spawn stands in its own kind's slot at its size")
	_drop(drive)

	# Half minibuses: a car redrawn as one wears a wandering minibus's red, and
	# one redrawn as a saloon the saloons' palette, never the red.
	var staged_table := table.duplicate() as TrafficProfile
	var half := PackedFloat32Array()
	half.resize(TrafficProfile.HOURS)
	half.fill(1.0)
	staged_table.kinds = {MINIBUS: half, "car_a": half}
	var staged: TrafficSystem = TrafficScript.new()
	staged.hour_override = PEAK_HOUR
	staged.bus_routes = BusRoutes.new()
	if not staged.setup(graph, staged_table, SEEDS[2]):
		_fail("hours", "a fleet of minibuses and saloons does not set up")
		staged.free()
		return
	root.add_child(staged)
	staged.centre = _signal_centre(staged.signals.plan)
	var red: Color = Color(table.wander_liveries[MINIBUS][0], 1.0)
	var minibus: int = staged._kinds.find(MINIBUS)
	var red_right: int = 0
	var red_wrong: int = 0
	var seen: Dictionary[int, int] = {}
	for tick: int in ticks * 2:
		if tick == ticks:
			staged.centre = _far_centre(staged)
		staged.step(TICK_S)
		for car: TrafficSystem.Car in staged.cars:
			if not car.live or car.lives < 2 or seen.get(car.id, 0) == car.lives:
				continue
			seen[car.id] = car.lives
			if (car.kind == minibus) == car.livery.is_equal_approx(red):
				red_right += 1
			else:
				red_wrong += 1
	print("  hours: a staged half-minibus fleet, %d respawns read" % (red_right + red_wrong))
	_expect(
		red_right > 0 and red_wrong == 0,
		"hours",
		"a respawned wandering minibus wears red, and nothing else does (%d wrong)" % red_wrong
	)
	_drop(staged)


## A point on a road the traffic drives, past `FAR_M` from the system's centre.
func _far_centre(system: TrafficSystem) -> Vector3:
	for edge: int in system._admitted:
		var at: Vector3 = system.graph.lane_at(edge, system.graph.plan_length_of(edge) * 0.5, true)
		if Vector2(at.x - system.centre.x, at.z - system.centre.z).length() > FAR_M:
			return at
	_fail("hours", "no road the traffic drives lies %.0f m from the centre" % FAR_M)
	return system.centre


## A level-0 one-way road with two lanes, `KNOCK_ROAD_M` long, nothing parked
## and no bus stop on it — a parked bus once stood at each stop and kept the
## knock off those roads (Tai Hang Road, edge 14 in Causeway Bay, is one lane
## floored to two, and a car queued beside the wreck blocks its way back),
## as `(edge, along)`, or `x` -1.
## Out of the tree at once, not at the frame's end: the drives after it find
## their own system first in `TrafficSystem.GROUP`, and a script runs in one frame.
func _drop(system: TrafficSystem) -> void:
	root.remove_child(system)
	system.free()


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
## `TrafficSystem._turn_path` lays it out: a curve's samples and a point past its end.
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


static func _knock_road(system: TrafficSystem) -> Vector2i:
	var stops: Dictionary[int, bool] = {}
	for route: BusRoutes.Route in system.bus_routes.routes:
		for stop: BusRoutes.Stop in route.stops:
			stops[stop.edge] = true
	for edge: int in system._admitted:
		var forward: bool = system.router.admits_way(edge, true)
		if forward == system.router.admits_way(edge, false):
			continue
		if (
			system.graph.level_of(edge) != 0
			or system.graph.lanes_each_way(edge) < 2
			or stops.has(edge)
			or system.graph.plan_length_of(edge) < KNOCK_ROAD_M
			or not system.parked_on(edge).is_empty()
		):
			continue
		return Vector2i(edge, 1 if forward else 0)
	return Vector2i(-1, 0)


## Each resident region's parked roster, stood where the scene stands it.
func _stand_parked(graph: RoadGraph) -> Array[Node]:
	var layers: Array[Node] = []
	for region: String in GeneratedRegions.resident():
		var holder := Node3D.new()
		holder.position = graph.region_offset(region)
		var layer: Node3D = ParkedLayerScript.new()
		layer.region = region
		holder.add_child(layer)
		root.add_child(holder)
		if layer.entry_count() > 0:
			layers.append(layer)
	_expect(not layers.is_empty(), "parked", "a parked roster is resident to drive past")
	return layers


func _print_parked(system: TrafficSystem) -> void:
	print("  parked:   source     lane 0  lane 1+  clear  one-lane")
	for source: String in system.parked_report:
		var row: Vector4i = system.parked_report[source]
		print("            %-9s %7d %8d %6d %9d" % [source, row.x, row.y, row.z, row.w])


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


## The mean of the signalled junctions: where the lights are, so the ring holds
## cars that meet them.
func _signal_centre(plan: SignalPlan) -> Vector3:
	var sum := Vector3.ZERO
	for junction: SignalPlan.Junction in plan.junctions:
		sum += junction.position
	return sum / plan.junctions.size()


## What the tool remembers of a car between ticks.
class Seen:
	extends RefCounted
	var edge: int = -1
	var along: bool = true
	var front_m: float = 0.0
	var live: bool = false
	var lives: int = 0
	var turning: bool = false
	var turn_side: int = 0
	## The lamp bits it showed: a turn is judged by the last tick before it.
	var written: int = 0
	## Whether it stood dwelling at its stop.
	var dwelling: bool = false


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


## The parked vehicle with the most others within `spawn_max_m` that stand in
## the one lane of a two-way road its way: where the ring meets them.
func _back_street_centre(system: TrafficSystem) -> Vector3:
	var blocking: Array[Vector3] = []
	var typical: float = system.extent_of(system.cars[0]).size.x * 0.5
	for edge: int in _back_streets(system):
		for parked: TrafficSystem.Parked in system.parked_on(edge):
			for along: bool in [true, false]:
				if parked.standing() and parked.in_lane(along, 0.0, typical, 0.0):
					blocking.append(parked.layer.obstacle_of(parked.index)["transform"].origin)
					break
	var best: Vector3 = Vector3.ZERO
	var most: int = -1
	for here: Vector3 in blocking:
		var near: int = 0
		for there: Vector3 in blocking:
			if RoadGraph.plan_distance(here, there) < system.profile.spawn_max_m:
				near += 1
		if near > most:
			most = near
			best = here
	print("  centre:   %d blocking parked vehicles within reach" % most)
	return best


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


## Two looks a car takes across the lanes (`Q219`), on the knock's road with
## `ahead` standing in the nearside lane. A car out at a part-lane behind it —
## as one squeezing past a parked row stands — is as near as the road says, not
## as the diagonal between them does. And a car in the next lane does not start
## across onto it from a speed it could not stop from, though it may at a crawl.
func _check_lane_looks(
	system: TrafficSystem, ahead: TrafficSystem.Car, behind: TrafficSystem.Car
) -> void:
	var tail_m: float = ahead.half_length + behind.half_length
	ahead.speed = 0.0
	_stage(system, behind, ahead.edge, ahead.along, ahead.s - tail_m - LOOK_GAP_M)
	behind.lane = LOOK_PART_LANE
	behind.pose = system._pose_on_edge(behind)
	var gap: float = system._gap_ahead(behind)
	_expect(
		absf(gap - LOOK_GAP_M) < 1e-3,
		"queue",
		"a car out at a part-lane is as far behind the one ahead as the road says (%.2f m)" % gap
	)
	var back_m: float = tail_m + system.profile.gap_m + LOOK_ROOM_M
	_stage(system, behind, ahead.edge, ahead.along, ahead.s - back_m)
	behind.lane = 1.0
	behind.pose = system._pose_on_edge(behind)
	behind.speed = sqrt(2.0 * system.profile.brake_mps2 * LOOK_ROOM_M) * 1.5
	var toward: float = 1.0 - LOOK_STEP
	_expect(
		system._lane_blocked(behind, toward),
		"queue",
		"a car does not start across onto one it could not stop behind"
	)
	behind.speed = 0.5
	_expect(not system._lane_blocked(behind, toward), "queue", "and does at a crawl")
	# A car part way through its turn onto the road (`Q301`): into the lane
	# beside, it is across the move; stood in its turn into this car's own
	# lane, behind it; still under way into that lane, where the move ends.
	var kept_edge: int = ahead.next_edge
	var kept_along: bool = ahead.next_along
	var kept_join: float = ahead.join_m
	var kept_lane: float = ahead.next_lane
	ahead.turning = true
	ahead.next_edge = behind.edge
	ahead.next_along = behind.along
	ahead.join_m = behind.s
	ahead.next_lane = 0.0
	var beside: bool = system._lane_blocked(behind, toward)
	ahead.next_lane = behind.lane
	var following: bool = system._lane_blocked(behind, toward)
	ahead.speed = system.profile.turn_mps
	var arriving: bool = system._lane_blocked(behind, toward)
	ahead.speed = 0.0
	ahead.turning = false
	ahead.next_edge = kept_edge
	ahead.next_along = kept_along
	ahead.join_m = kept_join
	ahead.next_lane = kept_lane
	_expect(
		beside and not following and arriving,
		"queue",
		"a car turning into the lane beside blocks a move across, one stood in its turn behind does not, one arriving does"
	)
	# A step across, it follows the car in the lane it is moving onto. Its own
	# lane runs on into the next road: bound for the lane `ahead` is, it would
	# follow it whatever lane it kept (`Q300`).
	behind.lane = toward
	behind.next_lane = ahead.next_lane + 1.0
	behind.shift = 1
	var onto: bool = TrafficSystem._on_path(behind, ahead)
	behind.shift = 0
	_expect(
		onto and not TrafficSystem._on_path(behind, ahead),
		"queue",
		"a car part way across follows the one in the lane it moves onto, and one keeping its lane does not"
	)
	_check_steer(system, ahead, behind)
	_check_grade(system, behind)
	_check_roll(system, behind)


## A car moving across the lanes is drawn turned the way it moves (`Q244`, the
## user's drive 2026-11-18: cars slid sideways into the next lane) — by the
## angle its path makes with the road, its pose still the road's — and straight
## again once it holds its lane. Alone on the knock's road, lane 1 to lane 0.
func _check_steer(
	system: TrafficSystem, ahead: TrafficSystem.Car, behind: TrafficSystem.Car
) -> void:
	ahead.live = false
	_stage(system, behind, ahead.edge, ahead.along, STEER_FROM_M)
	behind.lane = 1.0
	behind.lane_out = 0.0
	behind.pose = system._pose_on_edge(behind)
	# The lanes taper along a road, so the path's angle is read where the car is.
	var path_deg: float = 0.0
	var drawn_deg: float = 0.0
	var leant: bool = true
	var kept: bool = true
	var metres: float = 0.0
	while behind.lane > 0.0 and metres < system.profile.lane_change_m * 2.0:
		system._advance(behind, STEER_STEP_M)
		metres += STEER_STEP_M
		if behind.lane <= 0.0:
			break
		var at_m: float = TrafficScript._edge_m(behind.s, behind.length_m, behind.along)
		var nearside: Vector3 = (
			system.graph.lane_at(behind.edge, at_m, behind.along, 0.0)
			- system.graph.lane_at(behind.edge, at_m, behind.along, 1.0)
		)
		var drawn: Transform3D = TrafficSystem.drawn_pose(behind)
		leant = leant and (-drawn.basis.z).dot(nearside) > 0.0
		kept = kept and behind.pose.basis.is_equal_approx(system._pose_on_edge(behind).basis)
		path_deg = rad_to_deg(atan(nearside.length() / system.profile.lane_change_m))
		drawn_deg = rad_to_deg(absf(behind.steer))
	_expect(
		behind.lane == 0.0 and leant and kept and absf(drawn_deg - path_deg) < STEER_WITHIN_DEG,
		"lane",
		(
			"a car moving a lane over is drawn turned toward it by its path's angle (%.1f of %.1f deg)"
			% [drawn_deg, path_deg]
		)
	)
	for _step: int in int(system.profile.lane_steer_m * 12.0 / STEER_STEP_M):
		system._advance(behind, STEER_STEP_M)
	_expect(
		(
			behind.steer == 0.0
			and TrafficSystem.drawn_pose(behind).basis.x.is_equal_approx(behind.pose.basis.x)
		),
		"lane",
		"and is drawn straight once it holds its lane"
	)
	print(
		(
			"  lane:     a lane change is drawn turned %.1f deg, the path's %.1f"
			% [drawn_deg, path_deg]
		)
	)
	ahead.live = true


## A car on a slope is drawn nose-up climbing it and nose-down coming down it,
## its pose still upright (the user's drive 2026-11-19: traffic level on a
## hill). On the steepest road by its ends, at its middle, both ways.
func _check_grade(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var steepest: int = -1
	var grade: float = 0.0
	for edge: int in system.graph.edge_ids():
		var length: float = system.graph.plan_length_of(edge)
		if system.graph.is_stub(edge) or length <= 0.0:
			continue
		var rise: float = system.graph.point_at(edge, 1.0).y - system.graph.point_at(edge, 0.0).y
		if absf(rise / length) > absf(grade):
			steepest = edge
			grade = rise / length
	var climbs: bool = grade > 0.0
	var noses: Array[float] = []
	for along: bool in [true, false]:
		_stage(system, car, steepest, along, system.graph.plan_length_of(steepest) * 0.5)
		var drawn: Transform3D = TrafficSystem.drawn_pose(car)
		noses.append((-drawn.basis.z).y)
		_expect(
			car.pose.basis.y == Vector3.UP and drawn.basis.x.is_equal_approx(car.pose.basis.x),
			"lane",
			"a car on a slope keeps an upright pose and is drawn pitched about its own right only"
		)
	_expect(
		(noses[0] > 0.0) == climbs and (noses[1] > 0.0) != climbs,
		"lane",
		(
			"a car is drawn nose-up climbing e%d (%.1f%%) and nose-down coming down it (%.3f, %.3f)"
			% [steepest, grade * 100.0, noses[0], noses[1]]
		)
	)


## Of a turn: a car hundreds of metres out carries its position in single
## floats, a few tenths of a millimetre apart.
const ROLL_SLACK: float = 1e-4


## A car's wheels turn as it rolls (`Q279`): a car kind reads a wheel off its
## mesh, a quarter of its tread forward turns it a quarter and as far back
## undoes it, and neither a sideways shove nor a car put down somewhere new
## turns it at all.
func _check_roll(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	var radius: float = system._wheel_radii[car.kind]
	_expect(radius > 0.0, "roll", "a '%s' reads its wheel off its mesh" % system._kinds[car.kind])
	if radius <= 0.0:
		return
	var at: Transform3D = car.pose
	var quarter: Vector3 = -at.basis.z * TAU * radius * 0.25
	var ahead: float = TrafficSystem.wheel_turned(0.5, at, at.translated(quarter), radius)
	var back: float = TrafficSystem.wheel_turned(ahead, at.translated(quarter), at, radius)
	var shoved: float = TrafficSystem.wheel_turned(0.5, at, at.translated(at.basis.x), radius)
	var moved: float = TrafficSystem.wheel_turned(
		0.5, at, at.translated(-at.basis.z * (TrafficSystem.ROLL_JUMP_M + 1.0)), radius
	)
	_expect(
		(
			absf(ahead - 0.75) < ROLL_SLACK
			and absf(back - 0.5) < ROLL_SLACK
			and absf(shoved - 0.5) < ROLL_SLACK
			and absf(moved - 0.5) < ROLL_SLACK
		),
		"roll",
		(
			"a quarter of a %.2f m wheel's tread forward turns it a quarter and back undoes it (%.3f, %.3f); a shove and a jump turn none (%.3f, %.3f)"
			% [radius, ahead, back, shoved, moved]
		)
	)


static func _stage(
	system: TrafficSystem, car: TrafficSystem.Car, edge: int, along: bool, s: float
) -> void:
	car.live = true
	car.edge = edge
	car.along = along
	car.s = s
	car.lane = 0.0
	car.steer = 0.0
	car.lanes_moved = 0.0
	car.turning = false
	car.held = TrafficSystem.Held.NONE
	car.over_centre = false
	car.knocked = false
	car.slide = Vector3.ZERO
	car.spin = 0.0
	system._unwreck(car)
	system._enter(car)
	car.pose = system._pose_on_edge(car)
	car.pitch = system._pitch_on_edge(car)


## Drive `system` for `RUN_S`, every check on every tick; `at_signals` adds the
## checks that the lights were met at all.
func _drive(system: TrafficSystem, at_signals: bool, routed: bool = false) -> void:
	var off_route: int = 0
	var dwelling: int = 0
	var dwell_moving: int = 0
	var dwell_away: int = 0
	# Car-ticks dwelling with the stop's lamps (brake, left) and without; departures
	# from a stop winking right and not.
	var stop_lamps: Vector2i = Vector2i.ZERO
	var pull_out: Vector2i = Vector2i.ZERO
	# Kerbside stops stood on a no-stopping run: by a kind allowed to, and not.
	var on_line: Vector2i = Vector2i.ZERO
	# Car-ticks a minibus was looked at for its colour, and wore the wrong one.
	var minibus_looked: int = 0
	var minibus_wrong: int = 0
	var minibus: int = system._kinds.find(MINIBUS)
	var seen: Array[Seen] = []
	for _car: TrafficSystem.Car in system.cars:
		seen.append(Seen.new())
	# `P4-4`: the same moves read again off the graph alone, with no router, so a
	# rule `RoadRouter` lost would not pass because the checker asked it too; and
	# how much of the drive was off grade, so a pass there is not a run that
	# never reached a deck.
	var graph: RoadGraph = system.graph
	var banned_from: Dictionary[Vector2i, bool] = {}
	for ban: Vector3i in _turn_bans(graph):
		banned_from[Vector2i(ban.x, ban.y)] = true
	var unwitnessed: int = 0
	var off_ticks: int = 0
	var off_edges: Dictionary[int, bool] = {}
	var off_moves: int = 0
	var level_moves: int = 0
	var off_bans_faced: int = 0
	# The routed drive runs `ROUTED_RUNS` as long: a bus is found mid-dwell, and in
	# 90 s a departure may not yet have reached its next stop (Causeway Bay,
	# 2026-11-06); in 180 s at 60 cars none had (`Q219`).
	var ticks: int = roundi(RUN_S * (ROUTED_RUNS if routed else 1.0) / TICK_S)
	var ran_red: int = 0
	var bad_move: int = 0
	var bad_way: int = 0
	var on_stub: int = 0
	var rear_end: int = 0
	var too_fast: int = 0
	var held_light: int = 0
	var held_car: int = 0
	var held_parked: int = 0
	var held_give_way: int = 0
	var give_way_wait: Array[int] = []
	var longest_give_way: int = 0
	var passing: int = 0
	var inside_parked: int = 0
	var head_on: int = 0
	var winked: int = 0
	var bad_wink: int = 0
	var held_wink: int = 0
	var bad_hold: int = 0
	var over_centre: int = 0
	var shut_lane: int = 0
	var shut: Dictionary[int, int] = system.lanes_shut()
	var longest_wait: Array[int] = []
	var waited: Array[int] = []
	longest_wait.resize(system.cars.size())
	longest_wait.fill(0)
	waited.resize(system.cars.size())
	waited.fill(0)
	give_way_wait.resize(system.cars.size())
	give_way_wait.fill(0)
	var crossed: int = 0
	var driven_m: float = 0.0
	# Two cars in one another at a junction, by where: car-ticks then meetings.
	var junction_time: Dictionary[String, int] = {}
	var crossings: Dictionary[String, Vector2i] = {
		"signalled": Vector2i.ZERO, "unsignalled": Vector2i.ZERO, "mid-road": Vector2i.ZERO
	}
	var overlapping: Dictionary[int, bool] = {}
	var rings: Dictionary[PackedInt32Array, int] = {}
	var lasting_rings: int = 0
	var longest_ring: int = 0
	for tick: int in ticks:
		system.signals.clock_s += TICK_S
		system.step(TICK_S)
		for index: int in system.cars.size():
			var car: TrafficSystem.Car = system.cars[index]
			var before: Seen = seen[index]
			if not car.live:
				before.live = false
				before.dwelling = false
				continue
			driven_m += car.speed * TICK_S
			var dwells: bool = TrafficSystem.standing(car)
			if car.kerb_left > 0.0 and not before.dwelling:
				# Inside its footprint by `dwell_reach_m` each end: it stops that
				# short of, or past, the spot it picked clear of the line.
				var reach: float = car.half_length - system.profile.dwell_reach_m
				var a: float = TrafficScript._edge_m(car.s - reach, car.length_m, car.along)
				var b: float = TrafficScript._edge_m(car.s + reach, car.length_m, car.along)
				if system.graph.no_stopping(car.edge, car.along, minf(a, b), maxf(a, b)):
					if system.kerbside.may_stop_unlawfully(car):
						on_line.x += 1
					else:
						on_line.y += 1
						_problem("tick %d: car %d stood on a no-stopping line" % [tick, index])
			if dwells:
				if car.written & TrafficSystem.LAMP_BRAKE != 0 and _winks_side(1, car.written):
					stop_lamps.x += 1
				else:
					stop_lamps.y += 1
					_problem(
						"tick %d: car %d dwells with lamp bits %d" % [tick, index, car.written]
					)
			elif (
				before.live
				and before.dwelling
				and before.lives == car.lives
				and not car.knocked
				and not car.turning
				and not system.approaching_turn(car)
				and not system.pulling_in(car)
			):
				if _winks_side(-1, car.written):
					pull_out.x += 1
				else:
					pull_out.y += 1
					_problem(
						(
							"tick %d: car %d left its stop with lamp bits %d"
							% [tick, index, car.written]
						)
					)
			before.dwelling = dwells
			if car.route != null:
				# Its planned move off this road is the one its goal's tree takes.
				if (
					car.goal != null
					and not car.turning
					and not TrafficRouted.is_goal_way(car, car.edge, car.along)
				):
					var planned: Vector2i = (
						car.via[0]
						if not car.via.is_empty()
						else Vector2i(
							car.next_edge, int(car.next_along) if car.next_edge >= 0 else 0
						)
					)
					if planned != system.router.next_toward(car.goal, car.edge, car.along):
						off_route += 1
				if car.dwell_left > 0.0:
					dwelling += 1
					if car.speed >= TrafficSystem.STOPPED_MPS:
						dwell_moving += 1
					var stop: BusRoutes.Stop = car.route.stops[car.stop_index]
					# A pole nearer the road's start than half the vehicle stands it
					# at the start: placed, not driven to.
					if (
						stop.travel_m >= car.half_length
						and (
							car.edge != stop.edge
							or car.along != stop.along
							or (
								absf(TrafficRouted.to_pole(car, stop))
								> system.profile.dwell_reach_m + DWELL_SLACK_M
							)
						)
					):
						dwell_away += 1
			if routed and car.kind == minibus:
				minibus_looked += 1
				var liveries: Dictionary[String, PackedColorArray] = (
					system.profile.route_liveries if car.routed else system.profile.wander_liveries
				)
				if not _wears(car, minibus, liveries):
					minibus_wrong += 1
			if car.speed > car.cruise_mps + SPEED_SLACK_MPS:
				too_fast += 1
			if car.held == TrafficSystem.Held.LIGHT:
				held_light += 1
			elif car.held == TrafficSystem.Held.CAR:
				held_car += 1
			elif car.held == TrafficSystem.Held.PARKED:
				held_parked += 1
			elif car.held == TrafficSystem.Held.GIVE_WAY:
				held_give_way += 1
			give_way_wait[index] = (
				give_way_wait[index] + 1
				if car.held == TrafficSystem.Held.GIVE_WAY and car.speed < TrafficSystem.STOPPED_MPS
				else 0
			)
			longest_give_way = maxi(longest_give_way, give_way_wait[index])
			if car.passing:
				passing += 1
			if car.over_centre:
				over_centre += 1
			waited[index] = (
				waited[index] + 1
				if car.held == TrafficSystem.Held.PARKED and car.speed < TrafficSystem.STOPPED_MPS
				else 0
			)
			longest_wait[index] = maxi(longest_wait[index], waited[index])
			# A whole lane: a join beside a parked row lands between two (`Q298`).
			# Off the table, never `lanes_on`: that is the rule under test.
			if (
				shut.has(car.edge)
				and not car.turning
				and car.lane_out > float(shut[car.edge]) - 0.5
			):
				shut_lane += 1
			var inside: Node = _inside_parked(system, car)
			if inside != null:
				inside_parked += 1
				_problem(
					(
						"tick %d: car %d stands inside a parked vehicle on edge %d"
						% [tick, index, car.edge]
					)
				)
			if not system.router.admits_way(car.edge, car.along):
				bad_way += 1
				_problem(
					"tick %d: car %d drives edge %d a way it may not" % [tick, index, car.edge]
				)
			var new_way: bool = (
				not before.live
				or before.lives != car.lives
				or before.edge != car.edge
				or before.along != car.along
			)
			if new_way and not _witness_way(graph, Vector2i(car.edge, int(car.along))):
				unwitnessed += 1
				_problem(
					(
						"tick %d: car %d drives edge %d a way the graph forbids"
						% [tick, index, car.edge]
					)
				)
			if graph.level_of(car.edge) != 0:
				off_ticks += 1
				off_edges[car.edge] = true
			if not car.turning and system.graph.is_stub(car.edge):
				on_stub += 1
			var front: float = car.s + car.half_length
			if before.lives != car.lives:
				# Respawned this tick: a new car, nothing to compare.
				before.live = false
				before.lives = car.lives
			if before.live and (before.edge != car.edge or before.along != car.along):
				var left: Vector2i = Vector2i(before.edge, 1 if before.along else 0)
				var joined: Vector2i = Vector2i(car.edge, 1 if car.along else 0)
				var here: Vector2i = left
				for step: Vector2i in car.crossed + [joined]:
					if not _witness_move(graph, here, step):
						unwitnessed += 1
						_problem(
							(
								"tick %d: car %d moved %d -> %d, an arc the graph forbids"
								% [tick, index, here.x, step.x]
							)
						)
					if graph.level_of(here.x) != 0 or graph.level_of(step.x) != 0:
						off_moves += 1
						if banned_from.has(Vector2i(here.x, _exit_node(graph, here))):
							off_bans_faced += 1
					if graph.level_of(here.x) != graph.level_of(step.x):
						level_moves += 1
					here = step
				if not _legal_chain(system.router, left, car.crossed, joined):
					bad_move += 1
					_problem(
						(
							"tick %d: car %d moved %d -> %d, no legal arc"
							% [tick, index, before.edge, car.edge]
						)
					)
			elif before.live and not car.turning:
				var stop: float = system.stop_travel_m(car)
				if stop >= 0.0 and before.front_m < stop and front >= stop:
					crossed += 1
					var light: SignalController.Light = system.signals.state_of(car.edge, car.along)
					if (
						light == SignalController.Light.RED
						or light == SignalController.Light.RED_AMBER
					):
						ran_red += 1
						_problem(
							(
								"tick %d: car %d crossed edge %d's stop on %s at %.2f m/s"
								% [
									tick,
									index,
									car.edge,
									SignalController.Light.keys()[light],
									car.speed
								]
							)
						)
			if before.live and car.turning and not before.turning:
				# A turn is judged on its approach's last tick; straight on, as it
				# starts, since the approach may have winked for a lane change.
				var bits: int = before.written if car.turn_side != 0 else car.written
				if _winks_side(car.turn_side, bits):
					winked += absi(car.turn_side)
				else:
					bad_wink += 1
					_problem(
						(
							"tick %d: car %d turns %d with lamp bits %d"
							% [tick, index, car.turn_side, car.written]
						)
					)
			# Still winking the finished turn's side as it joins, unless the next
			# turn's approach, or a stop straight round the corner, already took
			# the indicator over (`_winking`'s order; seed 23's routed drive on
			# the two regions joined pulls in 5 m past a right turn).
			if (
				before.live
				and before.turning
				and not car.turning
				and before.turn_side != 0
				and not system.approaching_turn(car)
				and not system.standing(car)
				and not system.pulling_in(car)
			):
				if _winks_side(before.turn_side, car.written):
					held_wink += 1
				else:
					bad_hold += 1
					_problem(
						(
							"tick %d: car %d joined from a %d turn with lamp bits %d"
							% [tick, index, before.turn_side, car.written]
						)
					)
			before.turning = car.turning
			before.turn_side = car.turn_side
			before.written = car.written
			before.live = true
			before.edge = car.edge
			before.along = car.along
			before.front_m = front
		rear_end += _rear_ends(system)
		head_on += _head_ons(system)
		_count_crossings(system, crossings, overlapping)
		_age_rings(system, rings)
		for ring: PackedInt32Array in rings:
			if rings[ring] == roundi(RING_S / TICK_S):
				lasting_rings += 1
				print("  ring:     %s" % _ring_line(system, ring))
			longest_ring = maxi(longest_ring, rings[ring])
		if routed:
			_tally_junctions(system, junction_time)
	_expect(
		system.spawned > 0,
		"drive",
		"%d cars spawned, %d retired" % [system.spawned, system.retired]
	)
	_expect(driven_m > 0.0, "drive", "%.0f m driven in %.0f s" % [driven_m, RUN_S])
	_expect(
		ran_red == 0,
		"lights",
		"no stop crossed on red: %d crossings, %d on red" % [crossed, ran_red]
	)
	if at_signals:
		_expect(crossed > 0, "lights", "some car crossed a stop line at all")
		_expect(
			held_light > 0, "lights", "some car was held by a light (%d car-ticks)" % held_light
		)
	_expect(held_car > 0, "queue", "some car was held by the car ahead (%d car-ticks)" % held_car)
	_expect(
		held_give_way > 0,
		"give way",
		"some car gave way at its line (%d car-ticks)" % held_give_way
	)
	_expect(bad_move == 0 and bad_way == 0, "graph", "every move a legal arc, every way admitted")
	_expect(
		unwitnessed == 0,
		"graph",
		"read off the graph alone, no move against a one-way, a turn ban or a U-turn"
	)
	var off_routed: int = 0
	for edge: int in system.router.admitted_edge_ids():
		off_routed += int(graph.level_of(edge) != 0)
	print(
		(
			(
				"  levels: %d car-ticks on %d of %d routed off-grade edges, %d moves off grade,"
				+ " %d between levels, %d past a turn ban"
			)
			% [off_ticks, off_edges.size(), off_routed, off_moves, level_moves, off_bans_faced]
		)
	)
	# Round the signals the ring takes in the flyovers' ramps in both regions; on
	# the back streets it reaches none, which is that run's point, not a gap.
	if at_signals and off_routed > 0:
		_expect(level_moves > 0, "levels", "some car drove a ramp between levels")
	_expect(on_stub == 0, "graph", "no car drove a road inside a junction (%d car-ticks)" % on_stub)
	_expect(rear_end == 0, "queue", "no car stood inside the one ahead (%d car-ticks)" % rear_end)
	_expect(too_fast == 0, "speed", "no car over its cruise (%d car-ticks)" % too_fast)
	_expect(
		inside_parked == 0,
		"parked",
		"no car stood inside a parked vehicle (%d car-ticks)" % inside_parked
	)
	_expect(
		passing > 0,
		"parked",
		(
			"some car moved out to pass a parked vehicle (%d car-ticks; %d held behind one)"
			% [passing, held_parked]
		)
	)
	_expect(
		bad_wink == 0 and winked > 0,
		"wink",
		(
			"every turn winked its own side, none straight on (%d turns winked, %d wrong)"
			% [winked, bad_wink]
		)
	)
	_expect(
		bad_hold == 0 and held_wink > 0,
		"wink",
		(
			"every turn still winked its side as it joined (%d held, %d dropped)"
			% [held_wink, bad_hold]
		)
	)
	_expect(
		head_on == 0,
		"parked",
		(
			"no two cars met head on (%d car-ticks; %d out over the centre line)"
			% [head_on, over_centre]
		)
	)
	print("  parked:   the longest stand behind one %.1f s" % (longest_wait.max() * TICK_S))
	if routed:
		_print_pinches(system, waited)
		var causes: Array[String] = junction_time.keys()
		causes.sort()
		for cause: String in causes:
			print("  junction: %9d car-ticks %s" % [junction_time[cause], cause])
	_expect(
		lasting_rings == 0,
		"ring",
		(
			"no ring of cars stood waiting on each other %.0f s (%d did, the longest %.1f s)"
			% [RING_S, lasting_rings, longest_ring * TICK_S]
		)
	)
	_expect(
		crossings["mid-road"].y <= MID_ROAD_MEETINGS,
		"crossing",
		(
			"no two roads are drawn over each other: %d meetings mid-road, at most %d"
			% [crossings["mid-road"].y, MID_ROAD_MEETINGS]
		)
	)
	var shut_names: PackedStringArray = []
	for edge: int in shut:
		shut_names.append("e%d %d of %d" % [edge, shut[edge], system.graph.lanes_each_way(edge)])
	print(
		(
			"  lanes: %d one-way roads drive fewer lanes beside a road coming the other way (%s)"
			% [shut.size(), ", ".join(shut_names)]
		)
	)
	_expect(
		shut_lane == 0, "lanes", "no car made for a lane that is shut (%d car-ticks)" % shut_lane
	)
	# Gated where the lights and the give-way both hold; without a light one pair
	# in seed 4 meets where two roads cross with no junction between them.
	if not routed:
		_expect(
			crossings["signalled"].x == 0,
			"give way",
			"no two cars met in a signalled junction (%d car-ticks)" % crossings["signalled"].x
		)
	else:
		_check_routed(
			system,
			off_route,
			dwelling,
			dwell_moving,
			dwell_away,
			minibus_looked,
			minibus_wrong,
			stop_lamps,
			pull_out,
			on_line
		)
	for where: String in crossings:
		print(
			(
				"  crossing: %-11s %d car-ticks in another car, %d meetings"
				% [where, crossings[where].x, crossings[where].y]
			)
		)
	print(
		(
			"  give way: %d car-ticks held, the longest stand %.1f s"
			% [held_give_way, longest_give_way * TICK_S]
		)
	)
	# The staged cars below are read every tick: the camera goes first.
	if _camera != null:
		root.remove_child(_camera)
		_camera.free()
		_camera = null
		# With no camera a car it kept in view past `retire_m` goes at once: one
		# tick, so that none of the staged cars below is on its way out.
		system.step(TICK_S)
	_check_near(system)
	_check_horn(system)
	if routed:
		var staged: Vector2i = _stage_minibuses(system)
		_expect(
			staged == Vector2i.ONE,
			"route",
			(
				"a minibus staged on a route wears green and one staged wandering red (routed %d, wandering %d)"
				% [staged.x, staged.y]
			)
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


## The horns the loop's awards draw: the car close-called, and on a docked hit the
## car with the taxi in its path or the car struck; a car's own wait does not hold
## them. `car` stands with `taxi` 6 m ahead of it.
func _check_reactions(system: TrafficSystem, car: TrafficSystem.Car, taxi: Node3D) -> void:
	# The steps before spawned new cars round the taxi, and each would answer too.
	_isolate(system, car)
	var cases: Array[Array] = [
		[Fare.Skill.CLOSE_CALL, car.obstacle, 1, "the car close-called sounds its horn"],
		[Fare.Skill.CLOSE_CALL, {}, 0, "a close call on something else does not"],
		[Fare.Skill.NEAR_MISS, car.obstacle, 0, "nor does a near miss"],
		[Fare.Skill.CRASH, {}, 1, "a crash with the taxi in its path does"],
		[Fare.Skill.BUMP, {}, 1, "and so does a collision"],
		[Fare.Skill.DRIFT, {}, 0, "a drift does not"],
	]
	var rolls: int = system._rng.state
	car.temper = 0.0
	var temper: float = car.temper
	for case: Array in cases:
		var award := Fare.Award.new(case[0], 1.0)
		award.passed = case[1]
		car.horn_wait = 99.0
		var before: int = system.horn.horns
		system.react_to(award)
		_expect(system.horn.horns == before + int(case[2]), "react", case[3])
	# `P3-79`: a pattern rolls on its own RNG, never the traffic's.
	_expect(system._rng.state == rolls, "react", "a honk's pattern moves no car's roll")
	_expect(car.temper > temper, "react", "a honk raises the car's temper")
	var presses: int = system.horn.presses
	for _tick: int in 400:
		system.horn.step(1.0 / 60.0)
	_expect(
		system.horn.idle(),
		"react",
		"every pattern plays out and frees its voice (%d presses)" % (presses)
	)
	var crash := Fare.Award.new(Fare.Skill.CRASH, -5.0)
	var forward: Vector3 = -car.pose.basis.z
	taxi.global_position = car.pose.origin - forward * 20.0
	var horns: int = system.horn.horns
	system.react_to(crash)
	_expect(system.horn.horns == horns, "react", "a crash 20 m behind it does not")
	taxi.global_position = car.pose.origin + car.pose.basis.x * 2.5
	system.react_to(crash)
	_expect(system.horn.horns == horns + 1, "react", "a crash into its flank does")
	# Heard off the loop's own signals, paid and practised alike.
	var loop: FareSystem = FareSystemScript.new()
	system._listen(loop)
	horns = system.horn.horns
	loop.practised.emit(crash)
	loop.skilled.emit(null, crash)
	_expect(
		system.horn.horns == horns + 2, "react", "the loop's awards reach it, empty or carrying"
	)
	system.fares = null
	loop.free()
	taxi.global_position = car.pose.origin + forward * 6.0


func _step_for(system: TrafficSystem, seconds: float) -> void:
	for _tick: int in int(seconds / TICK_S):
		system.step(TICK_S)


## Leave `car` the system's one live car: a car not live gives up its place.
static func _isolate(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	for other: TrafficSystem.Car in system.cars:
		if other != car:
			other.live = false


## `_step_for` with `car` the one live car: `horn.horns` counts the fleet, and
## a car spawned behind the stood one sounds its own wait into it (seed 23 on
## the two regions joined). One spawned on a tick is cleared on the next, long
## before its own `horn_after_s`; one spawned on the last is cleared by the
## next caller's `_isolate`.
func _step_alone(system: TrafficSystem, car: TrafficSystem.Car, seconds: float) -> void:
	for _tick: int in int(seconds / TICK_S):
		_isolate(system, car)
		system.step(TICK_S)


## The horn (`Q178`): a car on no signal's approach, the taxi stood in front of it.
## The drive is run on until one is under way and held by nothing: at its last
## tick every such car may be slowing for a give-way.
func _check_horn(system: TrafficSystem) -> void:
	var car: TrafficSystem.Car = null
	for _searched: int in roundi(HORN_SEARCH_S / TICK_S):
		for candidate: TrafficSystem.Car in system.cars:
			if (
				candidate.live
				and not candidate.turning
				and candidate.held == TrafficSystem.Held.NONE
				and candidate.speed > 2.0
				and system.stop_travel_m(candidate) < 0.0
			):
				car = candidate
				break
		if car != null:
			break
		system.signals.clock_s += TICK_S
		system.step(TICK_S)
	if car == null:
		_expect(false, "horn", "no car under way off a signal's approach to stage the horn on")
		return
	_isolate(system, car)
	var table: TrafficProfile = system.profile
	var taxi := Node3D.new()
	root.add_child(taxi)
	system.vehicle = taxi
	# Pulled out on it at the car's own speed, close enough to be a cut-up.
	car.speed = maxf(car.speed, 10.0)
	car.horn_wait = 0.0
	var horns: int = system.horn.horns
	taxi.global_position = car.pose.origin - car.pose.basis.z * 12.0
	system.step(TICK_S)
	_expect(car.held == TrafficSystem.Held.TAXI, "horn", "the taxi holds the car")
	_expect(system.horn.horns == horns + 1, "horn", "cut up, it sounds its horn on the tick")
	# Stood right up behind it: a car left to brake could run on round a bend, off the
	# taxi's line (seed 23).
	car.speed = 0.0
	taxi.global_position = car.pose.origin - car.pose.basis.z * 6.0
	system.step(TICK_S)
	_expect(car.speed < TrafficSystem.STOPPED_MPS, "horn", "and stands behind the taxi")
	# The wait, from both sides: nothing short of it, the horn on it, then the repeat.
	car.horn_wait = 0.0
	car.taxi_stood_s = 0.0
	horns = system.horn.horns
	_step_alone(system, car, table.horn_after_s - 0.1)
	_expect(system.horn.horns == horns, "horn", "not before horn_after_s")
	_step_alone(system, car, 0.2)
	_expect(system.horn.horns == horns + 1, "horn", "stood horn_after_s, it sounds")
	_step_alone(system, car, table.horn_repeat_s - 0.1)
	_expect(system.horn.horns == horns + 1, "horn", "not again before horn_repeat_s")
	_step_alone(system, car, 0.2)
	_expect(system.horn.horns == horns + 2, "horn", "and again after it")
	# Creeping up behind the taxi is not standing behind it.
	car.horn_wait = 0.0
	car.taxi_stood_s = 0.0
	horns = system.horn.horns
	car.held = TrafficSystem.Held.TAXI
	car.speed = 1.0
	for _tick: int in int(table.horn_after_s * 2.0 / TICK_S):
		system.horn.mind(car, 1.0, false, TICK_S)
	_expect(system.horn.horns == horns, "horn", "a car still creeping has not stood")
	car.speed = 0.0
	# A queue at a red is quiet: the wait starts when the light stops being the reason.
	car.horn_wait = 0.0
	car.taxi_stood_s = 0.0
	horns = system.horn.horns
	car.held = TrafficSystem.Held.TAXI
	for _tick: int in int(table.horn_after_s * 2.0 / TICK_S):
		system.horn.mind(car, 0.0, true, TICK_S)
	_expect(system.horn.horns == horns, "horn", "a car at a red with the taxi ahead stays quiet")
	for _tick: int in int((table.horn_after_s + 0.1) / TICK_S):
		system.horn.mind(car, 0.0, false, TICK_S)
	_expect(system.horn.horns == horns + 1, "horn", "and sounds once the light has gone")
	_check_reactions(system, car, taxi)
	print("  horn: %d sounded" % system.horn.horns)
	system.vehicle = null
	taxi.free()


## What the near miss is handed (`Q175`): a live car on its own pose with the
## velocity it really moves at, reached further by what it covers in the look,
## and no two the same id.
func _check_near(system: TrafficSystem) -> void:
	var car: TrafficSystem.Car = null
	for candidate: TrafficSystem.Car in system.cars:
		if candidate.live and not candidate.turning and candidate.speed > 2.0:
			car = candidate
			break
	if car == null:
		_expect(false, "near", "no car under way to hand the near miss")
		return
	var found: Array[Dictionary] = system.near_cars(car.pose.origin, 1.0, 0.0)
	var mine: Dictionary = {}
	for obstacle: Dictionary in found:
		if obstacle["transform"] == car.pose:
			mine = obstacle
	_expect(not mine.is_empty(), "near", "a live car is handed in on its own pose")
	if mine.is_empty():
		return
	# The earlier runs' fleets stand until the frame ends: the first run's is the
	# one the group answers with.
	if get_first_node_in_group(TrafficSystem.GROUP) == system:
		_expect(
			FareSystem.obstacles_near(self, car.pose.origin, 1.0, 0.0).has(mine),
			"near",
			"FareSystem finds it by the group, beside the parked ones"
		)
	var off := Vector3(car.speed * 2.0 + 4.0, 0.0, 0.0)
	var reached: bool = system.near_cars(car.pose.origin + off, 5.0, 2.0).has(mine)
	var short: bool = system.near_cars(car.pose.origin + off, 5.0, 0.0).has(mine)
	_expect(reached and not short, "near", "the look widens the disc by what the car covers")
	var ids: Dictionary[int, bool] = {}
	for obstacle: Dictionary in system.near_cars(car.pose.origin, 1e6, 0.0):
		ids[int(obstacle["id"])] = true
	_expect(
		ids.size() == system.near_cars(car.pose.origin, 1e6, 0.0).size(),
		"near",
		"no two cars share an id (%d live)" % ids.size()
	)
	var velocity: Vector3 = mine["velocity"]
	var was: Vector3 = car.pose.origin
	var speed: float = car.speed
	system.step(TICK_S)
	var moved: Vector3 = car.pose.origin - was
	_expect(
		moved.dot(velocity) > 0.0 and is_equal_approx(velocity.length(), speed),
		"near",
		"its velocity is the way it moves, at its speed (%.1f m/s)" % speed
	)


## The parked vehicle standing on `car`'s road or the road its turn joins whose
## plan box `car`'s overlaps by more than `INSIDE_M`, or null.
func _inside_parked(system: TrafficSystem, car: TrafficSystem.Car) -> Node:
	var extent: AABB = system.extent_of(car)
	var mine: Array[Vector2] = _plan_box(car.pose, extent)
	for edge: int in [car.edge, car.next_edge]:
		for parked: TrafficSystem.Parked in system.parked_on(edge):
			if not parked.standing():
				continue
			var obstacle: Dictionary = parked.layer.obstacle_of(parked.index)
			var theirs: Array[Vector2] = _plan_box(obstacle["transform"], obstacle["extent"])
			if _overlap(mine, theirs) > INSIDE_M:
				return parked.layer
	return null


## The cars standing behind a parked vehicle at the end of the routed drive,
## `PINCH_STOOD_S` or longer, a line each (printed, not gated): on its own road
## or at its join into the next, the turn's side, and the widest room across
## its way's half of the road clear of every standing footprint in that stretch
## against what the car needs, its width and `side_clear_m` each side. Then the
## routed vehicles still on their routes, by what holds them.
func _print_pinches(system: TrafficSystem, waited: Array[int]) -> void:
	var lines: PackedStringArray = []
	for index: int in system.cars.size():
		var car: TrafficSystem.Car = system.cars[index]
		if not car.live or waited[index] * TICK_S < PINCH_STOOD_S:
			continue
		var on_road: bool = (
			not car.turning
			and (
				system._parked_ahead(car, car.lane)
				or car.next_edge < 0
				or car.leave_m - car.s - car.half_length > system.profile.look_m
			)
		)
		var edge: int = car.edge if on_road else car.next_edge
		var along: bool = car.along if on_road else car.next_along
		var from_m: float = car.s - car.half_length if on_road else car.join_m
		var to_m: float = (
			car.s + car.half_length + system.profile.pass_look_m
			if on_road
			else car.join_m + system.profile.look_m
		)
		var room: Vector2 = _widest_room(system, edge, along, from_m, to_m)
		var need: float = 2.0 * (car.half_width + system.profile.side_clear_m)
		var line: String = (
			"    car %d %s on e%d %s, side %d, %d lanes: room %.2f m of %.2f at lane %.2f"
			% [
				index,
				"routed" if car.route != null else "wandering",
				edge,
				"road" if on_road else "join",
				car.turn_side,
				system.graph.lanes_each_way(edge),
				room.x,
				need,
				room.y,
			]
		)
		lines.append(line)
	print("  pinch:    %d cars stood %.0f s or more behind parking" % [lines.size(), PINCH_STOOD_S])
	for line: String in lines:
		print(line)
	var held: Dictionary[String, int] = {}
	for car: TrafficSystem.Car in system.cars:
		if car.live and car.route != null:
			var why: String = TrafficSystem.Held.find_key(car.held)
			held[why] = held.get(why, 0) + 1
	print("  pinch:    routed vehicles on their routes at the end, by hold: %s" % held)


## The widest stretch across `edge`'s way `along`, kerb to its half's edge (the
## whole road one way), clear of every standing footprint between travel metres
## `from_m` and `to_m`: `x` its width in metres, `y` its middle in lane
## positions; `(INF, -1)` where nothing stands there.
static func _widest_room(
	system: TrafficSystem, edge: int, along: bool, from_m: float, to_m: float
) -> Vector2:
	var length_m: float = system.graph.plan_length_of(edge)
	var blocks: Array[Vector2] = []
	var lane_m: float = 0.0
	for parked: TrafficSystem.Parked in system.parked_on(edge):
		var span: Vector2 = parked.span(along, length_m)
		if parked.standing() and span.y > from_m and span.x < to_m:
			blocks.append(parked.across_along if along else parked.across_against)
			lane_m = parked.lane_m
	if lane_m <= 0.0:
		return Vector2(INF, -1.0)
	var high: float = (
		float(system.graph.lane_positions(edge)) - 0.5
		if system.graph.is_one_way(edge)
		else float(system.graph.lanes_each_way(edge)) - 0.5
	)
	blocks.sort_custom(func(a: Vector2, b: Vector2) -> bool: return a.x < b.x)
	blocks.append(Vector2(high, high))
	var best := Vector2(0.0, -1.0)
	var at: float = -0.5
	for block: Vector2 in blocks:
		var open: float = minf(block.x, high) - at
		if open * lane_m > best.x:
			best = Vector2(open * lane_m, at + open * 0.5)
		at = maxf(at, block.y)
	return best


## Whether lamp `bits` show a turn's indicator (`side` 1 left, -1 right) and not
## the other — or neither for straight on.
static func _winks_side(side: int, bits: int) -> bool:
	var left: bool = bits & TrafficSystem.LAMP_LEFT != 0
	var right: bool = bits & TrafficSystem.LAMP_RIGHT != 0
	match side:
		1:
			return left and not right
		-1:
			return right and not left
	return not left and not right


## Pairs of cars on one edge, opposite ways, off the turn, whose plan boxes
## overlap.
static func _head_ons(system: TrafficSystem) -> int:
	var found: int = 0
	var live: Array[TrafficSystem.Car] = []
	for car: TrafficSystem.Car in system.cars:
		if car.live and not car.turning:
			live.append(car)
	for a: int in live.size():
		for b: int in range(a + 1, live.size()):
			var one: TrafficSystem.Car = live[a]
			var two: TrafficSystem.Car = live[b]
			if one.edge != two.edge or one.along == two.along:
				continue
			var mine: Array[Vector2] = _plan_box(one.pose, system.extent_of(one))
			var theirs: Array[Vector2] = _plan_box(two.pose, system.extent_of(two))
			if _overlap(mine, theirs) > INSIDE_M:
				found += 1
	return found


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


static func _ring_line(system: TrafficSystem, ring: PackedInt32Array) -> String:
	var cars: PackedStringArray = []
	for id: int in ring:
		var car: TrafficSystem.Car = system.cars[id]
		cars.append(
			(
				"car %d %s on e%d for e%d, %s, waits on %d"
				% [
					id,
					system.kind_name(car),
					car.edge,
					car.next_edge,
					TrafficSystem.Held.find_key(car.held),
					car.waits_on
				]
			)
		)
	return "; ".join(cars)


## Where the cars' waiting goes this tick, into `tally` in car-ticks: a
## measurement, printed and never gated. Every car held by a light, the car
## ahead or a give-way is counted under what its wait ends at (`_wait_root`),
## and a car stood in its turn is in the box.
static func _tally_junctions(system: TrafficSystem, tally: Dictionary[String, int]) -> void:
	var stood: Array[TrafficSystem.Car] = []
	for car: TrafficSystem.Car in system.cars:
		if not car.live or car.knocked:
			continue
		if car.turning and car.speed < TrafficSystem.STOPPED_MPS:
			stood.append(car)
			var lit: bool = system.stop_travel_m(car) >= 0.0
			_count(tally, "stood in the box %s" % ("at a signal" if lit else "with no signal"))
	for car: TrafficSystem.Car in system.cars:
		if not car.live or car.knocked:
			continue
		if car.held in WAITS:
			_count(tally, "waiting on %s" % _wait_root(system, car, stood))


static func _count(tally: Dictionary[String, int], cause: String) -> void:
	tally[cause] = tally.get(cause, 0) + 1


## What `car`'s wait ends at, followed car to car: from a car held by the one
## ahead to that one, and from a car keeping a junction clear to the queued car
## past it. A car ahead stood in its turn ends the chain: it is in the box. A
## chain that comes back to a car already on it is a ring: no car on
## it can move until another does.
static func _wait_root(
	system: TrafficSystem, car: TrafficSystem.Car, stood: Array[TrafficSystem.Car]
) -> String:
	var seen: Dictionary[int, bool] = {}
	var at: TrafficSystem.Car = car
	while true:
		if seen.has(at.id):
			return "a ring"
		seen[at.id] = true
		var next: TrafficSystem.Car = null
		match at.held:
			TrafficSystem.Held.LIGHT:
				return "a red"
			TrafficSystem.Held.PARKED:
				return "parking"
			TrafficSystem.Held.DWELL:
				return "a stop"
			TrafficSystem.Held.CAR:
				next = _car_ahead(system, at)
				if next == null:
					return "a car it cannot be traced to"
				if next.turning and stood.has(next):
					return "a car stood in the box"
			TrafficSystem.Held.GIVE_WAY:
				if not at.turning and at.next_edge >= 0:
					next = system._queued_past_join(at)
				if next == null:
					return _give_way_to(system, at, stood)
			_:
				return "a car under way"
		at = next
	return ""


## The nearest car ahead of `car` on its road and in its lane; with none, the
## car in the turn `car` takes next, or the last car on the road and lane that
## turn joins; or null.
static func _car_ahead(system: TrafficSystem, car: TrafficSystem.Car) -> TrafficSystem.Car:
	var lead: TrafficSystem.Car = null
	var road: int = car.next_edge if car.turning else car.edge
	var along: bool = car.next_along if car.turning else car.along
	var lane: float = car.next_lane if car.turning else car.lane
	var from_m: float = car.join_m if car.turning else car.s
	for hop: int in 2:
		if road < 0:
			break
		for other: TrafficSystem.Car in system._cars_on(road):
			if other == car or not other.live:
				continue
			# In its turn onto this road and lane, it stands at its join.
			var onto: bool = other.turning and other.next_edge == road
			var here: bool = not other.turning and other.edge == road
			if not onto and not here:
				continue
			var its_along: bool = other.next_along if onto else other.along
			var its_lane: float = other.next_lane if onto else other.lane
			var its_m: float = other.join_m if onto else other.s
			if its_along != along or not TrafficSystem.same_lane(its_lane, lane):
				continue
			if its_m > from_m and (lead == null or its_m < _ahead_m(lead, road)):
				lead = other
		if lead != null or car.turning:
			break
		road = car.next_edge
		along = car.next_along
		lane = car.next_lane
		from_m = -INF
	return lead


## Where `other` is along `road`: at its join while it turns onto it.
static func _ahead_m(other: TrafficSystem.Car, road: int) -> float:
	return other.join_m if other.turning and other.next_edge == road else other.s


static func _give_way_to(
	system: TrafficSystem, car: TrafficSystem.Car, stood: Array[TrafficSystem.Car]
) -> String:
	var near_m: float = system.profile.give_way_look_m * 2.0 + system.profile.look_m
	for other: TrafficSystem.Car in stood:
		if (
			other != car
			and absf(other.pose.origin.y - car.pose.origin.y) <= TrafficSystem.LEVEL_APART_M
			and RoadGraph.plan_distance(other.pose.origin, car.pose.origin) <= near_m
		):
			return "a car stood in the box"
	return "traffic under way at a give-way"


## Pairs of live cars on one level whose plan boxes overlap — two cars in one
## another — into `found`: where neither is in its turn and they are on two
## roads, "mid-road" (two carriageways drawn over each other, `Q306`); else in a
## junction, by whether either turns off a signalled approach. `x` car-ticks,
## `y` meetings (a pair's first tick in).
## `overlapping` carries the pairs in one another between ticks.
static func _count_crossings(
	system: TrafficSystem, found: Dictionary[String, Vector2i], overlapping: Dictionary[int, bool]
) -> void:
	var now: Dictionary[int, bool] = {}
	var cars: Array[TrafficSystem.Car] = system.cars
	var boxes: Array[Array] = []
	for car: TrafficSystem.Car in cars:
		boxes.append(_plan_box(car.pose, system.extent_of(car)) if car.live else [])
	for a: int in cars.size():
		var one: TrafficSystem.Car = cars[a]
		if not one.live:
			continue
		for b: int in range(a + 1, cars.size()):
			var two: TrafficSystem.Car = cars[b]
			if not two.live:
				continue
			var mid_road: bool = not one.turning and not two.turning
			# On one road they are `_rear_ends`' and `_head_ons`'.
			if mid_road and one.edge == two.edge:
				continue
			# One on a deck over the other is not a meeting (seeds 4 and 7, Wan Chai alone).
			if absf(one.pose.origin.y - two.pose.origin.y) > TrafficSystem.LEVEL_APART_M:
				continue
			if _overlap(boxes[a], boxes[b]) <= INSIDE_M:
				continue
			var where: String = "mid-road" if mid_road else "unsignalled"
			for car: TrafficSystem.Car in [one, two]:
				if car.turning and system.stop_travel_m(car) >= 0.0:
					where = "signalled"
			var key: int = a * cars.size() + b
			now[key] = true
			if not overlapping.has(key):
				for car: TrafficSystem.Car in [one, two]:
					print(
						(
							"  meeting: %s e%d at %.1f of %.1f m, lane %.2f, %s"
							% [
								where,
								car.edge,
								car.s,
								car.length_m,
								car.lane,
								system.kind_name(car)
							]
						)
					)
			found[where] += Vector2i(1, 0 if overlapping.has(key) else 1)
	overlapping.assign(now)


## The routed fleet's own checks, after a drive with it (`P3-78`).
func _check_routed(
	system: TrafficSystem,
	off_route: int,
	dwelling: int,
	dwell_moving: int,
	dwell_away: int,
	minibus_looked: int,
	minibus_wrong: int,
	stop_lamps: Vector2i,
	pull_out: Vector2i,
	on_line: Vector2i,
) -> void:
	print(
		(
			"  route: %d routes resident, %d placed; stops %d served, %d driven past, %d unreachable"
			% [
				system.bus_routes.routes.size(),
				system.routed_spawned,
				system.stops_served,
				system.stops_missed,
				system.stops_unreachable,
			]
		)
	)
	_expect(system.routed_spawned > 0, "route", "the routed fleet was placed on its routes")
	# Gated in every region since `Q295`: Causeway Bay's, printed from `Q289`,
	# served none behind fill cars on its stops' own roads.
	_expect(system.stops_served > 0, "route", "some routed vehicle drove to its stop and stood")
	_expect(
		off_route == 0,
		"route",
		"a routed vehicle plans the move its stop's search takes (%d car-ticks off)" % off_route
	)
	_expect(
		dwelling > 0 and dwell_moving == 0,
		"route",
		(
			"a dwelling vehicle stands still (%d car-ticks dwelling, %d moving)"
			% [dwelling, dwell_moving]
		)
	)
	_expect(
		dwell_away == 0,
		"route",
		(
			"a dwelling vehicle stands with its front at its stop's pole (%d car-ticks away)"
			% dwell_away
		)
	)
	_expect(
		stop_lamps.x > 0 and stop_lamps.y == 0,
		"route",
		(
			"a dwelling vehicle shows its brake lamps and left indicator (%d car-ticks, %d wrong)"
			% [stop_lamps.x, stop_lamps.y]
		)
	)
	print(
		(
			(
				"  kerb: %d kerbside stops picked (%d on a no-stopping line), %d stood at, "
				+ "%d driven past"
			)
			% [system.kerb_picked, system.kerb_unlawful, system.kerb_served, system.kerb_missed]
		)
	)
	_expect(
		on_line.y == 0,
		"route",
		(
			"only a red minibus or a taxi stops on a no-stopping line (%d did, %d others)"
			% [on_line.x, on_line.y]
		)
	)
	_expect(system.kerb_served > 0, "route", "some minibus or taxi stood at a kerbside stop")
	_expect(
		pull_out.x > 0 and pull_out.y == 0,
		"route",
		(
			"a vehicle pulling away from its stop winks right (%d departures, %d wrong)"
			% [pull_out.x, pull_out.y]
		)
	)
	# Every tick of the drive, not its last: the census draws a wandering minibus
	# rarely (`Q186`), and the six routed slots may all draw a bus (seed 23 once the
	# MTR exits moved the parked fleet), so the drive may see none: `_stage_minibuses`
	# spawns one of each after the staged checks (`Q270`).
	_expect(
		minibus_wrong == 0,
		"route",
		(
			"a routed minibus wears green and a wandering one red as driven (%d car-ticks, %d wrong)"
			% [minibus_looked, minibus_wrong]
		)
	)


## A minibus spawned on a route and one drawn wandering, each by the fleet's own
## spawn: a routed slot retired and placed at a stop of a minibus route, a
## wandering car retired and redrawn at the first life its mix draws a minibus.
## 1 where each was drawn a minibus in its own livery, else 0. It leaves the fleet
## changed: the drive's last step.
static func _stage_minibuses(system: TrafficSystem) -> Vector2i:
	var minibus: int = system._kinds.find(MINIBUS)
	var found := Vector2i.ZERO
	if minibus < 0:
		return found
	var fleet: TrafficRouted = system.route_fleet
	var pool: Array[Vector2i] = []
	for at: Vector2i in fleet._spawn_pool:
		if system.bus_routes.routes[at.x].kind == MINIBUS:
			pool.append(at)
	# Mid-ring from each stop in turn: the one stop offered, so the draw is that stop.
	var ring_m: float = (system.profile.spawn_min_m + system.profile.spawn_max_m) * 0.5
	fleet._spawn_weights = PackedFloat32Array([1.0])
	for car: TrafficSystem.Car in system.cars:
		if not car.routed or pool.is_empty():
			continue
		system._retire(car)
		for at: Vector2i in pool:
			var stop: BusRoutes.Stop = system.bus_routes.routes[at.x].stops[at.y]
			var length_m: float = system.graph.plan_length_of(stop.edge)
			var pole: Vector3 = system.graph.lane_at(
				stop.edge, TrafficSystem._edge_m(stop.travel_m, length_m, stop.along), stop.along
			)
			fleet._spawn_pool.assign([at])
			fleet.try_spawn(car, pole + Vector3.RIGHT * ring_m)
			if car.live:
				break
		found.x = int(car.live and _wears(car, minibus, system.profile.route_liveries))
		break
	for car: TrafficSystem.Car in system.cars:
		if car.routed or car.kind == minibus:
			continue
		for lives: int in 64:
			if system.fleet_mix.kind_for(car.id, lives) == minibus:
				system._retire(car)
				system._redraw(car, lives)
				found.y = int(_wears(car, minibus, system.profile.wander_liveries))
				return found
	return found


## Whether `car` is a `minibus` in `liveries`' minibus colour.
static func _wears(
	car: TrafficSystem.Car, minibus: int, liveries: Dictionary[String, PackedColorArray]
) -> bool:
	return car.kind == minibus and car.livery.is_equal_approx(Color(liveries[MINIBUS][0], 1.0))


## A box's plan rectangle: its centre, then its two half-axes.
static func _plan_box(at: Transform3D, extent: AABB) -> Array[Vector2]:
	var centre: Vector3 = at * extent.get_center()
	var x: Vector3 = at.basis.x * extent.size.x * 0.5
	var z: Vector3 = at.basis.z * extent.size.z * 0.5
	return [Vector2(centre.x, centre.z), Vector2(x.x, x.z), Vector2(z.x, z.z)]


## How far two plan rectangles interpenetrate along their least-separating
## axis (separating axes), or a negative number where they are apart.
static func _overlap(a: Array[Vector2], b: Array[Vector2]) -> float:
	var least: float = INF
	for axis: Vector2 in [a[1], a[2], b[1], b[2]]:
		var unit: Vector2 = axis.normalized()
		var reach_a: float = absf(a[1].dot(unit)) + absf(a[2].dot(unit))
		var reach_b: float = absf(b[1].dot(unit)) + absf(b[2].dot(unit))
		var apart: float = absf((b[0] - a[0]).dot(unit))
		least = minf(least, reach_a + reach_b - apart)
	return least


## The node a car leaves `way` (edge, 1 along) by.
static func _exit_node(graph: RoadGraph, way: Vector2i) -> int:
	return graph.to_node_of(way.x) if way.y == 1 else graph.from_node_of(way.x)


## The node a car joins `way` (edge, 1 along) at.
static func _entry_node(graph: RoadGraph, way: Vector2i) -> int:
	return graph.from_node_of(way.x) if way.y == 1 else graph.to_node_of(way.x)


## Whether the graph alone lets a car drive `way` (edge, 1 along): an edge the
## lane bar routes, and a one-way only its signed way (`P4-4`).
static func _witness_way(graph: RoadGraph, way: Vector2i) -> bool:
	return graph.is_routable(way.x) and (way.y == 1 or not graph.is_one_way(way.x))


## Whether the graph alone allows leaving `from` onto `to`: the two meet at the
## node left by, `to` may be driven its way, it is not `from` turned round, and
## the source bans no such turn (`P4-4`). It reads no router, so it is a second
## witness to `_legal_chain` rather than the same answer asked twice.
static func _witness_move(graph: RoadGraph, from: Vector2i, to: Vector2i) -> bool:
	var node: int = _exit_node(graph, from)
	return (
		node == _entry_node(graph, to)
		and to.x != from.x
		and _witness_way(graph, to)
		and not graph.is_turn_banned(from.x, node, to.x)
	)


## Every published turn ban the graph holds, as (from edge, via node, to edge):
## `RoadGraph` answers a ban only when asked, so the edges at each node are asked.
static func _turn_bans(graph: RoadGraph) -> Array[Vector3i]:
	var at_node: Dictionary[int, PackedInt32Array] = {}
	for edge: int in graph.edge_ids():
		for node: int in [graph.from_node_of(edge), graph.to_node_of(edge)]:
			if not at_node.has(node):
				at_node[node] = PackedInt32Array()
			at_node[node].append(edge)
	var found: Array[Vector3i] = []
	for node: int in at_node:
		for from: int in at_node[node]:
			for to: int in at_node[node]:
				if graph.is_turn_banned(from, node, to) and not found.has(Vector3i(from, node, to)):
					found.append(Vector3i(from, node, to))
	return found


## Whether `router` drives `edge` some way that leaves it by `node` (or, with
## `leaving` false, joins it at `node`). Both ways are asked: an edge can start
## and end at one node.
static func _routed_at(
	router: RoadRouter, graph: RoadGraph, edge: int, node: int, leaving: bool
) -> bool:
	for along: int in [1, 0]:
		var way := Vector2i(edge, along)
		var at: int = _exit_node(graph, way) if leaving else _entry_node(graph, way)
		if at == node and router.admits_way(edge, along == 1):
			return true
	return false


## Whether `from`, through each of `via` in turn, to `to` is a chain of legal
## arcs.
static func _legal_chain(
	router: RoadRouter, from: Vector2i, via: Array[Vector2i], to: Vector2i
) -> bool:
	var here: Vector2i = from
	for step: Vector2i in via + [to]:
		if not router.moves_from(here.x, here.y == 1).has(step):
			return false
		here = step
	return true


## Pairs of cars on one edge one way, off the turn, closer than their
## half-lengths.
static func _rear_ends(system: TrafficSystem) -> int:
	var found: int = 0
	var live: Array[TrafficSystem.Car] = []
	for car: TrafficSystem.Car in system.cars:
		if car.live and not car.turning:
			live.append(car)
	for a: int in live.size():
		for b: int in range(a + 1, live.size()):
			var one: TrafficSystem.Car = live[a]
			var two: TrafficSystem.Car = live[b]
			if one.edge != two.edge or one.along != two.along:
				continue
			if not TrafficSystem.same_lane(one.lane, two.lane):
				continue
			if absf(one.s - two.s) < one.half_length + two.half_length:
				found += 1
	return found


## Every arc the traffic's router offers, read off the graph alone (`P4-4`): the
## drive meets a ban on a deck a few times and its pick seldom lands on the
## banned arc, so a router that dropped one would pass there. Here every way the
## legal profile drives is walked, every move it offers must be one
## `_witness_move` allows, and every published ban in reach — both ways routed
## and meeting at the ban's node — must be missing from the moves.
func _check_arcs(graph: RoadGraph) -> void:
	var router := RoadRouter.new(graph, RoadRouter.Profile.legal())
	var arcs: int = 0
	var off_arcs: int = 0
	var unwitnessed: int = 0
	var offered: Dictionary[Vector3i, bool] = {}
	for edge: int in router.admitted_edge_ids():
		for along: int in [1, 0]:
			if not router.admits_way(edge, along == 1):
				continue
			var from := Vector2i(edge, along)
			for to: Vector2i in router.moves_from(edge, along == 1):
				arcs += 1
				off_arcs += int(graph.level_of(edge) != 0 or graph.level_of(to.x) != 0)
				offered[Vector3i(edge, _exit_node(graph, from), to.x)] = true
				if not _witness_move(graph, from, to):
					unwitnessed += 1
					_problem("router offers %s -> %s, an arc the graph forbids" % [from, to])
	var in_reach: int = 0
	var off_in_reach: int = 0
	var offered_banned: int = 0
	for ban: Vector3i in _turn_bans(graph):
		if (
			ban.x == ban.z
			or not _routed_at(router, graph, ban.x, ban.y, true)
			or not _routed_at(router, graph, ban.z, ban.y, false)
		):
			continue
		in_reach += 1
		off_in_reach += int(graph.level_of(ban.x) != 0 or graph.level_of(ban.z) != 0)
		if offered.has(ban):
			offered_banned += 1
			_problem("router offers banned turn %d -> %d -> %d" % [ban.x, ban.y, ban.z])
	_expect(
		arcs > 0 and unwitnessed == 0,
		"arcs",
		"every one of %d routed arcs (%d off grade) the graph alone allows" % [arcs, off_arcs]
	)
	_expect(
		offered_banned == 0,
		"arcs",
		"none of %d turn bans in reach (%d off grade) offered" % [in_reach, off_in_reach]
	)


## `lane_at` against `nearest_edge`'s lane centre at each edge's middle, both
## ways on a two-way edge. Where the query resolves another edge (a junction's
## stub nearer the point), the edge is skipped and not counted.
func _check_lane(graph: RoadGraph) -> void:
	var compared: int = 0
	var worst: float = 0.0
	for edge: int in graph.edge_ids():
		var length: float = graph.plan_length_of(edge)
		if length <= 0.0 or not graph.is_drivable(edge):
			continue
		var a: Vector3 = graph.point_at(edge, 0.49)
		var b: Vector3 = graph.point_at(edge, 0.51)
		var middle: Vector3 = graph.point_at(edge, 0.5)
		for along: bool in [true, false]:
			if not along and graph.is_one_way(edge):
				continue
			var hit: RoadGraph.Hit = graph.nearest_edge(
				middle, (b - a) * (1.0 if along else -1.0), 5.0
			)
			if hit.edge_id != edge or hit.along != along:
				continue
			var placed: Vector3 = graph.lane_at(edge, length * hit.t, along)
			worst = maxf(worst, RoadGraph.plan_distance(placed, hit.lane_centre))
			compared += 1
	_expect(
		compared > 0 and worst < 0.01,
		"lane",
		"lane_at agrees with Hit.lane_centre on %d ways, worst %.4f m" % [compared, worst]
	)


## The camera's rules (`Q214`, the user's ask 2026-11-14: "chasing a car just
## passed us should be possible", "no cars should just suddenly show up"), with
## a camera staged at the signals looking down +x — the seeded drives above run
## with none, and must, so it leaves the tree before they start.
func _check_view(graph: RoadGraph, table: TrafficProfile) -> void:
	var system: TrafficSystem = TrafficScript.new()
	system.hour_override = PEAK_HOUR
	system.bus_routes = BusRoutes.new()
	if not system.setup(graph, table, SEEDS[0]):
		_fail("view", "the shipped table and city carry no traffic")
		system.free()
		return
	root.add_child(system)
	var eye: Vector3 = _signal_centre(system.signals.plan) + Vector3.UP * VIEW_EYE_M
	var ahead := Vector3(1.0, 0.0, 0.0)
	var foot := Vector3(eye.x, eye.y - VIEW_EYE_M, eye.z)
	var camera := Camera3D.new()
	camera.far = 400.0
	root.add_child(camera)
	camera.look_at_from_position(eye, eye + ahead)
	camera.make_current()
	system._read_view()
	var seen_min: float = table.spawn_seen_min_m
	_expect(
		system.placed_fade(foot + ahead * (seen_min - 20.0)) < 0.0,
		"view",
		"a car is not placed in view nearer than spawn_seen_min_m"
	)
	_expect(
		is_equal_approx(system.placed_fade(foot + ahead * (seen_min + 20.0)), 0.0),
		"view",
		"one placed in view past it starts faded out"
	)
	_expect(
		is_equal_approx(system.placed_fade(foot - ahead * (seen_min - 20.0)), 1.0),
		"view",
		"and one placed behind the camera starts whole"
	)
	# A wall between the camera and a near place: the city's hides it, a car's not.
	var wall_at: Vector3 = foot + ahead * 40.0 + Vector3.UP * 2.0
	var city: StaticBody3D = _wall("tile_9_collision", wall_at)
	system.add_child(city)
	_expect(
		is_equal_approx(system.placed_fade(foot + ahead * 80.0), 1.0),
		"view",
		"a car is placed in view behind a building (a `_collision` body)"
	)
	system.remove_child(city)
	city.free()
	var car_body: StaticBody3D = _wall("car_99", wall_at)
	system.add_child(car_body)
	_expect(system.placed_fade(foot + ahead * 80.0) < 0.0, "view", "but not behind another vehicle")
	system.remove_child(car_body)
	car_body.free()
	_expect(TrafficSystem.fade_bits(1.0) == 0, "view", "a whole car writes no fade bits")
	_expect(
		TrafficSystem.fade_bits(0.0) == TrafficSystem.FADE_BIT * TrafficSystem.FADE_STEPS,
		"view",
		"a car faded out writes every step"
	)
	_expect(
		TrafficSystem.fade_bits(0.0) & (TrafficSystem.FADE_BIT - 1) == 0,
		"view",
		"and none of the lamps' bits"
	)
	# Retirement, a car stood by hand. `here` is the camera's foot: the ring's
	# centre is the taxi, and the camera rides behind it.
	var car := TrafficSystem.Car.new()
	car.half_length = 2.3
	car.live = true
	var kept_s: float = 2.0
	car.pose = Transform3D(Basis(), foot + ahead * (table.retire_m + 40.0))
	_expect(
		not _retired_within(system, car, foot, kept_s),
		"view",
		"a car in view past retire_m is kept, so the taxi can chase it"
	)
	car.pose = Transform3D(Basis(), foot - ahead * (table.retire_m + 40.0))
	var gone_s: float = _retired_after(system, car, foot, kept_s)
	_expect(
		gone_s >= table.retire_unseen_s - TICK_S and gone_s <= table.retire_unseen_s + TICK_S,
		"view",
		"one out of view past it leaves after retire_unseen_s, not at once (%.2f s)" % gone_s
	)
	car.unseen_s = 0.0
	car.pose = Transform3D(Basis(), foot - ahead * (table.retire_m - 40.0))
	_expect(not _retired_within(system, car, foot, kept_s), "view", "and one inside it stays")
	car.pose = Transform3D(Basis(), foot + ahead * (camera.far - table.retire_far_margin_m + 10.0))
	gone_s = _retired_after(system, car, foot, kept_s)
	_expect(
		car.leaving and gone_s >= table.fade_out_s - TICK_S * 2.0,
		"view",
		"one in view near the camera's far fades out before it leaves (%.2f s)" % gone_s
	)
	car.leaving = false
	car.fade = 0.0
	car.pose = Transform3D(Basis(), foot + ahead * 100.0)
	var faded_s: float = 0.0
	while car.fade < 1.0 and faded_s < kept_s:
		system._step_view(car, foot, TICK_S)
		faded_s += TICK_S
	_expect(
		absf(faded_s - table.fade_in_s) <= TICK_S * 2.0,
		"view",
		"a car placed in view fades in over fade_in_s (%.2f s)" % faded_s
	)
	# The fleet driven with the camera on: no car placed in view inside the bar.
	system.centre = foot
	var lives: Dictionary[int, int] = {}
	var placed: int = 0
	var placed_in_view: int = 0
	var placed_near: int = 0
	for _tick: int in roundi(30.0 / TICK_S):
		system.step(TICK_S)
		for other: TrafficSystem.Car in system.cars:
			if not other.live or lives.get(other.id, 0) == other.lives:
				continue
			lives[other.id] = other.lives
			placed += 1
			if system.seen(other.pose.origin, system._reach_m):
				placed_in_view += 1
				if other.pose.origin.distance_to(eye) < seen_min:
					placed_near += 1
	_expect(placed > 0, "view", "the fleet is placed with a camera on")
	_expect(
		placed_near == 0,
		"view",
		"no car is placed in view nearer than %.0f m (%d were)" % [seen_min, placed_near]
	)
	print(
		(
			"  view: %d placed in 30 s, %d in view past %.0f m fading in"
			% [placed, placed_in_view, seen_min]
		)
	)
	root.remove_child(camera)
	camera.free()
	_drop(system)


## The batches draw only what the camera can see, or a car's shadow can (`Q286`):
## cars stood by hand in and out of a camera's view, swapped in their batch with
## their livery and pose, and a car behind the camera kept for its shadow only
## while a low sun throws it into view and within the sun's reach.
func _check_cull(graph: RoadGraph, table: TrafficProfile) -> void:
	var system: TrafficSystem = TrafficScript.new()
	system.hour_override = PEAK_HOUR
	system.bus_routes = BusRoutes.new()
	if not system.setup(graph, table, SEEDS[0]):
		_fail("cull", "the shipped table and city carry no traffic")
		system.free()
		return
	root.add_child(system)
	var foot: Vector3 = _signal_centre(system.signals.plan)
	var eye: Vector3 = foot + Vector3.UP * VIEW_EYE_M
	var ahead := Vector3(1.0, 0.0, 0.0)
	var camera := Camera3D.new()
	camera.far = 400.0
	root.add_child(camera)
	camera.look_at_from_position(eye, eye + ahead * 10.0 - Vector3.UP * 1.5)
	camera.make_current()
	# Alternately ahead and behind, so the cull has cars to swap past each other.
	var kind: int = system.cars[0].kind
	var stood: Array[TrafficSystem.Car] = []
	for index: int in 6:
		var car: TrafficSystem.Car = system.cars[index]
		var along: float = (30.0 + 10.0 * index) * (1.0 if index % 2 == 0 else -1.0)
		car.kind = kind
		car.live = true
		car.pose = Transform3D(Basis(), foot + ahead * along)
		car.posed_at = car.pose
		car.livery = Color(0.1 * index, 0.5, 0.25, 0.0)
		system._take_slot(car)
		stood.append(car)
	var batch: MultiMesh = system._batches[kind]
	system.cull_to(camera)
	# Headless, the batch keeps no buffer to read back: what a swap writes is
	# proved in frames (`Q286`), and here the record each write follows.
	var misdrawn: int = 0
	for index: int in stood.size():
		var car: TrafficSystem.Car = stood[index]
		if system.drawn_now(car) != (index % 2 == 0) or not system.draws(car):
			misdrawn += 1
	_expect(misdrawn == 0, "cull", "the cars ahead are drawn, those behind hold a slot undrawn")
	# The margin: a point just outside a side of the view is drawn, one well out not.
	var side: Plane = camera.get_frustum()[4]
	var edge: Vector3 = side.project(foot + ahead * 50.0 + Vector3.UP * VIEW_EYE_M)
	var near_box := AABB(edge + side.normal * (table.cull_margin_m * 0.5), Vector3.ONE * 0.01)
	var far_box := AABB(edge + side.normal * (table.cull_margin_m * 2.0), Vector3.ONE * 0.01)
	_expect(system._meets_view(near_box), "cull", "a box within cull_margin_m of the view is drawn")
	_expect(not system._meets_view(far_box), "cull", "one further out is not")
	# A car just behind the camera, and a sun low behind it.
	var behind: TrafficSystem.Car = stood[1]
	behind.pose = Transform3D(Basis(), foot - ahead * 6.0)
	behind.posed_at = behind.pose
	system._write_instance(behind)
	system.cull_to(camera)
	_expect(
		not system.drawn_now(behind), "cull", "a car behind the camera with no sun is not drawn"
	)
	var rig := LightingRig.new()
	var sun := DirectionalLight3D.new()
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 100.0
	sun.basis = Basis.looking_at(Vector3(1.0, -0.1, 0.0).normalized())
	rig.add_child(sun)
	root.add_child(rig)
	system.cull_to(camera)
	_expect(
		system.drawn_now(behind), "cull", "but is under a low sun throwing its shadow into view"
	)
	system._cull_eye = eye + Vector3.UP * 200.0
	_expect(
		not system._cull_keeps(behind), "cull", "and not where the shadow is past the sun's reach"
	)
	sun.basis = Basis.looking_at(Vector3(1.0, 0.1, 0.0).normalized())
	system.cull_to(camera)
	_expect(not system.drawn_now(behind), "cull", "nor with the sun under the horizon")
	# A car placed between two culls draws the whole batch until the next.
	var late: TrafficSystem.Car = system.cars[6]
	late.kind = kind
	late.live = true
	late.pose = Transform3D(Basis(), foot - ahead * 90.0)
	late.posed_at = late.pose
	system._take_slot(late)
	_expect(
		batch.visible_instance_count == system._shown[kind].size(),
		"cull",
		"a car placed after a cull is drawn until the next one"
	)
	stood.append(late)
	for car: TrafficSystem.Car in stood:
		system._drop_slot(car)
		car.live = false
	root.remove_child(rig)
	rig.free()
	root.remove_child(camera)
	camera.free()
	_drop(system)


## A 10 m box named `name`, standing at `at`.
static func _wall(name: String, at: Vector3) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = name
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(1.0, 10.0, 10.0)
	shape.shape = box
	body.add_child(shape)
	body.position = at
	return body


## Whether `car` is taken away within `seconds` of ticks.
func _retired_within(
	system: TrafficSystem, car: TrafficSystem.Car, here: Vector3, seconds: float
) -> bool:
	return _retired_after(system, car, here, seconds) < seconds


## Seconds of ticks until `car` is taken away, or `seconds` if it is not.
func _retired_after(
	system: TrafficSystem, car: TrafficSystem.Car, here: Vector3, seconds: float
) -> float:
	var run_s: float = 0.0
	while run_s < seconds:
		run_s += TICK_S
		if system._step_view(car, here, TICK_S):
			return run_s
	return seconds
