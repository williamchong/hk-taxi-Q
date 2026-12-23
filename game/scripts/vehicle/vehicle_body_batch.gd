class_name VehicleBodyBatch
extends RefCounted
## `vehicle_body.gdshader` for a `MultiMesh`: the same material with its two
## `instance uniform`s compiled out (`VEHICLE_BATCHED`).
##
## ⚠️ **Not an optimisation: the web build ran out of slots.** Every node drawn
## with an instance uniform holds 16 slots of the global shader buffer, which the
## Compatibility renderer caps at the hardware's uniform block. A parked cell's
## kinds are a `MultiMeshInstance3D` each, so the web build asked for more than
## there were and logged 83 `Too many instances using shader instance variables`
## a load. A batch reads its lamps from `INSTANCE_CUSTOM.a` and never had its
## instance channels written — only `VehicleLamps` writes them, on the player's
## car — so the constants are what it drew all along.
##
## One material, built once from `vehicle_body.tres` so the two cannot drift: a
## `duplicate` carries every parameter, and only the shader differs — its own
## and its outline pass's (`Q248`), which fades with the car.

const MATERIAL_PATH: String = "res://tuning/vehicle_body.tres"
## The indicators' bits in `INSTANCE_CUSTOM.a` (`vehicle_body.gdshader`'s
## `winking`): the one spelling the traffic, the parked layer and the verify
## tools read. `LAMP_RUNNING` is the shader's `running`: the head lamps and, at
## night, the tails.
const LAMP_RUNNING: int = 2
const LAMP_BRAKE: int = 4
const LAMP_LEFT: int = 8
const LAMP_RIGHT: int = 16
## A moving taxi's roof sign, lit for hire (`Q183`): the shader's `for_hire`.
const ROOF_SIGN: int = 32
## The fade's bits above the lamps' (`Q214`): `FADE_BIT` times how far out the
## car is faded, in `FADE_STEPS`ths. 0 is drawn whole, so a parked vehicle and a
## tram, which write none, are whole. Must match `vehicle_fade.gdshaderinc`'s
## `FADE_BIT` and `FADE_STEPS`.
const FADE_BIT: int = 64
const FADE_STEPS: int = 7
const DEFINE: String = "#define VEHICLE_BATCHED"
## The mesh meta the import door writes a body's wheel radius under (`Q279`).
const WHEEL_RADIUS_META: StringName = &"wheel_radius_m"
const SHADER_TYPE: String = "shader_type spatial;"

static var _material: ShaderMaterial = null
## Each car mesh's batched copy, by the source mesh's instance id.
static var _meshes: Dictionary[int, Mesh] = {}


## Every mesh of the vehicle library at `path`, by its node's name, put in
## `into`: what the traffic, the tram and the parked roster each walked for
## themselves (`Q345`). False where `path` is no scene, which the caller says.
static func library_meshes(path: String, into: Dictionary[String, Mesh]) -> bool:
	var packed := load(path) as PackedScene
	if packed == null:
		return false
	var library: Node = packed.instantiate()
	for node: Node in library.find_children("*", "MeshInstance3D", true, false):
		var found := node as MeshInstance3D
		if found.mesh != null:
			into[String(found.name)] = found.mesh
	library.free()
	return true


## `mesh`, or a copy of it whose `vehicle_body.tres` surfaces draw with the
## batched material. A mesh with no such surface is returned as it is.
static func batched(mesh: Mesh) -> Mesh:
	var array := mesh as ArrayMesh
	if array == null:
		return mesh
	var key: int = mesh.get_instance_id()
	var cached: Mesh = _meshes.get(key)
	if cached != null:
		return cached
	var copy: ArrayMesh = null
	for surface: int in array.get_surface_count():
		var worn := array.surface_get_material(surface)
		if worn == null or worn.resource_path != MATERIAL_PATH:
			continue
		if copy == null:
			copy = array.duplicate() as ArrayMesh
		copy.surface_set_material(surface, material())
	# Only a copy is kept: a fence or a sign rescans its few surfaces next time
	# rather than being pinned here for the session.
	if copy == null:
		return mesh
	_meshes[key] = copy
	return copy


## The radius of `mesh`'s rolling wheels (`Q279`), as the import door measured
## its largest axle, under `WHEEL_RADIUS_META`; 0 where
## nothing rolls. Off the meta, not the vertices: `surface_get_arrays` pulls the
## buffers back off the GPU, a stall a kind at boot. One for the body: every
## roster kind's wheels are one size, and a mixed pair would roll at the
## larger's rate.
static func wheel_radius_m(mesh: Mesh) -> float:
	return float(mesh.get_meta(WHEEL_RADIUS_META, 0.0))


## The batched material, built on first use.
static func material() -> ShaderMaterial:
	if _material != null:
		return _material
	var source := load(MATERIAL_PATH) as ShaderMaterial
	assert(source != null and source.shader != null, "%s has no shader" % MATERIAL_PATH)
	_material = source.duplicate() as ShaderMaterial
	_material.shader = batched_variant(source.shader)
	# The outline pass fades with its car (`Q248`): a line left whole round a
	# car dithered out is a black ghost of it.
	var outline := source.next_pass as ShaderMaterial
	if outline != null and outline.shader != null:
		var batched_outline := outline.duplicate() as ShaderMaterial
		batched_outline.shader = batched_variant(outline.shader)
		_material.next_pass = batched_outline
	var lamps := load(VehicleLampsProfile.PATH) as VehicleLampsProfile
	if lamps == null:
		push_warning(
			"VehicleBodyBatch: %s did not load; no indicator flashes" % VehicleLampsProfile.PATH
		)
	else:
		lamps.wire_material(_material)
	return _material


## `shader` with `VEHICLE_BATCHED` defined. Public for `compile_shaders.gd`: the
## variant is in no file, so the check builds it here to compile it.
static func batched_variant(shader: Shader) -> Shader:
	# After the `shader_type` line, which must come first.
	assert(shader.code.count(SHADER_TYPE) == 1, "%s's shader_type moved" % shader.resource_path)
	var batched_shader := Shader.new()
	batched_shader.code = shader.code.replace(SHADER_TYPE, SHADER_TYPE + "\n" + DEFINE)
	return batched_shader
