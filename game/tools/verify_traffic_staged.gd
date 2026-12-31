## `verify_traffic.gd`'s staged checks: the knock, the licences, the hours, the view and the cull. Moved here whole so
## each file can be read in one piece (`Q319`). Not a tool: `verify_traffic.gd`
## extends this and is what runs.
extends "res://tools/verify_tool.gd"

const TrafficScript = preload("res://scripts/traffic/traffic_system.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const TICK_S: float = 1.0 / 60.0
const RUN_S: float = 90.0
## Three fleets, each its own rolls. 4 is the seed that found the car creeping
## over the line at amber behind a slow leader (2026-10-29); 7 and 23 two more.
const SEEDS: Array[int] = [7, 4, 23]
## A car this far into a parked vehicle's box is inside it. Not zero: a car's
## heading snaps at a polyline vertex, and on one right-angle corner at a
## junction mouth (Wan Chai's edge 904, Causeway Bay's 110: one road) its box
## swings 0.086 / 0.13 m into a parked car's that the lanes say it clears
## (2026-10-30) — a box that is itself the mesh's bound, not its shape.
const INSIDE_M: float = 0.15
## The knock (`Q180`): the road at least this long, the car this far down it and the
## one coming this far behind, and how long it has to slide, stand and drive on.
const KNOCK_ROAD_M: float = 100.0
const KNOCK_AT_M: float = 40.0
const KNOCK_BEHIND_M: float = 25.0
const KNOCK_CLOSE_M: float = 12.0
const KNOCK_AGAIN_MPS: float = 4.0
const KNOCK_RUN_S: float = 40.0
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
## The signalled junction a region's drives are centred on when it is resident
## alone, where the mean of its junctions lies off the streets its lights stand
## on (`Q360`: Causeway Bay's is on Tin Hau Temple Road's hill since Fortress
## Hill's seventeen junctions joined it, a ring's reach from every flyover ramp
## and bus stop). A junction's id is its first node's: re-read it after a build
## that renumbers the nodes.
const RING_JUNCTION: Dictionary[String, int] = {"causeway_bay": 290}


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
	# Stood with no way on (`Q364`): watched it stays, unwatched it is taken off.
	var stood: Vector3 = struck.pose.origin
	var camera := Camera3D.new()
	camera.far = 400.0
	root.add_child(camera)
	camera.look_at_from_position(stood + Vector3(0.0, 3.0, 30.0), stood + Vector3.UP)
	camera.make_current()
	_step_for(system, table.strand_clear_s + table.recover_after_s * 2.0)
	_expect(
		struck.live and struck.knocked and system.stranded == 0,
		"knock",
		"stood with no way on, it stays while the camera sees it"
	)
	camera.look_at_from_position(stood + Vector3(0.0, 3.0, 30.0), stood + Vector3(0.0, 3.0, 90.0))
	_step_for(system, table.recover_after_s * 2.0)
	_expect(
		system.stranded == 1 and not struck.knocked,
		"knock",
		"and is taken off the road once it does not (%d stranded)" % system.stranded
	)
	camera.free()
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
			# A region staged no mix draws the vehicle's first mesh: with three
			# resident, the third (`central`, `Q346`).
			var mix: Dictionary = system.fleet_mix.licence_mixes.get(region, {})
			if mesh != table.taxi_kind if mix.is_empty() else not mix.has(mesh):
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


## `centre`, or the junction `named` holds for the one region of `resident`. A
## name no junction answers to is a failure, never the mean again: a build that
## renumbered the nodes left `central`'s id on none, and its drive went on at
## the mean without a word.
func _named_centre(
	plan: SignalPlan, centre: Vector3, resident: PackedStringArray, named: Dictionary[String, int]
) -> Vector3:
	if resident.size() != 1 or not named.has(resident[0]):
		return centre
	for junction: SignalPlan.Junction in plan.junctions:
		if junction.region == resident[0] and junction.id == named[resident[0]]:
			return junction.position
	_expect(false, "centre", "junction %d of %s is signalled" % [named[resident[0]], resident[0]])
	return centre


## The mean of the signalled junctions: where the lights are, so the ring holds
## cars that meet them. `RING_JUNCTION`'s where a region names one.
func _signal_centre(plan: SignalPlan) -> Vector3:
	var sum := Vector3.ZERO
	for junction: SignalPlan.Junction in plan.junctions:
		sum += junction.position
	return _named_centre(
		plan, sum / plan.junctions.size(), GeneratedRegions.resident(), RING_JUNCTION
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


func _step_for(system: TrafficSystem, seconds: float) -> void:
	for _tick: int in int(seconds / TICK_S):
		system.step(TICK_S)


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
