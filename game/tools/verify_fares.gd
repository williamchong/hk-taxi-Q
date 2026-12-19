extends "res://tools/verify_fares_score.gd"

## The fare loop's contracts (`P3-1a`, `Q141`): the tariff's arithmetic, the
## pools, the waiting customers and where each is going (`Q203`), the
## allowance, and the state machine driven by synthetic samples — dwells and
## bars from both sides, and every counter moved.
##
## Runs once per synced region (`check.sh`'s `VERIFY_TOOLS`): the pools and the
## pairs are that region's `fares.json` against its graph, and the stand with
## no legal destination at `min_trip_m` is a finding about the data, named.
##
## ⚠️ **The assertions are written so they can fail** (`Q72`). Each table is
## graded as shipped and then a duplicate is mutated to prove the check is
## live: a linear meter, a halved tip, a drop-off-only point smuggled into the
## pickup pool. A check that cannot fail certifies whatever the code does.
##
## 🔴 **This tool CAN print `verify_fares: ok` having checked nothing.** A
## `preload`ed script that fails to compile aborts the calling function at
## `new()`, and `_init` runs on to `quit(0)`. `tools/check.sh` greps stderr for
## `SCRIPT ERROR`; that is the guard, and why the tool is never run by hand.
##
## ⚠️ **Nothing here references a `class_name` global.** Everything is
## `preload`ed by path, so a fresh clone with no class cache still parses.

const GeneratedRoadGraph = preload("res://scripts/city/generated_road_graph.gd")
const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const RoadGraphScript = preload("res://scripts/city/road_graph.gd")
const RouterScript = preload("res://scripts/city/road_router.gd")
const CityManifestScript = preload("res://scripts/city/city_manifest.gd")
const TaxiHireScript = preload("res://scripts/fares/taxi_hire.gd")
const FareMeterScript = preload("res://scripts/core/fare_meter.gd")
const FareProfileScript = preload("res://scripts/fares/fare_profile.gd")
const FareTariffScript = preload("res://scripts/fares/fare_tariff.gd")
const SkillProfileScript = preload("res://scripts/fares/skill_profile.gd")
const HandlingProfileScript = preload("res://scripts/vehicle/handling_profile.gd")

## ⚠️ **The paths come from the scripts the game loads, never restated here.**


func _init() -> void:
	var document: Dictionary = GeneratedRoadGraph.load_graph()
	var manifest: CityManifest = CityManifestScript.load_manifest()
	if document.is_empty() or manifest == null:
		quit(1)
		return
	_graph = RoadGraphScript.from_document(document, manifest)
	_region = GeneratedRegions.selected()
	_fares = GeneratedFares.load_fares(manifest.fares_path)
	_profile = load(FareProfileScript.PATH) as FareProfile
	_tariff = load(FareTariffScript.PATH) as FareTariff
	_skills = load(SkillProfileScript.PATH) as SkillProfile
	var handling: HandlingProfile = load(HandlingProfileScript.PATH) as HandlingProfile
	if _fares.is_empty() or _profile == null or _tariff == null or _skills == null:
		printerr("  FAIL  fares, profile, tariff or skills did not load")
		quit(1)
		return
	if handling == null:
		printerr("  FAIL  %s did not load" % HandlingProfileScript.PATH)
		quit(1)
		return
	_slip_threshold_deg = handling.drift_slip_threshold_deg

	_check_tariff()
	_check_pools()
	_check_pairs()
	_check_seat()
	_check_allowance()
	_check_loop()
	_check_turnover()
	_check_beep()
	_check_skills()
	_check_practice()
	_check_combo()
	_check_penalties()
	_check_sparks()
	_check_near_miss()
	_check_close()
	_check_tally()
	_check_restore()

	_finish("verify_fares")


## The tariff against hand-computed points, in cents.
func _check_tariff() -> void:
	var cases: Array = [
		[0.0, 29.0],
		[2000.0, 29.0],
		[2001.0, 31.1],
		[2200.0, 31.1],
		[2201.0, 33.2],
		[9000.0, 102.5],
		[9200.0, 103.9],
	]
	for case: Array in cases:
		var meter: FareMeter = FareMeterScript.new(_tariff)
		meter.advance(float(case[0]), 0.0)
		_expect(
			is_equal_approx(meter.reading_hkd(), float(case[1])),
			"tariff",
			"%.0f m reads HK$%.1f (got %.2f)" % [case[0], case[1], meter.reading_hkd()]
		)

	# Waiting: nothing on the flagfall, a unit per minute past it, and the two
	# buckets reset together.
	var waiting: FareMeter = FareMeterScript.new(_tariff)
	waiting.advance(0.0, 600.0)
	_expect(
		is_equal_approx(waiting.reading_hkd(), 29.0), "tariff", "10 min on the flagfall is HK$29"
	)
	waiting.advance(2001.0, 0.0)
	waiting.advance(0.0, 60.0)
	_expect(is_equal_approx(waiting.reading_hkd(), 31.1), "tariff", "60 s waited is still one unit")
	waiting.advance(0.0, 1.0)
	_expect(is_equal_approx(waiting.reading_hkd(), 33.2), "tariff", "61 s waited begins the next")
	waiting.advance(100.0, 30.0)
	_expect(is_equal_approx(waiting.reading_hkd(), 33.2), "tariff", "30 s and 100 m fill neither")
	waiting.advance(101.0, 0.0)
	_expect(is_equal_approx(waiting.reading_hkd(), 35.3), "tariff", "201 m begins a unit")
	waiting.advance(0.0, 45.0)
	_expect(
		is_equal_approx(waiting.reading_hkd(), 35.3),
		"tariff",
		(
			"the time bucket was reset by the distance unit (%.1f at 75 s unreset)"
			% waiting.reading_hkd()
		)
	)
	waiting.advance(0.0, 16.0)
	_expect(
		is_equal_approx(waiting.reading_hkd(), 37.4), "tariff", "61 s after that unit, the next"
	)

	# Mutations: a linear meter fails the 2,200 m point; a zero unit is inert.
	var linear: FareTariff = _tariff.duplicate()
	linear.step_m = 1.0
	var mutated: FareMeter = FareMeterScript.new(linear)
	mutated.advance(2200.0, 0.0)
	_expect(
		not is_equal_approx(mutated.reading_hkd(), 31.1),
		"tariff",
		"mutation caught: step_m 1 reads HK$%.1f at 2,200 m" % mutated.reading_hkd()
	)
	var broken: FareTariff = _tariff.duplicate()
	broken.step_hkd = 0.0
	var inert: FareMeter = FareMeterScript.new(broken)
	inert.advance(9000.0, 0.0)
	_expect(
		not inert.usable() and is_zero_approx(inert.reading_hkd()),
		"tariff",
		"a zero price makes an inert meter, never a literal"
	)


## The two pools: what is in them and what is kept out, shipped and smuggled.
func _check_pools() -> void:
	var system: FareSystem = _system(_fares, _profile, SEED)
	_expect(system.usable(), "pools", "the shipped tables construct a usable system")
	# Every stop a customer may wait at: the pool now, and what drawing stranded.
	var pickups: Array[Fare.Stop] = system.pool() + system.stranded
	var dropoffs: Array[Fare.Stop] = system.dropoffs()
	var street: int = 0
	for stop: Fare.Stop in dropoffs:
		if str(stop.node.get("kind", "")) == GeneratedFares.STREET:
			street += 1
	print(
		(
			"  pools: %d pickups, %d destinations (%d street), %d stranded"
			% [pickups.size(), dropoffs.size(), street, system.stranded.size()]
		)
	)
	var published: int = (_fares.get("street", []) as Array).size()
	_expect(
		street > 0 or published == 0,
		"pools",
		"%d of the document's %d street spots are destinations" % [street, published]
	)
	_expect(not dropoffs.is_empty(), "pools", "the destination pool is non-empty")
	# A station exit (`Q268`) is a destination: every published one joins the
	# pool, as its name — the exit is what the passenger asks for.
	var exits_published: int = 0
	for node: Dictionary in _fares.get("nodes", []) as Array:
		if str(node.get("kind", "")) == GeneratedFares.STATION_EXIT and bool(node.get("dropoff")):
			exits_published += 1
	var exits: int = 0
	for stop: Fare.Stop in dropoffs:
		if str(stop.node.get("kind", "")) == GeneratedFares.STATION_EXIT:
			exits += 1
			_expect(
				stop.place("en") == stop.name("en") and not stop.name("en").is_empty(),
				"pools",
				"%s, a station exit, is called by its own name" % stop.id
			)
	_expect(
		exits == exits_published,
		"pools",
		"%d of the document's %d station exits are destinations" % [exits, exits_published]
	)
	# A region every pickup of which is stranded has an empty pool by the reach
	# rule, not by a load failure: `causeway_bay` alone is that region — its
	# stands reach Wan Chai only across the join. Said, and never silent.
	_expect(
		not pickups.is_empty() or not system.stranded.is_empty(),
		"pools",
		(
			"the pickup pool is non-empty"
			if not pickups.is_empty()
			else "SKIP: every pickup is stranded on this region alone"
		)
	)
	for stop: Fare.Stop in pickups:
		var kind: String = str(stop.node.get("kind", ""))
		var category: Variant = stop.node.get("stand_category", null)
		if kind == GeneratedFares.POI:
			_fail("pools", "%s is a tram stop in the pickup pool" % stop.id)
		if category != null and str(category) == GeneratedFares.CROSS_HARBOUR:
			_fail("pools", "%s is a cross-harbour stand in the pickup pool" % stop.id)
		if not bool(stop.node.get("pickup", false)):
			_fail("pools", "%s is drop-off only and in the pickup pool" % stop.id)
	for stop: Fare.Stop in dropoffs:
		if str(stop.node.get("kind", "")) == GeneratedFares.POI:
			_fail("pools", "%s is a tram stop in the destination pool" % stop.id)
	system.free()

	# Smuggle three nodes in and watch each pool refuse its own. On a
	# destination's edge: the pickup pool can be empty (Causeway Bay alone).
	var edge: int = int(dropoffs[0].node.get("nearest_edge", -1))
	var smuggled: Dictionary = _fares.duplicate(true)
	var nodes: Array = smuggled["nodes"]
	nodes.append(_node("x_dropoff", GeneratedFares.PUDO, null, edge, false, true))
	nodes.append(_node("x_tram", GeneratedFares.POI, null, edge, true, true))
	nodes.append(_node("x_exit", GeneratedFares.STATION_EXIT, null, edge, false, true))
	nodes.append(
		_node(
			"x_harbour", GeneratedFares.TAXI_STAND, GeneratedFares.CROSS_HARBOUR, edge, true, true
		)
	)
	var probe: FareSystem = _system(smuggled, _profile, SEED)
	_expect(
		probe.pool().size() + probe.stranded.size() == pickups.size(),
		"pools",
		"mutation caught: a drop-off-only point, a tram stop, a station exit and a cross-harbour stand hail nobody"
	)
	_expect(
		probe.dropoffs().size() == dropoffs.size() + 2,
		"pools",
		"mutation caught: only the drop-off-only point and the station exit join the destinations"
	)
	probe.free()


## The waiting customers (`Q203`): as many as `live_pickups` asks, each paired
## with a destination the legal network reaches at the bar, no stranded kerb
## among them; the street share's off switch; and a bar past every route
## stranding the whole pool.
func _check_pairs() -> void:
	var system: FareSystem = _system(_fares, _profile, SEED)
	var waiting: Array[Fare.Stop] = system.pickups()
	var names: PackedStringArray = []
	for stop: Fare.Stop in system.stranded:
		names.append(stop.id)
	var on_street: int = 0
	for stop: Fare.Stop in waiting:
		if str(stop.node.get("kind", "")) == GeneratedFares.STREET:
			on_street += 1
	print(
		(
			"  pairs: %d waiting (%d on the street) of %d pickups; %d stranded [%s]; %.1f ms"
			% [
				waiting.size(),
				on_street,
				system.pool().size(),
				names.size(),
				", ".join(names),
				system.pair_ms
			]
		)
	)
	_expect(
		waiting.size() == mini(_profile.live_pickups, system.pool().size()),
		"pairs",
		(
			"%d customers wait, as many as the pool allows of %d"
			% [waiting.size(), _profile.live_pickups]
		)
	)
	for stop: Fare.Stop in system.stranded:
		for pickup: Fare.Stop in system.pool():
			if pickup.same_as(stop):
				_fail("pairs", "%s is stranded and still in the pickup pool" % stop.id)

	# Every waiting customer is going somewhere, and that is a legal route at the
	# bar by a router of the tool's own.
	var unpaired: int = 0
	var short: int = 0
	var router: RoadRouter = RouterScript.new(_graph, RoadRouter.Profile.legal())
	for pickup: Fare.Stop in waiting:
		var chosen: Fare.Stop = system.pick_destination(pickup)
		if chosen == null:
			unpaired += 1
			continue
		var route: RoadRouter.Route = router.route(pickup.edge, pickup.t, chosen.edge, chosen.t)
		if not route.found or route.distance_m < _profile.min_trip_m:
			short += 1
	_expect(unpaired == 0, "pairs", "every waiting customer knows where they are going")
	_expect(
		short == 0, "pairs", "every pair is a legal route at %.0f m or more" % _profile.min_trip_m
	)
	system.free()

	# The off switch: no share, no customer on the street.
	var published_only: FareProfile = _profile.duplicate()
	published_only.street_share = 0.0
	var kerbless: FareSystem = _system(_fares, published_only, SEED)
	var street_drawn: int = 0
	for pickup: Fare.Stop in kerbless.pickups():
		for stop: Fare.Stop in [pickup, kerbless.pick_destination(pickup)]:
			if stop != null and str(stop.node.get("kind", "")) == GeneratedFares.STREET:
				street_drawn += 1
	_expect(
		street_drawn == 0,
		"pairs",
		"street_share 0 draws no street spot, waiting or bound (%d)" % street_drawn
	)
	kerbless.free()

	# Mutation: a bar past every route strands every pickup and leaves no one
	# waiting. The published points alone, so the tool does not pay a search a
	# street spot to prove the same rule.
	var published_nodes: Dictionary = {"nodes": _fares.get("nodes", [])}
	var unreachable: FareProfile = _profile.duplicate()
	unreachable.min_trip_m = 1.0e9
	var counted: FareSystem = _system(published_nodes, _profile, SEED)
	var hailable: int = counted.pool().size() + counted.stranded.size()
	counted.free()
	var mutated: FareSystem = _system(published_nodes, unreachable, SEED)
	_expect(
		mutated.pickups().is_empty() and mutated.stranded.size() == hailable,
		"pairs",
		"mutation caught: a bar past every route strands all %d pickups" % mutated.stranded.size()
	)
	mutated.free()


## `wait_at` (`Q203`): the harness seats a customer at the stand the car
## starts behind, so the game opens on a fare. First of the set, paired, the
## set's size kept by the last drawn stepping aside; idempotent; a stop that is
## not a pickup seats nobody.
func _check_seat() -> void:
	var system: FareSystem = _system(_fares, _profile, SEED)
	var last: Fare.Stop = system.pickups().back()
	var size: int = system.pickups().size()
	# The first stop not waiting that pairs: one that reaches nowhere is
	# stranded by `wait_at` and seats nobody, as a draw would.
	var seat: Fare.Stop = null
	var refused: int = 0
	for stop: Fare.Stop in system.pool().duplicate():
		if system.pickups().has(stop):
			continue
		if system.wait_at(stop.region, stop.id):
			seat = stop
			break
		refused += 1
		_expect(
			system.stranded.has(stop) and not system.pool().has(stop),
			"seat",
			"%s, reaching nowhere, is stranded rather than seated" % stop.id
		)
	if seat == null:
		_fail("seat", "no stop could be seated (%d refused)" % refused)
		system.free()
		return
	_expect(
		system.pickups()[0] == seat,
		"seat",
		"%s/%s waits first once seated (%d refused first)" % [seat.region, seat.id, refused]
	)
	_expect(
		system.pick_destination(seat) != null,
		"seat",
		"the seated customer knows where they are going"
	)
	_expect(
		system.pickups().size() == size and system.pick_destination(last) == null,
		"seat",
		"the set keeps %d waiting: the last drawn stepped aside, unbound" % size
	)
	_expect(
		system.wait_at(seat.region, seat.id) and system.pickups().size() == size,
		"seat",
		"seating the same stop twice seats it once"
	)
	_expect(
		not system.wait_at(seat.region, "no_such_stop") and system.pickups()[0] == seat,
		"seat",
		"a stop that is not a pickup seats nobody"
	)
	# The shipped start: the harness seats the frame's stand (`spawn_region` "").
	if _region == GeneratedRegions.frame():
		_expect(
			system.wait_at(_region, RoadSpawn.DEFAULT_FARE_ID),
			"seat",
			"a customer waits at the start stand %s" % RoadSpawn.DEFAULT_FARE_ID
		)
	system.free()


## The allowance is the legal route at par and nothing else (the user's call,
## 2026-11-12): no floor on a short trip. A pure function of the profile, so
## the system is built over no nodes: no customer to draw.
func _check_allowance() -> void:
	var system: FareSystem = _system({"nodes": []}, _profile, SEED)
	var per_s: float = _profile.par_kph / 3.6
	_expect(
		is_equal_approx(system.allowance_for(_profile.min_trip_m), _profile.min_trip_m / per_s),
		"allowance",
		(
			"the shortest trip, %.0f m, is priced at par with no floor (%.1f s)"
			% [_profile.min_trip_m, _profile.min_trip_m / per_s]
		)
	)
	_expect(
		is_equal_approx(system.allowance_for(2000.0), 2000.0 / per_s),
		"allowance",
		"2,000 m is priced at par (%.1f s)" % (2000.0 / per_s)
	)
	system.free()


## The state machine on synthetic samples.
func _check_loop() -> void:
	# Found with a throwaway system: every system below hails as its first
	# draw, so the same seed lands the same destination on each of them.
	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		# The loop is driven on the frame region; a neighbour with no pickup of
		# its own says so rather than certifying nothing (`Q72`).
		_expect(all_stranded, "loop", "SKIP: no pickup on this region alone to drive the loop from")
		return
	var system: FareSystem = _system(_fares, _profile, SEED)

	# Passing through at speed hails nobody.
	_tick(system, pickup.point, FAST, 2)
	_expect(system.state == FareSystem.State.IDLE, "loop", "driving past a stand hails nobody")

	# Stopping hails; the dwell from both sides.
	_tick(system, pickup.point, CRAWL, 1)
	_expect(system.state == FareSystem.State.BOARDING, "loop", "stopping at a stand hails")
	_expect(system.fare != null and system.fare.route_found, "loop", "the fare has a legal route")
	_expect(
		system.fare.par_m >= _profile.min_trip_m,
		"loop",
		"par %.0f m is at or beyond min_trip_m" % system.fare.par_m
	)
	_tick(system, pickup.point, CRAWL, 3)
	_expect(system.state == FareSystem.State.BOARDING, "loop", "0.75 s in, still boarding")
	_tick(system, pickup.point, CRAWL, 1)
	_expect(system.state == FareSystem.State.CARRYING, "loop", "1.0 s in, the passenger is aboard")
	var still_waiting: bool = false
	for stop: Fare.Stop in system.pickups():
		still_waiting = still_waiting or stop.same_as(pickup)
	_expect(
		not still_waiting and system.pick_destination(pickup) == null,
		"loop",
		"the passenger aboard no longer waits at the kerb (%d waiting)" % system.pickups().size()
	)
	_expect(
		is_equal_approx(system.fare.remaining_s, system.fare.allowance_s),
		"loop",
		"the clock starts full at %.1f s" % system.fare.allowance_s
	)
	_expect(
		is_equal_approx(system.fare.meter.reading_hkd(), _tariff.flagfall_hkd),
		"loop",
		"the meter starts at the flagfall"
	)

	# Arriving fast is not delivering; stopping is.
	var destination: Fare.Stop = system.fare.destination
	_tick(system, destination.point, FAST, 4)
	_expect(system.state == FareSystem.State.CARRYING, "loop", "arriving at speed does not deliver")
	var remaining: float = system.fare.remaining_s
	var reading: float = system.fare.meter.reading_hkd()
	_tick(system, destination.point, CRAWL, 1)
	_expect(system.state == FareSystem.State.IDLE, "loop", "stopping at the destination delivers")
	_expect(system.deliveries == 1, "loop", "deliveries counted")
	_expect(
		system.pickups().size() == mini(_profile.live_pickups, system.pool().size()),
		"loop",
		"the fare's end drew a replacement: %d waiting again" % system.pickups().size()
	)
	# The pending customer a reader may point at is never the stand the car
	# is disarmed on (the user's call): a delivery at a stand that is also a
	# pickup would otherwise aim the arrow at the kerb under the car.
	var pointed: Fare.Stop = system.nearest_pending(destination.point)
	_expect(
		(
			not system.armed()
			and (pointed == null or not pointed.same_as(destination))
			and (
				pointed == null
				or (
					RoadGraph.plan_distance(destination.point, pointed.point)
					> _profile.hail_radius_m
				)
			)
		),
		"loop",
		"and the pending customer pointed at is not the stand under the car"
	)
	# Nor is it marked (the user's call): the end of a trip is not the start of
	# another, so no ring or pin on a pickup the loop would refuse right now.
	var withheld: PackedInt32Array = system.withheld_pickups(destination.point)
	# The sample that delivered also refreshed the fields the readers use, and
	# they say what the queries say from the same spot.
	_expect(
		(
			(
				(system.pending == null and pointed == null)
				or (system.pending != null and system.pending.same_as(pointed))
			)
			and system.withheld == withheld
		),
		"loop",
		"the delivering sample left `pending` and `withheld` where the queries read them"
	)
	var marked_in_reach: int = 0
	var hidden_out_of_reach: int = 0
	for index: int in system.pickups().size():
		var apart: float = RoadGraph.plan_distance(destination.point, system.pickups()[index].point)
		var in_reach: bool = apart <= _profile.hail_radius_m
		if in_reach and not withheld.has(index):
			marked_in_reach += 1
		if not in_reach and withheld.has(index):
			hidden_out_of_reach += 1
	_expect(
		marked_in_reach == 0 and hidden_out_of_reach == 0,
		"loop",
		(
			"after a delivery no pickup in reach is marked and none beyond it is hidden (%d, %d)"
			% [marked_in_reach, hidden_out_of_reach]
		)
	)
	# Arriving with nearly the whole allowance left is an early arrival
	# (`P3-49`), so the tip is the time plus that one skill.
	var expected_time: float = (remaining - TICK_S) * _profile.tip_hkd_per_s
	var expected_tip: float = expected_time + _skills.early_hkd
	_expect(
		is_equal_approx(system.fare.time_hkd, expected_time),
		"loop",
		"the time tip is the seconds left times the rate (HK$%.2f)" % system.fare.time_hkd
	)
	_expect(
		(
			system.fare.awards.size() == 1
			and system.fare.awards[0].skill == Fare.Skill.EARLY
			and is_equal_approx(system.fare.skills_hkd, _skills.early_hkd)
		),
		"loop",
		"arriving with the clock nearly full pays the early arrival, and only that"
	)
	_expect(
		is_equal_approx(system.fare.tip_hkd, expected_tip),
		"loop",
		"the tip is the time plus the skills (HK$%.2f)" % system.fare.tip_hkd
	)
	_expect(
		is_equal_approx(system.fare.banked_hkd, reading + expected_tip),
		"loop",
		"delivery banks the reading plus the tip (HK$%.2f)" % system.fare.banked_hkd
	)
	_expect(
		is_equal_approx(system.earned_hkd, system.fare.banked_hkd),
		"loop",
		"the session earned what the fare banked"
	)
	var banked_fast: float = system.fare.banked_hkd

	# Stopped where the fare ended, nobody is hailed: no customer is drawn in
	# reach of it (`Q203`), and one already waiting there finds the hail
	# disarmed until the car has left.
	var waiting_here: bool = false
	for stop: Fare.Stop in system.pickups():
		waiting_here = (
			waiting_here
			or RoadGraph.plan_distance(stop.point, destination.point) <= _profile.hail_radius_m
		)
	_tick(system, destination.point, CRAWL, 2)
	_expect(
		system.state == FareSystem.State.IDLE and (not waiting_here or not system.armed()),
		"loop",
		"a fare cannot start where the last one ended (a customer in reach: %s)" % waiting_here
	)
	_tick(system, FAR_AWAY, FAST, 1)
	_expect(system.armed(), "loop", "leaving every stand re-arms the hail")
	system.free()

	# The same fare delivered later banks strictly less: the speed reward is live.
	var slower: FareSystem = _system(_fares, _profile, SEED)
	_tick(slower, pickup.point, CRAWL, 5)
	_expect(
		slower.state == FareSystem.State.CARRYING and slower.fare.destination.same_as(destination),
		"loop",
		"the same seed draws the same destination"
	)
	_tick(slower, destination.point, FAST, 12)
	_tick(slower, destination.point, CRAWL, 1)
	_expect(
		slower.deliveries == 1 and slower.fare.banked_hkd < banked_fast,
		"loop",
		"delivered 2 s later banks HK$%.2f against HK$%.2f" % [slower.fare.banked_hkd, banked_fast]
	)
	slower.free()

	# Mutation: a halved tip rate changes what the same drive banks.
	var stingy: FareProfile = _profile.duplicate()
	stingy.tip_hkd_per_s = _profile.tip_hkd_per_s * 0.5
	var mutated: FareSystem = _system(_fares, stingy, SEED)
	_tick(mutated, pickup.point, CRAWL, 5)
	_tick(mutated, destination.point, FAST, 4)
	_tick(mutated, destination.point, CRAWL, 1)
	_expect(
		mutated.deliveries == 1 and not is_equal_approx(mutated.fare.banked_hkd, banked_fast),
		"loop",
		"mutation caught: half the tip rate banks HK$%.2f" % mutated.fare.banked_hkd
	)
	mutated.free()

	# Leaving during boarding cancels.
	var leaver: FareSystem = _system(_fares, _profile, SEED)
	_tick(leaver, pickup.point, CRAWL, 2)
	_expect(leaver.state == FareSystem.State.BOARDING, "loop", "hailed again on a fresh system")
	_tick(leaver, FAR_AWAY, FAST, 1)
	_expect(
		leaver.state == FareSystem.State.IDLE and leaver.cancellations == 1,
		"loop",
		"driving off during boarding cancels, and is counted"
	)
	leaver.free()

	# The clock runs out: a bail banks nothing.
	var late: FareSystem = _system(_fares, _profile, SEED)
	_tick(late, pickup.point, CRAWL, 5)
	_expect(late.state == FareSystem.State.CARRYING, "loop", "carrying, to be run out")
	var allowance: float = late.fare.allowance_s
	var ticks: int = int(ceil(allowance / TICK_S))
	_tick(late, pickup.point, CRAWL, ticks - 1)
	_expect(
		late.state == FareSystem.State.CARRYING and late.fare.remaining_s > 0.0,
		"loop",
		"one tick short of the allowance, still carrying"
	)
	_tick(late, pickup.point, CRAWL, 1)
	_expect(
		late.state == FareSystem.State.IDLE and late.bails == 1,
		"loop",
		"the allowance ran out: bailed, and counted"
	)
	_expect(
		(
			is_zero_approx(late.fare.banked_hkd)
			and is_zero_approx(late.earned_hkd)
			and is_zero_approx(late.fare.tip_hkd)
		),
		"loop",
		"a bail banks nothing, and tips nothing"
	)
	_expect(
		late.fare.meter.reading_hkd() >= _tariff.flagfall_hkd,
		"loop",
		"the meter ran while the clock did (HK$%.1f)" % late.fare.meter.reading_hkd()
	)
	late.free()


## The meter's beep (`Q178`): one at the boarding, then one for every unit charged.
func _check_beep() -> void:
	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	scout.free()
	if pickup == null:
		_expect(true, "beep", "SKIP: no pickup on this region alone to board at")
		return
	var system: FareSystem = _system(_fares, _profile, SEED)
	var hire: TaxiHire = TaxiHireScript.new()
	var car := Node3D.new()
	hire.fares = system
	hire.vehicle = car
	# Called by hand: this tool runs from `_init`, before the root has entered the tree,
	# so no `_ready` would come until the run is over.
	hire._ready()
	# The hail's tick and the 1.0 s dwell, as `_check_loop` walks them.
	_tick(system, pickup.point, CRAWL, 5)
	_expect(system.state == FareSystem.State.CARRYING, "beep", "the passenger is aboard")
	_expect(hire.beeps == 1, "beep", "the flagfall beeps once (%d)" % hire.beeps)
	# Waiting on the flagfall moves no reading, so nothing beeps.
	_tick(system, pickup.point, 0.0, 8)
	_expect(hire.beeps == 1, "beep", "waiting on the flagfall is silent (%d)" % hire.beeps)
	# 100 m a tick at the pickup, far from the destination: 3.4 km on the odometer.
	_tick(system, pickup.point, 400.0, 34)
	if system.state == FareSystem.State.CARRYING:
		var steps: int = system.fare.meter.steps
		_expect(steps > 1, "beep", "the drive charged units (%d)" % steps)
		_expect(hire.beeps == steps + 1, "beep", "%d units, %d beeps" % [steps, hire.beeps])
	else:
		_expect(false, "beep", "the staged drive ended the fare before it charged a unit")
	_check_cabin_sounds(system, hire)
	hire.free()
	car.free()
	system.free()


## The cabin's sounds (`P3-79`), off the loop's own signals: the flag down at the
## boarding and up at the end, and the tip paid in coins.
func _check_cabin_sounds(system: FareSystem, hire: TaxiHire) -> void:
	var table := load(TaxiAudioProfile.PATH) as TaxiAudioProfile
	_expect(hire.flags_down == 1, "cabin", "the boarding turns the flag down once")
	var paid := Fare.new()
	paid.tip_hkd = table.coin_hkd * 5.0
	system.delivered.emit(paid)
	_expect(hire.payouts == 1, "cabin", "the delivery pays out once")
	_expect(hire.coins == 5, "cabin", "a tip of five coins' worth is five coins (%d)" % hire.coins)
	_expect(hire.flags_up == 1, "cabin", "and turns the flag up")
	paid.tip_hkd = table.coin_hkd * float(table.coin_max * 3)
	system.delivered.emit(paid)
	_expect(hire.coins == 5 + table.coin_max, "cabin", "a huge tip stops at coin_max")
	system.bailed.emit(paid)
	_expect(
		hire.flags_up == 3 and hire.payouts == 2, "cabin", "a bail turns it up and pays nothing"
	)
	# The hazards (`Q187`): on from the hail to the boarding or a cancel, and held
	# at every drop-off — two deliveries and a bail above.
	_expect(
		hire.hazard_holds == 3,
		"hazards",
		"each fare out holds the hazards (%d)" % hire.hazard_holds
	)
	system.hailed.emit(paid)
	_expect(hire.hazards, "hazards", "a hail turns the hazards on")
	system.boarded.emit(paid)
	_expect(not hire.hazards, "hazards", "the boarding turns them off")
	system.hailed.emit(paid)
	system.cancelled.emit(paid)
	_expect(not hire.hazards, "hazards", "a cancel turns them off")


## A saved run put back (`Q253`): a fare mid-carry is restored onto a fresh
## system through the text a `ConfigFile` writes, with its meter, its clock,
## its receipt and the run's books as they were, and the next sample delivers
## it to the same money; its tally is already banked. A passenger still walking
## to the car waits at the kerb and is hailed again; a fare whose stop no
## longer resolves leaves the books and nobody aboard.
func _check_restore() -> void:
	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	scout.free()
	if pickup == null:
		_expect(true, "restore", "SKIP: no pickup on this region alone to carry a fare from")
		return
	var system: FareSystem = _system(_fares, _profile, SEED)
	_tick(system, pickup.point, CRAWL, 1 + int(_profile.board_s / TICK_S))
	# A run far from everything, past the flagfall's distance: the meter
	# steps, and the speed skill pays. 3 km in 3 s, so the clock keeps time.
	_tick(system, FAR_AWAY, 1000.0, 12)
	_expect(
		(
			system.state == FareSystem.State.CARRYING
			and system.fare.meter.steps > 0
			and not system.fare.awards.is_empty()
		),
		"restore",
		(
			"carrying, the meter %d unit(s) past the flagfall and %d award(s) on the receipt, to save"
			% [system.fare.meter.steps, system.fare.awards.size()]
		)
	)
	if system.state != FareSystem.State.CARRYING:
		system.free()
		return
	var saved: Dictionary = str_to_var(var_to_str(system.snapshot()))
	var resumed: FareSystem = _system(_fares, _profile, SEED + 1)
	var seated: Array[int] = [0]
	resumed.restored.connect(func(_fare: Fare) -> void: seated[0] += 1)
	var aboard: bool = resumed.restore(saved, pickup.point, Vector3.FORWARD)
	var was: Fare = system.fare
	var now: Fare = resumed.fare
	_expect(
		aboard and seated[0] == 1 and resumed.state == FareSystem.State.CARRYING,
		"restore",
		"the passenger is back aboard, said once"
	)
	_expect(
		(
			now.meter.reading_hkd() == was.meter.reading_hkd()
			and now.meter.steps == was.meter.steps
			and is_equal_approx(now.meter.distance_m(), was.meter.distance_m())
		),
		"restore",
		"mutation caught: the meter reads HK$%.1f as saved" % was.meter.reading_hkd()
	)
	_expect(
		(
			is_equal_approx(now.remaining_s, was.remaining_s)
			and is_equal_approx(now.allowance_s, was.allowance_s)
			and is_equal_approx(now.tip_hkd, was.tip_hkd)
			and now.awards.size() == was.awards.size()
			and now.destination.same_as(was.destination)
			and now.route != null
		),
		"restore",
		"the clock, the tip, the receipt and the destination as saved, the route planned"
	)
	_expect(
		(
			resumed.tally.counts == system.tally.counts
			and is_equal_approx(resumed.tally.top_speed_kph, system.tally.top_speed_kph)
			and resumed.tally.take_unsaved().is_empty()
		),
		"restore",
		"the run's books as saved, and already banked"
	)
	var still_waiting: bool = false
	for stop: Fare.Stop in resumed.pickups():
		still_waiting = still_waiting or stop.same_as(pickup)
	_expect(not still_waiting, "restore", "the passenger aboard does not also wait at the kerb")
	var destination: Vector3 = was.destination.point
	_tick(system, destination, CRAWL, 1)
	_tick(resumed, destination, CRAWL, 1)
	_expect(
		(
			resumed.deliveries == 1
			and system.deliveries == 1
			and is_equal_approx(resumed.earned_hkd, system.earned_hkd)
		),
		"restore",
		"delivered to the same money as the run never saved: HK$%.1f" % system.earned_hkd
	)
	resumed.free()

	# A passenger still walking to the car is seated at their kerb again.
	var boarding: FareSystem = _system(_fares, _profile, SEED)
	_tick(boarding, pickup.point, CRAWL, 1)
	var walking: Dictionary = str_to_var(var_to_str(boarding.snapshot()))
	var kerb: FareSystem = _system(_fares, _profile, SEED + 1)
	kerb.restore(walking, pickup.point, Vector3.FORWARD)
	var waits: bool = false
	for stop: Fare.Stop in kerb.pickups():
		waits = waits or stop.same_as(pickup)
	_expect(
		kerb.state == FareSystem.State.IDLE and waits,
		"restore",
		"a passenger walking to the car waits at the kerb again"
	)
	_tick(kerb, pickup.point, CRAWL, 1)
	_expect(kerb.state == FareSystem.State.BOARDING, "restore", "and the next stop hails them")
	boarding.free()
	kerb.free()

	# A stop the bundle no longer publishes: the books, nobody aboard.
	(saved["fare"] as Dictionary)["destination"] = "nowhere/f_000"
	var stale: FareSystem = _system(_fares, _profile, SEED)
	var refused: bool = not stale.restore(saved, pickup.point, Vector3.FORWARD)
	_expect(
		(
			refused
			and stale.state == FareSystem.State.IDLE
			and is_equal_approx(stale.earned_hkd, float(saved["earned_hkd"]))
		),
		"restore",
		"a fare whose stop is gone leaves the books and nobody aboard"
	)
	stale.free()
	system.free()


static func _node(
	id: String, kind: String, category: Variant, edge: int, pickup: bool, dropoff: bool
) -> Dictionary:
	return {
		"id": id,
		"pos": [0.0, 0.0, 0.0],
		"kind": kind,
		"stand_category": category,
		"name": {"en": id, "zh": id},
		"nearest_edge": edge,
		"edge_t": 0.5,
		"pickup": pickup,
		"dropoff": dropoff,
	}
