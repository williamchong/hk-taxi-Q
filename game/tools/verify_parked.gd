## Checks the parked roster against its contract, headless (`P3-73`, `Q161`).
##
##     godot --headless --path game --script res://tools/verify_parked.gd
##
## Three things, each of which renders as a perfectly plausible street when
## wrong: the LIBRARY — every kind one `vehicle_body` surface on
## `vehicle_body.tres`, coloured, collider-free, on the ground, nose north —
## the JOIN between the library and the region's `parked_placements.json`
## (`GeneratedPlacements.check_join`, both ways, as the signs and lamps are
## graded), and the ROSTER's arithmetic: the clock, the windows from both
## sides, the chance drawn the same twice and differently on the next roll.
##
## ⚠️ **Absence is a pass.** A city with no `parked:` block ships no document
## and the manifest names none; `verify_city.gd` is what holds a NAMED document
## to the file, so a manifest naming it with the file gone fails there.
##
## 🔴 **What this tool CANNOT see is the hour a vehicle stands at in the
## game.** The windows are graded here; which hour the rig reads is
## `DayClock`'s, and the evidence that a van is gone at night is a frame at
## `--time-of-day=0.9` beside one by day.
extends "res://tools/verify_tool.gd"

const CityManifestScript = preload("res://scripts/city/city_manifest.gd")
const GeneratedPlacements = preload("res://scripts/city/generated_placements.gd")
const MeshContract = preload("res://tools/mesh_contract.gd")
const MeshMeasure = preload("res://scripts/city/mesh_measure.gd")
const ParkedLayerScript = preload("res://scripts/city/parked_layer.gd")
const ParkedRoster = preload("res://scripts/city/parked_roster.gd")

## The material every kind must import to, `generated_scene_import.gd`'s
## merge of the `vehicle_*` parts `tools/make_parked.py` writes.
const BODY_MATERIAL: String = "res://tuning/vehicle_body.tres"
## The budget per kind (`ART_DESIGN.md`'s 800–2,000, the upper bar).
const TRIANGLE_BUDGET: int = 2000
## A kind's underside may sit this far off the ground, in metres.
const GROUND_SLACK_M: float = 0.02
## `vehicle_body.gdshader`'s `MARKER_LIVERY`, read off a vertex's `UV.y`. Must
## match it, `MARKER_LIVERY` in `tools/make_vehicle.py` and the importer's
## `vehicle_livery` row.
const LIVERY_MARKER: float = 4.0
## Its `MARKER_CABIN` and `MARKER_CABIN_DIM`, likewise, by the kinds that wear them.
const CABIN_MARKER: float = 5.0
const CABIN_DIM_MARKER: float = 6.0
const LIT_CABINS: Dictionary[String, float] = {
	"minibus": CABIN_DIM_MARKER, "bus": CABIN_MARKER, "tram": CABIN_MARKER
}

## The kinds `tools/make_parked.py` presses a relief into (`joints_m`,
## `crease_y_m`, `box_ribs_m`), and the markers the import door hands one on
## for: paint, trim, livery. `RELIEF_SPAN` is the door's and the shader's.
const PRESSED: Array[String] = ["car_a", "car_b", "minibus", "bus", "van", "lorry"]
const RELIEF_MARKERS: Array[float] = [0.0, 3.0, 4.0]
const RELIEF_SPAN: float = 256.0
## The kinds whose wheels do not roll (`Q279`): skirted to the sill.
const UNROLLED: Array[String] = ["tram"]

var _problems: PackedStringArray = []


func _init() -> void:
	var manifest: CityManifest = CityManifestScript.load_manifest()
	if manifest == null:
		quit(1)
		return
	_check_roster()
	_check_profile()
	if manifest.parked_placements_path.is_empty():
		print("  skip  no parked roster shipped for this region")
	else:
		var document: Dictionary = GeneratedPlacements.load_placements(
			manifest.parked_placements_path, "parked vehicles"
		)
		if document.is_empty():
			_problems.append("%s did not load" % manifest.parked_placements_path)
		else:
			var library: Dictionary[String, Mesh] = _check_library(
				String(document.get("library", ""))
			)
			if not library.is_empty():
				_check_join(document, library)
				_check_liveries(library)
				_check_cabins(library)
				_check_relief(library)
				_check_wheels(library)
			_check_entries(document)
	_report(_problems, "verify_parked")


func _holds(held: bool, what: String) -> void:
	if not held:
		_problems.append(what)


## The library as imported: one merged `vehicle_body` surface a kind.
func _check_library(path: String) -> Dictionary[String, Mesh]:
	var library: Dictionary[String, Mesh] = {}
	var packed := load(path) as PackedScene
	if packed == null:
		_problems.append("library %s did not load as a scene" % path)
		return library
	var scene_root: Node3D = packed.instantiate()
	library = MeshContract.library_meshes(scene_root, 1, _problems)
	for mesh_name: String in library:
		var mesh := library[mesh_name] as ArrayMesh
		var where: String = "'%s'" % mesh_name
		_problems.append_array(MeshContract.check_surface(mesh, 0, where, true))
		_problems.append_array(MeshContract.check_shader_material(mesh, 0, where, BODY_MATERIAL))
		var triangles: int = MeshMeasure.mesh_triangles(mesh)
		_holds(
			triangles <= TRIANGLE_BUDGET,
			"%s is %d triangles, over the %d budget" % [where, triangles, TRIANGLE_BUDGET]
		)
		var box: AABB = mesh.get_aabb()
		_holds(
			absf(box.position.y) <= GROUND_SLACK_M,
			(
				"%s stands %.3f m off the ground; the library's ground is y = 0"
				% [where, box.position.y]
			)
		)
		_holds(
			box.position.z < 0.0 and box.end.z > 0.0 and box.position.x < 0.0 and box.end.x > 0.0,
			"%s is not centred on its origin in plan" % where
		)
	_problems.append_array(
		MeshContract.check_no_collision(
			scene_root,
			"the parked library",
			"tools/make_parked.py — the layer stands its own boxes"
		)
	)
	scene_root.free()
	return library


## The join, one way: every entry names a library mesh and decodes. ⚠️ **Not
## `GeneratedPlacements.check_join`**, which also fails a library mesh stood
## nowhere — right for a generated library, whose every mesh was drawn for a
## stand, and wrong for an AUTHORED roster: a region with no taxi stand
## stands no taxi, and that is the data, not a defect. The unstood kinds are
## printed so a reader can see the selection rather than take it.
func _check_join(document: Dictionary, library: Dictionary[String, Mesh]) -> void:
	var joined: Dictionary = GeneratedPlacements.group(document, library)
	_holds(
		int(joined["no_mesh"]) == 0,
		"%d placements name a mesh the library does not carry" % int(joined["no_mesh"])
	)
	_holds(
		int(joined["no_transform"]) == 0,
		"%d placements carry no usable transform" % int(joined["no_transform"])
	)
	var unstood: PackedStringArray = joined["unstood"]
	if not unstood.is_empty():
		print("  info  library kinds stood nowhere in this region: %s" % ", ".join(unstood))


## Every `liveries` key names a library kind that carries livery panels
## (`Q167`): a palette on a kind with none would repaint nothing, silently.
func _check_liveries(library: Dictionary[String, Mesh]) -> void:
	var profile := load(ParkedProfile.PATH) as ParkedProfile
	if profile == null:
		return
	for kind: String in profile.liveries:
		if not library.has(kind):
			_problems.append("liveries names '%s', which the library does not carry" % kind)
			continue
		_holds(not profile.liveries[kind].is_empty(), "liveries '%s' is an empty palette" % kind)
		var arrays: Array = library[kind].surface_get_arrays(0)
		var marked: int = 0
		for uv: Vector2 in arrays[Mesh.ARRAY_TEX_UV] as PackedVector2Array:
			if is_equal_approx(floorf(uv.y), LIVERY_MARKER):
				marked += 1
		_holds(marked > 0, "liveries '%s' has a palette but the mesh has no livery panel" % kind)
	print("  info  liveried kinds: %s" % ", ".join(PackedStringArray(profile.liveries.keys())))


## The public transport's glass came through the import as lit cabin, and no
## other kind's did: a lost marker is a dark window at night and no error.
func _check_cabins(library: Dictionary[String, Mesh]) -> void:
	for kind: String in library:
		var arrays: Array = library[kind].surface_get_arrays(0)
		var marked: Dictionary[float, bool] = {}
		for uv: Vector2 in arrays[Mesh.ARRAY_TEX_UV] as PackedVector2Array:
			var marker: float = floorf(uv.y)
			if is_equal_approx(marker, CABIN_MARKER) or is_equal_approx(marker, CABIN_DIM_MARKER):
				marked[marker] = true
		var wanted: Array[float] = []
		if LIT_CABINS.has(kind):
			wanted.append(LIT_CABINS[kind])
		_holds(
			marked.keys() == wanted,
			"'%s' carries cabin markers %s, and should carry %s" % [kind, marked.keys(), wanted]
		)


## The pressed relief came through the import door as `UV.y`'s fraction, a
## whole code over `RELIEF_SPAN`, on painted vertices of the pressed kinds and
## on nothing else: a door that drops it ships every side flat and no error,
## and a fraction on glass or a lens would be read as a marker's by nothing.
func _check_relief(library: Dictionary[String, Mesh]) -> void:
	var pressed: PackedStringArray = []
	for kind: String in library:
		var arrays: Array = library[kind].surface_get_arrays(0)
		var codes: Dictionary[int, bool] = {}
		var stray: int = 0
		for uv: Vector2 in arrays[Mesh.ARRAY_TEX_UV] as PackedVector2Array:
			var code: float = (uv.y - floorf(uv.y)) * RELIEF_SPAN
			if is_zero_approx(code):
				continue
			if not is_equal_approx(code, roundf(code)) or not RELIEF_MARKERS.has(floorf(uv.y)):
				stray += 1
			codes[roundi(code)] = true
		_holds(
			stray == 0, "'%s': %d vertices carry a relief that is no code on paint" % [kind, stray]
		)
		_holds(
			codes.size() == (1 if PRESSED.has(kind) else 0),
			(
				"'%s' carries relief codes %s; a pressed kind carries one, and they are %s"
				% [kind, codes.keys(), PRESSED]
			)
		)
		if not codes.is_empty():
			pressed.append("%s %d" % [kind, codes.keys()[0]])
	print("  info  pressed kinds: %s" % ", ".join(pressed))


## Every kind but the tram rolls (`Q279`): the import door found its axles, so
## `VehicleBodyBatch.wheel_radius_m` reads a wheel the roster's size — a door
## that drops `CUSTOM0` or the wheel slots reads 0, and the traffic's wheels
## stand still with no error. The tram's trucks are skirted and do not roll.
func _check_wheels(library: Dictionary[String, Mesh]) -> void:
	var rolled: PackedStringArray = []
	for kind: String in library:
		var radius: float = VehicleBodyBatch.wheel_radius_m(library[kind])
		_holds(
			(radius > 0.0) == (kind not in UNROLLED),
			"'%s' rolls wheels of %.2f m; every kind but %s rolls one" % [kind, radius, UNROLLED]
		)
		if radius > 0.0:
			rolled.append("%s %.2f" % [kind, radius])
	print("  info  rolling wheels: %s" % ", ".join(rolled))


## Every entry's `hours` is a window or null and its `chance` a share.
func _check_entries(document: Dictionary) -> void:
	var kinds: Dictionary[String, int] = {}
	var sources: Dictionary[String, int] = {}
	var bad_hours: int = 0
	var bad_chance: int = 0
	for entry: Dictionary in document.get("placements", []) as Array:
		var hours: Variant = entry.get("hours")
		if hours != null and not (hours is Array and (hours as Array).size() == 2):
			bad_hours += 1
		var chance: float = float(entry.get("chance", 1.0))
		if chance <= 0.0 or chance > 1.0:
			bad_chance += 1
		var kind: String = String(entry.get("kind", ""))
		kinds[kind] = kinds.get(kind, 0) + 1
		var source: String = String(entry.get("source", ""))
		sources[source] = sources.get(source, 0) + 1
	_holds(bad_hours == 0, "%d placements carry hours that are not [from_h, to_h]" % bad_hours)
	_holds(bad_chance == 0, "%d placements carry a chance outside (0, 1]" % bad_chance)
	print("  info  parked kinds: %s" % JSON.stringify(kinds))
	var profile := load(ParkedProfile.PATH) as ParkedProfile
	if profile != null:
		var lit: int = 0
		for source: String in profile.hazard_sources:
			lit += sources.get(source, 0)
		# Both regions stand some; none would be a source renamed under the table.
		_holds(
			lit > 0, "no placement stands on its hazards (%s)" % ", ".join(profile.hazard_sources)
		)
		print(
			(
				"  info  hazards on: %d of %d placements (%s; sources %s)"
				% [
					lit,
					sources.values().reduce(func(a: int, b: int) -> int: return a + b, 0),
					", ".join(profile.hazard_sources),
					JSON.stringify(sources)
				]
			)
		)


## The table and its bars, through `ParkedLayer`'s own refusal.
func _check_profile() -> void:
	var profile := load(ParkedProfile.PATH) as ParkedProfile
	_holds(profile != null, "%s did not load" % ParkedProfile.PATH)
	if profile == null:
		return
	_holds(ParkedLayerScript._usable(profile), "%s is refused by ParkedLayer" % ParkedProfile.PATH)
	var folded: ParkedProfile = profile.duplicate()
	folded.clock_end_h = folded.clock_start_h
	_holds(not ParkedLayerScript._usable(folded), "mutation caught: an empty day is refused")
	var sizeless: ParkedProfile = profile.duplicate()
	sizeless.cell_m = 0.0
	_holds(not ParkedLayerScript._usable(sizeless), "mutation caught: a zero cell is refused")


## The roster's arithmetic, from both sides of every bar.
func _check_roster() -> void:
	_holds(
		is_equal_approx(ParkedRoster.hour_of(0.0, 12.0, 24.0), 12.0),
		"the clock starts at clock_start_h"
	)
	_holds(is_equal_approx(ParkedRoster.hour_of(0.5, 12.0, 24.0), 18.0), "and runs linearly")
	_holds(
		is_equal_approx(ParkedRoster.hour_of(1.0, 12.0, 24.0), 0.0), "midnight reads as 0, wrapping"
	)
	_holds(
		is_equal_approx(ParkedRoster.hour_of(1.0, 18.0, 30.0), 6.0), "a day past midnight wraps too"
	)
	_holds(
		is_equal_approx(ParkedRoster.hour_of(1.5, 7.0, 21.0), 4.0),
		"a looping day's 1.5 on a 07:00–21:00 clock is 04:00"
	)
	_holds(ParkedRoster.in_window(13.0, []), "no window is always")
	_holds(ParkedRoster.in_window(8.0, [8, 19]), "a window includes its start")
	_holds(not ParkedRoster.in_window(19.0, [8, 19]), "and excludes its end")
	_holds(ParkedRoster.in_window(18.99, [8, 19]), "a tick short of the end is in")
	_holds(not ParkedRoster.in_window(7.99, [8, 19]), "a tick short of the start is out")
	_holds(ParkedRoster.in_window(23.0, [19, 7]), "a window past midnight holds the evening")
	_holds(ParkedRoster.in_window(3.0, [19, 7]), "and the small hours")
	_holds(not ParkedRoster.in_window(12.0, [19, 7]), "and not the day")
	_holds(ParkedRoster.in_window(0.0, [19, 7]), "midnight itself is in a night window")
	_holds(ParkedRoster.present(3, [], 1.0, 12.0, 0), "a chance of 1 always stands")
	_holds(not ParkedRoster.present(3, [19, 7], 1.0, 12.0, 0), "but not outside its window")
	_holds(
		ParkedRoster.draw(5, 2) == ParkedRoster.draw(5, 2), "the same roll draws the same number"
	)
	var differs: bool = false
	for roll: int in 8:
		if ParkedRoster.draw(5, roll) != ParkedRoster.draw(5, roll + 1):
			differs = true
	_holds(differs, "and the next roll draws another")
	_holds(
		(
			ParkedRoster.key_of(Vector3(12.34, 5.0, 7.0))
			== ParkedRoster.key_of(Vector3(12.31, 5.0, 7.0))
		),
		"a placement is keyed on where it stands, to 0.1 m"
	)
	_holds(
		(
			ParkedRoster.key_of(Vector3(12.3, 5.0, 7.0))
			!= ParkedRoster.key_of(Vector3(12.5, 5.0, 7.0))
		),
		"and its neighbour on another key"
	)
	var stood: int = 0
	for index: int in 1000:
		if ParkedRoster.present(index, [], 0.35, 12.0, 0):
			stood += 1
	_holds(
		stood > 250 and stood < 450,
		"a chance of 0.35 stands about a third of 1,000 placements, not %d" % stood
	)
	_holds(
		ParkedRoster.livery(5, PackedColorArray()).a == 0.0,
		"an empty palette wears the authored colour"
	)
	var two := PackedColorArray([Color(1.0, 0.0, 0.0, 0.0), Color(0.0, 0.0, 1.0, 0.0)])
	_holds(ParkedRoster.livery(5, two).a == 1.0, "a drawn livery is applied")
	var hazards := PackedStringArray(["layby"])
	var worn: Color = ParkedRoster.livery(5, two)
	_holds(
		(
			ParkedLayerScript.datum_of(worn, "layby", hazards)
			== Color(worn.r, worn.g, worn.b, 1.0 + ParkedLayerScript.HAZARD_BITS)
		),
		"a stopping car keeps its livery and lights both indicators (a = 1 + the hazards' bits)"
	)
	# The literal, not the constant: 2 running, 8 and 16 the indicators (`Q325`).
	_holds(
		ParkedLayerScript.HAZARD_BITS == 26.0,
		"a stopping car runs its head lamps and tails with both indicators (2 + 8 + 16)"
	)
	_holds(
		(
			ParkedLayerScript.datum_of(ParkedRoster.NO_LIVERY, "layby", hazards).a
			== ParkedLayerScript.HAZARD_BITS
		),
		"and a kind with no palette lights them over its authored colour"
	)
	_holds(
		ParkedLayerScript.datum_of(worn, "bay", hazards) == worn, "a parked car stays switched off"
	)
	_holds(
		ParkedRoster.livery(5, two) == ParkedRoster.livery(5, two),
		"a placement wears the same colour every time"
	)
	var reds: int = 0
	for index: int in 1000:
		if ParkedRoster.livery(index, two).r > 0.5:
			reds += 1
	_holds(
		reds > 400 and reds < 600,
		"two colours share 1,000 placements about evenly, not %d to %d" % [reds, 1000 - reds]
	)
	_holds(
		ParkedRoster.cell_of(Vector3(301.0, 0.0, -1.0), 300.0) == Vector2i(1, -1),
		"a point goes to the cell its plan origin is in"
	)
	# `Q214`: hidden is measured to the cell's nearest edge. An eye 420 m from
	# the centre of cell (0, 0) — past 415 m — is 270 m from its edge, in view.
	var cell := Vector2i(0, 0)
	_holds(
		is_equal_approx(ParkedRoster.cell_distance(Vector3(570.0, 0.0, 150.0), cell, 300.0), 270.0),
		"a cell is as far as its nearest edge, not its centre (420 m off)"
	)
	_holds(
		ParkedRoster.cell_distance(Vector3(570.0, 0.0, 150.0), cell, 300.0) <= 415.0,
		"so a cell whose centre is past the range but whose edge is not stays in view"
	)
	_holds(
		ParkedRoster.cell_distance(Vector3(716.0, 0.0, 150.0), cell, 300.0) > 415.0,
		"and one past the range from its nearest edge is hidden"
	)
	_holds(
		is_equal_approx(
			ParkedRoster.cell_distance(Vector3(600.0, 50.0, 700.0), cell, 300.0), 500.0
		),
		"a corner's distance runs in plan to the corner (300, 400 off)"
	)
	_holds(
		ParkedRoster.cell_distance(Vector3(10.0, 0.0, 10.0), cell, 300.0) == 0.0,
		"an eye inside the cell is 0 from it"
	)
