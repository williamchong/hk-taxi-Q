class_name MinimapMesh
extends RefCounted
## The minimap's roads as ONE mesh (`P3-44`, `Q136`).
##
## 🔴 **One mesh, not a `draw_polyline` an edge.** A canvas polyline is a polygon
## command with a vertex buffer of its own, and those do not batch: Wan Chai's
## 792 edges would be hundreds of draw calls against a frame budgeted at
## 136-150. One `ArrayMesh` is one call and a static buffer, and the map then
## moves by a transform that rebuilds nothing.
##
## **Decks draw over streets by being emitted later.** A mesh draws its
## triangles in index order, so levels go in ascending, and each level above
## grade is preceded by its own casing — a wider stroke in the FIELD's colour —
## which is what makes Canal Road Flyover read as over Hennessy rather than as a
## junction with it.
##
## ⚠️ **Both colours must be opaque** and `verify_hud.gd` says so: strokes
## overlap at every joint and every junction, and a translucent road draws each
## overlap as a darker blot.

## Sides of the cap at a junction. Interior vertices take a bevel — one
## triangle — and only the ends, where edges meet at any angle, need something
## round; six sides is round at the 4-6 px radius a road has here.
const CAP_SIDES: int = 6

## `sin` of the turn under which a joint gets no bevel: the notch it would fill
## is `half * sin`, which on a 10 m road at 6 degrees is half a metre — under
## half a pixel at any span this map is drawn at.
const BEVEL_MIN_SIN: float = 0.1

## How finely two stroke ends are told apart when their caps are shared, in
## metres. The graph's nodes are exact; this only has to absorb float noise.
const NODE_SNAP_M: float = 0.1
## How far from a node a stroke takes to return to its own width from the one
## it meets there (`Q363`). A stroke no longer than two of these never returns.
const TAPER_M: float = 12.0
## Two ends at one node are one road running through where their directions
## are within 30 degrees of opposite.
const THROUGH_MAX_DOT: float = -0.866
## How many short strokes in a row a width is handed through.
const JOIN_PASSES: int = 3

# 🔴 **The three above are what the map costs a frame.** Built naively — a cap a
# stroke end, a bevel each side of every vertex, every published vertex kept —
# the two shipped regions are 37.7k triangles, an eighth of the mobile budget,
# for a 240 px readout. Ends at one node share a cap, a bevel is one triangle on
# the outside of a turn that needs it, and `strokes_of` drops vertices that move
# the line less than the caller's tolerance.


## One road edge in plan metres.
class Stroke:
	var points: PackedVector2Array = PackedVector2Array()
	var width_m: float = 0.0
	## The width at each end, where the road runs on through the node into a
	## wider edge (`joined`); 0 is `width_m`.
	var start_width_m: float = 0.0
	var end_width_m: float = 0.0
	var level: int = 0
	## True where the law runs one way — along `points`, always: the ETL
	## reverses a backward edge's polyline (`road_graph.gd`).
	var one_way: bool = false
	## True for a main road (`RoadGraph.is_main`): drawn after the level's minor
	## roads, in its own colour, so it runs unbroken through their junctions.
	var main: bool = false


## The one-way arrows (`Q136`, the user's call), in plan metres: an arrowhead
## `length_m` long every `spacing_m` along a one-way stroke.
##
## **No colour of its own.** Where the head fits inside its road it is drawn in
## the FIELD's colour, a light arrow on the dark carriageway; where the road is
## narrower than the head it is drawn in the ROAD's, and reads as barbs standing
## out of a thin line. Both are what a printed street map does, and a third
## colour at 5 px would be noise.
class Arrows:
	var length_m: float = 0.0
	var spacing_m: float = 0.0


## The ground under the roads — the harbour and the parks, the ETL's
## `basemap.json` — as coloured triangles in plan metres, emitted before any
## road so every road draws over it. Water and parks are published disjoint.
class Ground:
	var vertices: PackedVector2Array = PackedVector2Array()
	var colours: PackedColorArray = PackedColorArray()

	## `document`'s water and parks, moved by `offset` — the region's place in
	## the frame (`RoadGraph.region_offset`), in plan metres.
	func add(document: Dictionary, offset: Vector2, water: Color, park: Color) -> void:
		for layer: Array in [[document.get("water", []), water], [document.get("parks", []), park]]:
			var ink: Color = layer[1]
			for triangle: Variant in layer[0]:
				if not triangle is Array or (triangle as Array).size() != 6:
					continue
				var flat: Array = triangle
				for corner: int in 3:
					vertices.append(
						offset + Vector2(float(flat[corner * 2]), float(flat[corner * 2 + 1]))
					)
					colours.append(ink)


## Every drivable edge of `graph` as a stroke, no narrower than `min_width_m`,
## less the vertices that move it under `tolerance_m`.
static func strokes_of(graph: RoadGraph, min_width_m: float, tolerance_m: float) -> Array[Stroke]:
	var strokes: Array[Stroke] = []
	for edge_id: int in graph.edge_ids():
		if not graph.is_drivable(edge_id):
			continue
		var stroke := Stroke.new()
		stroke.points = simplified(_projected(graph, edge_id), tolerance_m)
		stroke.width_m = maxf(graph.width_of(edge_id), min_width_m)
		stroke.level = graph.level_of(edge_id)
		stroke.one_way = graph.is_one_way(edge_id)
		stroke.main = graph.is_main(edge_id)
		strokes.append(stroke)
	joined(strokes)
	return strokes


## Carries a through road's width across each node (`Q363`). A divided road is
## two strokes side by side that meet at a junction's node, and the junction
## is one short stroke at one carriageway's width, so the band the pair draws
## pinched to half at every crossroads. An end takes the summed width of the
## strokes it runs on into, where that is wider than its own; a stroke too
## short to return to its own width hands the wider on, `JOIN_PASSES` deep.
static func joined(strokes: Array[Stroke]) -> void:
	var ends: Dictionary[Vector3i, Array] = {}
	var short: Dictionary[Stroke, bool] = {}
	for stroke: Stroke in strokes:
		var last: int = stroke.points.size() - 1
		if last < 1:
			continue
		var length: float = _length(stroke.points)
		short[stroke] = length <= TAPER_M * 2.0
		# Where it comes from, read two tapers back: a divided road's
		# carriageways bend in to the node over their last metres.
		var reach: float = minf(1.0, TAPER_M * 2.0 / maxf(length, 0.001))
		for at_start: bool in [true, false]:
			var end: Vector2 = stroke.points[0 if at_start else last]
			var back: PackedVector2Array = (
				cut(stroke.points, 0.0, reach) if at_start else cut(stroke.points, 1.0 - reach, 1.0)
			)
			var inner: Vector2 = back[back.size() - 1 if at_start else 0]
			var node := Vector2i((end / NODE_SNAP_M).round())
			var key := Vector3i(node.x, node.y, stroke.level)
			if not ends.has(key):
				ends[key] = []
			ends[key].append([stroke, at_start, (inner - end).normalized()])
	for _pass: int in JOIN_PASSES:
		for key: Vector3i in ends:
			var here: Array = ends[key]
			for mine: Array in here:
				var onward: float = 0.0
				for other: Array in here:
					var away: Vector2 = other[2]
					if other[0] == mine[0] or away.dot(mine[2]) >= THROUGH_MAX_DOT:
						continue
					var partner: Stroke = other[0]
					var carried: float = partner.width_m
					if short[partner]:
						# Its far end's: what it met there is what it brings here.
						var far: float = partner.end_width_m if other[1] else partner.start_width_m
						carried = maxf(carried, far)
					onward += carried
				var stroke: Stroke = mine[0]
				if onward > stroke.width_m:
					if mine[1]:
						stroke.start_width_m = onward
					else:
						stroke.end_width_m = onward


## The drawn route (`P3-46`) as one polyline in plan metres: `route`'s edges
## in driving order, each read against its vertex order where `forward` says
## so, the first cut to start at `from_t` and the last to end at `to_t` — the
## car's hit and the stop point. Empty where the route was not found, so a
## caller draws nothing rather than a stale line.
##
## The cut is by plan length along the polyline, the same parameter
## `RoadGraph.point_at` and `Hit.t` use, so the line starts ON the car's hit.
## ⚠️ One edge driven from `from_t` to `to_t` is the whole route: cut from the
## near end, then to the far one, in whichever direction it is driven.
static func route_points(
	graph: RoadGraph, route: RoadRouter.Route, from_t: float, to_t: float
) -> PackedVector2Array:
	var points := PackedVector2Array()
	if route == null or not route.found or route.edges.is_empty():
		return points
	var last: int = route.edges.size() - 1
	for index: int in route.edges.size():
		var edge_id: int = route.edges[index]
		var along: bool = route.forward[index] == 1
		var published: PackedVector2Array = _projected(graph, edge_id)
		if not along:
			published.reverse()
		# In the DRIVEN order the start is `t` from the driven-from end: `from_t`
		# along, `1 - from_t` against.
		var start: float = 0.0
		var stop: float = 1.0
		if index == 0:
			start = from_t if along else 1.0 - from_t
		if index == last:
			stop = to_t if along else 1.0 - to_t
		var piece: PackedVector2Array = cut(
			published, clampf(start, 0.0, 1.0), clampf(stop, 0.0, 1.0)
		)
		# Every edge's first point is the last edge's last: a junction node.
		var skip: int = 1 if not points.is_empty() and not piece.is_empty() else 0
		for point_index: int in range(skip, piece.size()):
			points.append(piece[point_index])
	return points


## An edge's polyline in plan metres.
static func _projected(graph: RoadGraph, edge_id: int) -> PackedVector2Array:
	var published := PackedVector2Array()
	for point: Vector3 in graph.polyline_of(edge_id):
		published.append(MinimapProjection.plan(point))
	return published


## `points` between `start` and `stop`, both fractions of its plan length, the
## two cut points included; empty where `stop` is not past `start`.
static func cut(points: PackedVector2Array, start: float, stop: float) -> PackedVector2Array:
	var piece := PackedVector2Array()
	if points.size() < 2 or stop <= start:
		return piece
	var total: float = 0.0
	for index: int in points.size() - 1:
		total += points[index].distance_to(points[index + 1])
	if total <= 0.0:
		return piece
	var from_m: float = start * total
	var to_m: float = stop * total
	var walked: float = 0.0
	for index: int in points.size() - 1:
		var a: Vector2 = points[index]
		var b: Vector2 = points[index + 1]
		var run: float = a.distance_to(b)
		var end_m: float = walked + run
		if end_m >= from_m and piece.is_empty():
			piece.append(a.lerp(b, clampf((from_m - walked) / run, 0.0, 1.0) if run > 0.0 else 0.0))
		if not piece.is_empty():
			if end_m >= to_m:
				piece.append(
					a.lerp(b, clampf((to_m - walked) / run, 0.0, 1.0) if run > 0.0 else 1.0)
				)
				break
			piece.append(b)
		walked = end_m
	return piece


## The route as a mesh of its own (`P3-46`): one stroke `width_m` wide in `ink`,
## bevelled like a road, or null for under two points. Rebuilt only when the
## route's edges change, and moved with the roads by their transform.
static func route_mesh(points: PackedVector2Array, width_m: float, ink: Color) -> ArrayMesh:
	if points.size() < 2 or width_m <= 0.0:
		return null
	var vertices := PackedVector2Array()
	_emit(vertices, points, width_m * 0.5)
	var colours := PackedColorArray()
	colours.resize(vertices.size())
	colours.fill(ink)
	return CanvasMesh.of(vertices, colours)


## `points` less every interior vertex within `tolerance_m` of the line through
## the last vertex kept and the next one. Greedy and one pass: the ends are a
## junction's and never move.
static func simplified(points: PackedVector2Array, tolerance_m: float) -> PackedVector2Array:
	if points.size() < 3:
		return points
	var kept := PackedVector2Array([points[0]])
	for index: int in range(1, points.size() - 1):
		var from: Vector2 = kept[kept.size() - 1]
		var along: Vector2 = (points[index + 1] - from).normalized()
		if absf(along.cross(points[index] - from)) > tolerance_m:
			kept.append(points[index])
	kept.append(points[points.size() - 1])
	return kept


## The mesh, or null where there is nothing to draw. `arrows` null draws none,
## and `ground` null draws the roads on the bare field. `main_road` is a main
## road's colour; minor roads take `road`.
static func build(
	strokes: Array[Stroke],
	road: Color,
	main_road: Color,
	casing: Color,
	casing_m: float,
	arrows: Arrows = null,
	ground: Ground = null
) -> ArrayMesh:
	var by_level: Dictionary[int, Array] = {}
	for stroke: Stroke in strokes:
		if stroke.points.size() < 2:
			continue
		if not by_level.has(stroke.level):
			by_level[stroke.level] = []
		by_level[stroke.level].append(stroke)
	if by_level.is_empty():
		return null

	var levels: Array = by_level.keys()
	levels.sort()
	var vertices := PackedVector2Array()
	var colours := PackedColorArray()
	if ground != null:
		vertices.append_array(ground.vertices)
		colours.append_array(ground.colours)
	for level: int in levels:
		# The casing first and whole, then the roads: cased a stroke at a time, a
		# deck's casing would cut the deck it joins at a node.
		if level > 0:
			_emit_pass(vertices, colours, by_level[level], casing_m, casing)
		# Minor then main, each a pass of its own: a junction's cap is the pass's,
		# so a main road's is drawn over the minor road meeting it and the main
		# road reads as one line through the grid.
		var minor: Array = by_level[level].filter(
			func(stroke: Stroke) -> bool: return not stroke.main
		)
		var main: Array = by_level[level].filter(func(stroke: Stroke) -> bool: return stroke.main)
		_emit_pass(vertices, colours, minor, 0.0, road)
		_emit_pass(vertices, colours, main, 0.0, main_road)
		# After this level's roads and before the next level's casing, so a deck
		# hides the arrows of the street under it and carries its own.
		if arrows != null:
			for stroke: Stroke in by_level[level]:
				if stroke.one_way:
					_emit_arrows(vertices, colours, stroke, arrows, road, casing)

	return CanvasMesh.of(vertices, colours)


## One level in one colour: every stroke, then one cap a junction at the widest
## half that meets there.
static func _emit_pass(
	vertices: PackedVector2Array,
	colours: PackedColorArray,
	strokes: Array,
	grow_m: float,
	colour: Color
) -> void:
	var before: int = vertices.size()
	var caps: Dictionary[Vector2i, float] = {}
	var centres: Dictionary[Vector2i, Vector2] = {}
	for stroke: Stroke in strokes:
		_emit_tapered(vertices, stroke, grow_m)
		# Each end's own width: one flared at one node is not at the other.
		var ends: Array = [
			[stroke.points[0], stroke.start_width_m],
			[stroke.points[stroke.points.size() - 1], stroke.end_width_m]
		]
		for found: Array in ends:
			var end: Vector2 = found[0]
			var wide: float = found[1]
			var half: float = maxf(stroke.width_m, wide) * 0.5 + grow_m
			var key := Vector2i((end / NODE_SNAP_M).round())
			caps[key] = maxf(caps.get(key, 0.0), half)
			centres[key] = end
	for key: Vector2i in caps:
		for step: int in CAP_SIDES:
			var from: float = TAU * float(step) / float(CAP_SIDES)
			var to: float = TAU * float(step + 1) / float(CAP_SIDES)
			vertices.append_array(
				[
					centres[key],
					centres[key] + Vector2.from_angle(from) * caps[key],
					centres[key] + Vector2.from_angle(to) * caps[key]
				]
			)
	colours.resize(vertices.size())
	for index: int in range(before, vertices.size()):
		colours[index] = colour


## How wide an arrowhead is, as a share of its length.
const ARROW_ASPECT: float = 0.8


## `stroke`'s arrowheads: evenly spaced about its middle, at least one on any
## stroke half a spacing long, each pointing along the vertex order.
static func _emit_arrows(
	vertices: PackedVector2Array,
	colours: PackedColorArray,
	stroke: Stroke,
	arrows: Arrows,
	road: Color,
	field: Color
) -> void:
	var length: float = 0.0
	for index: int in stroke.points.size() - 1:
		length += stroke.points[index].distance_to(stroke.points[index + 1])
	if length < arrows.spacing_m * 0.5 or length < arrows.length_m:
		return
	var count: int = maxi(1, roundi(length / arrows.spacing_m))
	var fits: bool = stroke.width_m >= arrows.length_m * ARROW_ASPECT * 1.25
	var ink: Color = field if fits else road
	var next: int = 0
	var walked: float = 0.0
	for index: int in stroke.points.size() - 1:
		var a: Vector2 = stroke.points[index]
		var b: Vector2 = stroke.points[index + 1]
		var run: float = a.distance_to(b)
		while next < count and (float(next) + 0.5) * length / float(count) <= walked + run:
			var along: Vector2 = (b - a) / maxf(run, 0.001)
			var at: Vector2 = a + along * ((float(next) + 0.5) * length / float(count) - walked)
			var half: Vector2 = along.orthogonal() * arrows.length_m * ARROW_ASPECT * 0.5
			var tail: Vector2 = at - along * arrows.length_m * 0.5
			vertices.append_array([at + along * arrows.length_m * 0.5, tail + half, tail - half])
			colours.append_array([ink, ink, ink])
			next += 1
		walked += run


## `stroke`'s triangles at its own width, flared to the width it meets at
## either end over `TAPER_M`.
static func _emit_tapered(vertices: PackedVector2Array, stroke: Stroke, grow_m: float) -> void:
	var own: float = stroke.width_m * 0.5 + grow_m
	if stroke.start_width_m <= 0.0 and stroke.end_width_m <= 0.0:
		_emit(vertices, stroke.points, own)
		return
	var first: float = maxf(stroke.start_width_m, stroke.width_m) * 0.5 + grow_m
	var last: float = maxf(stroke.end_width_m, stroke.width_m) * 0.5 + grow_m
	var length: float = _length(stroke.points)
	var points: PackedVector2Array = stroke.points
	if length > TAPER_M * 2.0:
		var share: float = TAPER_M / length
		points = cut(points, 0.0, share)
		var middle: PackedVector2Array = cut(stroke.points, share, 1.0 - share)
		var tail: PackedVector2Array = cut(stroke.points, 1.0 - share, 1.0)
		points.append_array(middle.slice(1))
		points.append_array(tail.slice(1))
	var halves := PackedFloat32Array()
	var walked: float = 0.0
	for index: int in points.size():
		if index > 0:
			walked += points[index - 1].distance_to(points[index])
		if length > TAPER_M * 2.0:
			var from_start: float = clampf(walked / TAPER_M, 0.0, 1.0)
			var from_end: float = clampf((length - walked) / TAPER_M, 0.0, 1.0)
			halves.append(maxf(lerpf(first, own, from_start), lerpf(last, own, from_end)))
		else:
			halves.append(lerpf(first, last, walked / maxf(length, 0.001)))
	_emit_halves(vertices, points, halves)


## A polyline's length in plan metres.
static func _length(points: PackedVector2Array) -> float:
	var length: float = 0.0
	for index: int in points.size() - 1:
		length += points[index].distance_to(points[index + 1])
	return length


## One stroke's triangles at one half-width.
static func _emit(vertices: PackedVector2Array, points: PackedVector2Array, half: float) -> void:
	var halves := PackedFloat32Array()
	halves.resize(points.size())
	halves.fill(half)
	_emit_halves(vertices, points, halves)


## One stroke's triangles: a quad a segment, a bevel on the outside of a turn.
static func _emit_halves(
	vertices: PackedVector2Array, points: PackedVector2Array, halves: PackedFloat32Array
) -> void:
	var last_normal := Vector2.ZERO
	for index: int in points.size() - 1:
		var a: Vector2 = points[index]
		var b: Vector2 = points[index + 1]
		if a.is_equal_approx(b):
			continue
		var normal: Vector2 = (b - a).normalized().orthogonal()
		var side: Vector2 = normal * halves[index]
		var far: Vector2 = normal * halves[index + 1]
		vertices.append_array([a - side, a + side, b + far, a - side, b + far, b - far])
		# `cross` of the two normals is `sin(turn)`, signed by which way the road
		# bends — which is also which side the notch opens on.
		var turn: float = last_normal.cross(normal)
		if last_normal != Vector2.ZERO and absf(turn) > BEVEL_MIN_SIN:
			# `orthogonal()` is `(y, -x)`: right then down is a positive turn, and its
			# notch is up and to the right — the `+side` of both segments.
			var outer: float = signf(turn) * halves[index]
			vertices.append_array([a, a + last_normal * outer, a + normal * outer])
		last_normal = normal
