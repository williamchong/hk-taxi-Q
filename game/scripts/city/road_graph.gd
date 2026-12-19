class_name RoadGraph
extends RefCounted
## The road graph at runtime: one parse, and the queries that read it (`P2-2`).
##
## Every consumer in a scene shares one parse. The document is 0.65 MB on disk
## and ~6 MB parsed, so a second reader of the same file in the same scene is
## pure waste — hold the result in a **member**, never a local, or the shared
## instance is refcounted away the moment `_ready` returns.
##
## 🔴 **`nearest_edge` DOES return an off-grade edge now, and that reverses
## `P2-2`'s acceptance criterion deliberately (`P4-1`, `Q111`).** It read *"never
## returns an off-grade edge"* and that was `Q13`'s decision for a slice with no
## ramps: the elevated network was topologically connected to the streets and
## geometrically unreachable, so the flyovers were scenery. `P2-7` ramped the
## touchdowns and made 39 of 60 off-grade edges physically reachable, `Q108`
## published a corridor for level 1, and `Q110` measured that no barrier is owed
## on any of the four blocked bridges — so the refusal now hides a road the
## player is standing on rather than protecting one they cannot reach.
##
## 🔴 **What replaced it is a MEASUREMENT and not a level.** `is_drivable` is
## true at grade and true off-grade wherever the bundle published a corridor, so
## the tunnels stay out because `Q108` deliberately refused to measure them —
## 0 of 15 level-−1 edges carry a `clear_width_m` — and no level literal has to
## be maintained beside `fence.touchdown_levels`. The two are pinned to each
## other in the ETL by `test_the_open_levels_are_the_measured_levels`.
##
## ⚠️ **Ask for a closed edge by id and you still get it.** `P3-3`'s traffic and
## `P4-3`'s ramp work need all 60 to exist; what changed is which of them a
## *query* will hand a car.
##
## ⚠️ **Passability is expressed here, never enforced.** Some drivable level-0
## edges keep less than one lane clear (`Q19`, `Q51`), so `is_routable` exists
## to keep `P3-3`'s traffic off them — but `nearest_edge` is untouched and answers on a
## blocked edge exactly as it does anywhere else. That is deliberately *not*
## `Q13`'s pattern above: an off-grade edge is refused because a car cannot be
## there, while a car can be — and `RoadSpawn` can already put one — on a
## blocked level-0 edge. Refusing those would blank the road name and the lane
## centre precisely where the player is stuck against a wall (`Q51`). What a
## query does instead is *report* it: `Hit.clear_width_m` is the gap where the
## hit landed, so a consumer that must not put a car in a wall — `RoadSpawn` —
## can guard itself without the index deciding for every other caller.
##
## What is unreachable is what `elevation_levels` *draws* — a flat deck at
## `terrain + 6.0` with a cliff at each end — rather than anything the source
## failed to publish. All 36 mixed-level nodes are ramps, and the climb is split
## across a level-0 and a level-1 edge because `ELEVATION` flips partway up
## rather than at the touchdown. `P2-7` will sample both sides from the map
## sheets; this refusal stays regardless, because opening the network is Phase 4.
##
## **Topology is loaded here and traversed nowhere here** (`P3-43`). Each edge's
## `from` / `to` node, the turn bans and a 64-bit plan length are read so that
## `road_router.gd` can build its directed-edge search over the accessors; the
## graph itself stays an index and an attribute table. `_prefix` is float32 and
## serves `t`; `plan_length_of` is summed from the document's own doubles and is
## the number `tools/reachability.py` publishes, which is why a route summed
## from it can be diffed against that tool at a millimetre.

const GeneratedRoadGraph = preload("res://scripts/city/generated_road_graph.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const RoadJoin = preload("res://scripts/city/road_join.gd")

## The fewest lanes `lane_offset` will divide a carriageway into (`Q114`).
##
## 🔴 **The floor is HERE and not in the ETL, and that is the whole of `Q114`.**
## `lane_offset` puts the lane centre at exactly 0 for a one-lane road — the
## centreline, the one place on the network a wheel must not go, for the reasons
## its own comment gives. The ETL used to keep that unreachable by publishing
## two lanes wherever it measured one; but `lanes` has a **second** consumer,
## `road_markings.gdshader`, which cuts the drawn ribbon into `lanes` equal
## strips — so that floor painted a lane line down 57 of the region's edges that
## have no lane line, and drew 1.92 m strips on the interchange ramps (`Q113` B).
## The measurement ships as measured and the floor stands where the hazard is.
##
## ⚠️ **It floors the DIVISOR and never the published count.** Nothing writes
## back: `_lanes[slot]` stays whatever the graph said, so the markings, the
## arrows and every other reader of `lanes` see the one lane that is there.
const LANE_FLOOR: int = 2

## Plan-space cell for the segment index. Wan Chai's streets are ~50-150 m
## between junctions, so 25 m keeps a cell's occupancy in single figures without
## making a query straddle more than the four cells it already has to test.
const CELL_M: float = 25.0

## How far above or below a query a road may sit and still count as the road the
## query is *on*.
##
## 🔴 **A preference, never a rank** (`P4-1`). `Hit.distance` stays plan distance
## for the reason it always did — a 3D rank would order edges by suspension
## travel — so height is used only to decide *which level* the query is on, and
## within that level the nearest edge in plan still wins. Without it, opening
## the index put the Canal Road Flyover under the wheels of a car on Canal Road:
## **318 of 825** level-1 vertices sit within 5 m in plan of a level-0 edge.
##
## ✅ **Measured, and the value is not load-bearing.** Of the 263 of those that
## share no node with the level-0 edge they are nearest to — genuinely different
## roads rather than a ramp meeting its own street — the vertical separation is
## p10 **7.07 m** and the count still ambiguous under this bar is **1 of 263,
## flat from 1.0 m to 5.0 m**. 2.5 m sits between a car's ride height and that
## 7.07, and any value in the swept range picks the same roads.
##
## ⚠️ **The fallback is what keeps a miss from appearing.** A query with nothing
## within this band still resolves — to the nearest edge at any height — because
## a car in the air over a parapet should read the street below rather than
## blank the HUD. See `nearest_edge`.
const LEVEL_REACH_M: float = 2.5
## How far `nearest_edge` looks unless told: past it a query is a miss.
const NEAREST_REACH_M: float = 60.0

## `direction` values in the contract. The source publishes only these two —
## `P1-3` maps `TRAVEL_DIRECTION` onto them and reverses the polyline for the
## backward case, so a "forward" edge always travels along its own vertex order.
const BOTH: StringName = &"both"
const FORWARD: StringName = &"forward"

## `street_class`'s main-road value in the contract (`roads.py`'s `STREET_MAIN`).
const STREET_MAIN: StringName = &"main"


## What the car is on: the edge, where on it, and which way the law runs there.
class Hit:
	extends RefCounted

	## Edge id from `roadgraph.json`, or -1 for a miss.
	var edge_id: int = -1
	## Closest point on the centreline, at the graph's own height.
	var point: Vector3 = Vector3.ZERO
	## Plan distance from the query point to `point`. Plan, not 3D: the car sits
	## a ride height above the road and `P2-3` may raise it further, so a 3D
	## distance would rank edges by suspension travel.
	var distance: float = INF
	## 0..1 along the edge, by plan length — the same parameter `fares.json`
	## publishes as `edge_t`, so a fare node and a query agree about position.
	var t: float = 0.0
	## Unit travel direction, already resolved against the query heading for a
	## two-way edge. Never zero on a hit.
	var forward: Vector3 = Vector3.FORWARD
	## True where `forward` runs with the edge's vertex order — the router's
	## "along" state (`P3-46`); false where a two-way edge was turned round to
	## face the asker. Always true on a one-way edge, whichever way the car faces.
	var along: bool = true
	## Centre of the nearside lane for `forward` — where a car belongs, and
	## deliberately not the centreline. See `lane_offset`.
	var lane_centre: Vector3 = Vector3.ZERO
	## Widest gap a car could get through **where this hit is**, in metres
	## (`Q51` publishes it, `Q52` reads it here), or `CityManifest.NOT_MEASURED`
	## where no cross-section was judged — which is "nothing is known to stand
	## here" rather than "this is clear".
	##
	## Per hit, not per edge, because the two answer different questions. A
	## router traverses a whole edge and reads `min_clear_width_of`; anything
	## *placing* a car occupies one stretch of it, and reporting the edge's
	## minimum here would condemn a hit standing in clear road because a wall
	## stands somewhere else on the same street.
	##
	## ⚠️ **The resolution is the segment, not the point.** A segment is worth
	## the tighter of its two stations, and Wan Chai's run to 155 m — so on the
	## 201 level-0 edges publishing only two stations this and
	## `min_clear_width_of` are the same number. They differ on 31 of 2959
	## segments, always in the conservative direction.
	##
	## Carried, never enforced: the query still resolves on a blocked edge and
	## this is what lets a consumer guard itself. See the class docstring.
	var clear_width_m: float = CityManifest.NOT_MEASURED
	## True where the source signs the edge one-way.
	var one_way: bool = false
	## The street's name in each language the source publishes it in. Both are
	## empty on the 74 edges that carry no name, and **never one without the
	## other** — measured over the shipped document, `en` without `zh` and `zh`
	## without `en` are both 0 — so a consumer needs no mixed-language state.
	var road_name_en: String = ""
	var road_name_zh: String = ""

	func hit() -> bool:
		return edge_id >= 0


# Per-edge, parallel arrays indexed by the order edges appear in the document.
var _ids: PackedInt32Array = PackedInt32Array()
var _polylines: Array[PackedVector3Array] = []
var _one_way: PackedInt32Array = PackedInt32Array()
# 1 where the ETL classes the edge a main road (`street_class`, 2026-09-24); 0
# for a minor road, an unclassed edge, and a bundle built before the field.
var _main: PackedInt32Array = PackedInt32Array()
var _levels: PackedInt32Array = PackedInt32Array()
# The node each edge's polyline starts at and ends at, in travel order (the ETL
# reverses a `backward` source, so vertex order IS travel order). -1 where the
# document carried none. `P3-43`.
var _from: PackedInt32Array = PackedInt32Array()
var _to: PackedInt32Array = PackedInt32Array()
# Plan length of each edge in 64-bit, summed from the document's doubles before
# the `Vector3` cast. `_prefix` below is float32, and over a 3 km route the
# float32 sum drifts 4.7e-4 m from `reachability.py`'s — inside a millimetre,
# but not by enough to call an agreement at 0.001 m a check.
var _lengths: PackedFloat64Array = PackedFloat64Array()
# Every turn restriction the document carries, as `(from_edge, via_node, to_edge)`.
# Bans only: the source's impedance field is -1 throughout (`roads.py`).
var _banned: Dictionary[Vector3i, bool] = {}
var _widths: PackedFloat32Array = PackedFloat32Array()
var _lanes: PackedInt32Array = PackedInt32Array()
var _speed_limits: PackedInt32Array = PackedInt32Array()
# Each edge's published no-stopping runs (`kerbside`, `P3-13`), flat: side (1 the
# edge's nearside, -1 its offside), from_m, to_m along `polyline`, per run.
var _kerbside: Array[PackedFloat32Array] = []
var _names: PackedStringArray = PackedStringArray()
# The same names in Chinese. A second array rather than a joined string:
# the plate draws them as two lines in two different typefaces, which is
# what a Hong Kong street sign is, and splitting one back apart per query
# would be work on the path `P2-2` budgets at 1 ms.
var _names_zh: PackedStringArray = PackedStringArray()
var _by_id: Dictionary[int, int] = {}
var _node_count: int = 0
var _restriction_count: int = 0
# Drawn half-width per station of each edge, from `city.json`, resolved once at
# build time so a query is an array index rather than a dictionary lookup on the
# hot path. Parallel to `_polylines[slot]` since `Q23`: the width varies along an
# edge that climbs onto a bridge. An edge the manifest did not name gets an empty
# entry, and `_build` warns rather than papering over it.
var _drawn_half: Array[PackedFloat32Array] = []
# Where each station's ribbon is CENTRED, left of the edge's own vertex order,
# parallel to `_drawn_half` (`P3-35h`). 🔴 The drawn road is
# `[offset - half, offset + half]` and not `+-half` about the centreline
# (`Q106`): `Q107` left this table unread because every level-0 value was 0.0,
# and that expired at `P3-33c` — 288 of Wan Chai's 734 level-0 ribbons are drawn
# more than 1 m off their centreline, up to 6.49 m. EMPTY for an edge the
# manifest did not name, and empty reads as zero.
var _drawn_offset: Array[PackedFloat32Array] = []
# Widest gap a car could get through, per station, from `city.json`. Parallel to
# `_polylines[slot]` for the same reason as `_drawn_half`, and holding
# `CityManifest.NOT_MEASURED` where the ribbon was held back for a junction cap.
# An edge the manifest did not name gets an empty entry and reads as unknown
# rather than as blocked.
var _clear: Array[PackedFloat32Array] = []
# Half the kerb-to-kerb corridor per station, EMPTY for an edge that publishes
# none (`Q129`): every off-grade edge, and every edge of a bundle with no region.
var _corridor_half: Array[PackedFloat32Array] = []
## `trim_m` and `stub` by edge id (`P3-3c`); empty on a bundle that carries none.
var _trims: Dictionary[int, Vector2] = {}
var _stubs: Dictionary[int, bool] = {}
## 1 where `_clear` holds at least one measured station, 0 where it holds none.
##
## Derived once rather than scanned per call. ⚠️ **The saving is smaller than it
## looks and the honest figure is this**: the `_levels[slot] == 0` arm
## short-circuits, so only the 60 off-grade edges ever reach the scan at all.
## What the array really buys is that `is_drivable` stays a constant-time
## predicate for every caller, including the sweeps that ask it per edge.
var _measured: PackedByteArray = PackedByteArray()
# One lane, from `city.json`. The bar `is_passable` reads `_clear` against, and
# not derivable here: `width_m` is `lanes x lane_width_m` hand-tuned upward.
var _lane_width_m: float = 0.0
# The car's own width, from `city.json`. The bar `fits_car` reads the *same*
# `_clear` against — 🔴 two bars over one measurement, never two measurements.
# `_lane_width_m` is what `P3-3`'s traffic is routed on and this is what the
# player is fenced at, and `Q19` ruled they may never be merged: at 1.80 m the
# router would send traffic down `e207`'s 1.95 m, and at 3.20 m the fence would
# close `e781`'s 3.50 m against a car that fits.
var _car_width_m: float = 0.0

# Cumulative **plan** length to each vertex of an edge. Turns `t` into a prefix
# lookup instead of a walk, and `t` is plan-parameterised because that is what
# `fares.py` divides by and so what `edge_t` means.
var _prefix: Array[PackedFloat32Array] = []

# The index, over drivable segments only: flat per-segment arrays plus a
# cell -> segment-indices dictionary. `etl/pipeline/terrain.py` solves the same
# problem with sorted flat arrays and a run-start table, which is faster to
# query and slower to build; here the graph is a tenth of the terrain's triangle
# count and the build happens once per scene, so the simpler structure wins.
var _seg_edge: PackedInt32Array = PackedInt32Array()
var _seg_step: PackedInt32Array = PackedInt32Array()
var _seg_a: PackedVector3Array = PackedVector3Array()
var _seg_b: PackedVector3Array = PackedVector3Array()
var _cells: Dictionary[int, PackedInt32Array] = {}
var _columns: int = 0
var _rows: int = 0
var _origin: Vector2 = Vector2.ZERO

# The project's fourth singleton, and deliberately not its fourth autoload —
# `ARCHITECTURE.md`'s autoload list says why (`P5-25`).
#
# Held weakly on purpose. A plain static reference would satisfy "one parse" by
# holding 6 MB resident for the life of the process and serving a stale graph
# across an ETL re-run inside the editor — the objection `fare_preview.gd` raised
# against caching at all. A weak reference gives one parse per scene, because the
# scene's own nodes keep it alive and dropping the scene drops it.
static var _shared: WeakRef = null

## Per region, its documents' edge ids to this graph's (`P5-9d`); empty for one region.
var _edge_maps: Dictionary = {}
var _offsets: Dictionary = {}
var _join_report: Dictionary = {}
## The region that owns each merged edge id (`Q183`); empty for one region, where
## every edge is `_frame`'s.
var _owners: Dictionary[int, String] = {}
var _frame: String = ""
## Built from a merge, where a duplicate edge id is an error rather than a warning.
var _merged: bool = false


## The graph every consumer in a scene shares. Empty if it could not be read;
## `GeneratedRoadGraph` has already pushed the reason and the command to fix it.
##
## Every resident region's graph, merged (`P5-9d`): one region builds as it always
## did, and two or more go through `RoadJoin` in `GeneratedRegions.resident()`
## order, the frame first. A tool run with `--region=` holds that region alone.
static func shared() -> RoadGraph:
	var live: RoadGraph = _shared.get_ref() if _shared != null else null
	if live == null:
		live = resident(GeneratedRegions.resident())
		_shared = weakref(live)
	return live


## `regions` as one graph in the first one's frame. One region is read exactly
## as `shared()` read it before `P5-9d`; an unmergeable pair pushes why and
## returns the frame alone, so a drive still has roads under it.
static func resident(regions: PackedStringArray) -> RoadGraph:
	var inputs: Dictionary = merged_inputs(regions)
	var live := RoadGraph.new()
	live._edge_maps = inputs["edge_maps"]
	live._offsets = inputs["offsets"]
	live._join_report = inputs["report"]
	live._owners = inputs["owners"]
	live._frame = regions[0] if not regions.is_empty() else ""
	live._merged = regions.size() > 1 and not inputs.has("error")
	live._build(inputs["document"], inputs["manifest"])
	return live


## What `resident` builds from, exposed so `verify_join.gd` can diff the merged
## document and tables against `pipeline/join.py`'s: `document`, `manifest` (the
## frame's, its three per-station tables re-keyed to merged ids), `edge_maps`
## (region to its ids' merged ids), `offsets` (region to its place in the frame),
## `owners` (merged id to the region that owns it) and `report`, plus `error`
## where a pair would not merge.
static func merged_inputs(regions: PackedStringArray) -> Dictionary:
	var frame: String = regions[0] if not regions.is_empty() else ""
	var manifest: CityManifest = CityManifest.shared(frame)
	var document: Dictionary = GeneratedRoadGraph.load_graph(
		manifest.road_graph_path if manifest != null else ""
	)
	var owners: Dictionary[int, String] = {}
	var inputs: Dictionary = {
		"document": document,
		"manifest": manifest,
		"edge_maps": {},
		"offsets": {frame: Vector3.ZERO},
		"owners": owners,
		"report": {},
	}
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
	var tables: CityManifest = _copy_tables(manifest)
	var merged: Dictionary = document
	for index: int in range(1, regions.size()):
		var region: String = regions[index]
		var other: CityManifest = CityManifest.shared(region)
		var graph: Dictionary = GeneratedRoadGraph.load_graph(
			other.road_graph_path if other != null else ""
		)
		if other == null or graph.is_empty():
			inputs["error"] = "region %s has no usable graph" % region
			break
		var delta: Vector3 = other.city_offset - manifest.city_offset
		var result: Dictionary = RoadJoin.merge(merged, graph, delta, regions.slice(0, index + 1))
		if result.has("error"):
			inputs["error"] = result["error"]
			break
		var of_a: Dictionary[int, int] = result["edge_of"][0]
		var of_b: Dictionary[int, int] = result["edge_of"][1]
		for earlier: String in maps:
			var map: Dictionary[int, int] = maps[earlier]
			for local: int in map:
				map[local] = of_a.get(map[local], map[local])
		maps[region] = of_b
		owned_ids[region] = _owned_ids(graph)
		inputs["offsets"][region] = delta
		# Owned rows only: `city.json` publishes no carriageway for a foreign copy.
		for owned: Dictionary in graph.get("edges", []):
			var local: int = int(owned["id"])
			var id: int = of_b[local]
			for pair: Array in [
				[tables.carriageway_half_width_m, other.carriageway_half_width_m],
				[tables.carriageway_offset_m, other.carriageway_offset_m],
				[tables.carriageway_clear_width_m, other.carriageway_clear_width_m],
				[
					tables.carriageway_corridor_half_width_m,
					other.carriageway_corridor_half_width_m,
				],
				[tables.carriageway_trim_m, other.carriageway_trim_m],
				[tables.carriageway_stub, other.carriageway_stub],
			]:
				if (pair[1] as Dictionary).has(local):
					(pair[0] as Dictionary)[id] = (pair[1] as Dictionary)[local]
		merged = result["graph"]
		# Per-fold counters are summed, as `join.py`'s `_SUMMED` are: a clean
		# last fold must not hide a disagreement in an earlier one.
		var report: Dictionary = result["report"]
		for key: String in RoadJoin.SUMMED:
			report[key] = int(report[key]) + int((inputs["report"] as Dictionary).get(key, 0))
		inputs["report"] = report
	if inputs.has("error"):
		push_error("Road graphs of %s did not merge: %s" % [", ".join(regions), inputs["error"]])
		return inputs
	inputs["document"] = merged
	inputs["manifest"] = tables
	inputs["edge_maps"] = maps
	for region: String in owned_ids:
		var map: Dictionary[int, int] = maps[region]
		for local: int in owned_ids[region]:
			owners[map[local]] = region
	return inputs


## The ids of the edges `document` owns, not its foreign copies.
static func _owned_ids(document: Dictionary) -> PackedInt32Array:
	var ids := PackedInt32Array()
	for edge: Dictionary in document.get("edges", []):
		ids.append(int(edge["id"]))
	return ids


## The merged id of `local_id` as `region`'s own documents name it — a fare's
## `nearest_edge`, a fence's `edge`, a `carriageway[]` row. Identity where the
## graph holds one region; -1 for an id that region never published.
func edge_id_in(region: String, local_id: int) -> int:
	if not _edge_maps.has(region):
		return local_id
	var map: Dictionary[int, int] = _edge_maps[region]
	return map.get(local_id, -1)


## The region that owns `edge_id` (`Q183`): the frame's for one region, and for
## an id no region published.
func region_of(edge_id: int) -> String:
	return _owners.get(edge_id, _frame)


## Every region this graph holds, the frame first.
func resident_regions() -> PackedStringArray:
	return (
		PackedStringArray(_offsets.keys())
		if not _offsets.is_empty()
		else PackedStringArray([_frame])
	)


## Where `region` stands in this graph's frame; zero for the frame and for a
## region this graph does not hold.
func region_offset(region: String) -> Vector3:
	return _offsets.get(region, Vector3.ZERO)


## `join.json`'s counters for the merge that built this graph; empty for one region.
func join_report() -> Dictionary:
	return _join_report


## The frame manifest with its per-station tables copied, so re-keying the
## neighbour's rows into them never writes through to a cached manifest.
static func _copy_tables(manifest: CityManifest) -> CityManifest:
	var copy := CityManifest.new()
	copy.city_id = manifest.city_id
	copy.region_id = manifest.region_id
	copy.directory = manifest.directory
	copy.city_offset = manifest.city_offset
	copy.lane_width_m = manifest.lane_width_m
	copy.car_width_m = manifest.car_width_m
	copy.carriageway_half_width_m = manifest.carriageway_half_width_m.duplicate()
	copy.carriageway_offset_m = manifest.carriageway_offset_m.duplicate()
	copy.carriageway_clear_width_m = manifest.carriageway_clear_width_m.duplicate()
	copy.carriageway_corridor_half_width_m = (
		manifest.carriageway_corridor_half_width_m.duplicate()
	)
	copy.carriageway_trim_m = manifest.carriageway_trim_m.duplicate()
	copy.carriageway_stub = manifest.carriageway_stub.duplicate()
	return copy


## Parse a document directly, for tools that hold their own copy.
static func from_document(document: Dictionary, manifest: CityManifest = null) -> RoadGraph:
	var graph := RoadGraph.new()
	graph._frame = manifest.region_id if manifest != null else ""
	graph._build(document, manifest)
	return graph


func edge_count() -> int:
	return _ids.size()


## Segments the index will search — drivable ones only.
func indexed_segment_count() -> int:
	return _seg_edge.size()


func is_empty() -> bool:
	return _ids.is_empty()


## Every edge id the document carried, off-grade included.
func edge_ids() -> PackedInt32Array:
	return _ids.duplicate()


## The edge's street name in `language` — "en" or "zh" — or "" for an edge
## the graph does not hold or a name the publisher left null (74 of Wan
## Chai's 797 edges). The same strings a `Hit` reports, for a caller that
## holds an edge id and no position: a fare stop's road (`P3-5a`).
func name_of(edge_id: int, language: String) -> String:
	if not _by_id.has(edge_id):
		return ""
	var slot: int = _by_id[edge_id]
	return _names_zh[slot] if language == "zh" else _names[slot]


## Grade-separation level of an edge, or 0 for an id that is not in the graph.
func level_of(edge_id: int) -> int:
	return _levels[_by_id[edge_id]] if _by_id.has(edge_id) else 0


## Centreline of an edge, off-grade included — `P3-3` routes traffic on these.
func polyline_of(edge_id: int) -> PackedVector3Array:
	# Duplicated, like `edge_ids`. Godot's packed arrays are handed out by
	# reference, so returning the member itself would let any caller rewrite the
	# geometry every other consumer in the scene is sharing.
	if not _by_id.has(edge_id):
		return PackedVector3Array()
	return _polylines[_by_id[edge_id]].duplicate()


## True where the bundle has measured a corridor a car could be handed. `Q13`, `P4-1`.
##
## 🔴 **At grade unconditionally, off-grade only where it was measured.** The
## level-0 arm is not belt-and-braces: an edge whose every station falls inside a
## junction trim publishes no corridor at all, and dropping a street out of the
## network for that would be a hole nothing else would report. Off-grade there is
## no such fallback, deliberately — that is the whole refusal, and it is `Q108`'s
## rather than a literal repeated here.
func is_drivable(edge_id: int) -> bool:
	return _by_id.has(edge_id) and _drivable(_by_id[edge_id])


## `is_drivable` keyed by slot, for the callers that already hold one.
##
## ⚠️ **Not a micro-optimisation — `_by_id` is not injective.** A document with
## two edges sharing an id maps both to the *last* slot (`_build` warns and
## carries on), so `is_drivable(_ids[slot])` asked at the first of them answers
## about the second. `_index` and the two sweeps hold the slot already; going
## out to the id and back is both slower and less true.
func _drivable(slot: int) -> bool:
	return _levels[slot] == 0 or _measured[slot] == 1


## True where the source signs the edge one-way.
func is_one_way(edge_id: int) -> bool:
	return _by_id.has(edge_id) and _one_way[_by_id[edge_id]] == 1


## True where the published street hierarchy calls the edge a main road — the
## minimap draws it apart. False for a minor road and for an unclassed one.
func is_main(edge_id: int) -> bool:
	return _by_id.has(edge_id) and _main[_by_id[edge_id]] == 1


## The node an edge's polyline starts at, in travel order; -1 for an unknown id.
func from_node_of(edge_id: int) -> int:
	return _from[_by_id[edge_id]] if _by_id.has(edge_id) else -1


## The node an edge's polyline ends at, in travel order; -1 for an unknown id.
func to_node_of(edge_id: int) -> int:
	return _to[_by_id[edge_id]] if _by_id.has(edge_id) else -1


## Plan length of an edge in metres, 64-bit; 0.0 for an unknown id.
##
## This is the number `tools/reachability.py` sums a route from, so it is the
## one a router must sum too. `_prefix` is float32 and answers `t`, never this.
func plan_length_of(edge_id: int) -> float:
	return _lengths[_by_id[edge_id]] if _by_id.has(edge_id) else 0.0


## True where the source bans driving `from_edge` through `via_node` onto `to_edge`.
##
## The movement is a directed triple, which is why a router's state is an edge
## and not a node: "no right turn from HENNESSY into CANAL" is unsayable at a
## node that both roads pass through.
func is_turn_banned(from_edge: int, via_node: int, to_edge: int) -> bool:
	return _banned.has(Vector3i(from_edge, via_node, to_edge))


## The point `t` of the way along an edge by plan length — `Hit.t`'s inverse,
## and what `fares.json`'s `edge_t` names. The edge's own vertex order, so the
## start for `t = 0` whichever way a car would drive it. `Vector3.ZERO` for an
## unknown id.
func point_at(edge_id: int, t: float) -> Vector3:
	if not _by_id.has(edge_id):
		return Vector3.ZERO
	var slot: int = _by_id[edge_id]
	var points: PackedVector3Array = _polylines[slot]
	var lengths: PackedFloat32Array = _prefix[slot]
	# The ends are answered by name. `dedupe` rules out a repeated vertex, not a
	# repeated PLAN position: `e219` and `e686` end on a vertical step, whose
	# zero plan length the walk below would stop short of.
	if t <= 0.0:
		return points[0]
	if t >= 1.0:
		return points[points.size() - 1]
	var target: float = t * lengths[lengths.size() - 1]
	var step: int = 0
	while step < lengths.size() - 2 and lengths[step + 1] < target:
		step += 1
	var span_m: float = lengths[step + 1] - lengths[step]
	var fraction: float = (target - lengths[step]) / span_m if span_m > 0.0 else 0.0
	return points[step].lerp(points[step + 1], clampf(fraction, 0.0, 1.0))


## Where each end's ribbon meets its junction cap, `(start, end)` in metres
## along the edge (`P3-3c`); zero where the bundle published none.
func trim_of(edge_id: int) -> Vector2:
	return _trims.get(edge_id, Vector2.ZERO)


## True on road inside a junction: both ends in one of `surface.py`'s clusters.
func is_stub(edge_id: int) -> bool:
	return _stubs.has(edge_id)


## The lanes one way of travel has: all of a one-way edge's, half a two-way
## edge's, each over `LANE_FLOOR`'s divisor and never under one.
func lanes_each_way(edge_id: int) -> int:
	if not _by_id.has(edge_id):
		return 1
	var count: int = lane_positions(edge_id)
	return count if _one_way[_by_id[edge_id]] == 1 else maxi(floori(count / 2.0), 1)


## How many lane widths the carriageway is divided into, both ways together:
## the published count, floored at `LANE_FLOOR` as `lane_offset` floors it.
func lane_positions(edge_id: int) -> int:
	if not _by_id.has(edge_id):
		return LANE_FLOOR
	return maxi(_lanes[_by_id[edge_id]], LANE_FLOOR)


## Lane `lane`'s centre (0 the nearside, counting out; fractional between two)
## `distance_m` along an edge by plan length from its START, for travel `along`
## its vertex order or against it — where a car driving it belongs (`P3-3c`),
## lane 0 by the same expression `Hit.lane_centre` is. `Vector3.ZERO` for an
## unknown id.
func lane_at(edge_id: int, distance_m: float, along: bool, lane: float = 0.0) -> Vector3:
	if not _by_id.has(edge_id):
		return Vector3.ZERO
	var slot: int = _by_id[edge_id]
	var points: PackedVector3Array = _polylines[slot]
	var lengths: PackedFloat32Array = _prefix[slot]
	var target: float = clampf(distance_m, 0.0, lengths[lengths.size() - 1])
	var step: int = 0
	while step < lengths.size() - 2 and lengths[step + 1] < target:
		step += 1
	var span_m: float = lengths[step + 1] - lengths[step]
	var fraction: float = (
		clampf((target - lengths[step]) / span_m, 0.0, 1.0) if span_m > 0.0 else 0.0
	)
	var point: Vector3 = points[step].lerp(points[step + 1], fraction)
	var edge_dir: Vector3 = points[step + 1] - points[step]
	edge_dir.y = 0.0
	edge_dir = edge_dir.normalized() if edge_dir.length_squared() > 0.0 else Vector3.FORWARD
	return _lane_centre(
		slot, step, fraction, point, edge_dir, edge_dir if along else -edge_dir, lane
	)


## Where `point` falls along an edge, in plan metres from its START: the foot of
## the perpendicular on the nearest segment (`P3-3f`, a parked car's place on
## the road it was published on). -1 for an unknown id.
func distance_along(edge_id: int, point: Vector3) -> float:
	if not _by_id.has(edge_id):
		return -1.0
	var slot: int = _by_id[edge_id]
	var points: PackedVector3Array = _polylines[slot]
	var lengths: PackedFloat32Array = _prefix[slot]
	var best: float = INF
	var found: float = 0.0
	var at := Vector2(point.x, point.z)
	for step: int in points.size() - 1:
		var a := Vector2(points[step].x, points[step].z)
		var b := Vector2(points[step + 1].x, points[step + 1].z)
		var span: Vector2 = b - a
		var fraction: float = (
			clampf((at - a).dot(span) / span.length_squared(), 0.0, 1.0)
			if span.length_squared() > 0.0
			else 0.0
		)
		var apart: float = at.distance_squared_to(a + span * fraction)
		if apart < best:
			best = apart
			found = lerpf(lengths[step], lengths[step + 1], fraction)
	return found


## The street width the graph publishes — not what is drawn.
##
## ⚠️ **No longer always authored** (`Q95`): on the edges two publishers span,
## this is a measured carriageway rather than `lanes x lane_width_m`, and
## `width_source` on the edge says which. What it is never is the ribbon —
## that is `drawn_half_width_of`.
func width_of(edge_id: int) -> float:
	return _widths[_by_id[edge_id]] if _by_id.has(edge_id) else 0.0


## Half-width of the carriageway as `P1-4` actually drew it, from `city.json`,
## at one station of the edge's polyline.
##
## ⚠️ **Per station, not per edge**, since `Q23`. `elevation_level` is an
## attribute of a whole edge but a road becomes a bridge partway along one, and
## on a bridge the ribbon is drawn at its authored width — so a level-0 edge
## climbing onto a ramp is 3.20 m at one end and 5.12 m at the other. Asking
## without a station is asking which of the two you meant.
##
## `station` is a vertex index into `polyline_of(edge_id)`, clamped. It has no
## default: the whole point of this signature is that "the drawn half-width of
## edge N" stopped being a question with one answer, and a default would make
## the ambiguous call legal and quietly return the start of the edge. Between
## two vertices `_fill` interpolates instead, off the fraction the query already
## resolved.
##
## Falls back to half the authored width where the manifest carried no entry, so
## a preview opened without a built city still draws something — `_build` has
## already warned that the lane centres will be short.
func drawn_half_width_of(edge_id: int, station: int) -> float:
	if not _by_id.has(edge_id):
		return 0.0
	return _half_at(_by_id[edge_id], station, 0.0)


## Where station `station` of this edge's ribbon is centred, left of the edge's
## own vertex order (`P3-35h`). Zero for an edge the manifest named no offset for.
func drawn_offset_of(edge_id: int, station: int) -> float:
	if not _by_id.has(edge_id):
		return 0.0
	return _offset_at(_by_id[edge_id], station, 0.0)


## Whether this edge's ribbon is its TERRITORY (`Q129`) — a share of a
## carriageway it may share with other centrelines — rather than the whole road.
## Such an edge publishes a corridor, and two things stop being true of it: the
## ribbon need not cover `width_m`, and the clearance may exceed the ribbon.
func has_corridor(edge_id: int) -> bool:
	return _by_id.has(edge_id) and not _corridor_half[_by_id[edge_id]].is_empty()


## Half the corridor `clear_width_of` was measured across: kerb to kerb where the
## bundle publishes one, and the drawn ribbon everywhere else.
func corridor_half_width_of(edge_id: int, station: int) -> float:
	if not has_corridor(edge_id):
		return drawn_half_width_of(edge_id, station)
	var halves: PackedFloat32Array = _corridor_half[_by_id[edge_id]]
	return halves[clampi(station, 0, halves.size() - 1)]


## True when **every** edge has a published carriageway width behind it.
##
## Every, not any: one entry of 797 would otherwise pass the gate while the
## other 796 silently took the authored-width fallback.
func has_carriageway_widths() -> bool:
	return _complete(_drawn_half)


## One lane, in metres, as the bundle published it — the bar `is_passable` uses.
##
## Zero where no manifest was read, which makes every edge with a measurement
## passable. That is the same fallback `_build` warns about for the widths: a
## preview opened without a built city should still show a graph, and the
## warning is what says the answers are not the shipped ones.
func lane_width_m() -> float:
	return _lane_width_m


## The car's own width, in metres — the bar `fits_car` uses (`P3-29`).
##
## Zero where the bundle published none, which leaves every edge unfenced. Same
## fallback and same reason as `lane_width_m` above: a preview opened without a
## built city should still show a graph, and a missing bar is not a bar of zero.
func car_width_m() -> float:
	return _car_width_m


## Widest gap a car could get through at one station, in metres (`Q51`).
##
## `station` is a vertex index into `polyline_of(edge_id)`, clamped, and it has
## no default for the same reason `drawn_half_width_of` has none: a wall stands
## somewhere along an edge rather than over the whole of it, so "the clearance of
## edge N" is not a question with one answer.
##
## ⚠️ **A segment between two stations is judged by the *smaller* of its ends,
## never by interpolating them.** The widening tapers smoothly and `_half_at`
## lerps across it; a clearance does not taper — a wall has an edge — and lerping
## would invent a gap halfway into it that a router would then drive at.
##
## Returns `CityManifest.NOT_MEASURED` where `surface.py` held the ribbon back
## for a junction cap and there was no cross-section to judge, and `0.0` for an
## edge that is not in the graph.
func clear_width_of(edge_id: int, station: int) -> float:
	if not _by_id.has(edge_id):
		return 0.0
	return _clear_station(_by_id[edge_id], station)


## The tightest measured station of an edge — the number the bar is read against.
##
## `INF` where the edge has no measured station at all, which is "nothing is
## known to stand here" rather than "this is clear": every station of a short
## edge can be swallowed by the junction caps at its two ends. `0.0` for an edge
## that is not in the graph, so an id nobody recognises is never routable.
func min_clear_width_of(edge_id: int) -> float:
	if not _by_id.has(edge_id):
		return 0.0
	var tightest: float = INF
	for width: float in _clear[_by_id[edge_id]]:
		if width != CityManifest.NOT_MEASURED:
			tightest = minf(tightest, width)
	return tightest


## True where every measured station of the edge keeps at least one lane clear.
##
## Not a statement about the level: an off-grade edge can be perfectly passable
## and still be one `Q13` will not hand a car. `is_routable` is the conjunction.
func is_passable(edge_id: int) -> bool:
	if not _by_id.has(edge_id):
		return false
	# A missing bar is not a bar of zero. `0.0 >= 0.0` would call a measured
	# 0.00 m corridor passable, which is the one answer that is certainly
	# wrong; with nothing to compare against the honest reading is that the
	# edge is unjudged, and `_build` has already warned that it is.
	if _lane_width_m <= 0.0:
		return true
	return min_clear_width_of(edge_id) >= _lane_width_m


## True where the slice lets a car onto this edge **and** a car fits down it.
##
## The predicate `P3-3` routes on. Deliberately separate from `nearest_edge`,
## which still answers on a blocked edge — see the class docstring.
func is_routable(edge_id: int) -> bool:
	return is_drivable(edge_id) and is_passable(edge_id)


## Every drivable edge a car cannot fit down, in document order.
func impassable_edge_ids() -> PackedInt32Array:
	var blocked := PackedInt32Array()
	for slot: int in _ids.size():
		var edge_id: int = _ids[slot]
		if is_drivable(edge_id) and not is_passable(edge_id):
			blocked.append(edge_id)
	return blocked


## True where every measured station keeps the **car's own width** clear (`Q19`).
##
## 🔴 **Beside `is_passable`, never inside it.** The two read the same `_clear`
## against different bars because they answer different questions: `is_passable`
## is `P3-3`'s routing gate at one lane, this is whether the player is stuck.
## Merging them breaks whichever way it is merged — at 1.80 m traffic is routed
## down `e207`'s 1.95 m, at 3.20 m the player is fenced out of `e781`'s 3.50 m.
##
## A missing bar is not a bar of zero, exactly as in `is_passable`: with nothing
## published to compare against, the honest reading is that no edge is fenced
## rather than that every one is.
##
## ⚠️ **Lateral only, and that is measured rather than left undone.** `Q19`
## prescribed a vertical term beside this one and `P3-29` withdrew it: the
## 0.18-0.30 m band it would read is the band `Q23`'s bumper floor exists to
## suppress, so it fences climbing ramps and still misses `e99` FLEMING ROAD,
## which keeps 4.50 m of genuinely clear channel and passes this bar honestly.
func fits_car(edge_id: int) -> bool:
	if not _by_id.has(edge_id):
		return false
	if _car_width_m <= 0.0:
		return true
	return min_clear_width_of(edge_id) >= _car_width_m


## Every drivable edge the player is fenced out of, in document order (`P3-29`).
##
## Mirrors `impassable_edge_ids` in shape and is deliberately a different set:
## the fence is what `pipeline/fence.py` stands a barrier at, where the blocked
## set is what the router avoids. ⚠️ The fence is a **subset** of the blocked
## set by construction — the car is narrower than a lane — so a build where it
## is not is a build where the two bars have crossed.
func fenced_edge_ids() -> PackedInt32Array:
	var fenced := PackedInt32Array()
	for slot: int in _ids.size():
		var edge_id: int = _ids[slot]
		if is_drivable(edge_id) and not fits_car(edge_id):
			fenced.append(edge_id)
	return fenced


## True when **every** edge has a clearance measurement behind it.
##
## Every, not any — and implemented that way, which `has_carriageway_widths`
## above was not when `P2-2` shipped it. One entry of 797 would otherwise pass
## the gate while the other 796 silently read as unknown, and unknown reads as
## passable.
func has_clearances() -> bool:
	return _complete(_clear)


func speed_limit_of(edge_id: int) -> int:
	return _speed_limits[_by_id[edge_id]] if _by_id.has(edge_id) else 0


## Whether a published no-stopping run (`kerbside`: a double or a single yellow
## line) covers any of `from_m`..`to_m` along `edge_id` on its nearside (`near`)
## or offside kerb. An edge the graph does not hold is all restricted.
func no_stopping(edge_id: int, near: bool, from_m: float, to_m: float) -> bool:
	if not _by_id.has(edge_id):
		return true
	var runs: PackedFloat32Array = _kerbside[_by_id[edge_id]]
	var side: float = 1.0 if near else -1.0
	for index: int in range(0, runs.size(), 3):
		if runs[index] == side and runs[index + 1] < to_m and runs[index + 2] > from_m:
			return true
	return false


# Carried so a consumer that only wants to report the graph's size does not have
# to hold the parsed document alive to count them.
func node_count() -> int:
	return _node_count


func turn_restriction_count() -> int:
	return _restriction_count


## Distance from the centreline to the centre of the nearside lane, for a given
## carriageway width.
##
## ⚠️ **The width must be the *drawn* carriageway, not `roadgraph.json`'s
## `width_m`.** The graph publishes the street — measured where two publishers
## span it and authored elsewhere (`Q95`) — while `P1-4` draws the ribbon at
## `max(width_m, floor_for(speed_limit_kph, elevation_level))`: a 10.24 m floor
## by default and 0.0 m on structure, so it is not always wider than the street
## it covers, and since `Q95` it can be exactly equal at grade.
## `etl/pipeline/config.py` keeps that factor on the surface
## style deliberately: "the graph is a description of the city, this is how wide
## and how kerbed to draw it. A change here never changes `roadgraph.json`."
##
## So the drawn width arrives through `city.json`'s `carriageway` table instead,
## measured by the stage that drew it. Using the authored width here would put
## the nearside lane 1.60 m off the centreline on `EXPO DRIVE` where the tarmac
## puts it at 2.56 m — a car 0.96 m from where it belongs, and that much nearer
## the seam.
##
## Hong Kong drives on the left, so the nearside lane hugs the left kerb at
## `width_m / 2` whichever way the edge is signed, and its centre sits half a
## lane in from there. Two-way and one-way reduce to the same expression: a
## two-way edge gives each direction `lanes / 2` lanes over `width_m / 2`, a
## one-way edge gives one direction `lanes` lanes over `width_m`, and the lane
## width comes out at `width_m / lanes` either way.
##
## The centreline is the one place on the network a wheel must not go — it is
## where opposed carriageway ribbons overlap and junction caps double up, so a
## suspension ray finds two coplanar triangles centimetres apart and hunts
## between them. `P0-5`'s car crept at 0.8 m/s on 3 of 4 wheels until it moved
## off it.
##
## `lane` counts out from the nearside (`P3-3c`'s traffic, a right turn from
## the offside): each lane further is one lane width nearer the far kerb.
static func lane_offset(width_m: float, lanes: int, lane: float = 0.0) -> float:
	var count: int = maxi(lanes, LANE_FLOOR)
	return maxf(width_m, 0.0) * (float(count - 1) - 2.0 * lane) / (2.0 * float(count))


## The kerb side of a travel direction — left, because Hong Kong drives on it.
##
## One line, and named anyway: it is the direction a lane centre, a stand and a
## spawn all get offset along, and every consumer that writes the cross product
## out has to get the operand order right to mean "left" rather than "right".
static func left_of(forward: Vector3) -> Vector3:
	return Vector3.UP.cross(forward).normalized()


## The drivable edge nearest `point` in plan, or a `Hit` with `edge_id == -1`.
##
## `heading` resolves which way a two-way edge runs for the asker; pass the car's
## forward vector. A zero heading takes the edge's own vertex order.
##
## `accept` narrows the answer to the edges it returns true for, called with an
## edge id: the nearest road *of a kind*, for a caller that must not be handed a
## blocked one (`DriveLevel`'s reset). Absent, every drivable edge answers, as
## the class docstring says it must for everything that only reads the road.
func nearest_edge(
	point: Vector3,
	heading: Vector3 = Vector3.ZERO,
	radius_m: float = NEAREST_REACH_M,
	accept: Callable = Callable()
) -> Hit:
	var best := Hit.new()
	if _seg_edge.is_empty():
		return best

	var best_index: int = -1
	var best_point: Vector3 = Vector3.ZERO
	# 🔴 **The second candidate is the fallback, and it is not a tie-break**
	# (`P4-1`). The answer wanted is the nearest road *on the level the query is
	# on*; `any_*` is only ever read when nothing came within `LEVEL_REACH_M` at
	# all, so a car in the air over a parapet still resolves to the street below
	# instead of blanking the HUD. Ranking the two together would be a 3D rank,
	# which `Hit.distance` refuses for its own stated reason.
	var any_index: int = -1
	var any_point: Vector3 = Vector3.ZERO
	var any_distance: float = INF
	var reach: int = maxi(1, int(ceil(maxf(radius_m, 0.0) / CELL_M)))
	var centre: Vector2i = _cell_of(point.x, point.z)
	# One verdict an edge: it has a segment in every cell it crosses.
	var filtered: bool = accept.is_valid()
	var verdicts: Dictionary[int, bool] = {}

	# Rings outward from the query cell, stopping as soon as a ring cannot beat
	# what is already found: everything beyond it is at least `ring - 1` cells
	# away in plan. Without this a query near the region edge scans every cell it
	# is allowed to, and the radius is a correctness bound rather than a budget.
	#
	# ⚠️ **The bound is tested against the ON-LEVEL best only**, which is what
	# keeps both answers exact. Breaking on the fallback could stop one ring
	# short of an on-level road slightly further out and hand back a deck
	# overhead; and where no on-level road exists at all this never breaks, so
	# the fallback is scanned to the full radius and is the true nearest.
	for ring: int in reach + 1:
		if best.distance <= float(ring - 1) * CELL_M:
			break
		for cell: Vector2i in _ring(centre, ring):
			var key: int = cell.x + cell.y * _columns
			if not _cells.has(key):
				continue
			for index: int in _cells[key]:
				if filtered:
					var slot: int = _seg_edge[index]
					if not verdicts.has(slot):
						verdicts[slot] = accept.call(_ids[slot])
					if not verdicts[slot]:
						continue
				var closest: Vector3 = _closest_on_segment(_seg_a[index], _seg_b[index], point)
				var span: float = plan_distance(closest, point)
				if span < any_distance:
					any_distance = span
					any_index = index
					any_point = closest
				if span < best.distance and absf(closest.y - point.y) <= LEVEL_REACH_M:
					best.distance = span
					best_index = index
					best_point = closest

	# ⚠️ **`> radius_m` as well as `< 0`, and the first form was a bug.** Falling
	# back only when *nothing* on-level was found misses the case where an
	# on-level road was found beyond the radius while a nearer off-level one sits
	# inside it: the query returned a miss with a road under it. Measured on the
	# shipped bundle at **233 of 17,400** probes.
	#
	# The fallback is exact here for the reason the note above gives: if the
	# on-level best is past `radius_m` it is past `reach * CELL_M` too, so the
	# ring early-out cannot have fired and `any_*` is a full-reach scan.
	if best_index < 0 or best.distance > radius_m:
		best.distance = any_distance
		best_index = any_index
		best_point = any_point
	if best_index < 0 or best.distance > radius_m:
		return Hit.new()
	_fill(best, best_index, best_point, heading)
	return best


func _build(document: Dictionary, manifest: CityManifest = null) -> void:
	var half_widths: Dictionary[int, PackedFloat32Array] = {}
	var clearances: Dictionary[int, PackedFloat32Array] = {}
	var corridors: Dictionary[int, PackedFloat32Array] = {}
	var offsets: Dictionary[int, PackedFloat32Array] = {}
	if manifest != null:
		half_widths = manifest.carriageway_half_width_m
		offsets = manifest.carriageway_offset_m
		clearances = manifest.carriageway_clear_width_m
		corridors = manifest.carriageway_corridor_half_width_m
		for id: int in manifest.carriageway_trim_m:
			var pair: PackedFloat32Array = manifest.carriageway_trim_m[id]
			if pair.size() == 2:
				_trims[id] = Vector2(pair[0], pair[1])
		_stubs = manifest.carriageway_stub.duplicate()
		_lane_width_m = manifest.lane_width_m
		# No second table: `fits_car` reads the same `clearances` against its own
		# bar, so there is nothing here that can fall out of step with the widths.
		_car_width_m = manifest.car_width_m
	var edges: Array = document.get("edges", [])
	if not edges.is_empty() and half_widths.is_empty():
		# Warned rather than tolerated. Without the table every lane centre is
		# short by a quarter of the widening — 0.96 m on a two-lane street — and
		# a car placed there sits that much closer to the ribbon seam. Silence
		# here would look exactly like a correct answer.
		push_warning(
			(
				(
					"No carriageway widths in %s; lane centres fall back to the authored "
					+ "street width and will sit short of the drawn lane. Rebuild the "
					+ "region and re-run tools/sync_generated.sh."
				)
				% CityManifest.path()
			)
		)
	if not edges.is_empty() and clearances.is_empty():
		# Louder than it looks. With no table every edge reads `INF` clear, so
		# `is_routable` is true everywhere, `impassable_edge_ids` is empty and
		# the overlay draws nothing — a graph that says the city is clear is
		# indistinguishable from one that has never been told otherwise.
		push_warning(
			(
				(
					"No carriageway clearances in %s; every edge will read as passable "
					+ "and traffic may be routed into a wall. Rebuild the region and "
					+ "re-run tools/sync_generated.sh."
				)
				% CityManifest.path()
			)
		)
	if edges.is_empty():
		return
	_node_count = (document.get("nodes", []) as Array).size()
	var rules: Array = document.get("turn_restrictions", [])
	_restriction_count = rules.size()
	var out_of_step: int = 0
	var clear_out_of_step: int = 0

	for edge: Dictionary in edges:
		var points: PackedVector3Array = PackedVector3Array()
		# The 64-bit sum runs over the raw doubles, in the same order
		# `pipeline.polyline.plan_lengths` takes them, BEFORE the `Vector3` cast
		# below rounds each coordinate to float32.
		var length_m: float = 0.0
		var previous: Array = []
		for raw: Array in edge.get("polyline", []):
			if not previous.is_empty():
				var dx: float = float(raw[0]) - float(previous[0])
				var dz: float = float(raw[2]) - float(previous[2])
				length_m += sqrt(dx * dx + dz * dz)
			previous = raw
			points.append(Vector3(raw[0], raw[1], raw[2]))
		# A one-point edge has no direction and no length; it would poison the
		# index with a zero-length segment that every query ties on.
		if points.size() < 2:
			continue

		var id: int = int(edge.get("id", -1))
		if _by_id.has(id):
			# `nearest_edge` is defined as an id, so a collision means one of the
			# two is unreachable through every accessor here. Under a merge it is
			# the renumbering broken, not a stale bundle, so it is an error (`P5-9d`).
			var message: String = "Road graph has two edges with id %d; the later one wins" % id
			if _merged:
				push_error(message)
			else:
				push_warning(message)
		_by_id[id] = _ids.size()
		_ids.append(id)
		_polylines.append(points)
		_one_way.append(1 if StringName(edge.get("direction", BOTH)) == FORWARD else 0)
		_main.append(1 if StringName(str(edge.get("street_class", ""))) == STREET_MAIN else 0)
		_levels.append(int(edge.get("elevation_level", 0)))
		_from.append(int(edge.get("from", -1)))
		_to.append(int(edge.get("to", -1)))
		_lengths.append(length_m)
		_widths.append(float(edge.get("width_m", 6.0)))
		_lanes.append(int(edge.get("lanes", 2)))
		_speed_limits.append(int(edge.get("speed_limit_kph", 50)))
		var runs := PackedFloat32Array()
		for run: Dictionary in edge.get("kerbside", []):
			runs.append(1.0 if str(run.get("side", "")) == "near" else -1.0)
			runs.append(float(run.get("from_m", 0.0)))
			runs.append(float(run.get("to_m", 0.0)))
		_kerbside.append(runs)
		# 74 of Wan Chai's 797 edges publish `{"en": null}` — the key is present
		# and the value is not a string. `str(null)` is the literal "<null>", so
		# taking it unchecked puts that in front of a player rather than an
		# empty name a caller can substitute for.
		var names: Dictionary = edge.get("road_name", {})
		var english: Variant = names.get("en")
		_names.append(english if english is String else "")
		var chinese: Variant = names.get("zh")
		_names_zh.append(chinese if chinese is String else "")

		var lengths := PackedFloat32Array()
		lengths.resize(points.size())
		lengths[0] = 0.0
		for step: int in points.size() - 1:
			lengths[step + 1] = lengths[step] + plan_distance(points[step], points[step + 1])
		_prefix.append(lengths)
		var halves: PackedFloat32Array = PackedFloat32Array()
		if half_widths.has(id):
			var published: PackedFloat32Array = half_widths[id]
			if published.size() != points.size() and not published.is_empty():
				out_of_step += 1
			halves = _matched(published, points.size())
		_drawn_half.append(halves)
		_drawn_offset.append(
			_matched(offsets[id], points.size()) if offsets.has(id) else PackedFloat32Array()
		)
		_corridor_half.append(
			_matched(corridors[id], points.size()) if corridors.has(id) else PackedFloat32Array()
		)

		# Read the same way and counted separately: the two tables come from the
		# same document but a short one means different things. A short width
		# array is a lane centre off the tarmac; a short clearance array is a
		# station a router would call clear because nobody measured it.
		var clear: PackedFloat32Array = PackedFloat32Array()
		if clearances.has(id):
			var measured: PackedFloat32Array = clearances[id]
			if measured.size() != points.size() and not measured.is_empty():
				clear_out_of_step += 1
			clear = _matched(measured, points.size())
		_clear.append(clear)
		var judged: bool = false
		for width: float in clear:
			if width != CityManifest.NOT_MEASURED:
				judged = true
				break
		_measured.append(1 if judged else 0)

	_warn_out_of_step(out_of_step, "carriageway width")
	_warn_out_of_step(clear_out_of_step, "clearance")

	# Keyed, not listed: a router asks "is THIS turn banned" once per arc it
	# builds, and 217 rules against ~1,000 arcs is a hash each, not a scan each.
	for rule: Dictionary in rules:
		var key := Vector3i(
			int(rule.get("from_edge", -1)),
			int(rule.get("via_node", -1)),
			int(rule.get("to_edge", -1))
		)
		_banned[key] = true

	_index()


## One message for a table that does not line up with the polylines it indexes.
##
## Once, not per edge: a stale manifest misses on every edge it has, and 797
## identical warnings bury the one line that says what to do. Shared by both
## tables so the two cannot end up phrased differently for the same fault.
func _warn_out_of_step(count: int, what: String) -> void:
	if count <= 0:
		return
	push_warning(
		(
			(
				"%d edges publish a %s array that does not match their polyline; "
				+ "city.json and roadgraph.json are out of step. Re-run "
				+ "tools/sync_generated.sh."
			)
			% [count, what]
		)
	)


## True when every edge has an entry in a per-station table.
##
## **Every**, not any. `has_carriageway_widths` was documented "every" and
## implemented "any" when `P2-2` shipped it: one entry of 797 passed the gate
## while the other 796 silently took a fallback. Shared so the two tables cannot
## drift back apart.
func _complete(table: Array[PackedFloat32Array]) -> bool:
	for slot: int in table.size():
		if table[slot].is_empty():
			return false
	return not _ids.is_empty()


## A published per-station array, resized to the polyline it belongs to.
##
## Matched rather than trusted to match. The ETL writes both tables from one
## array and `test_surface.py` pins that they agree — but a stale `city.json`
## beside a fresh `roadgraph.json` is the one pairing `sync_generated.sh` cannot
## make impossible, and a short array read past its end is a wrong answer rather
## than an error. The matched case takes the published array whole: a
## `PackedFloat32Array` is copy-on-write, so that is O(1) and the per-station
## loop is only paid by a bundle that is already wrong.
static func _matched(published: PackedFloat32Array, count: int) -> PackedFloat32Array:
	if published.size() == count:
		return published
	if published.is_empty():
		return PackedFloat32Array()
	var padded := PackedFloat32Array()
	padded.resize(count)
	for step: int in count:
		padded[step] = published[mini(step, published.size() - 1)]
	return padded


## Bucket every drivable segment by the plan cells its bounding box touches.
##
## 🔴 **Drivable, not level 0** since `P4-1`. The two were the same test until
## `Q108` published an off-grade corridor; keeping the literal here would have
## left `nearest_edge` blind on exactly the decks `is_drivable` had just opened,
## which is a HUD with no street name and a wrong-way monitor that never rings,
## on 23.3% of the carriageway.
func _index() -> void:
	var low := Vector2(INF, INF)
	var high := Vector2(-INF, -INF)
	for slot: int in _ids.size():
		if not _drivable(slot):
			continue
		for point: Vector3 in _polylines[slot]:
			low = Vector2(minf(low.x, point.x), minf(low.y, point.z))
			high = Vector2(maxf(high.x, point.x), maxf(high.y, point.z))
	if low.x > high.x:
		return

	_origin = low
	_columns = maxi(1, int((high.x - low.x) / CELL_M) + 1)
	_rows = maxi(1, int((high.y - low.y) / CELL_M) + 1)

	for slot: int in _ids.size():
		if not _drivable(slot):
			continue
		var points: PackedVector3Array = _polylines[slot]
		for step: int in points.size() - 1:
			var a: Vector3 = points[step]
			var b: Vector3 = points[step + 1]
			var index: int = _seg_edge.size()
			_seg_edge.append(slot)
			_seg_step.append(step)
			_seg_a.append(a)
			_seg_b.append(b)

			var from: Vector2i = _cell_of(minf(a.x, b.x), minf(a.z, b.z))
			var to: Vector2i = _cell_of(maxf(a.x, b.x), maxf(a.z, b.z))
			for row: int in range(from.y, to.y + 1):
				for column: int in range(from.x, to.x + 1):
					var key: int = column + row * _columns
					# Read, append, write back. A `PackedInt32Array` is
					# copy-on-write, so `_cells[key].append(...)` appends to a
					# temporary and drops it — an index that silently stays
					# empty and a `nearest_edge` that never hits anything.
					var bucket: PackedInt32Array = _cells.get(key, PackedInt32Array())
					bucket.append(index)
					_cells[key] = bucket


func _cell_of(x: float, z: float) -> Vector2i:
	return Vector2i(
		clampi(int(floor((x - _origin.x) / CELL_M)), 0, _columns - 1),
		clampi(int(floor((z - _origin.y) / CELL_M)), 0, _rows - 1),
	)


## Cells exactly `ring` steps from `centre` — the ring itself, not the disc.
func _ring(centre: Vector2i, ring: int) -> Array[Vector2i]:
	var cells: Array[Vector2i] = []
	if ring == 0:
		if centre.x >= 0 and centre.x < _columns and centre.y >= 0 and centre.y < _rows:
			cells.append(centre)
		return cells
	# The horizontal runs take the corners and the vertical runs stop short of
	# them, so every cell is emitted exactly once. The earlier form walked both
	# axes over the full span and filtered duplicates with `Array.has`, which is
	# a linear scan inside the loop that produces it.
	for offset: int in range(-ring, ring + 1):
		_append_cell(cells, centre.x + offset, centre.y - ring)
		_append_cell(cells, centre.x + offset, centre.y + ring)
	for offset: int in range(-ring + 1, ring):
		_append_cell(cells, centre.x - ring, centre.y + offset)
		_append_cell(cells, centre.x + ring, centre.y + offset)
	return cells


func _append_cell(cells: Array[Vector2i], column: int, row: int) -> void:
	if column >= 0 and column < _columns and row >= 0 and row < _rows:
		cells.append(Vector2i(column, row))


## Distance in plan — the x/z ground plane, ignoring height.
##
## Everything positional here is plan-measured: `edge_t` is defined that way by
## `fares.py`, and a car sits a ride height above the road it is being matched
## to, so a 3D distance would rank edges by suspension travel.
static func plan_distance(a: Vector3, b: Vector3) -> float:
	return Vector2(b.x - a.x, b.z - a.z).length()


## `plan_distance` squared, for a compare against a squared bar: no root. The
## bar must not be negative, or its square reverses the test.
static func plan_distance_sq(a: Vector3, b: Vector3) -> float:
	var x: float = b.x - a.x
	var z: float = b.z - a.z
	return x * x + z * z


static func _closest_on_segment(a: Vector3, b: Vector3, point: Vector3) -> Vector3:
	# Projected in plan, then the height is taken from the road rather than from
	# the query. The caller is a car sitting a ride height above the tarmac.
	var span := Vector2(b.x - a.x, b.z - a.z)
	var length_squared: float = span.length_squared()
	if length_squared <= 0.0:
		return a
	var along := Vector2(point.x - a.x, point.z - a.z)
	var t: float = clampf(along.dot(span) / length_squared, 0.0, 1.0)
	return a.lerp(b, t)


## Everything a `Hit` reports beyond which segment won.
##
## Takes the index of the winning segment rather than re-deriving it. Re-walking
## the polyline would not only repeat the search — it could pick a *different*
## segment on a tie or a self-touching edge, leaving `t` and `forward`
## describing somewhere other than `point`.
func _fill(hit: Hit, index: int, point: Vector3, heading: Vector3) -> void:
	var slot: int = _seg_edge[index]
	var step: int = _seg_step[index]
	var a: Vector3 = _seg_a[index]

	hit.edge_id = _ids[slot]
	hit.point = point
	hit.one_way = _one_way[slot] == 1
	hit.road_name_en = _names[slot]
	hit.road_name_zh = _names_zh[slot]

	var lengths: PackedFloat32Array = _prefix[slot]
	var total: float = lengths[lengths.size() - 1]
	# `point` is `_closest_on_segment`'s output, so it lies on `[a, b]` and this
	# one distance answers both `t` and the width fraction below. Projecting
	# again would be the third copy of a maths `_closest_on_segment` already did
	# and discarded, on the query path `P2-2` budgets at 1 ms.
	var offset_m: float = plan_distance(a, point)
	hit.t = clampf((lengths[step] + offset_m) / total, 0.0, 1.0) if total > 0.0 else 0.0

	var along: Vector3 = _seg_b[index] - a
	along.y = 0.0
	along = along.normalized() if along.length_squared() > 0.0 else Vector3.FORWARD
	# A two-way edge has no travel direction of its own, so it takes the asker's.
	# Facing the wrong way down a one-way street is a fact about the car and must
	# survive into the overlay rather than being quietly corrected here.
	# The edge's own direction, taken BEFORE the asker can turn `along` round:
	# the ribbon is drawn `offset` to its left whichever way the car faces it.
	var edge_dir: Vector3 = along
	var flat_heading := Vector3(heading.x, 0.0, heading.z)
	hit.along = true
	if not hit.one_way and flat_heading.length_squared() > 0.0 and along.dot(flat_heading) < 0.0:
		along = -along
		hit.along = false
	hit.forward = along

	# The width where the car actually is, not where the edge starts. On the
	# `WAN CHAI INTERCHANGE` approaches those differ by the whole 1.6x widening
	# over a single edge, and the lane centre moves 0.96 m with it.
	#
	# The segment's own plan length comes off the prefix table rather than being
	# measured: `step + 1` is always in bounds, since `_index` only ever emits
	# `step` up to `points.size() - 2`. Zero length cannot occur — `dedupe` and
	# the two-point guard in `_build` rule it out — but a division by it would
	# reach a spawn transform as a NaN rather than as an error.
	var span_m: float = lengths[step + 1] - lengths[step]
	var fraction: float = offset_m / span_m if span_m > 0.0 else 0.0
	hit.lane_centre = _lane_centre(slot, step, fraction, point, edge_dir, along)
	hit.clear_width_m = _clear_at(slot, step)


## The nearside lane's centre beside `point` on segment `step` of `slot`, for an
## edge running `edge_dir` and travel running `travel`. 🔴 **About the MIDDLE OF
## THE DRAWN ROAD, not the centreline** (`P3-35h`).
func _lane_centre(
	slot: int,
	step: int,
	fraction: float,
	point: Vector3,
	edge_dir: Vector3,
	travel: Vector3,
	lane: float = 0.0
) -> Vector3:
	var half: float = _half_at(slot, step, fraction)
	var offset: float = _offset_at(slot, step, fraction)
	var across: float = lane_offset(half * 2.0, _lanes[slot], lane)
	var bent: Vector3 = _bent_dir(slot, step, fraction, edge_dir, absf(offset) + absf(across))
	var sign: float = 1.0 if travel.dot(edge_dir) >= 0.0 else -1.0
	return point + left_of(bent) * (offset + sign * across)


## `edge_dir` turned toward the bisector of an interior vertex within `reach_m`
## of it, all the way at the vertex: the lane rounds the corner on a radius of
## its own offset. Off a segment's perpendicular alone, a lane offset `o` jumps
## `o·√2` across a right-angle vertex — 4.64 m in a 0.05 m step on edge 904,
## which put a minibus through a parked car (2026-11-04). A vertex's reach is
## held to half the shorter segment beside it, so two vertices' bends never meet
## and both sides of one agree. Unchanged past it, and at the edge's own ends,
## where the turn curves take over.
func _bent_dir(slot: int, step: int, fraction: float, edge_dir: Vector3, reach_m: float) -> Vector3:
	if reach_m <= 0.0:
		return edge_dir
	var points: PackedVector3Array = _polylines[slot]
	var lengths: PackedFloat32Array = _prefix[slot]
	var span_m: float = lengths[step + 1] - lengths[step]
	var into_m: float = fraction * span_m
	if step > 0:
		var reach: float = minf(reach_m, minf(span_m, lengths[step] - lengths[step - 1]) * 0.5)
		if into_m < reach:
			return _toward_bisector(edge_dir, points[step] - points[step - 1], 1.0 - into_m / reach)
	if step + 2 < points.size():
		var reach: float = minf(reach_m, minf(span_m, lengths[step + 2] - lengths[step + 1]) * 0.5)
		if span_m - into_m < reach:
			return _toward_bisector(
				edge_dir, points[step + 2] - points[step + 1], 1.0 - (span_m - into_m) / reach
			)
	return edge_dir


## `edge_dir` turned `weight` of the way to the bisector of it and `neighbour`.
static func _toward_bisector(edge_dir: Vector3, neighbour: Vector3, weight: float) -> Vector3:
	neighbour.y = 0.0
	if neighbour.length_squared() <= 0.0:
		return edge_dir
	var bisector: Vector3 = edge_dir + neighbour.normalized()
	if bisector.length_squared() <= 1e-6:
		return edge_dir
	return edge_dir.lerp(bisector.normalized(), weight).normalized()


## Drawn half-width `fraction` of the way from station `step` to the next.
##
## Interpolated rather than snapped to the nearer station. `surface.py` tapers
## the width over ~15 m while `roads.py` resamples a lifted edge at 10 m, so a
## whole taper can live inside two stations — snapping would put a 1.9 m step in
## the lane centre exactly where the ribbon under it changes smoothly.
func _half_at(slot: int, step: int, fraction: float) -> float:
	var halves: PackedFloat32Array = _drawn_half[slot]
	if halves.is_empty():
		return _widths[slot] * 0.5
	var here: int = clampi(step, 0, halves.size() - 1)
	var next: int = mini(here + 1, halves.size() - 1)
	return lerpf(halves[here], halves[next], fraction)


## Where the drawn ribbon is centred, left of the edge's own vertex order,
## `fraction` of the way from station `step` to the next. Interpolated for
## `_half_at`'s reason, and zero where the manifest named no offset.
func _offset_at(slot: int, step: int, fraction: float) -> float:
	var offsets: PackedFloat32Array = _drawn_offset[slot]
	if offsets.is_empty():
		return 0.0
	var here: int = clampi(step, 0, offsets.size() - 1)
	var next: int = mini(here + 1, offsets.size() - 1)
	return lerpf(offsets[here], offsets[next], fraction)


## Clear width over the segment running from station `step` to the next.
##
## `_half_at`'s deliberate opposite, and that is why it is a second function
## rather than a flag on the first: the widening tapers, so a drawn half-width
## interpolates; a clearance does not taper — a wall has an edge — so a segment
## is worth the **smaller** of the two stations bounding it. That is
## `clear_width_of`'s rule, and this is where it gets applied to a segment
## rather than to a station.
##
## ⚠️ **An unmeasured end is skipped, not minimised.** `NOT_MEASURED` is -1.0 and
## so sorts below every real clearance; `minf` would read "nothing was judged
## here" off every segment with one end under a junction cap — **562 of Wan
## Chai's 2959**, the start line's own included. `min_clear_width_of` skips them
## for the same reason, and only both ends unmeasured is unjudged (45 more).
func _clear_at(slot: int, step: int) -> float:
	var here: float = _clear_station(slot, step)
	var next: float = _clear_station(slot, step + 1)
	if here == CityManifest.NOT_MEASURED:
		return next
	if next == CityManifest.NOT_MEASURED:
		return here
	return minf(here, next)


# One station's clear width, by slot. `clear_width_of` is this plus the id
# lookup and `_clear_at` calls it twice, which is the split `_half_at` and
# `drawn_half_width_of` already use — and it keeps the hash off `_fill`.
func _clear_station(slot: int, station: int) -> float:
	var widths: PackedFloat32Array = _clear[slot]
	if widths.is_empty():
		return CityManifest.NOT_MEASURED
	return widths[clampi(station, 0, widths.size() - 1)]
