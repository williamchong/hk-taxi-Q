class_name RoadMerge
extends RefCounted
## What `RoadGraph.resident` builds from (`P5-9d`): every resident region's graph
## folded through `RoadJoin` in order, and the frame's carriageway tables with
## each neighbour's rows re-keyed into them. Moved out of `road_graph.gd`
## (`Q345`), which holds the graph a drive queries; this is read once, at load.

const GeneratedRoadGraph = preload("res://scripts/city/generated_road_graph.gd")
const RoadJoin = preload("res://scripts/city/road_join.gd")


## One merge's result. `verify_join.gd` diffs `document` and `manifest` against
## `pipeline/join.py`'s.
class Inputs:
	extends RefCounted
	## The merged graph document; the frame's alone for one region or a refusal.
	var document: Dictionary = {}
	## The frame's manifest, its carriageway tables re-keyed to merged ids.
	var manifest: CityManifest = null
	## Region to its ids' merged ids.
	var edge_maps: Dictionary = {}
	## Region to its place in the frame.
	var offsets: Dictionary = {}
	## Merged id to the region that owns it.
	var owners: Dictionary[int, String] = {}
	## `join.json`'s counters, summed over the folds.
	var report: Dictionary = {}
	## Why a pair would not merge; empty where every one did.
	var error: String = ""


static func inputs_of(regions: PackedStringArray) -> Inputs:
	var frame: String = regions[0] if not regions.is_empty() else ""
	var manifest: CityManifest = CityManifest.shared(frame)
	var document: Dictionary = GeneratedRoadGraph.load_graph(
		manifest.road_graph_path if manifest != null else ""
	)
	var inputs := Inputs.new()
	inputs.document = document
	inputs.manifest = manifest
	inputs.offsets = {frame: Vector3.ZERO}
	if regions.size() < 2 or manifest == null or document.is_empty():
		return inputs

	# The frame's map starts as identity over every id its documents may name,
	# owned and foreign, and each fold re-points its foreign ids at their owners.
	var maps: Dictionary = {}
	var owned_ids: Dictionary = {frame: _owned_ids(document)}
	var frame_map: Dictionary[int, int] = {}
	for key: String in ["edges", "foreign_edges"]:
		for edge: Dictionary in document.get(key, []):
			frame_map[int(edge["id"])] = int(edge["id"])
	maps[frame] = frame_map
	var tables: CityManifest = manifest.with_own_tables()
	var into: Array[Dictionary] = tables.carriageway_tables()
	var merged: Dictionary = document
	for index: int in range(1, regions.size()):
		var region: String = regions[index]
		var other: CityManifest = CityManifest.shared(region)
		var graph: Dictionary = GeneratedRoadGraph.load_graph(
			other.road_graph_path if other != null else ""
		)
		if other == null or graph.is_empty():
			inputs.error = "region %s has no usable graph" % region
			break
		var delta: Vector3 = other.city_offset - manifest.city_offset
		var result: Dictionary = RoadJoin.merge(merged, graph, delta, regions.slice(0, index + 1))
		if result.has("error"):
			inputs.error = result["error"]
			break
		var of_a: Dictionary[int, int] = result["edge_of"][0]
		var of_b: Dictionary[int, int] = result["edge_of"][1]
		for earlier: String in maps:
			var map: Dictionary[int, int] = maps[earlier]
			for local: int in map:
				map[local] = of_a.get(map[local], map[local])
		maps[region] = of_b
		owned_ids[region] = _owned_ids(graph)
		inputs.offsets[region] = delta
		# Owned rows only: `city.json` publishes no carriageway for a foreign copy.
		var from: Array[Dictionary] = other.carriageway_tables()
		for owned: Dictionary in graph.get("edges", []):
			var local: int = int(owned["id"])
			var id: int = of_b[local]
			for table: int in into.size():
				if from[table].has(local):
					into[table][id] = from[table][local]
		merged = result["graph"]
		# Per-fold counters are summed, as `join.py`'s `_SUMMED` are: a clean
		# last fold must not hide a disagreement in an earlier one.
		var report: Dictionary = result["report"]
		for key: String in RoadJoin.SUMMED:
			report[key] = int(report[key]) + int(inputs.report.get(key, 0))
		inputs.report = report
	if not inputs.error.is_empty():
		push_error("Road graphs of %s did not merge: %s" % [", ".join(regions), inputs.error])
		return inputs
	inputs.document = merged
	inputs.manifest = tables
	inputs.edge_maps = maps
	for region: String in owned_ids:
		var map: Dictionary[int, int] = maps[region]
		for local: int in owned_ids[region]:
			inputs.owners[map[local]] = region
	return inputs


## The ids of the edges `document` owns, not its foreign copies.
static func _owned_ids(document: Dictionary) -> PackedInt32Array:
	var ids := PackedInt32Array()
	for edge: Dictionary in document.get("edges", []):
		ids.append(int(edge["id"]))
	return ids
