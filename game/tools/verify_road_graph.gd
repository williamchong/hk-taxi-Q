## Checks `RoadGraph`'s queries against the graph they read, headless (`P2-2`).
##
##     godot --headless --path game --script res://tools/verify_road_graph.gd
##
## The fourth verify tool, and the first that asserts *logic* rather than the
## shape of a generated asset. `P2-2`'s acceptance criteria say the queries are
## unit-tested, and this repo has no GDScript test framework — it has three tools
## that assert facts and exit non-zero, run by `tools/check.sh` for their exit
## code. Adding a fourth is a smaller change than adding a dependency, and it
## lands the assertions somewhere CI already runs.
##
## The load-bearing check is `Q13`: `nearest_edge` must never hand a car an
## off-grade edge. Everything else here exists so that a query which quietly
## stopped working could not pass by returning nothing.
##
## Exits non-zero if the graph is missing or any check fails.
extends "res://tools/verify_road_graph_router.gd"

const GeneratedRoadGraph = preload("res://scripts/city/generated_road_graph.gd")
## Below this and the index is not doing its job — Wan Chai has 737 level-0
## edges today. A floor rather than an equality: the region can grow.
const MIN_DRIVABLE_EDGES: int = 100

## A query this far from any road must miss rather than reach across the region.
const FAR_AWAY: Vector3 = Vector3(-5000.0, 0.0, -5000.0)


func _init() -> void:
	# Neither loader is re-explained here. Both have already pushed the reason
	# and the command that fixes it — and for a stale schema that reason is not
	# the missing-file hint, so repeating one would name the wrong fix half the
	# time. `verify_city.gd` and `verify_tiles.gd` refuse for the same reason.
	var document: Dictionary = GeneratedRoadGraph.load_graph()
	var manifest: CityManifest = CityManifest.load_manifest()
	if document.is_empty() or manifest == null:
		quit(1)
		return

	var graph: RoadGraph = RoadGraph.from_document(document, manifest)
	var problems: PackedStringArray = _check(graph, document, manifest)
	_report(problems, GeneratedRoadGraph.path())


func _check(graph: RoadGraph, document: Dictionary, manifest: CityManifest) -> PackedStringArray:
	var problems: PackedStringArray = []
	var edges: Array = document.get("edges", [])

	if graph.edge_count() < 1:
		problems.append("the graph parsed no edges")
		return problems
	if graph.indexed_segment_count() < 1:
		problems.append("no drivable segments were indexed")
		return problems

	# --- the graph keeps every edge, drivable or not -----------------------
	var off_grade: Array[int] = []
	var drivable: Array[int] = []
	for edge: Dictionary in edges:
		var id: int = int(edge.get("id", -1))
		if int(edge.get("elevation_level", 0)) == 0:
			drivable.append(id)
		else:
			off_grade.append(id)
		if graph.polyline_of(id).is_empty() and (edge.get("polyline", []) as Array).size() >= 2:
			problems.append("edge %d is in the document but not in the graph" % id)
	if drivable.size() < MIN_DRIVABLE_EDGES:
		problems.append(
			"%d drivable edges, expected at least %d" % [drivable.size(), MIN_DRIVABLE_EDGES]
		)
	if off_grade.is_empty():
		problems.append(
			(
				"no off-grade edges in the document — the Q13 check below cannot fail, "
				+ "so it would pass vacuously"
			)
		)

	# --- Q13, REVERSED by P4-1: a query serves the level it is asked on ----
	#
	# 🔴 **`P2-2`'s criterion was "nearest_edge never returns an off-grade edge"
	# and this is its deliberate reversal, not a relaxation.** The old rule is
	# kept exactly where the network is still shut, and the new one is asserted
	# where it is open.
	#
	# ⚠️ **These three counters pin CODE against CODE, not the bundle, and by
	# `Q72`'s standard that has to be said rather than implied.** `_cells` is
	# filled under `_drivable`, and `_fill` can only return an indexed segment,
	# so no data makes a closed edge leak into a query and no data leaves an open
	# deck unserved — every open probe stands on one of that edge's own indexed
	# vertices. What they catch is `_index`'s filter drifting from
	# `is_drivable`, which is a change someone makes and not one a region has.
	#
	# Asked where it is most likely to break rather than at random: every vertex
	# of every off-grade edge, which is exactly where a flyover centreline is
	# nearest in plan to the query point. A car under the Canal Road Flyover is
	# this query, and so is a car on top of it.
	var closed_leaks: int = 0
	var unserved: int = 0
	var wrong_level: int = 0
	var probes: int = 0
	var open_probes: int = 0
	for edge: Dictionary in edges:
		if int(edge.get("elevation_level", 0)) == 0:
			continue
		var open: bool = graph.is_drivable(int(edge.get("id", -1)))
		for raw: Array in edge.get("polyline", []):
			probes += 1
			var at := Vector3(raw[0], raw[1], raw[2])
			var hit: RoadGraph.Hit = graph.nearest_edge(at)
			if hit.hit() and not graph.is_drivable(hit.edge_id):
				closed_leaks += 1
				if closed_leaks == 1:
					problems.append(
						(
							"nearest_edge returned closed edge %d (level %d) at %s"
							% [hit.edge_id, graph.level_of(hit.edge_id), str(raw)]
						)
					)
			if not open:
				continue
			open_probes += 1
			# On an open deck the query stands on the centreline itself, so the
			# answer must be a road at that deck's own height. Which edge is not
			# asserted: two ramps of one interchange overlap in plan and either
			# is a defensible answer; the level is what P4-1 opened.
			if not hit.hit():
				unserved += 1
				if unserved == 1:
					problems.append("nearest_edge missed an open off-grade deck at %s" % str(raw))
			elif absf(hit.point.y - at.y) > RoadGraph.LEVEL_REACH_M:
				wrong_level += 1
				if wrong_level == 1:
					(
						problems
						. append(
							(
								"nearest_edge resolved an open deck at %s to edge %d, %.2f m off in height"
								% [str(raw), hit.edge_id, at.y - hit.point.y]
							)
						)
					)
	if closed_leaks > 0:
		problems.append("%d of %d probes resolved to a closed edge" % [closed_leaks, probes])
	if unserved > 0:
		problems.append("%d of %d open-deck probes hit nothing" % [unserved, open_probes])
	if wrong_level > 0:
		problems.append(
			"%d of %d open-deck probes resolved to another level" % [wrong_level, open_probes]
		)
	if probes == 0:
		problems.append("the Q13 check ran no probes")
	if open_probes == 0:
		problems.append(
			(
				"no off-grade edge is drivable, so P4-1's half of this check cannot fail "
				+ "and it would pass vacuously"
			)
		)
	else:
		print("  P4-1: %d of %d off-grade probes stand on an open deck" % [open_probes, probes])

	# --- queries resolve where a car actually is ---------------------------
	#
	# Every drivable edge's own midpoint must resolve to that edge. This is the
	# check that fails if the index buckets wrongly: a cell key computed with the
	# wrong stride still returns *an* edge, just not the one underfoot.
	var wrong: int = 0
	var missed: int = 0
	var first: String = ""
	for edge: Dictionary in edges:
		if int(edge.get("elevation_level", 0)) != 0:
			continue
		var points: Array = edge.get("polyline", [])
		if points.size() < 2:
			continue
		var mid: Array = points[floori(points.size() / 2.0)]
		var at := Vector3(mid[0], mid[1], mid[2])
		var hit: RoadGraph.Hit = graph.nearest_edge(at)
		if not hit.hit():
			missed += 1
		elif hit.edge_id != int(edge.get("id", -1)):
			# A tie is legitimate where two edges share a vertex, so only count
			# it wrong when the winner is genuinely further from the point.
			if hit.distance > 0.5:
				wrong += 1
				if first.is_empty():
					first = (
						"edge %d's midpoint resolved to edge %d at %.2f m"
						% [int(edge.get("id", -1)), hit.edge_id, hit.distance]
					)
	if missed > 0:
		problems.append("%d drivable edge midpoints resolved to nothing" % missed)
	if wrong > 0:
		problems.append("%d midpoints resolved to a different edge — %s" % [wrong, first])

	# --- a miss is a miss --------------------------------------------------
	if graph.nearest_edge(FAR_AWAY).hit():
		problems.append("a query 5 km outside the region still found a road")

	# --- the lane centre is off the centreline -----------------------------
	#
	# The seam between opposed carriageway ribbons is the one place a wheel must
	# not land, so a lane centre that coincides with the centreline is a silent
	# return to the bug `P0-5` hit. Checked on a real edge rather than argued.
	problems.append_array(_check_lanes(graph, edges))

	# --- Q23: the width follows the structure, part-way along an edge -------
	problems.append_array(_check_structure_width(graph, edges))

	# --- Q51: passability is expressed, and not enforced --------------------
	problems.append_array(_check_clearance(graph, edges, manifest))

	# --- Q19: the player's fence is a second bar, not a retuned first one ---
	problems.append_array(_check_car_bar(graph, edges, manifest))

	# --- Q54: the kerbside restrictions are well formed ---------------------
	problems.append_array(_check_kerbside(edges))
	problems.append_array(_check_foreign(edges, document.get("foreign_edges", [])))

	# --- P3-43: the topology a router reads is the document's ---------------
	problems.append_array(_check_topology(graph, edges, document.get("turn_restrictions", [])))

	# --- P3-43: the router agrees with reachability.py, pair for pair -------
	problems.append_array(_check_router(graph, manifest))

	# --- P3-43: a prepared route reads inside the query budget -------------
	problems.append_array(_check_route_time(graph, manifest))

	# --- P2-2: a query fits inside a frame ---------------------------------
	problems.append_array(_check_query_time(graph, manifest.bounds, edges))

	# --- Q229: a narrowed query never answers with an edge it was refused ---
	problems.append_array(_check_accept(graph, edges))

	if problems.is_empty():
		print(
			(
				"  road graph: %d edges, %d drivable, %d indexed segments, %d Q13 probes"
				% [graph.edge_count(), drivable.size(), graph.indexed_segment_count(), probes]
			)
		)
		# 🔴 **Split by level, never pooled** (`Q57`). Since `P4-1` opened the
		# off-grade network these two counters span two populations: ground
		# proud of a street and a parapet on a viaduct want opposite fixes, and
		# a single total hides which one moved. It is also the only place a
		# reader can see that the off-grade rows reach the counters at all.
		# Swept once each: both are O(edges x stations), and the print blocks
		# below asked for them twice more apiece.
		var blocked: PackedInt32Array = graph.impassable_edge_ids()
		var fenced: PackedInt32Array = graph.fenced_edge_ids()
		var blocked_off: int = _off_grade_share(graph, blocked)
		var fenced_off: int = _off_grade_share(graph, fenced)
		print(
			(
				"  clearance: %d drivable edges keep under one lane (%.2f m) clear — %d at grade, %d off"
				% [blocked.size(), graph.lane_width_m(), blocked.size() - blocked_off, blocked_off]
			)
		)
		print(
			(
				"  fence: %d of those keep under the car's own %.2f m — %d at grade, %d off"
				% [fenced.size(), graph.car_width_m(), fenced.size() - fenced_off, fenced_off]
			)
		)
	return problems


## How many of a set are off-grade, for the split above.
static func _off_grade_share(graph: RoadGraph, ids: PackedInt32Array) -> int:
	var off: int = 0
	for edge_id: int in ids:
		if graph.level_of(edge_id) != 0:
			off += 1
	return off


## `nearest_edge`'s `accept` (`Q229`, the reset's bar): at every edge's
## midpoint the plain answer is refused and the query asked again. The second
## answer is never the refused edge and never nearer than it; an `accept` that
## takes everything changes nothing; one that takes nothing is a miss. A filter
## applied to one of the two candidates the query keeps (`best`, `any`) and not
## the other hands back the refused edge wherever the level fallback is taken.
func _check_accept(graph: RoadGraph, edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = []
	var probes: int = 0
	var elsewhere: int = 0
	var reach: float = RoadGraph.NEAREST_REACH_M
	var all: Callable = func(_edge_id: int) -> bool: return true
	var nothing: Callable = func(_edge_id: int) -> bool: return false
	for at: Vector3 in _midpoints(edges):
		var plain: RoadGraph.Hit = graph.nearest_edge(at)
		if not plain.hit():
			continue
		probes += 1
		var refused: int = plain.edge_id
		var other: RoadGraph.Hit = graph.nearest_edge(
			at, Vector3.ZERO, reach, func(edge_id: int) -> bool: return edge_id != refused
		)
		if other.hit():
			elsewhere += 1
		if other.edge_id == refused or (other.hit() and other.distance < plain.distance - 1e-4):
			(
				problems
				. append(
					(
						"nearest_edge at %s answered edge %d at %.2f m with edge %d refused (plain %.2f m)"
						% [at, other.edge_id, other.distance, refused, plain.distance]
					)
				)
			)
			break
		var every: RoadGraph.Hit = graph.nearest_edge(at, Vector3.ZERO, reach, all)
		var none: RoadGraph.Hit = graph.nearest_edge(at, Vector3.ZERO, reach, nothing)
		if every.edge_id != refused or none.hit():
			(
				problems
				. append(
					(
						"nearest_edge at %s: accepting every edge answered %d (plain %d), accepting none %d"
						% [at, every.edge_id, refused, none.edge_id]
					)
				)
			)
			break
	if probes == 0 or elsewhere == 0:
		problems.append(
			(
				"nearest_edge's accept was never exercised: %d probes, %d answered elsewhere"
				% [probes, elsewhere]
			)
		)
	if problems.is_empty():
		print(
			(
				"  accept: %d midpoints, the refused edge never answered, %d found another"
				% [probes, elsewhere]
			)
		)
	return problems


## `P3-43`: `from` / `to`, the turn bans, the 64-bit plan length and `point_at`
## read back what the document says, edge by edge.
##
## The length is pinned at 1e-6 m against a float64 re-sum done HERE, over the
## raw doubles — that is what holds the loader to 64-bit. ⚠️ A loader that summed
## `Vector3`s instead would still land within 0.001 m (measured 4.7e-4 over the
## longest route), so a millimetre tolerance would not be a check of this.
func _check_topology(graph: RoadGraph, edges: Array, rules: Array) -> PackedStringArray:
	var problems: PackedStringArray = []
	var checked: int = 0
	var worst_length_m: float = 0.0
	for edge: Dictionary in edges:
		var polyline: Array = edge.get("polyline", [])
		if polyline.size() < 2:
			continue
		var id: int = int(edge.get("id", -1))
		checked += 1
		if graph.from_node_of(id) != int(edge.get("from", -2)):
			problems.append("e%d: from_node_of disagrees with the document" % id)
		if graph.to_node_of(id) != int(edge.get("to", -2)):
			problems.append("e%d: to_node_of disagrees with the document" % id)

		var expected_m: float = 0.0
		for step: int in polyline.size() - 1:
			var a: Array = polyline[step]
			var b: Array = polyline[step + 1]
			var dx: float = float(b[0]) - float(a[0])
			var dz: float = float(b[2]) - float(a[2])
			expected_m += sqrt(dx * dx + dz * dz)
		var error_m: float = absf(graph.plan_length_of(id) - expected_m)
		worst_length_m = maxf(worst_length_m, error_m)
		if error_m > 1e-6:
			problems.append(
				(
					"e%d: plan_length_of %.9f m against %.9f m re-summed from the document"
					% [id, graph.plan_length_of(id), expected_m]
				)
			)

		var points: PackedVector3Array = graph.polyline_of(id)
		var first: Vector3 = points[0]
		var last: Vector3 = points[points.size() - 1]
		if graph.point_at(id, 0.0) != first or graph.point_at(id, 1.0) != last:
			problems.append("e%d: point_at(0) / point_at(1) are not the polyline's ends" % id)
		var middle: Vector3 = graph.point_at(id, 0.5)
		if _plan_gap_to_polyline(middle, points) > 0.01:
			problems.append("e%d: point_at(0.5) is off the polyline" % id)

	if checked == 0:
		problems.append("no edge to check the topology of")
	if rules.is_empty():
		problems.append("no turn restriction to check is_turn_banned against")

	var keys: Dictionary[Vector3i, bool] = {}
	for rule: Dictionary in rules:
		keys[Vector3i(int(rule["from_edge"]), int(rule["via_node"]), int(rule["to_edge"]))] = true
	var reversals_checked: int = 0
	for key: Vector3i in keys:
		if not graph.is_turn_banned(key.x, key.y, key.z):
			problems.append(
				"turn %d -> %d -> %d is published and not banned" % [key.x, key.y, key.z]
			)
		# The reversed movement is a different turn and must NOT be banned by it,
		# unless the source bans both — then it is its own rule and is skipped.
		var reversed := Vector3i(key.z, key.y, key.x)
		if keys.has(reversed):
			continue
		reversals_checked += 1
		if graph.is_turn_banned(reversed.x, reversed.y, reversed.z):
			problems.append(
				"turn %d -> %d -> %d is banned and nothing publishes it" % [key.z, key.y, key.x]
			)
	if not rules.is_empty() and reversals_checked == 0:
		problems.append("every turn restriction has its reversal published too; nothing to refute")
	print(
		(
			"  topology: %d edges, %d turn bans (%d reversals refuted), plan length worst %.9f m"
			% [checked, keys.size(), reversals_checked, worst_length_m]
		)
	)
	return problems


## Plan distance from a point to the nearest segment of a polyline.
static func _plan_gap_to_polyline(point: Vector3, points: PackedVector3Array) -> float:
	var best: float = INF
	for step: int in points.size() - 1:
		var a := Vector2(points[step].x, points[step].z)
		var b := Vector2(points[step + 1].x, points[step + 1].z)
		var p := Vector2(point.x, point.z)
		var span: Vector2 = b - a
		var t: float = 0.0
		if span.length_squared() > 0.0:
			t = clampf((p - a).dot(span) / span.length_squared(), 0.0, 1.0)
		best = minf(best, p.distance_to(a + span * t))
	return best


## `P5-7e`: the neighbour-owned runs a region publishes for the join live in
## their own list and never in `edges`. What would fail silently is a foreign
## run leaking into `edges` — drawn by nothing, yet drivable — or an id shared
## between the two lists, which a turn restriction naming it could not resolve.
## Every entry of `foreign_edges` must name its owner, and ids stay unique
## across both lists: an owned edge keeps its read ordinal, so `edges` has gaps
## where a run turned foreign and no reader may index it by position.
func _check_foreign(edges: Array, foreign: Array) -> PackedStringArray:
	var problems: PackedStringArray = PackedStringArray()
	var ids: Dictionary = {}
	for edge: Dictionary in edges:
		var id: int = int(edge.get("id", -1))
		if ids.has(id):
			problems.append("edge %d appears twice in `edges`" % id)
		if edge.has("foreign"):
			problems.append("edge %d is flagged foreign but sits in `edges`" % id)
		ids[id] = true
	for edge: Dictionary in foreign:
		var id: int = int(edge.get("id", -1))
		if ids.has(id):
			problems.append("foreign edge %d shares an id with an owned edge" % id)
		if str(edge.get("foreign", "")).is_empty():
			problems.append("foreign edge %d names no owner" % id)
		if not edge.has("source_id") or not edge.has("run"):
			problems.append("foreign edge %d carries no (source_id, run) identity" % id)
	return problems
