## `verify_hud.gd`'s checks of the minimap. Moved here whole so each file can
## be read in one piece (`Q319`). Not a tool: `verify_hud.gd` extends this and
## is what runs.
extends "res://tools/verify_tool.gd"

const HudLayoutScript = preload("res://scripts/ui/hud_layout.gd")
const HudStyleScript = preload("res://scripts/ui/hud_style.gd")
const MinimapProfileScript = preload("res://scripts/ui/minimap_profile.gd")
const MinimapProjectionScript = preload("res://scripts/ui/minimap_projection.gd")
const MinimapMeshScript = preload("res://scripts/ui/minimap_mesh.gd")
const MinimapScript = preload("res://scripts/ui/minimap.gd")
## Least luminance separation an ink may have from the field it sits on. Three
## pairs are graded against it — plate, chip and the NO ENTRY bar on its disc —
## and it was written out three times before it had a name.
const MIN_CONTRAST: float = 0.30

## Least luminance separation between a main road and a minor one on the map:
## half the ink bar, because both sit on the same dark field and the eye reads
## the two strokes side by side rather than one against the field.
const MAIN_ROAD_CONTRAST: float = 0.15


## The map's arithmetic (`P3-44`), which no frame can be trusted to show.
##
## 🔴 **A mirrored map of a street grid looks right.** Game `-Z` is north, `+X`
## is east and a canvas has `+Y` down, so the one thing that can be wrong is the
## sign of the heading rotation — and a map turned the wrong way round still
## turns, convincingly. So east-is-right is asserted under BOTH orientations,
## and each heading is checked against a point that is not on its own axis.
func _check_minimap() -> void:
	var mapping: Resource = load(MinimapProfileScript.PATH)
	var style: Resource = load(HudStyleScript.PATH)
	if mapping == null or style == null:
		_fail("map", "%s did not load" % MinimapProfileScript.PATH)
		return

	# Named fields, not `get()` by string: a typo there drops a key from the check.
	var floors: Dictionary[String, float] = {
		"span_m": mapping.span_m,
		"min_stroke_px": mapping.min_stroke_px,
		"casing_px": mapping.casing_px,
		"marker_px": mapping.marker_px,
		"arrow_spacing_px": mapping.arrow_spacing_px,
	}
	for key: String in floors:
		if floors[key] <= 0.0:
			_fail("map", "%s is 0 — is it missing from the .tres?" % key)
	var anchor: Vector2 = mapping.anchor
	_expect(
		anchor.x > 0.0 and anchor.x < 1.0 and anchor.y > 0.0 and anchor.y < 1.0,
		"map",
		"the car's anchor is inside the slot (%.2f, %.2f)" % [anchor.x, anchor.y]
	)
	# The border's arrow stands on a ray FROM the car, so the car must be inside
	# the room it may stand in, or the arrow lands on the car or behind it.
	var layout: Resource = load(HudLayoutScript.PATH)
	if layout != null:
		var slot: Vector2 = layout.minimap.size
		var room: Vector3 = MinimapScript.beacon_room(slot, style)
		_expect(
			(slot * anchor).distance_to(Vector2(room.x, room.y)) + mapping.marker_px * 0.5 < room.z,
			"map",
			"the car stands clear inside the border arrow's room (%s in %s)" % [slot * anchor, room]
		)

	# 🔴 Opaque, both. Strokes overlap at every joint, a deck's casing is the
	# field drawn over the street beneath it, and the roads are clipped by the
	# field's drawn alpha — three things a translucent colour breaks quietly.
	_expect(
		(
			style.map_field.a == 1.0
			and style.map_road.a == 1.0
			and style.map_road_main.a == 1.0
			and style.map_water.a == 1.0
			and style.map_park.a == 1.0
		),
		"map",
		"the field, the roads, the water and the parks are opaque"
	)
	# The ground is the background, never the figure: a road over the harbour or
	# through Victoria Park reads as well as one on the bare field.
	_expect(
		(
			_contrast(style.map_road, style.map_water) >= MIN_CONTRAST
			and _contrast(style.map_road, style.map_park) >= MIN_CONTRAST
		),
		"map",
		"a minor road is legible over the water and the parks"
	)
	_expect(
		_contrast(style.map_road, style.map_field) >= MIN_CONTRAST,
		"map",
		"the roads are legible on the field"
	)
	# A main road that does not stand apart from a minor one is the defect the
	# class exists to fix; lighter, so it reads as the bigger road on the dark.
	_expect(
		(
			style.map_road_main.get_luminance() > style.map_road.get_luminance()
			and _contrast(style.map_road_main, style.map_road) >= MAIN_ROAD_CONTRAST
		),
		"map",
		(
			"a main road is lighter than a minor one, by %.2f"
			% _contrast(style.map_road_main, style.map_road)
		)
	)
	_expect(
		_contrast(style.map_marker, style.map_marker_edge) >= MIN_CONTRAST,
		"map",
		"the chevron's rim separates it from a road of any luminance"
	)

	var car := Vector3(500.0, 6.0, 300.0)
	var at := Vector2(120.0, 140.0)
	var north := Vector3(0.0, 0.0, -1.0)
	var east := Vector3(1.0, 0.0, 0.0)
	var scale: float = 0.75
	for heading_up: bool in [true, false]:
		var pinned: Transform2D = MinimapProjectionScript.roads_transform(
			car, north, heading_up, scale, at
		)
		var mode: String = "heading-up" if heading_up else "north-up"
		_expect(_lands(pinned, car, at), "map", "%s: the car is on its anchor" % mode)
		_expect(
			_lands(pinned, car + east * 100.0, at + Vector2(75.0, 0.0)),
			"map",
			"%s, facing north: 100 m east is 75 px RIGHT — the map is not mirrored" % mode
		)
		_expect(
			_lands(pinned, car + north * 100.0, at + Vector2(0.0, -75.0)),
			"map",
			"%s, facing north: 100 m north is 75 px up" % mode
		)

	# Facing east, the two orientations must now DISAGREE, and in a known way.
	var turned: Transform2D = MinimapProjectionScript.roads_transform(car, east, true, scale, at)
	_expect(
		_lands(turned, car + east * 100.0, at + Vector2(0.0, -75.0)),
		"map",
		"heading-up, facing east: the road ahead is up"
	)
	_expect(
		_lands(turned, car + north * 100.0, at + Vector2(-75.0, 0.0)),
		"map",
		"heading-up, facing east: north is to the LEFT, which is the turn's sign"
	)
	var fixed: Transform2D = MinimapProjectionScript.roads_transform(car, east, false, scale, at)
	_expect(
		_lands(fixed, car + north * 100.0, at + Vector2(0.0, -75.0)),
		"map",
		"north-up, facing east: north stays up"
	)
	_expect(
		is_equal_approx(MinimapProjectionScript.marker_rotation(east, false), PI * 0.5),
		"map",
		"and the chevron turns a quarter clockwise instead"
	)
	_expect(
		MinimapProjectionScript.marker_rotation(east, true) == 0.0,
		"map",
		"heading-up, the chevron stays up and the map turns"
	)

	_check_minimap_mesh()
	_check_minimap_pips(mapping, style)
	_check_minimap_route(mapping, style)
	_check_minimap_compass(mapping, style)


## The compass letters (`Q361`) stand where the map's north, east, south and
## west meet the ring — on the roads' own turn, so a mirrored ring fails here as
## a mirrored map does above.
func _check_minimap_compass(mapping: Resource, style: Resource) -> void:
	var north := Vector3(0.0, 0.0, -1.0)
	var east := Vector3(1.0, 0.0, 0.0)
	var ring := Vector3(140.0, 140.0, 100.0)
	var centre := Vector2(ring.x, ring.y)
	# N, E, S, W as offsets from the centre, by nose and orientation.
	var cases: Array[Array] = [
		[north, true, [Vector2.UP, Vector2.RIGHT, Vector2.DOWN, Vector2.LEFT], "facing north"],
		[east, true, [Vector2.LEFT, Vector2.UP, Vector2.RIGHT, Vector2.DOWN], "facing east"],
		[east, false, [Vector2.UP, Vector2.RIGHT, Vector2.DOWN, Vector2.LEFT], "north-up"],
	]
	for case: Array in cases:
		var held: bool = true
		for index: int in CompassRim.BEARINGS_DEG.size():
			var at: Vector2 = MinimapProjectionScript.compass_point(
				ring, CompassRim.BEARINGS_DEG[index], MinimapProjectionScript.turn(case[0], case[1])
			)
			var want: Vector2 = centre + (case[2][index] as Vector2) * ring.z
			held = held and at.distance_to(want) < 0.01
		_expect(held, "map", "compass, %s: N E S W stand where the map's own are" % case[3])
	for language: String in [Locale.ENGLISH, Locale.CHINESE]:
		_expect(
			CompassRim.letters_in(language).size() == CompassRim.BEARINGS_DEG.size(),
			"map",
			"compass: a letter a bearing in %s" % language
		)

	var slot := Vector2(280.0, 236.0)
	var map: Control = MinimapScript.new()
	map.setup(mapping, style, RoadGraph.new(), slot, 88.0)
	var compass: CompassRim = map.get_node_or_null("Compass") as CompassRim
	if mapping.compass_px > 0.0:
		if compass == null:
			_fail("map", "compass_px is %.1f and no compass was built" % mapping.compass_px)
			map.free()
			return
		var disc: Vector3 = ScopeDisc.circle_in(Rect2(Vector2.ZERO, slot))
		_expect(
			compass.ring.z + mapping.compass_px * 0.5 <= disc.z,
			"map",
			"compass: a letter on the ring stays inside the slot"
		)
		_expect(
			compass.ring.z - mapping.compass_px * 0.5 >= MinimapScript.beacon_room(slot, style).z,
			"map",
			"compass: and outside the room the border arrow stands in"
		)
		_expect(
			compass.get_index() > map.get_node("Frame").get_index(),
			"map",
			"compass: drawn over the ring, outside the field's clip"
		)
		var car := Vector3(500.0, 6.0, 300.0)
		var top := Vector2(compass.ring.x, compass.ring.y - compass.ring.z)
		map.follow(car, north)
		var up: bool = compass.point(0).distance_to(top) < 0.01
		map.follow(car, east)
		_expect(
			up and compass.point(1).distance_to(top) < 0.01,
			"map",
			"compass: follow turns it — N at the top facing north, E facing east"
		)
		map.letter(Locale.CHINESE, null)
		_expect(
			compass.letters == CompassRim.LETTERS_ZH,
			"map",
			"compass: lettered in the language it is handed"
		)
	map.free()

	var off: Resource = mapping.duplicate()
	off.compass_px = 0.0
	var bare: Control = MinimapScript.new()
	bare.setup(off, style, RoadGraph.new(), slot, 88.0)
	bare.letter(Locale.CHINESE, null)
	bare.follow(Vector3.ZERO, north)
	_expect(bare.get_node_or_null("Compass") == null, "map", "compass_px 0 builds no compass")
	bare.free()


## The fare's pips (`P3-5a`) ride the roads' transform: a destination east of
## a north-facing car lands right of the chevron, and the pool's mesh is the
## roads' child, so `follow` moves both for nothing. A pip parented to the
## field instead would sit still in the slot while the city turned under it.
func _check_minimap_pips(mapping: Resource, style: Resource) -> void:
	var marker: PackedVector2Array = MinimapScript.pin_shape(26.0)
	var above: bool = true
	for point: Vector2 in marker:
		above = above and point.y <= 0.0 and point.y >= -26.0
	_expect(
		marker[marker.size() - 1] == Vector2.ZERO and above and marker.size() >= 6,
		"map",
		"a pin stands on its tip: the tip at the origin, the head above it"
	)

	var map: Control = MinimapScript.new()
	# An empty graph: no roads, and everything else built as shipped.
	map.setup(mapping, style, RoadGraph.new(), Vector2(280.0, 236.0), 88.0)
	var pin: Polygon2D = map.get_node_or_null("Field/Pin") as Polygon2D
	if pin == null:
		_fail("map", "the pin is not the field's child — every assertion below is inert")
		map.free()
		return
	_expect(not pin.visible, "map", "the pin is hidden until there is a target")
	_expect(
		pin.get_index() < map.get_node("Field/Car").get_index(), "map", "and it draws under the car"
	)
	var car := Vector3(500.0, 6.0, 300.0)
	var north := Vector3(0.0, 0.0, -1.0)
	var east := Vector3(1.0, 0.0, 0.0)
	map.follow(car, north)
	map.set_target(car + east * 100.0, true)
	var anchor: Vector2 = Vector2(280.0, 236.0) * mapping.anchor
	var px_per_m: float = 280.0 / mapping.span_m
	_expect(
		pin.visible and pin.position.distance_to(anchor + Vector2(100.0 * px_per_m, 0.0)) < 0.01,
		"map",
		"facing north, a destination 100 m east lands right of the chevron"
	)
	_expect(pin.color == style.map_destination, "map", "in the destination's red")
	map.follow(car, east)
	_expect(
		pin.position.distance_to(anchor + Vector2(0.0, -100.0 * px_per_m)) < 0.01,
		"map",
		"and facing east it is ahead: follow re-places it, upright"
	)
	_expect(pin.rotation == 0.0, "map", "— the pin does not turn with the map")
	map.set_target(Vector3.ZERO, false)
	_expect(not pin.visible, "map", "and it hides again between targets")

	# Every pending customer a pin of its own, upright, re-placed by `follow`.
	map.follow(car, north)
	map.set_pickups(PackedVector3Array([car + north * 50.0, car + east * 50.0]))
	var first: Polygon2D = map.get_node_or_null("Field/Pending0") as Polygon2D
	var second: Polygon2D = map.get_node_or_null("Field/Pending1") as Polygon2D
	if first == null or second == null:
		_fail("map", "two pending customers are not two pins under the field")
	else:
		_expect(
			(
				first.position.distance_to(anchor + Vector2(0.0, -50.0 * px_per_m)) < 0.01
				and second.position.distance_to(anchor + Vector2(50.0 * px_per_m, 0.0)) < 0.01
			),
			"map",
			"two pending customers are two pins, each on its place"
		)
		_expect(
			first.color == style.map_pickup and first.get_index() < pin.get_index(),
			"map",
			"in the pool's amber, under the destination's pin"
		)
		map.follow(car, east)
		_expect(
			(
				first.position.distance_to(anchor + Vector2(-50.0 * px_per_m, 0.0)) < 0.01
				and first.rotation == 0.0
			),
			"map",
			"and facing east the northern one is to the left, upright: follow re-places them"
		)
		map.show_pending(false)
		_expect(
			not first.visible and not second.visible, "map", "hidden together while a fare runs"
		)
		map.show_pending(true)
		_expect(first.visible, "map", "and shown again")
	map.set_pickups(PackedVector3Array())
	_expect(
		(
			map.get_node_or_null("Field/Pending0") == null
			or map.get_node("Field/Pending0").is_queued_for_deletion()
		),
		"map",
		"an empty pool draws no pins"
	)
	map.free()


## The route (`P3-46`): cut by plan length like `Hit.t`, one stroke in its own
## colour, the roads' child so `follow` carries it, and off at `route_px` 0.
func _check_minimap_route(mapping: Resource, style: Resource) -> void:
	_expect(style.map_route.a == 1.0, "map", "the route is opaque: its strokes overlap at a bend")
	_expect(
		(
			_contrast(style.map_route, style.map_field) >= MIN_CONTRAST
			and _contrast(style.map_route, style.map_road) >= MAIN_ROAD_CONTRAST
			and _contrast(style.map_route, style.map_road_main) >= MAIN_ROAD_CONTRAST
		),
		"map",
		"and legible on the field and apart from both road colours"
	)
	_expect(mapping.route_px >= 0.0, "map", "route_px is a width or 0, never negative")

	var line := PackedVector2Array([Vector2(0.0, 0.0), Vector2(60.0, 0.0), Vector2(100.0, 0.0)])
	var middle: PackedVector2Array = MinimapMeshScript.cut(line, 0.25, 0.75)
	_expect(
		(
			middle.size() == 3
			and middle[0].is_equal_approx(Vector2(25.0, 0.0))
			and middle[1].is_equal_approx(Vector2(60.0, 0.0))
			and middle[2].is_equal_approx(Vector2(75.0, 0.0))
		),
		"map",
		"a cut is by plan length, keeping the vertex between its ends (%s)" % middle
	)
	_expect(
		MinimapMeshScript.cut(line, 0.75, 0.25).is_empty(),
		"map",
		"and a cut ending before it starts is empty"
	)
	_expect(MinimapMeshScript.cut(line, 0.0, 1.0) == line, "map", "the whole line cut is the line")

	var ink := Color.BLUE
	var north_50 := PackedVector2Array([Vector2(500.0, 300.0), Vector2(500.0, 250.0)])
	_expect(
		(
			MinimapMeshScript.route_mesh(PackedVector2Array([Vector2.ZERO]), 4.0, ink) == null
			and MinimapMeshScript.route_mesh(north_50, 0.0, ink) == null
		),
		"map",
		"one point, or no width, is no mesh"
	)
	var mesh: ArrayMesh = MinimapMeshScript.route_mesh(north_50, 4.0, ink)
	if mesh == null:
		_fail("map", "two points built no route mesh — every assertion below is inert")
		return
	var vertices: PackedVector2Array = mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var colours: PackedColorArray = mesh.surface_get_arrays(0)[Mesh.ARRAY_COLOR]
	var within: bool = vertices.size() == 6
	for index: int in vertices.size():
		within = within and absf(vertices[index].x - 500.0) <= 2.0 + 1e-4
		within = within and colours[index].is_equal_approx(ink)
	_expect(within, "map", "a straight route is one quad, half its width each side, in its ink")

	var map: Control = MinimapScript.new()
	map.setup(mapping, style, RoadGraph.new(), Vector2(280.0, 236.0), 88.0)
	var roads: MeshInstance2D = map.get_node_or_null("Field/Roads") as MeshInstance2D
	var route: MeshInstance2D = map.get_node_or_null("Field/Roads/Route") as MeshInstance2D
	if roads == null or route == null:
		_fail("map", "the route is not the roads' child — every assertion below is inert")
		map.free()
		return
	_expect(not route.visible and route.mesh == null, "map", "no route until one is set")
	var pin: Node = map.get_node("Field/Pin")
	_expect(roads.get_index() < pin.get_index(), "map", "the route draws under the pins")
	var car := Vector3(500.0, 6.0, 300.0)
	var north := Vector3(0.0, 0.0, -1.0)
	var east := Vector3(1.0, 0.0, 0.0)
	map.follow(car, north)
	map.set_route(north_50)
	var anchor: Vector2 = Vector2(280.0, 236.0) * mapping.anchor
	var px_per_m: float = 280.0 / mapping.span_m
	var placed: Transform2D = roads.transform * route.transform
	_expect(
		(
			route.visible
			and route.mesh != null
			and placed.basis_xform(Vector2.RIGHT).length() > 0.0
			and (placed * north_50[1]).distance_to(anchor + Vector2(0.0, -50.0 * px_per_m)) < 0.01
		),
		"map",
		"facing north, a route's far end 50 m north lands 50 m up from the chevron"
	)
	var widths: PackedVector2Array = route.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var expected_half: float = mapping.route_px / px_per_m * 0.5
	var at_width: bool = widths.size() == 6
	for vertex: Vector2 in widths:
		at_width = at_width and is_equal_approx(absf(vertex.x - 500.0), expected_half)
	_expect(at_width, "map", "drawn route_px wide at the slot's scale, in metres")
	var before: ArrayMesh = route.mesh
	map.set_route(north_50)
	_expect(route.mesh == before, "map", "the same points rebuild nothing")
	map.follow(car, east)
	placed = roads.transform * route.transform
	_expect(
		(placed * north_50[1]).distance_to(anchor + Vector2(-50.0 * px_per_m, 0.0)) < 0.01,
		"map",
		"and facing east it is to the left: the roads' transform carries it, follow untouched"
	)
	map.set_route(PackedVector2Array())
	_expect(not route.visible and route.mesh == null, "map", "an empty route hides it again")
	map.free()

	# The dial at 0: what `P3-9` runs.
	var off: Resource = mapping.duplicate()
	off.route_px = 0.0
	var bare: Control = MinimapScript.new()
	bare.setup(off, style, RoadGraph.new(), Vector2(280.0, 236.0), 88.0)
	bare.follow(car, north)
	bare.set_route(north_50)
	var none: MeshInstance2D = bare.get_node("Field/Roads/Route") as MeshInstance2D
	_expect(not none.visible and none.mesh == null, "map", "route_px 0 draws no route")
	bare.free()


## The draw order, which IS the grade separation: a mesh draws in index order.
func _check_minimap_mesh() -> void:
	# ⚠️ Black and white because a mesh keeps its colours as RGBA8: 0.1 comes
	# back as 26/255, and the assertions below are about ORDER, not quantising.
	var road := Color.BLACK
	var field := Color.WHITE
	var street: RefCounted = _stroke(Vector2(-50.0, 0.0), Vector2(50.0, 0.0), 0)
	var deck: RefCounted = _stroke(Vector2(0.0, -50.0), Vector2(0.0, 50.0), 1)
	_expect(
		MinimapMeshScript.build([], road, road, field, 2.0) == null, "map", "no strokes, no mesh"
	)

	# Deck handed in FIRST, so an order that merely preserved the input fails.
	var strokes: Array[MinimapMeshScript.Stroke] = [deck, street]
	var mesh: ArrayMesh = MinimapMeshScript.build(strokes, road, road, field, 2.0)
	if mesh == null:
		_fail("map", "two strokes built no mesh — every assertion below is inert")
		return
	var arrays: Array = mesh.surface_get_arrays(0)
	var vertices: PackedVector2Array = arrays[Mesh.ARRAY_VERTEX]
	var colours: PackedColorArray = arrays[Mesh.ARRAY_COLOR]
	var per_stroke: int = floori(vertices.size() / 3.0)
	_expect(
		vertices.size() == per_stroke * 3 and colours.size() == vertices.size(),
		"map",
		"street, casing and deck are three strokes of equal size, coloured a vertex"
	)
	_expect(
		absf(vertices[0].y) <= 4.0 and colours[0].is_equal_approx(road),
		"map",
		"the street is drawn first, whatever order it was handed in"
	)
	_expect(
		(
			colours[per_stroke].is_equal_approx(field)
			and colours[per_stroke * 2].is_equal_approx(road)
		),
		"map",
		"then the deck's casing in the field's colour, then the deck over it"
	)
	var casing_reach: float = 0.0
	var deck_reach: float = 0.0
	for index: int in range(per_stroke, per_stroke * 2):
		casing_reach = maxf(casing_reach, absf(vertices[index].x))
		deck_reach = maxf(deck_reach, absf(vertices[index + per_stroke].x))
	_expect(
		is_equal_approx(casing_reach - deck_reach, 2.0),
		"map",
		"and the casing stands 2.0 m proud of the deck (%.1f)" % (casing_reach - deck_reach)
	)

	# 🔴 One bevel a turn, so it has to be on the OUTSIDE — on the inside it is
	# under the two quads and the notch stays open, at a size no frame shows.
	# Right then down: the notch is up and to the right of the corner.
	var bend: RefCounted = _stroke(Vector2(-50.0, 0.0), Vector2(0.0, 50.0), 0)
	bend.points = PackedVector2Array([Vector2(-50.0, 0.0), Vector2.ZERO, Vector2(0.0, 50.0)])
	var bent: Array[MinimapMeshScript.Stroke] = [bend]
	var corner: PackedVector2Array = (
		MinimapMeshScript
		. build(bent, road, road, field, 2.0)
		. surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	)
	var bevels: int = 0
	var outside: bool = false
	for index: int in range(0, corner.size(), 3):
		if corner[index] == Vector2.ZERO:
			bevels += 1
			# The centroid: the third vertex is the corner itself, at the origin.
			var centre: Vector2 = (corner[index + 1] + corner[index + 2]) / 3.0
			outside = centre.x > 0.0 and centre.y < 0.0
	_expect(bevels == 1 and outside, "map", "a turn takes one bevel, on its outside")

	# Two roads meeting at a node share ONE cap, at the wider road's half — two
	# would be the 16k triangles this was cut from, and the narrower half would
	# leave the wide road's corner open.
	var lane: RefCounted = _stroke(Vector2(200.0, 0.0), Vector2(300.0, 0.0), 0)
	var avenue: RefCounted = _stroke(Vector2(200.0, 0.0), Vector2(200.0, 100.0), 0)
	avenue.width_m = 16.0
	var meeting: Array[MinimapMeshScript.Stroke] = [lane, avenue]
	var met: PackedVector2Array = (
		MinimapMeshScript
		. build(meeting, road, road, field, 2.0)
		. surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	)
	var fans: int = 0
	var reach: float = 0.0
	for index: int in range(0, met.size(), 3):
		if met[index] == Vector2(200.0, 0.0):
			fans += 1
			reach = maxf(reach, met[index].distance_to(met[index + 1]))
	_expect(
		fans == MinimapMeshScript.CAP_SIDES and is_equal_approx(reach, 8.0),
		"map",
		"two roads at one node share one cap, at the wider half (%d fans, %.1f m)" % [fans, reach]
	)

	_check_minimap_arrows(road, field)
	_check_minimap_main_roads(road, field)
	_check_minimap_ground(road, field)
	_check_minimap_beacon()
	_check_minimap_joined()

	var wobble := PackedVector2Array([Vector2.ZERO, Vector2(50.0, 0.2), Vector2(100.0, 0.0)])
	_expect(
		MinimapMeshScript.simplified(wobble, 0.5).size() == 2,
		"map",
		"a vertex 0.2 m off its road is dropped at a 0.5 m tolerance"
	)
	_expect(MinimapMeshScript.simplified(wobble, 0.1).size() == 3, "map", "and kept at a 0.1 m one")


## A divided road through a junction (`Q363`): two carriageways bend in to a
## node, one short stroke crosses the junction, and two leave. The short one
## carries both, and each carriageway flares to it; a side street does not.
func _check_minimap_joined() -> void:
	var strokes: Array[MinimapMeshScript.Stroke] = []
	for sign: float in [-1.0, 1.0]:
		var arriving := MinimapMeshScript.Stroke.new()
		arriving.points = PackedVector2Array(
			[Vector2(-100.0, 6.0 * sign), Vector2(-10.0, 6.0 * sign), Vector2.ZERO]
		)
		arriving.width_m = 10.0
		strokes.append(arriving)
		var leaving := MinimapMeshScript.Stroke.new()
		leaving.points = PackedVector2Array(
			[Vector2(8.0, 0.0), Vector2(18.0, 6.0 * sign), Vector2(108.0, 6.0 * sign)]
		)
		leaving.width_m = 10.0
		strokes.append(leaving)
	var junction := _stroke(Vector2.ZERO, Vector2(8.0, 0.0), 0)
	var side := _stroke(Vector2(0.0, 60.0), Vector2.ZERO, 0)
	strokes.append(junction)
	strokes.append(side)
	MinimapMeshScript.joined(strokes)
	_expect(
		(
			is_equal_approx(junction.start_width_m, 20.0)
			and is_equal_approx(junction.end_width_m, 20.0)
		),
		"map",
		(
			"a junction's stroke carries both carriageways of the road through it (%.1f, %.1f m)"
			% [junction.start_width_m, junction.end_width_m]
		)
	)
	_expect(
		is_equal_approx(strokes[0].end_width_m, 20.0) and strokes[0].start_width_m == 0.0,
		"map",
		"and a carriageway flares to it at the node alone (%.1f m)" % strokes[0].end_width_m
	)
	_expect(
		side.start_width_m == 0.0 and side.end_width_m == 0.0,
		"map",
		"a side street meeting the junction keeps its own width"
	)
	var before := PackedVector2Array()
	MinimapMeshScript._emit(before, strokes[0].points, 5.0)
	var after := PackedVector2Array()
	MinimapMeshScript._emit_tapered(after, strokes[0], 0.0)
	var widest: float = 0.0
	for vertex: Vector2 in after:
		if vertex.x > -1.0:
			widest = maxf(widest, absf(vertex.y))
	_expect(
		after.size() > before.size() and widest > 7.0,
		"map",
		"the flare is drawn: %.1f m either side of the node" % widest
	)


## The target's arrow on the scope's rim (the user's call, round since
## `Q163`): down while the target is on the map, on the rim on the line from
## the car toward it otherwise — the car off the disc's centre, so a beacon
## placed along the ray from the CENTRE would fail every case.
func _check_minimap_beacon() -> void:
	var room := Vector3(110.0, 60.0, 50.0)
	var centre := Vector2(room.x, room.y)
	var car := Vector2(110.0, 80.0)
	_expect(
		not MinimapScript.beacon_point(room, car, Vector2(130.0, 50.0)).is_finite(),
		"map",
		"a target on the map takes no beacon"
	)
	var east: Vector2 = MinimapScript.beacon_point(room, car, Vector2(1000.0, 80.0))
	_expect(
		east.is_equal_approx(Vector2(110.0 + sqrt(2100.0), 80.0)),
		"map",
		"a target due east stands the beacon on the rim, level with the car (%s)" % east
	)
	var ahead: Vector2 = MinimapScript.beacon_point(room, car, Vector2(170.0, -220.0))
	_expect(
		(
			is_equal_approx(ahead.distance_to(centre), room.z)
			and ahead.y < car.y
			and is_zero_approx((ahead - car).cross(Vector2(170.0, -220.0) - car))
		),
		"map",
		"a target ahead and right meets the rim ahead, on the line to it (%s)" % ahead
	)


## The ground is drawn FIRST, so every road is over it, and a region's triangles
## land where its offset puts them.
func _check_minimap_ground(road: Color, field: Color) -> void:
	var water := Color.BLUE
	var park := Color.GREEN
	var ground := MinimapMeshScript.Ground.new()
	ground.add(
		{"water": [[0.0, 0.0, 10.0, 0.0, 0.0, 10.0]], "parks": [[1.0, 1.0, 2.0, 1.0, 1.0, 2.0]]},
		Vector2(100.0, 0.0),
		water,
		park
	)
	ground.add({"water": [[0.0, 0.0, 1.0]]}, Vector2.ZERO, water, park)
	_expect(
		ground.vertices.size() == 6 and ground.vertices[1] == Vector2(110.0, 0.0),
		"map",
		"the ground moves by the region's offset, and a malformed triangle adds nothing"
	)
	var street: RefCounted = _stroke(Vector2(-50.0, 0.0), Vector2(50.0, 0.0), 0)
	var inks: PackedColorArray = (
		MinimapMeshScript
		. build([street], road, road, field, 2.0, null, ground)
		. surface_get_arrays(0)[Mesh.ARRAY_COLOR]
	)
	_expect(
		inks[0] == water and inks[3] == park and inks.find(road) == 6,
		"map",
		"the water and the parks are drawn before any road"
	)


## Main roads draw after the minor roads of their level, in their own colour:
## a junction's cap is its pass's, so a main road runs through the grid unbroken.
func _check_minimap_main_roads(road: Color, field: Color) -> void:
	var main_road := Color.RED
	var trunk: RefCounted = _stroke(Vector2(-50.0, 0.0), Vector2(50.0, 0.0), 0)
	trunk.main = true
	var side: RefCounted = _stroke(Vector2(0.0, -50.0), Vector2(0.0, 50.0), 0)
	# The main road handed in FIRST, so an order that kept the input fails.
	var inks: PackedColorArray = (
		MinimapMeshScript
		. build([trunk, side], road, main_road, field, 2.0)
		. surface_get_arrays(0)[Mesh.ARRAY_COLOR]
	)
	var first_main: int = inks.find(main_road)
	_expect(
		first_main > 0 and inks.rfind(road) < first_main and inks[inks.size() - 1] == main_road,
		"map",
		"a main road is drawn after the minor road it crosses, in its own colour"
	)


## The one-way arrows (`Q136`). 🔴 **An arrow pointing the wrong way is the one
## defect here that sends a driver into oncoming traffic**, and at 7 px no
## frame shows it — so the tip is asserted AHEAD along the vertex order, which
## is the way the ETL guarantees a `forward` edge travels.
func _check_minimap_arrows(road: Color, field: Color) -> void:
	var arrows := MinimapMeshScript.Arrows.new()
	arrows.length_m = 8.0
	arrows.spacing_m = 50.0
	var lawful: RefCounted = _stroke(Vector2(0.0, 300.0), Vector2(100.0, 300.0), 0)
	lawful.width_m = 16.0
	var plain: Array[MinimapMeshScript.Stroke] = [lawful]
	var bare: int = (
		MinimapMeshScript
		. build(plain, road, road, field, 2.0, arrows)
		. surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
		. size()
	)
	_expect(
		(
			bare
			== (
				MinimapMeshScript
				. build(plain, road, road, field, 2.0)
				. surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
				. size()
			)
		),
		"map",
		"a two-way road takes no arrows"
	)

	lawful.one_way = true
	var arrowed: Array = (
		MinimapMeshScript.build(plain, road, road, field, 2.0, arrows).surface_get_arrays(0)
	)
	var points: PackedVector2Array = arrowed[Mesh.ARRAY_VERTEX]
	var inks: PackedColorArray = arrowed[Mesh.ARRAY_COLOR]
	_expect(points.size() == bare + 6, "map", "100 m of one-way road at a 50 m spacing takes two")
	var tip: Vector2 = points[bare]
	var tail: Vector2 = (points[bare + 1] + points[bare + 2]) * 0.5
	_expect(
		is_equal_approx(tip.x - tail.x, 8.0) and is_equal_approx(tip.y, tail.y),
		"map",
		"each points ALONG the vertex order, tip ahead of tail"
	)
	_expect(
		is_equal_approx((tip.x + tail.x) * 0.5, 25.0) and is_equal_approx(points[bare + 3].x, 79.0),
		"map",
		"centred on the quarter points, not bunched at a junction"
	)
	_expect(inks[bare] == field, "map", "inside a road it fits, the arrow is the field's colour")

	lawful.width_m = 4.0
	var narrow: PackedColorArray = (
		MinimapMeshScript
		. build(plain, road, road, field, 2.0, arrows)
		. surface_get_arrays(0)[Mesh.ARRAY_COLOR]
	)
	_expect(
		narrow[narrow.size() - 1] == road,
		"map",
		"on a road narrower than its head it is the road's, standing out as barbs"
	)


func _stroke(from: Vector2, to: Vector2, level: int) -> RefCounted:
	var stroke := MinimapMeshScript.Stroke.new()
	stroke.points = PackedVector2Array([from, to])
	stroke.width_m = 8.0
	stroke.level = level
	return stroke


## True where `placed` carries `world` onto `wanted`, to a hundredth of a pixel.
static func _lands(placed: Transform2D, world: Vector3, wanted: Vector2) -> bool:
	return (placed * MinimapProjectionScript.plan(world)).distance_to(wanted) < 0.01


# -------------------------------------------------------------- fare face ----


## Luminance separation between two colours. Named because the bare expression
## appeared three times and reads as arithmetic rather than as the question it is.
static func _contrast(ink: Color, field: Color) -> float:
	return absf(ink.get_luminance() - field.get_luminance())
