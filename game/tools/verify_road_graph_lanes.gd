## `verify_road_graph.gd`'s checks of the lanes, the widths, the car bar, the
## clearance and the kerbside. Moved here whole so each file can be read in one
## piece (`Q319`). Not a tool: `verify_road_graph.gd` extends this and is what
## runs.
extends "res://tools/verify_tool.gd"

## The `kerbside` vocabulary schema 4 publishes. Spelled out rather than
## compared as literals because `P3-3`'s traffic and `P3-9a`'s fares are the
## consumers to come, and four bare strings in a checker is how the reader and
## the writer end up disagreeing about one of them.
const KERB_NEAR: StringName = &"near"
const KERB_OFF: StringName = &"off"
const KERB_SINGLE: StringName = &"single"
const KERB_DOUBLE: StringName = &"double"

## The `lanes_source` that stands on an authored width (`Q130`), spelled once.
const ARROWS_UNMEASURED: String = "arrows_unmeasured"


## `Q54`: the no-stopping runs schema 4 publishes say something a consumer can act on.
##
## Nothing in the engine reads them yet — the marking shader takes the extent off
## the road mesh, and `P3-3`'s traffic and `P3-9a`'s fares are the consumers to
## come — so this is the only thing standing between a malformed join and a
## build that looks fine. Every failure here is one a reader would otherwise hit
## as a wrong answer rather than as an error: a range running off the end of its
## polyline, two runs claiming the same metre of one kerb, or a vocabulary the
## reader has no case for.
##
## The emptiness check is the one that earns its place. A join that stopped
## finding anything publishes a document that parses, validates and draws — and
## the region has 650 restricted edge sides, so zero is not a quiet region.
func _check_kerbside(edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = PackedStringArray()
	var runs: int = 0
	var metres: float = 0.0
	var last: Dictionary = {}

	for edge: Dictionary in edges:
		var published: Array = edge.get("kerbside", [])
		if published.is_empty():
			continue
		var id: int = int(edge.get("id", -1))
		var points: Array = edge.get("polyline", [])
		var length: float = 0.0
		for index: int in range(1, points.size()):
			length += RoadGraph.plan_distance(
				Vector3(points[index - 1][0], points[index - 1][1], points[index - 1][2]),
				Vector3(points[index][0], points[index][1], points[index][2])
			)

		last.clear()
		for run: Dictionary in published:
			runs += 1
			var side: String = str(run.get("side", ""))
			var kind: String = str(run.get("kind", ""))
			var from_m: float = float(run.get("from_m", -1.0))
			var to_m: float = float(run.get("to_m", -1.0))
			metres += to_m - from_m

			if side != KERB_NEAR and side != KERB_OFF:
				problems.append("edge %d has a kerbside run on side '%s'" % [id, side])
			if kind != KERB_SINGLE and kind != KERB_DOUBLE:
				problems.append("edge %d has a kerbside run of kind '%s'" % [id, kind])
			if from_m < 0.0 or to_m <= from_m or to_m > length + 1.0:
				problems.append(
					(
						"edge %d has a kerbside run %.2f-%.2f m on a %.2f m polyline"
						% [id, from_m, to_m, length]
					)
				)
			# Ordered and disjoint per side, which is what lets a consumer stop
			# at the first run covering a position rather than scan them all.
			if last.has(side) and from_m < float(last[side]):
				problems.append(
					"edge %d has overlapping or unordered %s runs at %.2f m" % [id, side, from_m]
				)
			last[side] = to_m

	if runs == 0:
		problems.append(
			"no edge carries a kerbside run; the NSR join found nothing, or stopped running"
		)
	elif problems.is_empty():
		print("  kerbside: %d no-stopping runs over %.0f m of kerb" % [runs, metres])
	return problems


## `Q23`: a level-0 edge that climbs onto a ramp is narrow there and wide later.
##
## The case `_check_lanes` cannot reach. It samples the midpoint of the first 50
## level-0 edges, and the 16 edges this is about are neither early in the
## document nor on structure at their middle — so every assertion there would go
## on passing if the per-station width were quietly collapsed back to one number
## per edge. This finds an edge that is genuinely mixed and asserts both ends.
##
## Refuses to pass vacuously: a build with no mixed edge at all is reported,
## because "the case never came up" and "the case works" are the same green.
func _check_structure_width(graph: RoadGraph, edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = PackedStringArray()
	var examined: int = 0
	# Mixed edges the floor actually lifted off structure. See the assertion at
	# the foot of the loop for why a count is needed beside "never narrower".
	var tapered: int = 0

	# Mixed edges whose ribbon is their TERRITORY (`Q129`) and so answer to no
	# floor at all: `Q23` is a statement about where the widening stops, and a
	# territory edge is drawn at the carriageway a publisher surveyed, on a deck
	# and off it alike. Counted so that "nothing examined" below can tell a bundle
	# with no mixed edges from one where the question no longer arises.
	var territory: int = 0

	for edge: Dictionary in edges:
		if int(edge.get("elevation_level", 0)) != 0:
			continue
		var flags: Array = edge.get("on_structure", [])
		var points: Array = edge.get("polyline", [])
		if flags.size() != points.size() or points.size() < 2:
			continue
		if graph.has_corridor(int(edge.get("id", -1))):
			if flags.has(true) and flags.has(false):
				territory += 1
			continue
		# The first flagged station, and the unflagged one **furthest from any**
		# of them. Not simply the last unflagged one: `surface.py` tapers the
		# width over ~15 m of the approach, so a station just past the flag is
		# legitimately mid-taper and neither narrow nor fully widened. Taking the
		# far end is the only place the at-grade width is certain to have
		# arrived.
		var on: int = -1
		var off: int = -1
		var furthest: int = -1
		for station: int in flags.size():
			if bool(flags[station]):
				if on < 0:
					on = station
				continue
			var span: int = flags.size()
			for other: int in flags.size():
				if bool(flags[other]):
					span = mini(span, absi(station - other))
			if span > furthest:
				furthest = span
				off = station
		# Both, or there is nothing mixed here to check.
		if on < 0 or off < 0:
			continue
		examined += 1

		var edge_id: int = int(edge.get("id", -1))
		var authored_half: float = graph.width_of(edge_id) * 0.5
		var on_deck: float = graph.drawn_half_width_of(edge_id, on)
		var on_street: float = graph.drawn_half_width_of(edge_id, off)

		# On the deck the ribbon is drawn at the authored street width — a
		# viaduct ends at a parapet, and widening it hangs the carriageway over
		# air. That is the whole of `Q23`.
		if absf(on_deck - authored_half) > 0.01:
			problems.append(
				(
					(
						"edge %d is on structure at station %d but drawn %.3f m wide, not its "
						+ "authored %.3f m — the widening did not stop at the bridge"
					)
					% [edge_id, on, on_deck, authored_half]
				)
			)
			break
		# And off it the ribbon is never NARROWER than the street it covers.
		#
		# 🔴 **Not-narrower since `Q94`, where it used to be strictly wider —
		# `_check_lanes`'s inversion, arriving here a release late.** `Q95` made
		# the widening a floor, so an edge whose own carriageway reaches the
		# floor is drawn at its own width and the two are equal off structure as
		# well as on it. That became reachable when a third publisher licensed
		# `e522` at **10.232 m** against a 10.24 m floor: 4 mm of lift, inside
		# this test's own tolerance, reported as "the widening was lost". The
		# widening was not lost; there was nothing to lift.
		if on_street < authored_half - 0.001:
			problems.append(
				(
					(
						"edge %d is off structure at station %d and drawn %.3f m, NARROWER than "
						+ "its authored %.3f m — the ribbon does not cover the road it publishes"
					)
					% [edge_id, off, on_street, authored_half]
				)
			)
			break
		# ⚠️ **The positive half, and it is here because the test above had to be
		# weakened to allow the equal case** — `_check_lanes` carries the same
		# pair for the same reason. "Never narrower" is satisfied by a ribbon
		# that merely echoes the graph, which is exactly what the strict test
		# used to catch, so something still has to show the floor travels on a
		# mixed edge. Asserted below over every edge examined, not per edge.
		if on_street > authored_half + 0.01:
			tapered += 1

	if examined > 0 and tapered == 0:
		problems.append(
			(
				(
					"no mixed edge is drawn wider off structure than its authored width across "
					+ "%d examined — the carriageway floor did not travel across a taper"
				)
				% examined
			)
		)
	if examined == 0 and territory > 0:
		print(
			(
				(
					"  Q23: not asked — all %d mixed level-0 edges draw their territory (Q129), "
					+ "which no floor widens on a deck or off it"
				)
				% territory
			)
		)
	elif examined == 0:
		problems.append(
			(
				"no level-0 edge is on structure for part of its length, so Q23's per-station "
				+ "width was never exercised — check roadgraph.json carries on_structure"
			)
		)
	elif problems.is_empty():
		print("  Q23: %d level-0 edges narrow where they stand on structure" % examined)
	return problems


func _check_lanes(graph: RoadGraph, edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = []

	# The formula, independent of any edge: a two-lane 6.4 m road puts the
	# nearside centre 1.6 m off the centreline. Written out so a change to
	# `lane_offset` has to change this number too.
	var offset: float = RoadGraph.lane_offset(6.4, 2)
	if absf(offset - 1.6) > 0.001:
		problems.append("lane_offset(6.4, 2) is %.3f m, expected 1.600 m" % offset)
	# 🔴 **REVERSED at `Q114`, and it used to assert the opposite** — that a
	# one-lane road's nearside centre *is* its centreline. That was a true
	# statement about the formula and a description of the hazard, not of a
	# requirement: the ETL kept it unreachable by publishing two lanes wherever
	# it measured one, and the price was a lane line painted down 57 edges that
	# have no lane line. The floor moved into `lane_offset` as `LANE_FLOOR`, so
	# a single-lane road is now driven exactly where a two-lane one of the same
	# width is, and this is the line that says so.
	if RoadGraph.lane_offset(6.4, 1) != RoadGraph.lane_offset(6.4, 2):
		problems.append("a single-lane road is not floored to LANE_FLOOR's driving line")
	if RoadGraph.lane_offset(6.4, 1) <= 0.0:
		problems.append("a single-lane road's nearside centre is on its centreline")

	# The published table is the whole reason the lane centre is right, so its
	# absence is a failure rather than a fallback. `RoadGraph` degrades to the
	# authored width when it is missing, which is 0.96 m short on a two-lane
	# street — a wrong answer that looks like a right one.
	if not graph.has_carriageway_widths():
		problems.append(
			(
				"city.json published no carriageway widths — lane centres would fall back "
				+ "to the authored street width"
			)
		)
		return problems

	var checked: int = 0
	# Samples whose ribbon is drawn more than a metre off its centreline — the
	# population `P3-35h` exists for. Zero of them checked is a verifier that
	# would pass with the offset never read.
	var offset_checked: int = 0
	# At-grade edges the floor actually lifted. Asserted non-zero below, because
	# a "never narrower" test alone passes on a table that echoes the graph.
	# ⚠️ **Counted over BOTH arms since `Q114`**, so the message below reports
	# `checked + single` — `checked` alone is the multi-lane budget and would
	# understate the population this was measured over by up to ten.
	var widened: int = 0
	# 🔴 **Single-lane edges get their OWN budget, and the guard that used to
	# skip them is gone** (`Q114`). It read `lanes < 2` and was unreachable while
	# the ETL floored a measured single lane to two — so removing the floor
	# without this would have handed 57 at-grade edges to a verifier that steps
	# over them, and they are precisely the population `LANE_FLOOR` exists for.
	# A shared cap in document order is not enough either: the general one fills
	# from `e0` and never reaches them.
	var single: int = 0
	var single_available: int = 0
	var at_node: int = 0
	var tied_elsewhere: int = 0
	for edge: Dictionary in edges:
		if int(edge.get("elevation_level", 0)) != 0:
			continue
		var points: Array = edge.get("polyline", [])
		if points.size() < 2:
			continue
		var lanes: int = int(edge.get("lanes", 2))
		var is_single: bool = lanes < RoadGraph.LANE_FLOOR
		if is_single:
			single_available += 1
			if single >= 10:
				continue
		elif checked >= 50:
			continue
		# The station is sampled as well as the point, because since `Q23` the
		# drawn width varies along an edge and "the drawn half-width" is not a
		# question you can ask without saying where.
		var station: int = floori(points.size() / 2.0)
		# 🔴 **The sample is the MIDPOINT of the middle segment, never a vertex**
		# (`Q122`). On a two-point edge the "mid" vertex is the end node, where
		# three edges tie at 0.000 m in plan and `nearest_edge` hands back
		# whichever it scanned first — on `mong_kok` that was `e21`, three lanes
		# over 13.111 m, graded against `e30`'s two over 12.044 m, and the check
		# went red on a lane centre that was right. Wan Chai had four of the
		# same tie and passed by index order alone. An interior point of the
		# edge's own segment is nearest to that edge by construction, so the
		# hit below can be *asserted* to be the sampled edge rather than assumed.
		var seg: int = mini(station, points.size() - 2)
		var a: Array = points[seg]
		var b: Array = points[seg + 1]
		var mid := Vector3(
			(float(a[0]) + float(b[0])) * 0.5,
			(float(a[1]) + float(b[1])) * 0.5,
			(float(a[2]) + float(b[2])) * 0.5
		)
		var hit: RoadGraph.Hit = graph.nearest_edge(mid)
		if not hit.hit():
			continue
		if is_single:
			single += 1
		else:
			checked += 1

		# The claim under test: the lane centre comes off the *drawn* carriageway,
		# not the authored width the graph publishes. On a two-lane street those
		# differ by a quarter of the widening.
		var edge_id: int = int(edge.get("id", -1))
		# A finding, not a skip: the count of samples is the evidence that every
		# one was interior, and a midpoint that resolves elsewhere is either a
		# duplicate edge lying on this one or the sample having stopped being
		# interior — both are the defect `Q122` found, arriving again.
		if hit.edge_id != edge_id:
			problems.append(
				(
					(
						"edge %d's segment midpoint resolves to edge %d — the sample is not "
						+ "on its own edge"
					)
					% [edge_id, hit.edge_id]
				)
			)
			break
		# Lerped between the segment's two stations exactly as `_half_at` does
		# for the hit, so the expectation is the graph's own reading at that
		# point and not the nearer station's.
		var drawn_half: float = lerpf(
			graph.drawn_half_width_of(edge_id, seg),
			graph.drawn_half_width_of(edge_id, seg + 1),
			0.5
		)
		var expected: float = RoadGraph.lane_offset(drawn_half * 2.0, lanes)
		# 🔴 **About the MIDDLE OF THE DRAWN ROAD, never the centreline (`P3-35h`).**
		# The ribbon is `[offset - half, offset + half]` left of the edge's own
		# vertex order (`Q106`), and at level 0 that offset is up to 6.49 m since
		# `P3-33c`. Built here from the segment's own direction rather than read
		# off the hit, so the graph is not graded against its own arithmetic.
		var edge_along := Vector3(float(b[0]) - float(a[0]), 0.0, float(b[2]) - float(a[2]))
		var drawn_offset: float = lerpf(
			graph.drawn_offset_of(edge_id, seg), graph.drawn_offset_of(edge_id, seg + 1), 0.5
		)
		var middle: Vector3 = hit.point + RoadGraph.left_of(edge_along) * drawn_offset
		var actual: float = hit.lane_centre.distance_to(middle)
		if absf(actual - expected) > 0.01:
			problems.append(
				(
					(
						"edge %d's lane centre is %.3f m off the middle of its drawn road, "
						+ "expected %.3f m from its drawn half-width of %.3f m and offset of "
						+ "%.3f m at the midpoint of segment %d"
					)
					% [edge_id, actual, expected, drawn_half, drawn_offset, seg]
				)
			)
			break
		if absf(drawn_offset) > 1.0:
			offset_checked += 1
		# 🔴 **The offset belongs to the ROAD and must not turn round with the
		# asker.** Facing the other way down a two-way edge flips which side the
		# lane is on, never where the road is: the two lane centres straddle the
		# drawn middle. With the offset taken from the reversed direction they
		# straddle a point `2 x offset` away and every check above still passes,
		# because those ask with no heading at all.
		if not hit.one_way:
			var back: RoadGraph.Hit = graph.nearest_edge(mid, -edge_along)
			var between: Vector3 = (hit.lane_centre + back.lane_centre) * 0.5
			if back.edge_id == edge_id and RoadGraph.plan_distance(between, middle) > 0.01:
				problems.append(
					(
						(
							"edge %d's two travel directions straddle a point %.3f m from the "
							+ "middle of its drawn road (offset %.3f m) — the offset turned "
							+ "round with the asker"
						)
						% [edge_id, RoadGraph.plan_distance(between, middle), drawn_offset]
					)
				)
				break
		# Reported, never gated (`Q122`): what the vertex sample this replaced
		# would have seen. `at_node` counts samples whose mid vertex is the edge's
		# end node; `tied_elsewhere` counts those the graph resolves to ANOTHER
		# edge with a different lane offset — the exact shape of the red check.
		# Printed so a reader can see the population the old sample was exposed
		# to on this region, and so a region where it reads 0 is not taken for
		# one where the ambiguity does not exist.
		var vertex: Array = points[station]
		var at_vertex: RoadGraph.Hit = graph.nearest_edge(
			Vector3(float(vertex[0]), float(vertex[1]), float(vertex[2]))
		)
		if station == points.size() - 1:
			at_node += 1
		if at_vertex.hit() and at_vertex.edge_id != edge_id:
			var vertex_expected: float = RoadGraph.lane_offset(
				graph.drawn_half_width_of(edge_id, station) * 2.0, lanes
			)
			var vertex_actual: float = at_vertex.lane_centre.distance_to(at_vertex.point)
			if absf(vertex_actual - vertex_expected) > 0.01:
				tied_elsewhere += 1
		# ⚠️ Conditional since `Q23`, and 🔴 **NOT-NARROWER since `Q95`, where it
		# used to be strictly wider.** The widening became a floor —
		# `max(width_m, floor)` — rather than a multiplier, so an edge whose
		# *measured* carriageway already exceeds the floor is drawn at exactly
		# its own width and the two are equal at grade. Asserting "wider" there
		# is asserting the multiplier, and it failed on `e10` TUNG LO WAN ROAD,
		# an 11.9 m street the survey measured. What survives, and is the claim
		# that actually matters, is that the ribbon is never drawn *narrower*
		# than the road the graph publishes. On structure the two are equal for
		# the older reason: a deck ends at a parapet, so its floor is 0.0 m.
		# Either end of the sampled segment on structure counts: the lerped
		# half-width is between two stations, and a deck ends at whichever.
		var flags: Array = edge.get("on_structure", [])
		var on_structure: bool = (
			(seg < flags.size() and bool(flags[seg]))
			or (seg + 1 < flags.size() and bool(flags[seg + 1]))
		)
		if not on_structure and drawn_half > graph.width_of(edge_id) * 0.5 + 0.001:
			widened += 1
		# 🔴 **Not asked of a TERRITORY edge (`Q129`).** Its ribbon is its share of
		# the carriageway, and `width_m` is the carriageway's: three centrelines
		# in GLOUCESTER ROAD's 25 m each draw a third of it. What covers the road
		# there is the corridor, and that it is never narrower than the ribbon is
		# asserted in `_check_corridor`.
		if not graph.has_corridor(edge_id) and drawn_half < graph.width_of(edge_id) * 0.5 - 0.001:
			problems.append(
				(
					(
						"edge %d's drawn half-width %.3f m is NARROWER than half its "
						+ "authored width %.3f m at the midpoint of segment %d "
						+ "(on structure: %s) — the ribbon does not cover the road it publishes"
					)
					% [edge_id, drawn_half, graph.width_of(edge_id) * 0.5, seg, on_structure]
				)
			)
			break

		# Asked where the offset expected is itself that far: a share 1.80 m wide
		# inside a junction's trim puts two lanes 0.45 m off its middle (`central`
		# JOHNSTON ROAD (333, 0), `Q360`), and that is the offset, not its absence.
		if expected >= 0.5 and hit.lane_centre.distance_to(middle) < 0.5:
			problems.append(
				(
					"edge %d's lane centre sits on the middle of its drawn road"
					% int(edge.get("id", -1))
				)
			)
			break
		# Left of travel, because Hong Kong drives on the left. The cross product
		# is the whole claim, so it is asserted rather than assumed.
		var to_lane: Vector3 = (hit.lane_centre - middle).normalized()
		if to_lane.dot(Vector3.UP.cross(hit.forward).normalized()) < 0.99:
			problems.append("edge %d's lane centre is not left of travel" % int(edge.get("id", -1)))
			break
		if not is_finite(hit.forward.length()) or absf(hit.forward.length() - 1.0) > 0.001:
			problems.append("edge %d's travel direction is not a unit vector" % int(edge.get("id")))
			break

	var offset_available: bool = false
	for edge: Dictionary in edges:
		var edge_points: Array = edge.get("polyline", [])
		for station: int in edge_points.size():
			if absf(graph.drawn_offset_of(int(edge.get("id", -1)), station)) > 1.0:
				offset_available = true
				break
		if offset_available:
			break
	if offset_available and offset_checked == 0:
		problems.append(
			(
				"ribbons are drawn more than 1 m off their centrelines and no lane centre "
				+ "was checked on one — the drawn offset is ungraded (P3-35h)"
			)
		)
	if checked == 0:
		problems.append("no multi-lane drivable edge was available to check lane placement")
	# ⚠️ **Conditional on the region and not on this file** (`Q114`). A region
	# whose every measured width brackets to two or more lanes has none of these
	# and is not defective; a region that *has* them and checked none has a
	# verifier stepping over the population its own floor was written for.
	if single_available > 0 and single == 0:
		problems.append(
			(
				(
					"%d at-grade single-lane edges exist and none was checked — "
					+ "LANE_FLOOR's population is ungraded"
				)
				% single_available
			)
		)
	# 🔴 **The positive half of the floor claim, and it is here because the test
	# above had to be weakened to allow it** (`Q95`). "Never narrower" can be
	# satisfied by a drawn half-width that simply echoes the authored one, which
	# is exactly the failure the strict "wider" test used to catch — so something
	# still has to show the floor travels. Most of the region is authored 6.4 m
	# under a 10.24 m floor, so *some* at-grade edge must come back wider; zero
	# means the drawn table has stopped being read.
	if widened == 0:
		problems.append(
			(
				(
					"no at-grade edge is drawn wider than its authored width across %d checked — "
					+ "the carriageway floor did not travel"
				)
				% (checked + single)
			)
		)
	# Printed rather than only asserted, on `bars:`' precedent: `Q114` opened a
	# population that did not exist before, and a reader has to be able to see it
	# arrive. ⚠️ **The count is not the test** — a region can legitimately have
	# none — so the assertion above is what fails and this is what a reader
	# checks against `roads.py`'s own single-lane line.
	print(
		(
			(
				"  Q114: %d of %d at-grade single-lane edges checked — LANE_FLOOR holds their "
				+ "driving line off the centreline"
			)
			% [single, single_available]
		)
	)
	print(
		(
			(
				"  Q122: %d of %d lane-centre samples have their mid vertex at the edge's end "
				+ "node, %d of which the graph resolves to another edge with a different "
				+ "offset — every sample above was taken at a segment midpoint instead"
			)
			% [at_node, checked + single, tied_elsewhere]
		)
	)
	problems.append_array(_check_lane_source(edges))
	problems.append_array(_check_lanes_forward(edges))
	return problems


## `Q126`: `lanes_forward` is total over the graph and a split is strictly
## inside its road.
##
## Three claims, each reachable in the failing direction. A one-way edge's
## lanes are all its own, so the field is `lanes` there — anything else is a
## consumer's "which side of a one-way street is oncoming" question with a
## wrong answer waiting. A two-way edge's split is a lane boundary between the
## two flows, so it is at least 1 and at most `lanes - 1`; 0 puts every lane in
## the backward flow and `lanes` puts the centre line on the kerb. And `null` is
## the odd two-way count nothing split — the one honest gap — so a `null` on an
## even count is the ETL having stopped filling the field.
##
## ⚠️ **Not a check that the split is RIGHT.** Nothing published can grade a
## direction (`Q62`); the row of arrows that decided it is graded a second time
## by `arrows.json`'s `lanes_split_disagreement`, and the frame is the evidence.
func _check_lanes_forward(edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = []
	var missing: int = 0
	var one_way_wrong: int = 0
	var out_of_range: int = 0
	var null_on_even: int = 0
	var asymmetric: int = 0
	for edge: Dictionary in edges:
		if not edge.has("lanes_forward"):
			missing += 1
			continue
		var lanes: int = int(edge.get("lanes", 2))
		var forward: Variant = edge.get("lanes_forward")
		if str(edge.get("direction", "both")) != "both":
			if forward == null or int(forward) != lanes:
				one_way_wrong += 1
			continue
		if forward == null:
			if lanes % 2 == 0:
				null_on_even += 1
			continue
		if int(forward) < 1 or int(forward) >= lanes:
			out_of_range += 1
		elif int(forward) * 2 != lanes:
			asymmetric += 1
	if missing > 0:
		problems.append("%d edges carry no `lanes_forward` at all" % missing)
	if one_way_wrong > 0:
		problems.append(
			(
				"%d one-way edges publish a `lanes_forward` other than their own `lanes`"
				% one_way_wrong
			)
		)
	if out_of_range > 0:
		problems.append(
			"%d two-way edges publish a `lanes_forward` outside 1..lanes-1" % out_of_range
		)
	if null_on_even > 0:
		problems.append(
			(
				"%d two-way edges with an even count publish no split — the ETL stopped filling it"
				% null_on_even
			)
		)
	print("  lanes_forward: %d two-way edges split off the middle" % asymmetric)
	return problems


## 🔴 **The one thing about the lane COUNT this file can check, and it needs
## saying why the rest of `_check_lanes` is not it.**
##
## Every assertion above re-derives its expectation from the same `lanes` it
## read out of the edge dictionary, so a count that is simply wrong satisfies
## all of them — they grade the width plumbing. Since `Q94` the count is a
## *reading* on part of the region rather than authored policy throughout, and
## a derivation that silently fell back to authored everywhere would leave this
## whole function green. `widened` exists against the same weakness and `Q95`
## records why it had to.
##
## ⚠️ **Conditional on the width survey having run**, not asserted outright: a
## city whose file transcribes no design manual measures nothing and publishes
## an authored count everywhere, which is correct rather than broken. What
## cannot be true is a region with measured *widths* and no measured count
## anywhere — TD's through-lane range resolves over half of them.
func _check_lane_source(edges: Array) -> PackedStringArray:
	var problems: PackedStringArray = []
	var measured_widths: int = 0
	var measured_lanes: int = 0
	var unattributed: int = 0
	var lanes_without_width: int = 0
	var unmeasured_on_measured: int = 0
	var unconfirmed_strips: int = 0
	var confirmed_non_strips: int = 0
	for edge: Dictionary in edges:
		var width_source: String = str(edge.get("width_source", "authored"))
		var lanes_source: String = str(edge.get("lanes_source", "authored"))
		var publisher: String = str(edge.get("width_publisher", ""))
		if width_source != "authored":
			measured_widths += 1
		if lanes_source != "authored":
			measured_lanes += 1
		# 🔴 **A width read from a LINE PUBLISHER names which ones read it, and
		# nothing else names any.** Since `Q94` the three publishers do not
		# measure the same quantity — HyD reads the trafficable carriageway
		# where the two line sources read kerb to kerb — so such a width with no
		# publisher beside it is a width whose meaning cannot be recovered.
		#
		# ⚠️ **`deck` is a third state and not a loophole (`Q103`).** It is
		# measured — off-grade the line publishers are not merely silent but
		# WRONG, because their 2D lines find the street under the deck — and it
		# is read from the model, which is not one of the names this field
		# enumerates. Writing one here would hand a consumer splitting on `+` a
		# fourth source that never read a line, which is the exact confusion the
		# field exists to prevent. `width_source` already says `deck`.
		var names_a_publisher: bool = width_source != "authored" and width_source != "deck"
		if names_a_publisher == publisher.is_empty():
			unattributed += 1
		# 🔴 **A lane count is bracketed off a MEASURED width.** One standing on
		# an authored 6.4 m would be the speed-limit table laundered into a
		# reading — the exact move `Q95` was opened about — and nothing else in
		# the bundle can see it: every counter would close and every frame would
		# render.
		#
		# ⚠️ **`arrows_unmeasured` is the one exception, and it is checked the
		# other way round** (`Q130`): a row of arrows raising the count where the
		# survey licensed no width. It must stand on an AUTHORED width — on a
		# measured one the bracket owns the count, and this source there would
		# mean the raise ran over a width it was not offered.
		if lanes_source == ARROWS_UNMEASURED:
			if width_source != "authored":
				unmeasured_on_measured += 1
		elif lanes_source != "authored" and width_source == "authored":
			lanes_without_width += 1
		# 🔴 **A `hyd_strip` width exists only because something agreed with it
		# (`Q128`).** Alone the strip reads |p90| 2.53 m against the ray survey's
		# own widths and 4.69 m on the short edges it is for — no better than the
		# invented `lanes x lane_width_m` it replaces — so an unconfirmed one is
		# not a weaker measurement, it is the thing the ETL refused to publish.
		# Both directions, because a confirmation on any OTHER source would mean
		# the field had come loose from the rule that sets it.
		var confirmed: String = str(edge.get("width_confirmed_by", ""))
		if width_source == "hyd_strip" and confirmed.is_empty():
			unconfirmed_strips += 1
		elif width_source != "hyd_strip" and not confirmed.is_empty():
			confirmed_non_strips += 1
	if unattributed > 0:
		problems.append(
			(
				(
					"%d edges disagree about where their width was read — `width_publisher` "
					+ "is named exactly when `width_source` is a line publisher, and empty "
					+ "for `authored` and for `deck`"
				)
				% unattributed
			)
		)
	if lanes_without_width > 0:
		problems.append(
			(
				(
					"%d edges carry a measured lane count over an AUTHORED width — the bracket "
					+ "read the speed-limit table and called it a measurement"
				)
				% lanes_without_width
			)
		)
	if unmeasured_on_measured > 0:
		problems.append(
			(
				(
					"%d edges carry `arrows_unmeasured` over a MEASURED width — the row may "
					+ "only raise a count the survey left authored"
				)
				% unmeasured_on_measured
			)
		)
	if unconfirmed_strips > 0:
		problems.append(
			(
				(
					"%d edges publish a `hyd_strip` width with nothing confirming it — the "
					+ "strip is a candidate and the agreement is the licence"
				)
				% unconfirmed_strips
			)
		)
	if confirmed_non_strips > 0:
		problems.append(
			(
				(
					"%d edges name a confirming reading on a width that is not a strip — "
					+ "`width_confirmed_by` has come loose from the rule that sets it"
				)
				% confirmed_non_strips
			)
		)
	if measured_widths > 0 and measured_lanes == 0:
		problems.append(
			(
				(
					"%d edges carry a measured width and not one carries a measured lane "
					+ "count — the bracket did not travel"
				)
				% measured_widths
			)
		)
	return problems


## `Q51`: the graph knows which edges a car cannot fit down, and says so without
## refusing them.
##
## Three separate claims, because they fail in different directions:
##
## 1. **Every edge carries a measurement.** An edge with no clearance array reads
##    as unknown, and unknown reads as passable — so a table covering 796 of 797
##    edges routes traffic into the 797th and nothing says a word.
## 2. **`is_routable` differs from `is_drivable` on exactly the blocked set.**
##    The predicate `P3-3` will route on, checked against the set the overlay
##    paints, so the two cannot drift apart.
## 3. **`nearest_edge` still answers on a blocked edge.** This is the whole of
##    `Q51`'s decision and the half a later change is most likely to undo: it is
##    tempting to reuse `Q13`'s refusal here, and it would blank the road name
##    and the lane centre exactly where the player is stuck against a wall.
##
## Refuses to pass vacuously, and deliberately **not** by requiring the blocked
## set to be non-empty: a build that finally clears all 26 has to pass. What is
## asserted instead is that the measurement ran — that some station reads
## narrower than the carriageway drawn over it.
func _check_clearance(graph: RoadGraph, edges: Array, manifest: CityManifest) -> PackedStringArray:
	var problems: PackedStringArray = PackedStringArray()
	if not graph.has_clearances():
		problems.append("some edges carry no clearance measurement; unknown reads as passable")
		return problems

	var narrowed: int = 0
	for edge: Dictionary in edges:
		var edge_id: int = int(edge.get("id", -1))
		if not graph.is_drivable(edge_id):
			continue
		var stations: int = graph.polyline_of(edge_id).size()
		for station: int in stations:
			var clear: float = graph.clear_width_of(edge_id, station)
			if clear == CityManifest.NOT_MEASURED:
				continue
			# The corridor the clearance was measured ACROSS (`Q129`): kerb to kerb
			# on a level-0 territory edge, the ribbon everywhere else.
			var drawn: float = graph.corridor_half_width_of(edge_id, station) * 2.0
			if clear > drawn + 0.01:
				problems.append(
					(
						"edge %d station %d keeps %.2f m clear of a %.2f m carriageway"
						% [edge_id, station, clear, drawn]
					)
				)
			elif clear < drawn:
				narrowed += 1
	if narrowed == 0:
		# Every station of every edge reads exactly as wide as the tarmac over
		# it. That is not a clear city, it is an instrument that never fired.
		problems.append("no station anywhere reads narrower than its carriageway")

	var blocked: PackedInt32Array = graph.impassable_edge_ids()
	for edge_id: int in blocked:
		if graph.is_routable(edge_id):
			problems.append("edge %d is impassable and routable at the same time" % edge_id)
		var points: PackedVector3Array = graph.polyline_of(edge_id)
		if points.size() < 2:
			continue
		# On its own centreline, where nothing can be nearer. A miss here means
		# passability has been folded into the index and the player has lost the
		# road under their wheels.
		var hit: RoadGraph.Hit = graph.nearest_edge(points[floori(points.size() / 2.0)])
		if not hit.hit():
			problems.append("edge %d is blocked and nearest_edge no longer finds it" % edge_id)

	# Re-derived from the **manifest's own arrays**, not from
	# `impassable_edge_ids`. That set is built out of `is_passable`, so
	# comparing the two would be a tautology no bug could fail — it says only
	# that a definition equals itself. Reading the published widths straight
	# from `city.json` instead tests what could actually go wrong: the parse,
	# and whether each edge's array landed in the right parallel-array slot.
	for edge: Dictionary in edges:
		var edge_id: int = int(edge.get("id", -1))
		var published: PackedFloat32Array = manifest.carriageway_clear_width_m.get(
			edge_id, PackedFloat32Array()
		)
		var tightest: float = INF
		for width: float in published:
			if width != CityManifest.NOT_MEASURED:
				tightest = minf(tightest, width)
		# A closed street (`Q359`) is wide enough and routed over by nothing.
		var expected: bool = (
			graph.is_drivable(edge_id)
			and not edge.get("closed", false)
			and tightest >= manifest.lane_width_m
		)
		if graph.is_routable(edge_id) != expected:
			problems.append(
				(
					"edge %d reads %s from the graph and %s from %s"
					% [edge_id, graph.is_routable(edge_id), expected, CityManifest.path()]
				)
			)
	return problems


## The player's fence is a **second** bar over the same measurement (`Q19`).
##
## Four claims, and the third is the one a later change is most likely to undo:
##
## 1. **Both bars are published.** A fence with no bar leaves every edge open,
##    which is the honest fallback but not a shipped state — so a bundle that
##    names a clearance table and no car width is a finding.
## 2. **The fence agrees with the published widths.** Re-derived from the
##    manifest's own arrays, never from `fenced_edge_ids`, for the reason
##    `_check_clearance` gives at length: comparing a set built out of
##    `fits_car` against `fits_car` is a tautology no bug could fail.
## 3. **The two bars have not been merged.** `is_passable` must still read the
##    lane and `fits_car` the car. `Q19` forbids merging them in either
##    direction: at the car's bar the router is sent down `e207`'s 1.95 m, at
##    the lane's the player is fenced out of road that fits. The bar *ordering*
##    is asserted; how many edges fall between the bars is **printed, not
##    asserted**, because a region could honestly have none and failing the
##    build on a fact about Hong Kong is a finding turned into a bar.
##
## ⚠️ **What is deliberately NOT here**: "a fenced edge must not be routable".
## The guard below returns early unless `car_width_m < lane_width_m`, so
## `fenced` already implies `not is_passable` implies `not is_routable` — that
## test would be proved by the guard rather than by the data, and a check no
## input can fail is `Q72`'s tautology.
##
## Refuses to pass vacuously, and — as in `_check_clearance` — **not** by
## requiring the fence to be non-empty: a build that finally clears every edge
## has to pass. What is asserted instead is that the two bars are different
## numbers in the right order.
func _check_car_bar(graph: RoadGraph, edges: Array, manifest: CityManifest) -> PackedStringArray:
	var problems := PackedStringArray()
	if not graph.has_clearances():
		# Already reported by `_check_clearance`; saying it twice would double
		# every message on a bundle with no measurement at all.
		return problems
	if manifest.car_width_m <= 0.0:
		problems.append(
			(
				"%s names a clearance table but no car_width_m, so nothing is fenced"
				% CityManifest.path()
			)
		)
		return problems
	if manifest.car_width_m >= manifest.lane_width_m:
		# The order is what makes the fence a subset of the blocked set. Reversed
		# or equal, claims 3 and 4 are unreachable and this whole function passes
		# by construction — `Q72`'s tautology, caught before it can certify.
		problems.append(
			(
				(
					"car_width_m %.2f m is not under lane_width_m %.2f m; the player fence"
					+ " and the routing bar have converged (Q19)"
				)
				% [manifest.car_width_m, manifest.lane_width_m]
			)
		)
		return problems

	var between: int = 0
	for edge: Dictionary in edges:
		var edge_id: int = int(edge.get("id", -1))
		var published: PackedFloat32Array = manifest.carriageway_clear_width_m.get(
			edge_id, PackedFloat32Array()
		)
		var tightest: float = INF
		for width: float in published:
			if width != CityManifest.NOT_MEASURED:
				tightest = minf(tightest, width)
		# ⚠️ Expressed as expected-**fenced** and compared with `!=`, exactly as
		# `_check_clearance` expresses expected-routable. Deriving "fits" and
		# comparing it against "fenced" reads naturally and is wrong on every
		# off-grade edge, where both are false because neither is drivable —
		# which is how this first ran, failing on five flyover edges.
		#
		# `tightest` is `INF` on an edge whose stations were all swallowed by the
		# junction caps, and `INF < bar` is false: unmeasured is unfenced, on
		# `min_clear_width_of`'s own "nothing is known to stand here" terms.
		var expected: bool = graph.is_drivable(edge_id) and tightest < manifest.car_width_m
		var fenced: bool = graph.is_drivable(edge_id) and not graph.fits_car(edge_id)
		if fenced != expected:
			problems.append(
				(
					"edge %d reads fenced=%s from the graph against %s from %s"
					% [edge_id, fenced, expected, CityManifest.path()]
				)
			)
		if fenced and graph.is_routable(edge_id):
			problems.append(
				(
					"edge %d is fenced against the car and still routable; the bars have crossed"
					% edge_id
				)
			)
		# Claim 3's evidence, counted rather than asserted per edge: an edge
		# wider than the car and narrower than a lane can only exist while the
		# two bars are still two.
		if (
			graph.is_drivable(edge_id)
			and not graph.is_passable(edge_id)
			and graph.fits_car(edge_id)
		):
			between += 1
	# ⚠️ **Printed, never appended.** A region could honestly have no edge between
	# the two bars — that is a fact about Hong Kong, and failing the build on it
	# is a finding turned into a bar. The merge this was written to catch is
	# already caught twice over: by the `car_width_m >= lane_width_m` guard above
	# for a config merge, and by the per-edge re-derivation for a code one, which
	# a mutation pointing `fits_car` at `_lane_width_m` fails by name.
	print(
		(
			"  bars: %d drivable edges blocked at the lane (%.2f m), clear at the car (%.2f m)"
			% [between, manifest.lane_width_m, manifest.car_width_m]
		)
	)
	return problems
