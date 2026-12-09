## Joins the paint layers' cell meshes that share a material and a plan cell
## into one mesh, so the cell costs one draw call where it cost one a layer
## (`Q285`).
##
## Five painted layers draw on two materials: the white paint (road marks, the
## white stop marks, the lettering, the zebras) on `roadmarks.tres`, the yellow
## (boxes, the signal crossings, the yellow stop marks) on `boxjunctions.tres`.
## Each stage ships its own `.glb`, a mesh a 300 m cell (`Q135`), so a cell held
## up to three meshes of one material: Wan Chai 101 meshes, 53 once merged.
##
## Merged here, at load, rather than by the ETL: each stage keeps its own file,
## its verify tool and its graders, and `city.json` does not move. No vertex
## moves either — `SurfaceTool.append_from` copies the sources whole — so the
## paint stacks at each layer's own `lift_m` as before.
##
## Which layers take part is `GeneratedLayer.merges`; which meshes join is read
## off what the importer gave them: the surface's material and the cell in the
## mesh's name (`meshbuild.cell_name`). A mesh with no cell in its name, or more
## than one surface, is left as it is.
##
## A layer node hidden before this runs is left out, so `drive.sh
## --hide-layers=` still costs one layer off a frame.
extends Node3D

const CityLayer = preload("res://scripts/city/city_layer.gd")
const GeneratedLayer = preload("res://scripts/city/generated_layer.gd")

## `meshbuild.cell_name`'s suffix.
const CELL_PATTERN: String = "_c(-?\\d+)_r(-?\\d+)$"


func _ready() -> void:
	var began: int = PerfClock.begin()
	var region: Node3D = get_parent() as Node3D
	var layers: Array[Node3D] = []
	for sibling: Node in region.get_children():
		var city := sibling as CityLayer
		if city == null or not city.visible or not GeneratedLayer.merges(city.layer):
			continue
		# A layer readies its meshes in its own `_ready`: one shipped and
		# childless here is this node standing before it in the scene.
		if city.get_child_count() == 0 and GeneratedLayer.is_present(city.layer, city.region):
			push_error("paint_merge: %s is not built yet; stand PaintMerge after it" % city.name)
		layers.append(city)
	var result: Dictionary = merge(layers, region)
	for problem: String in result["problems"] as PackedStringArray:
		push_error("paint_merge: %s" % problem)
	for group: Array in result["from"] as Array[Array]:
		for source: MeshInstance3D in group:
			source.free()
	var merged: Array[MeshInstance3D] = result["merged"]
	for node: MeshInstance3D in merged:
		# Built in the region's frame; this node's own transform undone.
		node.transform = transform.affine_inverse()
		add_child(node)
	print(
		(
			"paint merge: %d meshes into %d, %d draws a pass fewer"
			% [merged.size() + int(result["saved"]), merged.size(), result["saved"]]
		)
	)
	PerfClock.boot("paint merge", began)


## Groups the cell meshes under `layers` by surface material and plan cell, and
## builds one mesh a group of two or more, in `root`'s frame.
##
## Returns `merged` (the new nodes, outside the tree), `from` (parallel to it,
## the sources each replaces, for the caller to free), `saved` (draws a pass
## fewer) and `problems`. Touches nothing itself, so `verify_paint_merge.gd` can run it on
## the shipped assets outside a scene.
static func merge(layers: Array[Node3D], root: Node3D) -> Dictionary:
	var cell_of := RegEx.new()
	cell_of.compile(CELL_PATTERN)
	var groups: Dictionary[String, Array] = {}
	for layer_node: Node3D in layers:
		for found: Node in layer_node.find_children("*", "MeshInstance3D", true, false):
			var source := found as MeshInstance3D
			var hit: RegExMatch = cell_of.search(String(source.name))
			if source.mesh == null or source.mesh.get_surface_count() != 1 or hit == null:
				continue
			var material: Material = source.mesh.surface_get_material(0)
			if material == null:
				continue
			var key: String = (
				"%s_c%s_r%s" % [_material_name(material), hit.get_string(1), hit.get_string(2)]
			)
			if not groups.has(key):
				groups[key] = []
			groups[key].append(source)
	var merged: Array[MeshInstance3D] = []
	var from: Array[Array] = []
	var saved: int = 0
	var problems: PackedStringArray = []
	for key: String in groups:
		var group: Array[MeshInstance3D] = []
		group.assign(groups[key])
		if group.size() < 2:
			continue
		var first: MeshInstance3D = group[0]
		var refused: bool = false
		for source: MeshInstance3D in group:
			if source.cast_shadow != first.cast_shadow or source.layers != first.layers:
				problems.append(
					(
						"%s: %s and %s differ in shadow or visual layers"
						% [key, first.name, source.name]
					)
				)
				refused = true
			if not source.visible or source.material_override != null:
				problems.append("%s: %s is hidden or overrides its material" % [key, source.name])
				refused = true
		if refused:
			continue
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		for source: MeshInstance3D in group:
			tool.append_from(source.mesh, 0, relative(source, root))
		var mesh: ArrayMesh = tool.commit()
		mesh.surface_set_material(0, first.mesh.surface_get_material(0))
		var node := MeshInstance3D.new()
		node.name = "paint_" + key
		node.mesh = mesh
		node.cast_shadow = first.cast_shadow
		node.layers = first.layers
		merged.append(node)
		from.append(group)
		saved += group.size() - 1
	return {"merged": merged, "from": from, "saved": saved, "problems": problems}


## The material's file name where it has one — the importer's shared `.tres` —
## else its instance, which then joins nothing but itself.
static func _material_name(material: Material) -> String:
	if material.resource_path.is_empty():
		return str(material.get_instance_id())
	return material.resource_path.get_file().get_basename()


## `node`'s transform in `root`'s frame, walked up the parents, so it holds for
## nodes outside the tree as well as in it. `root` must be an ancestor.
static func relative(node: Node3D, root: Node3D) -> Transform3D:
	var at: Transform3D = node.transform
	var parent: Node = node.get_parent()
	while parent != null and parent != root:
		var spatial := parent as Node3D
		if spatial != null:
			at = spatial.transform * at
		parent = parent.get_parent()
	return at
