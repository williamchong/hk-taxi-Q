class_name TrafficLanes
extends RefCounted
## The lanes a one-way road is driven in beside a road coming the other way
## (`Q310`). Pure and static: `TrafficSystem` asks it once at `setup`.
##
## Two one-way roads at grade with no kerb between them are each published two
## lanes and painted one (Hysan Avenue's e556 / e618, centrelines 3.3 m apart):
## the offside lane of each is the other's, and two buses in them met mid-road.
## An offside lane whose centre runs within two vehicles abreast of a lane
## coming the other way on another road, for a vehicle's length, is not driven.
##
## ⚠️ At grade only, and only roads sharing no node or both, one each way: a
## deck's two roads are `Q306`'s, and two roads at one junction are the give-way's.

## Metres between a lane's samples.
const STEP_M: float = 4.0
## The plan cell roads are found near one another by: a road is looked for in
## the cells round each one its centreline crosses, so one within a cell of it
## is always seen. Two roads whose lanes meet have centrelines nearer than that.
const CELL_M: float = 16.0


## One lane one way: its centre in plan every `STEP_M`, and the box it lies in.
class Lane:
	var plan: PackedVector2Array = []
	var along: bool = true
	var bounds := Rect2()


## Each one-way road of `edges` that drives fewer lanes than it publishes, by
## edge id, and how many: its lanes shut from the offside in, never the last.
## A lane is shut where its centre keeps under `apart_m` from one lane of one
## other road, travelling against it, over `run_m` on end. The other road's
## lanes are the ones it publishes, so the answer does not turn on the order
## the roads are read in.
static func driven(
	graph: RoadGraph, router: RoadRouter, edges: PackedInt32Array, apart_m: float, run_m: float
) -> Dictionary[int, int]:
	var cells: Dictionary[Vector2i, PackedInt32Array] = {}
	var cells_of: Dictionary[int, Array] = {}
	var centres: Dictionary[int, PackedVector2Array] = {}
	var boxes: Dictionary[int, Rect2] = {}
	var reaches: Dictionary[int, float] = {}
	for edge: int in edges:
		if graph.level_of(edge) != 0:
			continue
		centres[edge] = TrafficTurns.plan_points(graph.polyline_of(edge))
		boxes[edge] = TrafficTurns.plan_bounds(centres[edge])
		reaches[edge] = _reach(graph, edge)
		cells_of[edge] = _cells_of(centres[edge])
		for cell: Vector2i in cells_of[edge]:
			if not cells.has(cell):
				cells[cell] = PackedInt32Array()
			cells[cell].append(edge)
	var lanes: Dictionary[int, Array] = {}
	var found: Dictionary[int, int] = {}
	for edge: int in cells_of:
		var count: int = graph.lanes_each_way(edge)
		if not graph.is_one_way(edge) or count < 2:
			continue
		# Only a road whose asphalt comes within `apart_m` has its lanes read.
		var near: PackedInt32Array = []
		for other: int in _near(graph, edge, cells_of[edge], cells):
			var reach: float = apart_m + reaches[edge] + reaches[other]
			if (
				boxes[edge].grow(reach).intersects(boxes[other])
				and _gap(centres[edge], centres[other]) <= reach
			):
				near.append(other)
		if near.is_empty():
			continue
		var along: bool = router.admits_way(edge, true)
		var kept: int = count
		for lane: int in range(count - 1, 0, -1):
			var mine: Lane = _lane(graph, edge, along, lane)
			var shut: bool = false
			for other: int in near:
				if not lanes.has(other):
					lanes[other] = _lanes_of(graph, router, other)
				if _runs_beside(mine, lanes[other], apart_m, run_m):
					shut = true
					break
			if not shut:
				break
			kept = lane
		if kept < count:
			found[edge] = kept
	return found


## The plan cells a centreline passes through, read every half cell along it.
static func _cells_of(centre: PackedVector2Array) -> Array[Vector2i]:
	var seen: Array[Vector2i] = []
	for index: int in centre.size() - 1:
		var pieces: int = maxi(
			ceili(centre[index].distance_to(centre[index + 1]) * 2.0 / CELL_M), 1
		)
		for piece: int in pieces + 1:
			var point: Vector2 = centre[index].lerp(centre[index + 1], float(piece) / pieces)
			var cell := Vector2i(floori(point.x / CELL_M), floori(point.y / CELL_M))
			if not seen.has(cell):
				seen.append(cell)
	return seen


## How far from its centreline an edge's drawn road reaches, at its widest.
static func _reach(graph: RoadGraph, edge: int) -> float:
	var reach: float = 0.0
	for station: int in graph.polyline_of(edge).size():
		reach = maxf(
			reach,
			graph.drawn_half_width_of(edge, station) + absf(graph.drawn_offset_of(edge, station))
		)
	return reach


## The least plan distance between two centrelines.
static func _gap(a: PackedVector2Array, b: PackedVector2Array) -> float:
	var least: float = INF
	for i: int in a.size() - 1:
		for j: int in b.size() - 1:
			least = minf(least, TrafficTurns.segment_gap(a[i], a[i + 1], b[j], b[j + 1]))
	return least


## The at-grade roads in the cells round `edge`'s own that share no node with
## it, or both of its nodes the other way round.
static func _near(
	graph: RoadGraph, edge: int, own: Array[Vector2i], cells: Dictionary[Vector2i, PackedInt32Array]
) -> PackedInt32Array:
	var ends: Array[int] = [graph.from_node_of(edge), graph.to_node_of(edge)]
	var near: PackedInt32Array = []
	for cell: Vector2i in own:
		for column: int in range(cell.x - 1, cell.x + 2):
			for row: int in range(cell.y - 1, cell.y + 2):
				for other: int in cells.get(Vector2i(column, row), PackedInt32Array()):
					if other == edge or near.has(other):
						continue
					# A pair between the same two junctions, one each way, is two
					# roads side by side for its whole length (TIN HAU TEMPLE ROAD's
					# e109 / e51, `Q360`); a road met at one junction is the give-way's.
					var back: bool = (
						graph.from_node_of(other) == ends[1] and graph.to_node_of(other) == ends[0]
					)
					if (
						not back
						and (
							ends.has(graph.from_node_of(other)) or ends.has(graph.to_node_of(other))
						)
					):
						continue
					near.append(other)
	return near


## Lane `lane` of `edge`, sampled from the edge's start to its end.
static func _lane(graph: RoadGraph, edge: int, along: bool, lane: int) -> Lane:
	var length_m: float = graph.plan_length_of(edge)
	var steps: int = maxi(ceili(length_m / STEP_M), 1)
	var points: PackedVector3Array = []
	for step: int in steps + 1:
		points.append(graph.lane_at(edge, length_m * step / steps, along, float(lane)))
	var made := Lane.new()
	made.plan = TrafficTurns.plan_points(points)
	made.along = along
	made.bounds = TrafficTurns.plan_bounds(made.plan)
	return made


## Every lane of `edge` each way it is driven.
static func _lanes_of(graph: RoadGraph, router: RoadRouter, edge: int) -> Array[Lane]:
	var all: Array[Lane] = []
	for along: bool in [true, false]:
		if not router.admits_way(edge, along):
			continue
		for lane: int in graph.lanes_each_way(edge):
			all.append(_lane(graph, edge, along, lane))
	return all


## Whether `mine` keeps within `apart_m` of lanes of `theirs` travelling
## against it over a stretch `run_m` long. Such a stretch holds one sample in
## every `stride`, so only those are read until one is met.
static func _runs_beside(mine: Lane, theirs: Array[Lane], apart_m: float, run_m: float) -> bool:
	var close: Array[Lane] = []
	for lane: Lane in theirs:
		if mine.bounds.grow(apart_m).intersects(lane.bounds):
			close.append(lane)
	var last: int = mine.plan.size() - 1
	if close.is_empty() or last < 1:
		return false
	# `need` samples on end span one stretch fewer.
	var need: int = ceili(run_m / mine.plan[0].distance_to(mine.plan[1])) + 1
	var stride: int = maxi(need, 1)
	for index: int in range(stride - 1, last + 1, stride):
		if not _met(mine, index, close, apart_m):
			continue
		var run: int = 1
		var back: int = index - 1
		while back >= 0 and run < need and _met(mine, back, close, apart_m):
			run += 1
			back -= 1
		var on: int = index + 1
		while on <= last and run < need and _met(mine, on, close, apart_m):
			run += 1
			on += 1
		if run >= need:
			return true
	return false


## Whether sample `index` of `mine` is within `apart_m` of a stretch of one of
## `theirs` travelling against it.
static func _met(mine: Lane, index: int, theirs: Array[Lane], apart_m: float) -> bool:
	var here: Vector2 = mine.plan[index]
	var next: int = mini(index + 1, mine.plan.size() - 1)
	var heading: Vector2 = mine.plan[next] - mine.plan[next - 1]
	if not mine.along:
		heading = -heading
	for lane: Lane in theirs:
		if not lane.bounds.grow(apart_m).has_point(here):
			continue
		var against: float = -1.0 if lane.along else 1.0
		for piece: int in lane.plan.size() - 1:
			var from: Vector2 = lane.plan[piece]
			var to: Vector2 = lane.plan[piece + 1]
			if heading.dot(to - from) * against <= 0.0:
				continue
			var nearest: Vector2 = Geometry2D.get_closest_point_to_segment(here, from, to)
			if here.distance_to(nearest) < apart_m:
				return true
	return false
