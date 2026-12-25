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
extends "res://tools/verify_traffic_rules.gd"

const PlanScript = preload("res://scripts/traffic/signal_plan.gd")
const FareSystemScript = preload("res://scripts/fares/fare_system.gd")
const ParkedLayerScript = preload("res://scripts/city/parked_layer.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const CommandLine = preload("res://scripts/core/cmdline.gd")

const SPEED_SLACK_MPS: float = 1e-3
## How long the drive runs on for a car to stage the horn on.
const HORN_SEARCH_S: float = 30.0
## The hour the routed fleet is driven at: the morning peak, TD's busiest.
const ROUTED_HOUR: float = 8.0
## How many `RUN_S` the routed drive runs.
const ROUTED_RUNS: float = 3.0
## The routed drive's `pinch:` lines name each car stood this long behind
## parking at its end (`Q295`).
const PINCH_STOOD_S: float = 30.0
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
		if routed:
			system.centre = _routed_centre(
				system.signals.plan, system.centre, GeneratedRegions.resident()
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
	print(TrafficPriority.holds_line(system))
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
