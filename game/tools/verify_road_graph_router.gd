## `verify_road_graph.gd`'s checks of the router and its clocked queries. Moved
## here whole so each file can be read in one piece (`Q319`). Not a tool:
## `verify_road_graph.gd` extends this and is what runs.
extends "res://tools/verify_road_graph_lanes.gd"

const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const RouterScript = preload("res://scripts/city/road_router.gd")
const RouterDiff = preload("res://tools/router_diff.gd")

## `P3-43`: what preparing one destination may cost — a frame at 60 fps. Paid
## once per fare at the hail, never per query.
const PREPARE_BUDGET_USEC: float = 16000.0

## Where a route's points are put for the timing sweep and the re-sum pins:
## off the middle, so a source state driven against the vertex order pays a
## different partial from one driven along it — at 0.5 the two are equal and a
## partial written the wrong way round would pass.
const ROUTE_FROM_T: float = 0.25
const ROUTE_TO_T: float = 0.6

## How many routes `RoutePins` re-sums, ties to the table, and checks the
## defined answer on — enough to spread over dozens of destinations, few enough
## that the pins are not the tool's runtime.
const RESUM_PINS: int = 200
const RESUM_PER_TARGET: int = 5
const TABLE_PINS: int = 20
const UNREACHABLE_PINS: int = 20


## Every pair one router routes is routed by another no longer; what is not.
class Monotone:
	extends RefCounted

	var pairs: int = 0
	var lost: int = 0
	var longer: int = 0
	var shorter: int = 0

	## One destination's columns: `from_column` by the narrower router,
	## `to_column` by the wider one.
	func add(from_column: Dictionary, to_column: Dictionary, tolerance_m: float) -> void:
		for source: Variant in from_column:
			pairs += 1
			if not to_column.has(source):
				lost += 1
			elif float(to_column[source]) > float(from_column[source]) + tolerance_m:
				longer += 1
			elif float(to_column[source]) < float(from_column[source]) - tolerance_m:
				shorter += 1


## `route()` pinned against a destination's column: the defined answer for no
## route, `route(1.0 -> 1.0)` against the table's own cell on one-way pairs, and
## the point-to-point distance re-summed here from the returned path.
class RoutePins:
	extends RefCounted

	var problems: PackedStringArray = []
	var unreachable: int = 0
	var resummed: int = 0
	var started_against: int = 0
	var tied: int = 0
	## Re-summed routes also drawn (`_check_drawn`); every re-sum is.
	var drawn: int = 0

	func done() -> bool:
		return (
			unreachable >= UNREACHABLE_PINS
			and tied >= TABLE_PINS
			and resummed >= RESUM_PINS
			and started_against > 0
		)

	## `column` is `router.distances_to(target)`. The table pins come first, all
	## at `t = 1.0`, then the re-sums at `ROUTE_FROM_T` / `ROUTE_TO_T`, so the
	## destination's tree is searched twice and not once per alternation.
	func visit(graph: RoadGraph, router: RoadRouter, target: int, column: Dictionary) -> void:
		if done() or column.is_empty():
			return
		var sources: PackedInt32Array = router.admitted_edge_ids()
		for source: int in sources:
			if tied >= TABLE_PINS:
				break
			if source == target or not column.has(source):
				continue
			if not graph.is_one_way(source) or not graph.is_one_way(target):
				continue
			# From the END of a one-way source to the end of a one-way target
			# is the table's own convention — the source's length excluded, the
			# target's whole length included.
			tied += 1
			var whole: RoadRouter.Route = router.route(source, 1.0, target, 1.0)
			if absf(whole.distance_m - float(column[source])) > 1e-6:
				problems.append(
					(
						"e%d -> e%d: route(1.0 -> 1.0) is %.6f m, the table cell %.6f m"
						% [source, target, whole.distance_m, float(column[source])]
					)
				)
		var resummed_here: int = 0
		for source: int in sources:
			if source == target:
				continue
			if not column.has(source):
				if unreachable < UNREACHABLE_PINS:
					unreachable += 1
					_check_unreachable(router, source, target)
				continue
			if resummed_here >= RESUM_PER_TARGET:
				break
			if resummed >= RESUM_PINS and started_against > 0:
				break
			resummed += 1
			resummed_here += 1
			_check_resum(graph, router, source, target)

	func _check_unreachable(router: RoadRouter, source: int, target: int) -> void:
		var none: RoadRouter.Route = router.route(source, ROUTE_FROM_T, target, ROUTE_TO_T)
		if none.found or not none.edges.is_empty() or none.distance_m != none.plan_m:
			problems.append(
				"e%d -> e%d: no route, and the answer is not the defined one" % [source, target]
			)
		if none.plan_m <= 0.0:
			problems.append("e%d -> e%d: plan_m is not filled without a route" % [source, target])

	func _check_resum(graph: RoadGraph, router: RoadRouter, source: int, target: int) -> void:
		var route: RoadRouter.Route = router.route(source, ROUTE_FROM_T, target, ROUTE_TO_T)
		if not route.found or route.edges.is_empty():
			problems.append(
				"e%d -> e%d: reachable in the table and route() found nothing" % [source, target]
			)
			return
		if route.edges[0] != source or route.edges[route.edges.size() - 1] != target:
			problems.append("e%d -> e%d: the route starts or ends elsewhere" % [source, target])
		if route.forward.size() != route.edges.size():
			problems.append("e%d -> e%d: forward is not parallel to edges" % [source, target])
			return
		if route.forward[0] == 0:
			started_against += 1
		var expected_m: float = resum(graph, route, ROUTE_FROM_T, ROUTE_TO_T)
		if absf(expected_m - route.distance_m) > 1e-6:
			problems.append(
				(
					"e%d -> e%d: distance_m %.6f, the path re-sums to %.6f"
					% [source, target, route.distance_m, expected_m]
				)
			)
		_check_drawn(graph, route, source, target)
		for index: int in route.edges.size() - 1:
			var leave: int = (
				graph.to_node_of(route.edges[index])
				if route.forward[index] == 1
				else graph.from_node_of(route.edges[index])
			)
			var enter: int = (
				graph.from_node_of(route.edges[index + 1])
				if route.forward[index + 1] == 1
				else graph.to_node_of(route.edges[index + 1])
			)
			if leave != enter:
				problems.append("e%d -> e%d: the route breaks between its edges" % [source, target])
				return

	## The route as the minimap draws it (`P3-46`, `MinimapMesh.route_points`):
	## starts on the source point, ends on the target point, one polyline with
	## no jump, and as long as the router says the drive is. The polyline is
	## float32 and the length 64-bit, so the pin is a centimetre, not 1e-6.
	func _check_drawn(graph: RoadGraph, route: RoadRouter.Route, source: int, target: int) -> void:
		var points: PackedVector2Array = MinimapMesh.route_points(
			graph, route, ROUTE_FROM_T, ROUTE_TO_T
		)
		if points.size() < 2:
			problems.append("e%d -> e%d: the drawn route has under two points" % [source, target])
			return
		var start: Vector3 = graph.point_at(source, ROUTE_FROM_T)
		var stop: Vector3 = graph.point_at(target, ROUTE_TO_T)
		if points[0].distance_to(Vector2(start.x, start.z)) > 0.01:
			problems.append(
				(
					"e%d -> e%d: the drawn route starts %s, the source point is %s"
					% [source, target, points[0], Vector2(start.x, start.z)]
				)
			)
		var end: Vector2 = points[points.size() - 1]
		if end.distance_to(Vector2(stop.x, stop.z)) > 0.01:
			problems.append(
				(
					"e%d -> e%d: the drawn route ends %s, the target point is %s"
					% [source, target, end, Vector2(stop.x, stop.z)]
				)
			)
		var drawn_m: float = 0.0
		for index: int in points.size() - 1:
			drawn_m += points[index].distance_to(points[index + 1])
		if absf(drawn_m - route.distance_m) > 0.05:
			problems.append(
				(
					"e%d -> e%d: the drawn route is %.3f m, distance_m %.3f"
					% [source, target, drawn_m, route.distance_m]
				)
			)
		drawn += 1

	## What a route's path costs, summed here from the graph: the source's
	## remainder, every edge between whole, and the target's part.
	static func resum(
		graph: RoadGraph, route: RoadRouter.Route, from_t: float, to_t: float
	) -> float:
		var last: int = route.edges.size() - 1
		if last == 0:
			return absf(to_t - from_t) * graph.plan_length_of(route.edges[0])
		var total: float = 0.0
		for index: int in route.edges.size():
			var length_m: float = graph.plan_length_of(route.edges[index])
			var along: bool = route.forward[index] == 1
			if index == 0:
				total += ((1.0 - from_t) if along else from_t) * length_m
			elif index == last:
				total += (to_t if along else (1.0 - to_t)) * length_m
			else:
				total += length_m
		return total


## `P2-2`'s last acceptance criterion, as one query's budget in microseconds.
const QUERY_BUDGET_USEC: float = 1000.0

## Plan spacing of the timing lattice, in metres. 10 m over Wan Chai is ~15,000
## probes: enough that a p99 is a property of the code rather than of the sample,
## and fine enough that the lattice lands on roads as well as between them.
const PROBE_SPACING_M: float = 10.0

## Queries run before timing starts, so the first call's lazy allocation is not
## charged to the distribution it would otherwise dominate.
const WARMUP_PROBES: int = 200


## `P2-2`'s last acceptance criterion: nearest-edge is sub-millisecond.
##
## **Timed over a lattice covering the whole region, not along the road.** The
## two are different costs and only the worse one is the budget: a query on a
## centreline is won in the first ring, while a query in the middle of a block
## finds nothing near it and expands rings until the radius bound stops it. A
## road-only probe would measure the easy half and report it as the answer, so
## the misses are here on purpose and are counted separately.
##
## **Asserted on p99 rather than on the maximum.** Every sample carries two
## `Time.get_ticks_usec()` calls and whatever the OS did during the query, so a
## lone outlier is a fact about the machine; a p99 over thousands of probes is a
## fact about the code. The maximum is printed anyway — it costs nothing and a
## pathological one is worth seeing — but it is not the gate.
##
## The measurement is pessimistic by construction, which is the direction that
## matters: the timer calls are charged to the query, so overhead can only make
## a fast query look slow and never the reverse.
##
## ⚠️ **This is the acceptance criterion, not a regression alarm.** Measured by
## disabling `nearest_edge`'s ring early-exit: on-road p50 went 5 -> 56 us and
## p99 10 -> 117 us, an order of magnitude, and the budget never noticed because
## 117 us is still comfortably sub-millisecond. Catching that needs the printed
## distribution to be compared against the baseline in `PROGRESS.md` by someone
## reading it. Tightening the budget to make it fail would be inventing a
## requirement `P2-2` never set.
func _check_query_time(graph: RoadGraph, bounds: AABB, edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = []

	var lattice: PackedVector3Array = PlanLattice.over(bounds, PROBE_SPACING_M)
	var on_road: PackedVector3Array = _midpoints(edges)
	if lattice.size() < WARMUP_PROBES or on_road.is_empty():
		problems.append(
			(
				"too few probes to time: %d over the region, %d on the road"
				% [lattice.size(), on_road.size()]
			)
		)
		return problems

	# 🔴 **Lifted to a road-like height, because `PlanLattice.over` returns
	# `y = 0` and no road in this region is there** — 27 of 3,696 level-0
	# vertices lie within `LEVEL_REACH_M` of zero, against a p50 of 4.22 m. Left
	# as published, `P4-1`'s height preference finds no on-level candidate for
	# 95.7% of these probes, so `nearest_edge` falls through to its fallback and
	# scans the full radius every time: the sweep would time the one case a car
	# is never in, and stop timing the common one. ⚠️ **The budget cannot catch
	# that** — this function's own note below records the same class of miss,
	# where disabling the ring early-exit moved on-road p50 5 → 56 us and the
	# gate never noticed.
	#
	# ⚠️ Both arms still run: a lattice cell over a flyover, a rooftop or the
	# harbour is off-level at this height too, so the fallback keeps a real
	# share of the population rather than being tuned out of it.
	var deck: float = _median_height(on_road)
	for index: int in lattice.size():
		lattice[index] = Vector3(lattice[index].x, deck, lattice[index].z)

	# Discarded on purpose. Without it the first sample carries the allocation of
	# every `Hit` and `Array[Vector2i]` the query path touches, which lands in the
	# maximum and reads as a pathological query.
	for index: int in WARMUP_PROBES:
		graph.nearest_edge(lattice[index])

	problems.append_array(_time_queries(graph, "whole region", lattice))
	problems.append_array(_time_queries(graph, "on the road", on_road))
	return problems


## The median height of the drawn road, so the region lattice sits where a car does.
##
## Through `_percentile` rather than indexing the middle: that is this file's one
## statement of how a rank is taken from a sorted sample, and a second one here
## would be an integer division to get wrong.
static func _median_height(points: PackedVector3Array) -> float:
	var heights: PackedFloat32Array = PackedFloat32Array()
	for point: Vector3 in points:
		heights.append(point.y)
	heights.sort()
	return _percentile(heights, 0.5)


## Time one probe population and report its distribution, failing on p99.
func _time_queries(
	graph: RoadGraph, label: String, points: PackedVector3Array
) -> PackedStringArray:
	var problems: PackedStringArray = []
	var samples := PackedFloat32Array()
	samples.resize(points.size())
	var hits: int = 0
	for index: int in points.size():
		var started: int = Time.get_ticks_usec()
		var hit: RoadGraph.Hit = graph.nearest_edge(points[index])
		samples[index] = float(Time.get_ticks_usec() - started)
		if hit.hit():
			hits += 1
	samples.sort()

	var p99: float = _percentile(samples, 0.99)
	print(
		(
			"  query time (%s): n=%d, %d hit — p50 %.1f us, p99 %.1f us, max %.1f us"
			% [
				label,
				samples.size(),
				hits,
				_percentile(samples, 0.5),
				p99,
				samples[samples.size() - 1],
			]
		)
	)
	if p99 > QUERY_BUDGET_USEC:
		problems.append(
			(
				"nearest_edge p99 is %.1f us over the %s, above the %.0f us budget"
				% [p99, label, QUERY_BUDGET_USEC]
			)
		)
	return problems


## `P3-43`: `RoadRouter` against `tools/reachability.py --json`, and the shipped
## profiles against the graph's own predicates.
##
## The survey profiles reproduce the tool's two populations exactly (level 0,
## every rule, no U-turn) and are diffed pair for pair. The shipped `legal` and
## `player` profiles are a different population — `is_drivable` admits the
## measured level-1 edges the tool never routes — so they are pinned three ways
## instead: `admits` equals the predicate it claims, edge by edge; every lane
## pair is still routed by `legal` no longer than before (edges were added,
## none taken); every legal pair is routed by `player` no longer, and at least
## one strictly shorter — rules broken buy something. Direction is pinned by
## the state count and not by a route: a player profile that quietly obeyed
## one-way would still shorten routes through the turns and U-turns it frees.
##
## One pass per legal destination: its column is searched once and read by
## both monotonicity checks and the route pins alike, which is what keeps this
## at a few seconds a region rather than a search per check per target.
func _check_router(graph: RoadGraph, manifest: CityManifest) -> PackedStringArray:
	var problems: PackedStringArray = []
	var out: String = (
		ProjectSettings.globalize_path("res://../etl/out/%s" % manifest.region_id).simplify_path()
	)
	var path: String = out.path_join("reachability.json")
	var command: String = RouterDiff.reference_command(manifest.region_id, "")
	var table: Dictionary = RouterDiff.read(path)
	if table.is_empty():
		problems.append("no reachability table at %s. Write it: %s" % [path, command])
		return problems
	var stale: String = RouterDiff.staleness(table, graph, manifest.lane_width_m)
	if not stale.is_empty():
		problems.append("%s is stale: %s. Re-run: %s" % [path, stale, command])
		return problems
	problems.append_array(RouterDiff.check_surveys(graph, table.get("populations", {})))

	var legal_profile: RoadRouter.Profile = RoadRouter.Profile.legal()
	var player_profile: RoadRouter.Profile = RoadRouter.Profile.player()
	var off_grade_admitted: int = 0
	var between_bars: int = 0
	for edge_id: int in graph.edge_ids():
		var legal_admits: bool = legal_profile.admits(graph, edge_id)
		var player_admits: bool = player_profile.admits(graph, edge_id)
		if legal_admits != graph.is_routable(edge_id):
			problems.append("e%d: legal.admits disagrees with is_routable" % edge_id)
		if player_admits != (graph.is_drivable(edge_id) and graph.fits_car(edge_id)):
			problems.append("e%d: player.admits disagrees with is_drivable and fits_car" % edge_id)
		if legal_admits and graph.level_of(edge_id) != 0:
			off_grade_admitted += 1
		if player_admits and not legal_admits:
			between_bars += 1
	# Refused vacuity: with no edge between the two bars the two profiles admit
	# one network, and with no off-grade edge admitted the survey diff above
	# already was the whole of this check.
	if off_grade_admitted == 0:
		problems.append("the legal profile admits no off-grade edge; nothing beyond the survey")
	if between_bars == 0:
		problems.append("no edge is admitted by the player and refused to traffic (Q19)")

	var lane: RoadRouter = RouterScript.new(
		graph, RoadRouter.Profile.survey(RoadRouter.Profile.Bar.LANE)
	)
	var legal: RoadRouter = RouterScript.new(graph, legal_profile)
	var player: RoadRouter = RouterScript.new(graph, player_profile)
	var legal_edges: PackedInt32Array = legal.admitted_edge_ids()
	var two_way: int = 0
	for edge_id: int in legal_edges:
		if not graph.is_one_way(edge_id):
			two_way += 1
	if legal.state_count() != legal_edges.size() + two_way:
		problems.append(
			(
				"legal holds %d states over %d edges of which %d two-way; one-way is not obeyed"
				% [legal.state_count(), legal_edges.size(), two_way]
			)
		)
	if player.state_count() != 2 * player.admitted_edge_ids().size():
		problems.append(
			(
				"player holds %d states over %d edges; it is obeying one-way"
				% [player.state_count(), player.admitted_edge_ids().size()]
			)
		)

	var lane_to_legal := Monotone.new()
	var legal_to_player := Monotone.new()
	var pins := RoutePins.new()
	for target: int in legal_edges:
		var by_legal: Dictionary = legal.distances_to(target)
		if lane.is_admitted(target):
			lane_to_legal.add(lane.distances_to(target), by_legal, RouterDiff.TOLERANCE_M)
		legal_to_player.add(by_legal, player.distances_to(target), RouterDiff.TOLERANCE_M)
		pins.visit(graph, legal, target, by_legal)
	if lane_to_legal.lost > 0 or lane_to_legal.longer > 0:
		problems.append(
			(
				"legal loses %d of the lane population's %d pairs and lengthens %d"
				% [lane_to_legal.lost, lane_to_legal.pairs, lane_to_legal.longer]
			)
		)
	if legal_to_player.lost > 0 or legal_to_player.longer > 0:
		problems.append(
			(
				"player loses %d of legal's %d pairs and lengthens %d"
				% [legal_to_player.lost, legal_to_player.pairs, legal_to_player.longer]
			)
		)
	if legal_to_player.shorter == 0:
		problems.append("the player profile shortens no legal route; it is obeying the rules")
	problems.append_array(pins.problems)
	if pins.unreachable == 0:
		problems.append("no unreachable pair found to check the defined answer on")
	if pins.started_against == 0:
		problems.append("no re-summed route set off against its source's vertex order")
	if pins.tied == 0:
		problems.append("no one-way pair to tie route() to the table")
	problems.append_array(_check_same_edge(graph, legal))
	problems.append_array(_check_source_tree(legal))
	print(
		(
			"  router[legal]: %d states, %d off-grade edges, %d pairs; %d pairs no longer than at the lane"
			% [legal.state_count(), off_grade_admitted, legal_to_player.pairs, lane_to_legal.pairs]
		)
	)
	print(
		(
			"  router[player]: %d states, %d edges between the bars, %d of %d legal pairs shorter"
			% [
				player.state_count(),
				between_bars,
				legal_to_player.shorter,
				legal_to_player.pairs,
			]
		)
	)
	print(
		(
			(
				"  routes: %d re-summed (%d set off against, %d drawn), %d tied to the table, "
				+ "%d without a route"
			)
			% [pins.resummed, pins.started_against, pins.drawn, pins.tied, pins.unreachable]
		)
	)
	return problems


## Staying on one edge: forward on a one-way edge, and backward on a two-way one.
func _check_same_edge(graph: RoadGraph, router: RoadRouter) -> PackedStringArray:
	var problems: PackedStringArray = []
	var one_way_checked: bool = false
	var two_way_checked: bool = false
	for edge_id: int in router.admitted_edge_ids():
		var length_m: float = graph.plan_length_of(edge_id)
		if graph.is_one_way(edge_id) and not one_way_checked:
			one_way_checked = true
			var along: RoadRouter.Route = router.route(edge_id, 0.25, edge_id, 0.75)
			if (
				not along.found
				or along.edges != PackedInt32Array([edge_id])
				or absf(along.distance_m - 0.5 * length_m) > 1e-6
			):
				problems.append(
					"e%d: 0.25 -> 0.75 along a one-way edge is not half its length" % edge_id
				)
		if not graph.is_one_way(edge_id) and not two_way_checked:
			two_way_checked = true
			var back: RoadRouter.Route = router.route(edge_id, 0.75, edge_id, 0.25)
			if (
				not back.found
				or back.edges != PackedInt32Array([edge_id])
				or back.forward[0] != 0
				or absf(back.distance_m - 0.5 * length_m) > 1e-6
			):
				problems.append(
					"e%d: 0.75 -> 0.25 on a two-way edge is not half its length, against" % edge_id
				)
			# Seeded the way the car faces (`P3-46`): facing along, the point
			# behind is reached the long way round or not at all, never by
			# turning on the spot; seeded against, it is the direct drive again.
			var facing: RoadRouter.Route = router.route(
				edge_id, 0.75, edge_id, 0.25, RoadRouter.Facing.ALONG
			)
			if facing.found and (facing.forward[0] != 1 or facing.edges.size() < 2):
				problems.append(
					"e%d: 0.75 -> 0.25 seeded along still turns round on the spot" % edge_id
				)
			if facing.found and facing.distance_m <= back.distance_m:
				problems.append(
					"e%d: the drive round the block is no longer than the U-turn" % edge_id
				)
			var turned: RoadRouter.Route = router.route(
				edge_id, 0.75, edge_id, 0.25, RoadRouter.Facing.AGAINST
			)
			if (
				not turned.found
				or turned.edges != back.edges
				or absf(turned.distance_m - back.distance_m) > 1e-6
			):
				problems.append("e%d: seeded against is not the direct drive back" % edge_id)
		if one_way_checked and two_way_checked:
			break
	if not one_way_checked or not two_way_checked:
		problems.append("no one-way and two-way edge pair to check the same-edge routes on")
	return problems


## `Q203`: the forward search agrees with `route` on every pair of a sample of
## edges, both ways along each, the same edge included — found or not.
func _check_source_tree(router: RoadRouter) -> PackedStringArray:
	var problems: PackedStringArray = []
	var edges: PackedInt32Array = router.admitted_edge_ids()
	var sample: PackedInt32Array = []
	var stride: int = maxi(1, floori(edges.size() / 40.0))
	for i: int in range(0, edges.size(), stride):
		sample.append(edges[i])
	var trees: Array[RoadRouter.SourceTree] = []
	for source: int in sample:
		trees.append(router.source_tree(source, 0.7))
	var pairs: int = 0
	var unreached: int = 0
	var worst_m: float = 0.0
	for target: int in sample:
		for to_t: float in [0.2, 0.9]:
			for i: int in sample.size():
				var by_route: RoadRouter.Route = router.route(sample[i], 0.7, target, to_t)
				var by_tree: float = router.distance_from(trees[i], target, to_t)
				pairs += 1
				if not by_route.found:
					unreached += 1
					if by_tree != INF:
						problems.append(
							(
								"e%d -> e%d: the forward search reaches what route() cannot"
								% [sample[i], target]
							)
						)
					continue
				var gap: float = absf(by_tree - by_route.distance_m)
				worst_m = maxf(worst_m, gap)
				if gap > 1e-6:
					problems.append(
						(
							"e%d -> e%d at %.1f: the forward search says %.3f m, route() %.3f m"
							% [sample[i], target, to_t, by_tree, by_route.distance_m]
						)
					)
		if problems.size() > 10:
			break
	if router.source_tree(-1, 0.5) != null:
		problems.append("a forward search from an edge off the network")
	print(
		(
			"  source trees: %d pairs from %d sources tied to route(), %d unreached, worst %f m"
			% [pairs, sample.size(), unreached, worst_m]
		)
	)
	return problems


## `P3-43`: `prepare` inside a frame and `route` inside the query budget, for
## both shipped profiles, from every admitted edge to every fare node.
##
## Every edge as a source rather than the fare pairs alone: Causeway Bay has
## seven fares, and 42 pairs is not a distribution a p99 can be read off.
func _check_route_time(graph: RoadGraph, manifest: CityManifest) -> PackedStringArray:
	var problems: PackedStringArray = []
	var fares: Dictionary = GeneratedFares.load_fares(manifest.fares_path)
	var nodes: Array = fares.get("nodes", [])
	if nodes.is_empty():
		problems.append("no fare nodes to time routes to")
		return problems
	for label: String in ["legal", "player"]:
		var profile: RoadRouter.Profile = (
			RoadRouter.Profile.legal() if label == "legal" else RoadRouter.Profile.player()
		)
		var router: RoadRouter = RouterScript.new(graph, profile)
		var sources: PackedInt32Array = router.admitted_edge_ids()
		var prepares := PackedFloat32Array()
		var samples := PackedFloat32Array()
		var found: int = 0
		for node: Dictionary in nodes:
			var target: int = int(node.get("nearest_edge", -1))
			var target_t: float = float(node.get("edge_t", 0.0))
			if not router.is_admitted(target):
				continue
			var started: int = Time.get_ticks_usec()
			router.prepare(target, target_t)
			prepares.append(float(Time.get_ticks_usec() - started))
			# The first route after a prepare carries no allocation of its own,
			# but the sweep is warmed once anyway, as `_check_query_time` is.
			router.route(sources[0], ROUTE_FROM_T, target, target_t)
			for source: int in sources:
				started = Time.get_ticks_usec()
				var route: RoadRouter.Route = router.route(source, ROUTE_FROM_T, target, target_t)
				samples.append(float(Time.get_ticks_usec() - started))
				if route.found:
					found += 1
		if samples.size() < 100:
			problems.append("%s: %d route samples is too few to time" % [label, samples.size()])
			continue
		prepares.sort()
		samples.sort()
		var prepare_max: float = prepares[prepares.size() - 1]
		var p99: float = _percentile(samples, 0.99)
		print(
			(
				"  route time (%s): %d destinations prepared, p50 %.0f us, max %.0f us; %d routes, %d found — p50 %.1f us, p99 %.1f us, max %.1f us"
				% [
					label,
					prepares.size(),
					_percentile(prepares, 0.5),
					prepare_max,
					samples.size(),
					found,
					_percentile(samples, 0.5),
					p99,
					samples[samples.size() - 1],
				]
			)
		)
		if prepare_max > PREPARE_BUDGET_USEC:
			problems.append(
				(
					"%s: preparing a destination took %.0f us, above the %.0f us frame"
					% [label, prepare_max, PREPARE_BUDGET_USEC]
				)
			)
		if p99 > QUERY_BUDGET_USEC:
			problems.append(
				(
					"%s: route p99 is %.1f us, above the %.0f us budget"
					% [label, p99, QUERY_BUDGET_USEC]
				)
			)
	return problems


## Midpoint of every drivable edge — where the car actually asks from.
func _midpoints(edges: Array) -> PackedVector3Array:
	var points := PackedVector3Array()
	for edge: Dictionary in edges:
		if int(edge.get("elevation_level", 0)) != 0:
			continue
		var polyline: Array = edge.get("polyline", [])
		if polyline.size() < 2:
			continue
		var mid: Array = polyline[floori(polyline.size() / 2.0)]
		points.append(Vector3(mid[0], mid[1], mid[2]))
	return points


## Value at `fraction` through an ascending sample.
static func _percentile(sorted_samples: PackedFloat32Array, fraction: float) -> float:
	if sorted_samples.is_empty():
		return 0.0
	var last: int = sorted_samples.size() - 1
	return sorted_samples[clampi(int(fraction * float(last) + 0.5), 0, last)]
