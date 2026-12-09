## Checks that `PaintMerge` joins the shipped paint without losing or moving any
## of it (`Q285`), headless.
##
## Runs the merge the game runs on the selected region's paint layers, outside
## a scene, and holds each merged mesh to the sources it replaces: the same
## triangles, the same box, one surface on the sources' material. A merge that
## dropped a source or placed one in the wrong frame draws a plausible street
## with paint missing, and no frame says which. Run:
##
##     godot --headless --path game --script res://tools/verify_paint_merge.gd
##
## Exits non-zero if the merge fails any check. A region shipping fewer than two
## merging layers is a pass with nothing to join.
extends SceneTree

const GeneratedLayer = preload("res://scripts/city/generated_layer.gd")
const MeshMeasure = preload("res://scripts/city/mesh_measure.gd")
const PaintMerge = preload("res://scripts/city/paint_merge.gd")

## How far a merged box may sit from its sources' union, in metres: the
## importer's 16-bit lattice over a 300 m cell is ~5 mm.
const BOX_TOLERANCE_M: float = 0.01

## The vertex channels a merge must carry over, whatever it does to storage.
const CHANNELS: int = (
	Mesh.ARRAY_FORMAT_NORMAL
	| Mesh.ARRAY_FORMAT_TANGENT
	| Mesh.ARRAY_FORMAT_COLOR
	| Mesh.ARRAY_FORMAT_TEX_UV
	| Mesh.ARRAY_FORMAT_TEX_UV2
	| Mesh.ARRAY_FORMAT_CUSTOM0
)


func _init() -> void:
	var problems: PackedStringArray = _check_table()
	var holder := Node3D.new()
	var layers: Array[Node3D] = []
	for layer: String in GeneratedLayer.ids():
		if not GeneratedLayer.merges(layer) or not GeneratedLayer.is_present(layer):
			continue
		var packed: PackedScene = GeneratedLayer.load_layer(layer)
		if packed == null:
			problems.append("%s exists but did not load as a scene" % GeneratedLayer.path(layer))
			continue
		var instance: Node3D = packed.instantiate()
		holder.add_child(instance)
		layers.append(instance)
	var result: Dictionary = PaintMerge.merge(layers, holder)
	problems.append_array(result["problems"] as PackedStringArray)
	var merged: Array[MeshInstance3D] = result["merged"]
	var from: Array[Array] = result["from"]
	for index: int in merged.size():
		problems.append_array(_check_group(merged[index], from[index], holder))
		merged[index].free()
	if layers.size() >= 2 and merged.is_empty():
		problems.append("%d merging layers shipped and no cell joined" % layers.size())
	holder.free()
	for problem: String in problems:
		printerr("  FAIL  ", problem)
	if problems.is_empty():
		print(
			(
				"  ok    paint merge: %d layers, %d merged meshes, %d draws a pass fewer"
				% [layers.size(), merged.size(), result["saved"]]
			)
		)
	quit(1 if not problems.is_empty() else 0)


## A merging layer ships merged cell meshes: not a library, which is stood as a
## `MultiMesh` the merge cannot join, and not drawn past the far plane.
func _check_table() -> PackedStringArray:
	var problems: PackedStringArray = []
	for layer: String in GeneratedLayer.ids():
		if not GeneratedLayer.merges(layer):
			continue
		if GeneratedLayer.has_placements(layer):
			problems.append("%s merges and is a library of props" % layer)
		if GeneratedLayer.beyond_far(layer):
			problems.append("%s merges and is drawn past the far plane" % layer)
	return problems


func _check_group(node: MeshInstance3D, sources: Array, holder: Node3D) -> PackedStringArray:
	var problems: PackedStringArray = []
	var where: String = String(node.name)
	if node.mesh.get_surface_count() != 1:
		problems.append("%s has %d surfaces" % [where, node.mesh.get_surface_count()])
		return problems
	var triangles: int = 0
	var boxes: Array[AABB] = []
	var channels: int = node.mesh.surface_get_format(0) & CHANNELS
	for source: MeshInstance3D in sources:
		triangles += MeshMeasure.mesh_triangles(source.mesh)
		boxes.append(PaintMerge.relative(source, holder) * source.mesh.get_aabb())
		if source.mesh.surface_get_material(0) != node.mesh.surface_get_material(0):
			problems.append("%s is not on %s's material" % [where, source.name])
		if source.mesh.surface_get_format(0) & CHANNELS != channels:
			problems.append("%s does not carry %s's vertex channels" % [where, source.name])
	var drawn: int = MeshMeasure.mesh_triangles(node.mesh)
	if drawn != triangles:
		problems.append("%s holds %d triangles, its sources %d" % [where, drawn, triangles])
	var union: AABB = MeshMeasure.union(boxes)
	var box: AABB = node.mesh.get_aabb()
	if (
		box.position.distance_to(union.position) > BOX_TOLERANCE_M
		or box.end.distance_to(union.end) > BOX_TOLERANCE_M
	):
		problems.append("%s spans %s, its sources %s" % [where, box, union])
	return problems
