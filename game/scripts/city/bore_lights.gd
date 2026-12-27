## The lights under the roof of a bore open at both ends (`Q352`): a fitting
## and a pool of light at each point the lamps' placements list under `KEY`
## (`etl/pipeline/borelights.py`).
##
## The pool is `bore_pool.gdshader`'s: a street lamp's cylinder of air, lit by
## day as well and never hidden, since a tunnel has no sky to light it. Static,
## and `city_layer.gd` is the one caller, as it is of `lamp_pools.gd`.
extends RefCounted

const LampPools = preload("res://scripts/city/lamp_pools.gd")
const PropBatch = preload("res://scripts/city/prop_batch.gd")

## The placements document's key (`borelights.BORE_LIGHTS_KEY`): each light as
## `[x, y, z]`, the fitting's underside. Absent from a region with no such bore.
const KEY: String = "bore_lights"
## The pools' material, and the cylinder's two dimensions.
const POOLS_PATH: String = "res://tuning/bore_pools.tres"
## The fitting: a box and its unlit colour.
const FITTING_PATH: String = "res://tuning/bore_fittings.tres"


## Where each listed light hangs. An entry that is not an array of three is
## skipped and counted in `refused[0]`.
static func points(document: Dictionary, refused: PackedInt32Array) -> PackedVector3Array:
	var found := PackedVector3Array()
	var listed: Variant = document.get(KEY, [])
	if not listed is Array:
		refused[0] += 1
		return found
	for entry: Variant in listed as Array:
		if not entry is Array or (entry as Array).size() != 3:
			refused[0] += 1
			continue
		var at: Array = entry
		found.append(Vector3(float(at[0]), float(at[1]), float(at[2])))
	return found


## The fittings and their pools, by the lamps' own cells: two batches a cell.
## Empty where the document lists no light or either resource is missing.
static func stand(
	document: Dictionary, cells: PropCellProfile, refused: PackedInt32Array
) -> Array[MultiMeshInstance3D]:
	var nodes: Array[MultiMeshInstance3D] = []
	var hung: PackedVector3Array = points(document, refused)
	if hung.is_empty():
		return nodes
	var pool := load(POOLS_PATH) as ShaderMaterial
	var fitting := load(FITTING_PATH) as BoxMesh
	if pool == null or fitting == null:
		refused[0] += hung.size()
		return nodes
	var fittings: Array[Transform3D] = []
	var pools: Array[Transform3D] = []
	var rise := Vector3(0.0, fitting.size.y * 0.5, 0.0)
	var half_drop := Vector3(0.0, float(pool.get_shader_parameter(&"drop_m")) * 0.5, 0.0)
	for at: Vector3 in hung:
		fittings.append(Transform3D(Basis.IDENTITY, at + rise))
		pools.append(Transform3D(Basis.IDENTITY, at - half_drop))
	nodes.append_array(PropBatch.batches(fitting, fittings, "bore_fitting", cells))
	nodes.append_array(PropBatch.batches(LampPools.cylinder(pool), pools, "bore_pool", cells))
	for node: MultiMeshInstance3D in nodes:
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return nodes
