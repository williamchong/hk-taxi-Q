## Where the ETL's one-mesh layers live, and how to load them (`P5-1`).
##
## One table for the `.glb` layers that ship as a single mesh — or a
## library of props — per region, replacing a file each. Every one of those files carried the same three
## functions and the same reason for existing: two things want a layer for
## different purposes — the preview draws it, its verify tool checks it — and a
## path that only one of them learns about fails silently in the other. That
## reason is unchanged; what changed is that nine copies of it had drifted only
## in their comments, and a tenth layer would have been a tenth copy.
##
## Dev-only. `city.json` is what a shipped build reads and `CityManifest`
## (`P1-7`) resolves each path from it; this table is what the preview scene and
## the verify tools use, and `verify_city.gd` asserts the two agree per layer.
##
## ⚠️ **Optional is a property of the LAYER, not of the file being there.** Every
## row here is optional: a city whose estate publishes no tramway, marking
## symbols, box polygons, transverse markings, railing layer,
## utility point layer or shape-faced signs ships none, `city.json` names `null`
## rather than a path, and absence is a state to report rather than a failure to
## warn about. Each stage also names its asset from what it *drew*, so a declared
## block that survives no join ships nothing too. A row's `absence` sentence is
## what says so, and an empty one is what would make a layer required.
##
## ⚠️ **The road surface is NOT a row here since `P5-6`.** It is the one generated
## mesh that is required and the one that collides, and it ships as one chunk per
## tile of the building grid, listed by `city.json` as `road_surface` and streamed
## by `CityStreamer` beside the tiles — `CityManifest.road_chunks` is where it
## lives, `CityManifest.road_missing_hint()` is what says it is absent, and
## `verify_road_surface.gd` walks the chunks.
##
## ⚠️ **Some absences are more ordinary than others, and the distinction is kept
## here rather than lost in the merge.** Signs: 2,364 of Wan Chai's 3,276 are
## text-faced and refused under the no-texture rule, so a region whose signs are
## all time plates draws none and is correct to (`P3-16`). Lamps are the opposite: `UTILITYPOINTTYPE` **has** a published
## domain, so a region drawing none has declared no block or failed to find a
## kerb, never misread a vocabulary (`P3-26`). `verify_city.gd` carries the same
## two notes at its guard.
##
## ⚠️ **`is_present` and `load_layer` returning null answer different
## questions.** The first is "did the build ship this layer", which an optional
## layer answers honestly with `false`; the second is "it is there and did not
## load", which is a failure. Every caller keeps them apart for that reason —
## and asks them in that order, for `Q77`'s reason on `is_present`.
extends RefCounted

## The mesh carrying the sign lettering, if this region's faces have any
## (`P3-20`). Named here rather than in `verify_signs.gd` for this file's own
## reason: the preview scene and the verify tool both have to agree on what a
## second primitive in `signs.glb` *is*, and a name learned by only one of them
## is the silent failure this file exists to prevent. Mirrors
## `SIGNS_TEXT_MESH_NAME` in `etl/pipeline/signs.py`.
const SIGNS_TEXT_MESH: String = "signs_text"

## 🔴 **The pixel budget the sign layer declares, and the reason it may have an
## image at all** (`Q63`, `P3-20`).
##
## `mesh_contract.gd` refuses every undeclared texture in the bundle. A call site
## that passes a budget is declaring one *on purpose, in a diff*, and buys a
## ceiling with it — the shipped atlas is measured against this number and fails
## above it, and a declared texture that never arrived fails too.
##
## ⚠️ **This is 1536 x 256: one square cell for each of the SIX baked faces**,
## laid in a row — `TS102`'s GIVE WAY / 讓, `TS101`'s STOP / 停, `TS324`'s TAXI
## STAND / 的士站, the minibus stands' `TS322` / `TS323` and the pick-up plate
## `TS3643` (`P3-92`).
## `text_cell_px` in `hong_kong.yaml` is the other half, `signs.json` publishes
## what actually shipped as `text_atlas_px`, and `PROGRESS.md` quotes it as
## `Texture memory`. Three numbers that must move together, which is the cost
## `Q63` accepted in exchange for the check staying a check.
##
## ⚠️ **Raise it only for lettering that is going to ship.** A generous budget is
## a budget nothing reads, which is precisely what `Q63` refused when it declined
## to simply delete the rule. It went 256 x 256 -> 512 x 256 in the commit that
## added the second cell, and neither half of that is optional: a budget raised
## ahead of the lettering is slack, and lettering added ahead of the budget
## fails the build. That is the check working. It went to 1536 x 256 with the
## stand plates' four cells (`P3-92`).
##
## ⚠️ **The row holds eight cells.** `sign_text.py` lays cells in one row and
## WebGL2 guarantees a texture 2048 px wide; six are in. The ninth face needs a
## grid.
const SIGNS_TEXT_ATLAS_BUDGET_PX: int = 1536 * 256

## The signboards' lettering atlas (`P3-103` step 2, `Q260`): a coverage cell a
## character, `signboards.text.glyph_px` square plus padding, packed into the
## smallest power-of-two image. 95 characters at 64 px are 512 x 1024. Raised
## only with the vocabulary, on the signs' terms above.
const SIGNBOARDS_TEXT_ATLAS_BUDGET_PX: int = 512 * 1024

## The gantry boards' faces (`P3-105`, `Q265`): every board's panels filled at
## `direction_signs.px_per_m`, shelf-packed into the narrowest power-of-two
## width holding the widest (G27A's 19.1 m is 1224 px at 64) and the shortest
## power-of-two height. Wan Chai's nine boards are 2048 x 1024. Raised only with
## the boards, on the signs' terms above; 2048 is WebGL2's guaranteed width.
const DIRECTION_SIGNS_ATLAS_BUDGET_PX: int = 2048 * 1024

const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")

## The layer ids. Code callers pass these and never the bare string, so a
## misspelt layer fails to parse — which `check.sh` catches — instead of
## reading as "none shipped for this region", which it does not: `_row` pushes
## an error and returns nothing, `is_present` then answers `false`, and a verify
## tool's skip branch exits 0. The `.tscn` nodes carry the same strings by hand
## because an exported `String` is what a scene can store; `verify_city.gd`
## checks those against `ids()`.
const TRAMWAY: String = "tramway"
const ARROWS: String = "arrows"
const BOXJUNCTIONS: String = "boxjunctions"
const CROSSINGS: String = "crossings"
const STOPMARKS: String = "stopmarks"
const ROADTEXT: String = "roadtext"
const STOPS: String = "stops"
const ROADMARKS: String = "roadmarks"
const RAILINGS: String = "railings"
const LAMPS: String = "lamps"
const SIGNS: String = "signs"
const WATER: String = "water"
const TREES: String = "trees"
const PLANTERS: String = "planters"
const PATHS: String = "paths"
const SIGNBOARDS: String = "signboards"
const DIRECTION_SIGNS: String = "direction_signs"
const BACKDROP: String = "backdrop"

## One row per layer. `file` is the asset in a region's bundle directory; `noun` and
## `module` build the rebuild hint and the verify tools' skip line; `absence` is
## the sentence that makes the layer optional, and is empty for the one layer
## that is not; `placements` names the document that stands a PROP layer's
## library meshes in the world (`P5-2`), and is empty for a layer that ships
## merged; `casts_shadow` is whether the layer is drawn into the shadow passes —
## `false` for everything lying ON the road, which stands 12-16 mm proud and
## throws a shadow nobody can see: measured on the throttle route, the paint was
## 283,044 of ~1,000,000 primitives and exactly 3x its own triangle count, the
## main pass plus two cascades, because a `GeometryInstance3D` casts by default.
## `shadow_meshes` narrows a casting layer to the library meshes named, and is
## empty for a layer whose every mesh follows `casts_shadow`: a sign's post
## casts and its plates and lettering do not (`P3-66`) — each library mesh is a
## draw call a shadow pass, and 22 plates cost 12-20 of the frame's 150 for a
## shadow 288 px of one audit frame could show. `beyond_far` is whether the
## layer is drawn past the camera's far plane (`Q249`). `merges` is whether
## `PaintMerge` joins the layer's cell meshes with another layer's that share
## their material and cell, one draw where there were several (`Q285`).
## Every row carries every key, and the accessors index rather than
## `get`, so a row missing one fails loudly instead of defaulting.
const LAYERS: Dictionary[String, Dictionary] = {
	TRAMWAY:
	{
		"file": "tram.glb",
		"noun": "tramway",
		"module": "tramway",
		"absence": "A city whose sources publish no tramway ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	ARROWS:
	{
		"file": "arrows.glb",
		"noun": "turn arrows",
		"module": "arrows",
		"absence":
		"A city whose sources publish no marking symbols ships none, and that is not a failure.",
		"placements": "arrows_placements.json",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	BOXJUNCTIONS:
	{
		"file": "boxjunctions.glb",
		"noun": "box junctions",
		"module": "boxjunctions",
		"absence":
		"A city whose sources publish no box polygons ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": true,
	},
	CROSSINGS:
	{
		"file": "crossings.glb",
		"noun": "pedestrian crossings",
		"module": "crossings",
		"absence":
		"A city whose sources publish no crossing lines ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": true,
	},
	STOPMARKS:
	{
		"file": "stopmarks.glb",
		"noun": "stop and stand markings",
		"module": "stopmarks",
		"absence":
		"A city whose sources publish no stop markings ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": true,
	},
	ROADTEXT:
	{
		"file": "roadtext.glb",
		"noun": "road lettering",
		"module": "roadtext",
		"absence":
		"A city whose sources publish no road lettering ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": true,
	},
	ROADMARKS:
	{
		"file": "roadmarks.glb",
		"noun": "road markings",
		"module": "roadmarks",
		"absence":
		"A city whose sources publish no road markings ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": true,
	},
	# No shadow (`P2-6`): a 1.1 m fence of bars throws a strip the shadow map
	# blurs to nothing — a sunlit frame of the harbour railings could not tell
	# it gone — while it cost a draw a mesh a cell in each cascade.
	RAILINGS:
	{
		"file": "railings.glb",
		"noun": "railings",
		"module": "railings",
		"absence":
		"A city whose sources publish no railing layer ships none, and that is not a failure.",
		"placements": "railings_placements.json",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	LAMPS:
	{
		"file": "lamps.glb",
		"noun": "lamp posts",
		"module": "lamps",
		"absence":
		"A city whose sources publish no utility point layer ships none, and that is not a failure.",
		"placements": "lamps_placements.json",
		"casts_shadow": true,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	SIGNS:
	{
		"file": "signs.glb",
		"noun": "traffic signs",
		"module": "signs",
		"absence":
		"A city whose sources publish no shape-faced signs ships none, and that is not a failure.",
		"placements": "signs_placements.json",
		"casts_shadow": true,
		"shadow_meshes": ["pole"],
		"beyond_far": false,
		"merges": false,
	},
	# Authored flags and shelters at published stops (`P3-94`, `Q242`), a
	# library on the signs' terms. Only the shelter casts: its roof is shade, and a
	# flag's shadow cost a draw a mesh a cascade for a sliver (12 draws against 6).
	STOPS:
	{
		"file": "stops.glb",
		"noun": "stop furniture",
		"module": "stops",
		"absence": "A city that declares no `stops:` block ships none, and that is not a failure.",
		"placements": "stops_placements.json",
		"casts_shadow": true,
		"shadow_meshes": ["tram_shelter"],
		"beyond_far": false,
		"merges": false,
	},
	# The harbour (2026-09-25, the user's call): the basemap's sea, flat at sea
	# level. `casts_shadow` false for the paint's reason — a plane at the bottom
	# of the world throws a shadow onto nothing.
	WATER:
	{
		"file": "water.glb",
		"noun": "harbour water",
		"module": "basemap",
		"absence": "A region whose frame holds no shoreline ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	# The published trees (`P3-77`, `Q171`): a library of kinds, a crown and a
	# trunk each. They cast: a canopy's shadow is most of what reads as shade
	# on a street.
	TREES:
	{
		"file": "trees.glb",
		"noun": "trees",
		"module": "trees",
		"absence": "A city that declares no tree inventory ships none, and that is not a failure.",
		"placements": "trees_placements.json",
		"casts_shadow": true,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	# HyD's roadside planters (`P3-98`, `Q247`): a mesh a plan cell and the one
	# `-colonly` body a row of this table carries — the walls, so a car hits a
	# planter. It casts: a hedge with no shadow floats.
	PLANTERS:
	{
		"file": "planters.glb",
		"noun": "planters",
		"module": "planters",
		"absence": "A region HyD draws no planter wall in ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": true,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	# The pedestrian lines (`P3-101`, `Q250`): the topographic map's pavement
	# margins and footpaths, a ribbon on the ground a plan cell. No body, and no
	# shadow for the paint's reason: it lies on what it would fall on.
	PATHS:
	{
		"file": "paths.glb",
		"noun": "pedestrian lines",
		"module": "paths",
		"absence": "A city that declares no `paths:` block ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	# The signboards (`P3-103`, `Q260`): the Buildings Department's boards on
	# the walls, a mesh a plan cell. No body: a blade overhangs the pavement over
	# head height, and the walls under it already collide. They cast a shadow.
	SIGNBOARDS:
	{
		"file": "signboards.glb",
		"noun": "signboards",
		"module": "signboards",
		"absence":
		"A city that declares no `signboards:` block ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": true,
		"shadow_meshes": [],
		"beyond_far": false,
		"merges": false,
	},
	# TD's gantry boards over the road (`P3-105`, `Q265`): one mesh of steel and
	# board backs, one of faces on the atlas, and the legs' `-colonly` body, so a
	# car hits a leg. It casts: a gantry with no shadow floats.
	# Only the steel: it holds each board's whole slab, so the face is a second
	# copy of the same shadow and a draw per cascade.
	DIRECTION_SIGNS:
	{
		"file": "direction_signs.glb",
		"noun": "direction signs",
		"module": "direction_signs",
		"absence":
		"A city that declares no `direction_signs:` block ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": true,
		"shadow_meshes": ["direction_signs"],
		"beyond_far": false,
		"merges": false,
	},
	# The region's far version (`P3-100`, `Q249`): its skyline and the water
	# round it, past the camera's far plane. `beyond_far`, so the engine does
	# not cull at that plane what the material draws beyond it. No shadow:
	# nothing it could fall on is drawn.
	BACKDROP:
	{
		"file": "backdrop.glb",
		"noun": "far version",
		"module": "backdrop",
		"absence":
		"A city that declares no `backdrop:` block ships none, and that is not a failure.",
		"placements": "",
		"casts_shadow": false,
		"shadow_meshes": [],
		"beyond_far": true,
		"merges": false,
	},
}


## The layer whose asset a source file is, by its file name, or "" for any
## other scene — a tile, a road chunk, an authored asset. Asked by the
## importer (`generated_scene_import.gd`), which knows a path and no layer.
static func of_file(source: String) -> String:
	var file: String = source.get_file()
	for layer: String in LAYERS:
		if String(LAYERS[layer]["file"]) == file:
			return layer
	return ""


## Every layer id, in table order — what `verify_city.gd` holds the two dev
## scenes' `city_layer` nodes against, in both directions.
static func ids() -> PackedStringArray:
	return PackedStringArray(LAYERS.keys())


## The asset's `res://` path, or "" for an id the table does not know — which
## is pushed as an error rather than returned quietly, because a typo here is
## exactly the silently-diverged path this file exists to prevent. `region` ""
## is `GeneratedRegions.selected()`.
static func path(layer: String, region: String = "") -> String:
	var row: Dictionary = _row(layer)
	return "" if row.is_empty() else GeneratedRegions.dir(region) + String(row["file"])


## What the layer is called in a message: "lamp posts", "traffic signs".
static func noun(layer: String) -> String:
	var row: Dictionary = _row(layer)
	return layer if row.is_empty() else String(row["noun"])


## Whether a missing asset is an ordinary answer for this layer.
static func is_optional(layer: String) -> bool:
	var row: Dictionary = _row(layer)
	return not row.is_empty() and not String(row["absence"]).is_empty()


## Whether the asset is present at all — "did the build ship this layer".
##
## 🔴 **Ask this BEFORE `load_layer`, and do not "simplify" the pair back to
## one call.** `load()` on an absent path writes `ERROR: No loader found for
## resource` to the console *before* it returns null, so a graceful branch on
## the null runs after the damage is done. `Q77` dropped the signal layer and
## that error then shipped in the web build — into the console `P3-9a` tells
## testers to read, under a row claiming 0 errors.
static func is_present(layer: String, region: String = "") -> bool:
	var at: String = path(layer, region)
	return not at.is_empty() and ResourceLoader.exists(at)


## The layer as an instantiable scene, or null if it did not load. Present but
## unloadable is not the same as absent — reporting it as "none shipped" would
## describe a broken asset as an empty region — so callers ask `is_present`
## first and treat a null here as a failure.
static func load_layer(layer: String, region: String = "") -> PackedScene:
	var at: String = path(layer, region)
	return null if at.is_empty() else load(at) as PackedScene


## The document standing a prop layer's library in the world, or "" for a
## layer that ships merged.
static func placements_path(layer: String, region: String = "") -> String:
	var row: Dictionary = _row(layer)
	if row.is_empty() or String(row["placements"]).is_empty():
		return ""
	return GeneratedRegions.dir(region) + String(row["placements"])


## Whether the layer is a library of props placed by a document, rather than
## one merged mesh. Reading and decoding the document is
## `generated_placements.gd`'s; this table only says where it is.
static func has_placements(layer: String) -> bool:
	return not placements_path(layer).is_empty()


## Library meshes drawn only at night, by name prefix: the rig's night switch
## hides them by day (`LightingRig.show_at_night`), so they cost no draw and no
## fragment under the sun, and they cast no shadow — the signboards' neon tube
## is a thin ring 3 cm off its board.
const NIGHT_ONLY: Dictionary[String, String] = {SIGNBOARDS: "signboards_neon"}


static func night_only(layer: String, mesh_name: String) -> bool:
	return layer in NIGHT_ONLY and mesh_name.begins_with(NIGHT_ONLY[layer])


## Whether the layer's mesh of that name is drawn into the shadow passes — any
## mesh of a layer that names none in `shadow_meshes`. `true` for an id the
## table does not know, which is the engine's own default.
static func casts_shadow(layer: String, mesh_name: String) -> bool:
	if night_only(layer, mesh_name):
		return false
	var row: Dictionary = _row(layer)
	if row.is_empty():
		return true
	var only: Array = row["shadow_meshes"]
	return bool(row["casts_shadow"]) and (only.is_empty() or mesh_name in only)


## The visual layer a `beyond_far` layer is drawn on, and no other. The cull
## margin that keeps it past the far plane also puts its box round every lamp
## in the city, so the engine would pair each beam with it; a lamp leaves this
## layer out of its `light_cull_mask` (`vehicle_lamps.gd`) and is never paired.
const FAR_VISUAL_LAYER: int = 1 << 1


## Whether the layer is drawn past the camera's far plane
## (`far_shore.gdshaderinc`), and so must not be culled at it.
static func beyond_far(layer: String) -> bool:
	var row: Dictionary = _row(layer)
	return false if row.is_empty() else bool(row["beyond_far"])


## Whether `PaintMerge` joins the layer's cell meshes with others of their
## material and cell (`Q285`).
static func merges(layer: String) -> bool:
	var row: Dictionary = _row(layer)
	return false if row.is_empty() else bool(row["merges"])


## The library meshes a casting layer's shadow is narrowed to; empty when every
## mesh follows `casts_shadow`. `verify_signs.gd` holds each to the library.
static func shadow_meshes(layer: String) -> PackedStringArray:
	var row: Dictionary = _row(layer)
	return PackedStringArray() if row.is_empty() else PackedStringArray(row["shadow_meshes"])


## Message for the case that reads as "there is no such layer" rather than an
## error. For an optional layer it ends with the sentence that says so.
static func missing_hint(layer: String) -> String:
	var row: Dictionary = _row(layer)
	if row.is_empty():
		return "Unknown generated layer %s." % layer
	var hint: String = (
		"No %s at %s. Run the ETL and copy its output there:\n" % [row["noun"], path(layer)]
		+ "  python -m pipeline.%s --region wan_chai\n" % row["module"]
		+ "  cp etl/out/<region>/%s game/assets/generated/<region>/" % row["file"]
	)
	var absence: String = String(row["absence"])
	return hint if absence.is_empty() else hint + "\n" + absence


static func _row(layer: String) -> Dictionary:
	if not LAYERS.has(layer):
		push_error("generated_layer: no layer called %s" % layer)
		return {}
	return LAYERS[layer]
