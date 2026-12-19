## Checks the runtime road-graph merge against `pipeline/join.py`'s (`P5-9d`).
##
## The GDScript merge is a rule-for-rule mirror of the Python one, and the
## Python one is the reference: `reachability.py --graph-dir` routes across it,
## and `join.json` records what it did. So this reads the regions the sync
## listed — every one of `regions.json`, folded in its order — through
## `RoadGraph.merged_inputs`, reads `etl/out/<frame>+<other>[+…]/` beside the
## project, and diffs them:
##
## * `join.json`'s counters, every one;
## * every node — position within a millimetre, `kind` exactly;
## * every edge, field by field — its polyline within a millimetre, every other
##   field exactly — and no `(source_id, run)` twice;
## * the turns, in order;
## * the clearance rows, re-keyed through the id map, against `clearance.json`;
## * that every `nearest_edge` and every fence `edge` either region publishes
##   resolves through its id map to an edge the merged graph has;
## * that every fare stop `FareSystem` resolves sits beside its kerb in the frame.
##
## Before any of it, and with one region listed too, `_check_fold` folds three
## graphs written out here (`Q311`, `test_join.py`'s `_row_of_three`): no three
## regions are resident yet, and a fold that drops the middle region's copy of
## the third's road is green on every regions.
##
##     godot --headless --path game --script res://tools/verify_join.gd [-- --dump=<dir>]
##
## `--dump=` writes the runtime's merged `roadgraph.json` and `clearance.json`
## there, for `tools/reachability.py --graph-dir` to route across (`P5-9f`).
##
## With one region listed there is nothing more to merge and it says so and
## passes. With more and no reference it fails and names the command that writes one —
## a check that skips when its truth is missing is a check nobody reads.
extends SceneTree

const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const GeneratedFence = preload("res://scripts/city/generated_fence.gd")
const GeneratedRoadGraph = preload("res://scripts/city/generated_road_graph.gd")
const Manifest = preload("res://scripts/city/city_manifest.gd")
const Graph = preload("res://scripts/city/road_graph.gd")
const CommandLine = preload("res://scripts/core/cmdline.gd")
const MinimapMeshScript = preload("res://scripts/ui/minimap_mesh.gd")
const RouterDiff = preload("res://tools/router_diff.gd")
const FareSystemScript = preload("res://scripts/fares/fare_system.gd")
const RoadJoin = preload("res://scripts/city/road_join.gd")

const TOLERANCE_M: float = 0.001
## A stop's road point against its kerbside `pos`: ~10 m at worst when right.
const FARE_POINT_MAX_M: float = 25.0
const REPORT_KEYS: PackedStringArray = [
	"owned_a",
	"owned_b",
	"foreign_matched",
	"foreign_unmatched",
	"foreign_kept",
	"nodes",
	"nodes_unified",
	"edges",
	"turns",
	"turns_dropped",
]

var _problems: PackedStringArray = []


func _init() -> void:
	var regions: PackedStringArray = GeneratedRegions.listed()
	_check_fold()
	if regions.size() < 2:
		print("  SKIP  one region listed in %s — nothing to merge" % GeneratedRegions.PATH)
		_finish(regions)
		return
	var out: String = (
		ProjectSettings.globalize_path("res://../etl/out/%s" % "+".join(regions)).simplify_path()
	)
	var reference: Dictionary = RouterDiff.read(out.path_join("roadgraph.json"))
	var clearance: Dictionary = RouterDiff.read(out.path_join("clearance.json"))
	var report: Dictionary = RouterDiff.read(out.path_join("join.json"))
	if reference.is_empty() or clearance.is_empty() or report.is_empty():
		printerr(
			(
				(
					"  FAIL  no reference merge at %s. Write it:\n"
					+ "        cd etl && python -m pipeline.join --region-a %s --region-b %s%s"
				)
				% [out, regions[0], regions[1], _then(regions)]
			)
		)
		quit(1)
		return

	var inputs: Dictionary = Graph.merged_inputs(regions)
	if inputs.has("error"):
		_fail("the runtime merge refused: %s" % inputs["error"])
		_finish(regions)
		return
	var merged: Dictionary = inputs["document"]
	_check_report(inputs["report"], report)
	_check_nodes(merged.get("nodes", []), reference.get("nodes", []))
	_check_edges(merged.get("edges", []), reference.get("edges", []))
	_check_turns(merged.get("turn_restrictions", []), reference.get("turn_restrictions", []))
	_check_clearance(inputs["manifest"], clearance.get("clearance", []))
	var graph: RoadGraph = Graph.resident(regions)
	if graph.edge_count() != (reference.get("edges", []) as Array).size():
		_fail(
			(
				"RoadGraph holds %d edges, the reference %d"
				% [graph.edge_count(), (reference.get("edges", []) as Array).size()]
			)
		)
	_check_documents(graph, regions)
	_check_fare_points(graph, regions)
	_check_foreign_aliases(graph, merged, regions)
	_check_minimap(graph, regions)
	_check_router(graph, inputs["manifest"], out, regions)

	var dump: String = CommandLine.value("--dump=")
	if not dump.is_empty():
		_dump(dump, merged, inputs["manifest"], clearance)
	_finish(regions)


func _check_report(ours: Dictionary, theirs: Dictionary) -> void:
	for key: String in REPORT_KEYS:
		if int(ours.get(key, -1)) != int(theirs.get(key, -2)):
			_fail("join.json %s: runtime %s, reference %s" % [key, ours.get(key), theirs.get(key)])
	print(
		(
			"        merge: %d edges over %d nodes, %d unified, %d turns (%d dropped), foreign %d matched / %d unmatched"
			% [
				ours.get("edges"),
				ours.get("nodes"),
				ours.get("nodes_unified"),
				ours.get("turns"),
				ours.get("turns_dropped"),
				ours.get("foreign_matched"),
				ours.get("foreign_unmatched"),
			]
		)
	)


func _check_nodes(ours: Array, theirs: Array) -> void:
	if ours.size() != theirs.size():
		_fail("%d nodes, the reference %d" % [ours.size(), theirs.size()])
		return
	var worst: float = 0.0
	for index: int in ours.size():
		var a: Dictionary = ours[index]
		var b: Dictionary = theirs[index]
		if int(a["id"]) != int(b["id"]) or str(a["kind"]) != str(b["kind"]):
			_fail("node %d: %s against %s" % [index, a, b])
			continue
		worst = maxf(worst, _gap(a["pos"], b["pos"]))
	if worst > TOLERANCE_M:
		_fail("a node position differs by %.4f m" % worst)
	print("        %d nodes, worst position %.4f m" % [ours.size(), worst])


func _check_edges(ours: Array, theirs: Array) -> void:
	if ours.size() != theirs.size():
		_fail("%d edges, the reference %d" % [ours.size(), theirs.size()])
		return
	var identities: Dictionary = {}
	var worst: float = 0.0
	var fields_differing: int = 0
	for index: int in ours.size():
		var a: Dictionary = ours[index]
		var b: Dictionary = theirs[index]
		var key := Vector2i(int(a["source_id"]), int(a["run"]))
		if identities.has(key):
			_fail("(source_id, run) %s appears twice" % key)
		identities[key] = true
		if a.keys().size() != b.keys().size():
			_fail("edge %s carries %s, the reference %s" % [a["id"], a.keys(), b.keys()])
		for field: Variant in b:
			if field == "polyline":
				var pa: Array = a.get("polyline", [])
				var pb: Array = b["polyline"]
				if pa.size() != pb.size():
					_fail(
						(
							"edge %s polyline %d points, the reference %d"
							% [a["id"], pa.size(), pb.size()]
						)
					)
					continue
				for step: int in pa.size():
					worst = maxf(worst, _gap(pa[step], pb[step]))
			elif a.get(field) != b[field]:
				fields_differing += 1
				if fields_differing <= 5:
					_fail(
						"edge %s field %s: %s against %s" % [a["id"], field, a.get(field), b[field]]
					)
	if worst > TOLERANCE_M:
		_fail("a polyline vertex differs by %.4f m" % worst)
	if fields_differing > 5:
		_fail("and %d more fields differ" % (fields_differing - 5))
	print(
		(
			"        %d edges field by field, worst vertex %.4f m, %d duplicate identities"
			% [ours.size(), worst, ours.size() - identities.size()]
		)
	)


func _check_turns(ours: Array, theirs: Array) -> void:
	if ours.size() != theirs.size():
		_fail("%d turns, the reference %d" % [ours.size(), theirs.size()])
		return
	for index: int in ours.size():
		for key: String in ["from_edge", "via_node", "to_edge"]:
			if int(ours[index][key]) != int(theirs[index][key]):
				_fail("turn %d %s: %s against %s" % [index, key, ours[index], theirs[index]])
				break
	print("        %d turns in order" % ours.size())


func _check_clearance(tables: Manifest, rows: Array) -> void:
	var table: Dictionary = tables.carriageway_clear_width_m
	if table.size() != rows.size():
		_fail("%d clearance rows, the reference %d" % [table.size(), rows.size()])
	var worst: float = 0.0
	for row: Dictionary in rows:
		var edge: int = int(row["edge"])
		if not table.has(edge):
			_fail("the reference has clearance for edge %d, the runtime none" % edge)
			continue
		var ours: PackedFloat32Array = table[edge]
		var theirs: Array = row["clear_width_m"]
		if ours.size() != theirs.size():
			_fail(
				(
					"edge %d: %d clearance stations, the reference %d"
					% [edge, ours.size(), theirs.size()]
				)
			)
			continue
		for station: int in ours.size():
			worst = maxf(worst, absf(ours[station] - float(theirs[station])))
	if worst > TOLERANCE_M:
		_fail("a clearance width differs by %.4f m" % worst)
	print("        %d clearance rows re-keyed, worst %.4f m" % [table.size(), worst])


## Every edge id a region's own documents publish resolves to a merged edge.
func _check_documents(graph: RoadGraph, regions: PackedStringArray) -> void:
	var known: Dictionary = {}
	for id: int in graph.edge_ids():
		known[id] = true
	for region: String in regions:
		var fares: Dictionary = GeneratedFares.load_fares(GeneratedFares.path(region))
		var fence: Dictionary = GeneratedFence.load_fence(GeneratedFence.path(region))
		var named: Array[int] = []
		for node: Dictionary in fares.get("nodes", []):
			named.append(int(node.get("nearest_edge", -1)))
		for barrier: Dictionary in fence.get("barriers", []):
			named.append(int(barrier.get("edge", -1)))
		for edge: Variant in fence.get("fenced_edges", []):
			named.append(int(edge))
		var unresolved: int = 0
		for local: int in named:
			if not known.has(graph.edge_id_in(region, local)):
				unresolved += 1
		if unresolved > 0:
			_fail(
				(
					"%s: %d of %d document edge ids resolve to no merged edge"
					% [region, unresolved, named.size()]
				)
			)
		print(
			(
				"        %s: %d fare and fence edge ids resolve through the map"
				% [region, named.size()]
			)
		)


## Every fare stop `FareSystem` resolves lands beside its kerbside `pos` moved
## into the frame — the point the ring is drawn on and the delivery measured
## from. A stop read in its region's frame AND offset again sat 1,649 m east of
## every Causeway Bay kerb: no ring, no drop-off. Correct stops are within ~10 m.
func _check_fare_points(graph: RoadGraph, regions: PackedStringArray) -> void:
	# `setup` would need every tuning table and resolves only the pickup pool;
	# the graph alone is what `_stop` reads.
	var system: FareSystemScript = FareSystemScript.new()
	system._graph = graph
	for region: String in regions:
		var fares: Dictionary = GeneratedFares.load_fares(GeneratedFares.path(region))
		var offset: Vector3 = graph.region_offset(region)
		var worst_m: float = 0.0
		var count: int = 0
		for key: String in PackedStringArray(["nodes", "street"]):
			for node: Dictionary in fares.get(key, []):
				var stop: Fare.Stop = system._stop(region, node)
				var at: Variant = GeneratedFares.position_of(node)
				if stop == null or at == null:
					continue
				var kerb: Vector3 = (at as Vector3) + offset
				worst_m = maxf(worst_m, Graph.plan_distance(kerb, stop.point))
				count += 1
		if worst_m > FARE_POINT_MAX_M:
			_fail(
				(
					"%s: a fare stop resolves %.1f m from its kerb, over %.0f m"
					% [region, worst_m, FARE_POINT_MAX_M]
				)
			)
		print(
			"        %s: %d fare stops beside their kerbs, worst %.1f m" % [region, count, worst_m]
		)
	system.free()


## Every foreign copy either region publishes resolves to its owner's merged
## edge — the same `(source_id, run)`. No shipped fare, fence or turn names a
## foreign id today, so without this the alias could be dropped and every other
## check here would stay green; it was mutation-checked that way.
func _check_foreign_aliases(
	graph: RoadGraph, merged: Dictionary, regions: PackedStringArray
) -> void:
	var identity_of: Dictionary = {}
	for edge: Dictionary in merged.get("edges", []):
		identity_of[int(edge["id"])] = Vector2i(int(edge["source_id"]), int(edge["run"]))
	for region: String in regions:
		var document: Dictionary = GeneratedRoadGraph.load_graph(GeneratedRoadGraph.path(region))
		var copies: Array = document.get("foreign_edges", [])
		var wrong: int = 0
		for copy: Dictionary in copies:
			var id: int = graph.edge_id_in(region, int(copy["id"]))
			var own := Vector2i(int(copy["source_id"]), int(copy["run"]))
			if identity_of.get(id, Vector2i(-1, -1)) != own:
				wrong += 1
		if wrong > 0:
			_fail(
				(
					"%s: %d of %d foreign copies alias no owner of the same run"
					% [region, wrong, copies.size()]
				)
			)
		print("        %s: %d foreign copies alias their owner" % [region, copies.size()])


## The minimap draws ONE mesh from the merged graph, built once (`P3-44`), so
## crossing a region line is only safe while that mesh already reaches across
## it. Asserted on the strokes the map is built from: every drivable merged
## edge is one, and every region owns some of them — a map built from the frame
## alone stops dead at the line, with no error. By owner and not by which side
## of an offset a stroke stands, so a neighbour to the south counts as one to
## the east does.
func _check_minimap(graph: RoadGraph, regions: PackedStringArray) -> void:
	var strokes: Array = MinimapMeshScript.strokes_of(graph, 0.0, 0.0)
	var drivable: Dictionary[String, int] = {}
	var total: int = 0
	for edge_id: int in graph.edge_ids():
		if graph.is_drivable(edge_id):
			var region: String = graph.region_of(edge_id)
			drivable[region] = drivable.get(region, 0) + 1
			total += 1
	if strokes.size() != total:
		_fail("the minimap strokes %d edges of %d drivable" % [strokes.size(), total])
	var counts: PackedStringArray = []
	for region: String in regions:
		if drivable.get(region, 0) == 0:
			_fail("the minimap holds no road of %s" % region)
		counts.append("%d of %s" % [drivable.get(region, 0), region])
	print("        minimap: %d strokes, %s" % [strokes.size(), ", ".join(counts)])


## `P3-43`: `RoadRouter` over the runtime merge against `reachability.py`'s
## tables over the reference merge. No id map: both renumber the second region
## from the frame's maximum in document order, and `_check_edges` has already
## asserted `id`, `from` and `to` on every edge.
func _check_router(
	graph: RoadGraph, tables: Manifest, out: String, regions: PackedStringArray
) -> void:
	var path: String = out.path_join("reachability.json")
	var command: String = RouterDiff.reference_command(regions[0], "etl/out/%s" % "+".join(regions))
	var table: Dictionary = RouterDiff.read(path)
	if table.is_empty():
		_fail("no reachability table at %s. Write it: %s" % [path, command])
		return
	var stale: String = RouterDiff.staleness(table, graph, tables.lane_width_m)
	if not stale.is_empty():
		_fail("%s is stale: %s. Re-run: %s" % [path, stale, command])
		return
	for problem: String in RouterDiff.check_surveys(graph, table.get("populations", {})):
		_fail(problem)


func _dump(dir: String, merged: Dictionary, tables: Manifest, clearance: Dictionary) -> void:
	if DirAccess.make_dir_recursive_absolute(dir) != OK:
		_fail("could not create %s" % dir)
		return
	var rows: Array = []
	var ids: Array = tables.carriageway_clear_width_m.keys()
	ids.sort()
	for edge: int in ids:
		rows.append({"edge": edge, "clear_width_m": Array(tables.carriageway_clear_width_m[edge])})
	var out: Dictionary = clearance.duplicate()
	out["region_id"] = merged.get("region_id")
	out["clearance"] = rows
	for pair: Array in [["roadgraph.json", merged], ["clearance.json", out]]:
		var file := FileAccess.open(dir.path_join(pair[0]), FileAccess.WRITE)
		if file == null:
			_fail("could not write %s" % dir.path_join(pair[0]))
			return
		file.store_string(JSON.stringify(pair[1]))
	print("  dump  %s" % dir)


static func _gap(a: Variant, b: Variant) -> float:
	var pa: Array = a as Array
	var pb: Array = b as Array
	return maxf(
		absf(float(pa[0]) - float(pb[0])),
		maxf(absf(float(pa[1]) - float(pb[1])), absf(float(pa[2]) - float(pb[2])))
	)


func _fail(message: String) -> void:
	_problems.append(message)


func _finish(regions: PackedStringArray) -> void:
	for problem: String in _problems:
		printerr("  FAIL  ", problem)
	print(
		(
			"%s: runtime merge against pipeline/join.py, %d problem(s)"
			% [" + ".join(regions), _problems.size()]
		)
	)
	quit(1 if not _problems.is_empty() else 0)


## ` --then <region>` for each region past the second, as `pipeline.join` takes them.
static func _then(regions: PackedStringArray) -> String:
	var more: String = ""
	for index: int in range(2, regions.size()):
		more += " --then %s" % regions[index]
	return more


## Three regions in a row, folded (`Q311`): `test_join.py`'s `_row_of_three`,
## restated. Road 1 is west's and ends in mid, road 2 is mid's, road 3 is FAR's
## and runs back across the line to road 2's end — so mid carries a copy of
## far's road through the first fold, and far's own run must land on the node
## that copy stood on. Dropped at the first fold, the seam is two nodes and
## nothing routes across it.
func _check_fold() -> void:
	var west: Dictionary = _fold_graph(
		"west", [900.0, 1100.0], [_fold_edge(0, 1, 0, 1, 900.0, 1100.0, "")], [], []
	)
	var mid: Dictionary = _fold_graph(
		"mid",
		[-100.0, 100.0, 900.0, 1100.0],
		[_fold_edge(1, 2, 1, 2, 100.0, 900.0, "")],
		[
			_fold_edge(0, 1, 0, 1, -100.0, 100.0, "west"),
			_fold_edge(2, 3, 3, 2, 1100.0, 900.0, "far"),
		],
		[{"from_edge": 1, "via_node": 2, "to_edge": 2}]
	)
	var far: Dictionary = _fold_graph(
		"far", [100.0, -100.0], [_fold_edge(0, 3, 0, 1, 100.0, -100.0, "")], [], []
	)
	var first: Dictionary = RoadJoin.merge(
		west, mid, Vector3(1000.0, 0.0, 0.0), PackedStringArray(["west", "mid"])
	)
	if first.has("error"):
		_fail("fold: %s" % first["error"])
		return
	var kept: int = int(first["report"]["foreign_kept"])
	var second: Dictionary = RoadJoin.merge(
		first["graph"], far, Vector3(2000.0, 0.0, 0.0), PackedStringArray(["west", "mid", "far"])
	)
	if second.has("error"):
		_fail("fold: %s" % second["error"])
		return
	var graph: Dictionary = second["graph"]
	var by_source: Dictionary = {}
	for edge: Dictionary in graph["edges"]:
		by_source[int(edge["source_id"])] = edge
	var nodes: int = (graph["nodes"] as Array).size()
	var turns: Array = graph["turn_restrictions"]
	if kept != 1:
		_fail("fold: %d copies carried through the first fold, not far's 1" % kept)
	if nodes != 4 or int(by_source[2]["to"]) != int(by_source[3]["to"]):
		_fail("fold: far's road ends on its own node — %d nodes for 4 places" % nodes)
	if not (graph["foreign_edges"] as Array).is_empty():
		_fail("fold: a copy is still carried with every owner merged")
	if turns.size() != 1 or int(turns[0]["to_edge"]) != int(by_source[3]["id"]):
		_fail("fold: mid's turn into far's road did not survive as a turn into the owner's run")
	print(
		(
			"        fold of three: %d carried, then %d nodes for 4 places, %d turn"
			% [kept, nodes, turns.size()]
		)
	)


static func _fold_graph(
	region: String, node_x: Array, edges: Array, foreign: Array, turns: Array
) -> Dictionary:
	var nodes: Array = []
	for x: float in node_x:
		nodes.append({"id": nodes.size(), "pos": [x, 0.0, 0.0], "kind": "endpoint"})
	return {
		"schema_version": 1,
		"city_id": "fold",
		"region_id": region,
		"nodes": nodes,
		"edges": edges,
		"foreign_edges": foreign,
		"turn_restrictions": turns,
	}


static func _fold_edge(
	id: int, source: int, from: int, to: int, x0: float, x1: float, owner: String
) -> Dictionary:
	var edge: Dictionary = {
		"id": id,
		"source_id": source,
		"run": 0,
		"from": from,
		"to": to,
		"polyline": [[x0, 0.0, 0.0], [x1, 0.0, 0.0]],
	}
	if not owner.is_empty():
		edge["foreign"] = owner
	return edge
