extends Node3D
## Dev: render the app icon's foreground layer — the taxi's tail mid-drift, seen
## from above and behind, on a transparent background — to a PNG, then quit.
##
## `tools/make_icon.py` lays it on the background and writes every icon the
## exports read. The taxi is `taxi.tscn` itself, settled on an undrawn slab so
## its wheels sit where the suspension puts them, then frozen and posed. Nothing
## of the city is drawn: the icon is hand-authored (CC BY-SA), and a frame of
## the city would be the government data committed in another form (hard
## rule 7).
##
## Not shipped: `scenes/dev/`, like the other dev scenes.

const TAXI: PackedScene = preload("res://scenes/vehicle/taxi.tscn")

## `--out=<path>`: where the PNG goes.
const OUT_ARG: String = "--out="
const DEFAULT_OUT: String = "res://assets/authored/icon/taxi_layer.png"
## `--yaw=<deg>`: the drift angle, nose turned right of the travel line.
const YAW_ARG: String = "--yaw="
## `--steer=<deg>`: the front wheels' counter-steer, left.
const STEER_ARG: String = "--steer="
## `--cam=<x,y,z>`: the camera's place, metres, the car at the origin
## travelling toward -Z.
const CAM_ARG: String = "--cam="
## `--look=<x,y,z>`: what the camera looks at.
const LOOK_ARG: String = "--look="
## `--fov=<deg>`.
const FOV_ARG: String = "--fov="
## `--puffs=<n>`: smoke puffs off each rear wheel, smallest first; 0 for none.
const PUFFS_ARG: String = "--puffs="

## Seconds the car settles on its springs before it is frozen.
const SETTLE_S: float = 1.5
## Frames drawn after the pose before the capture: the lamps and shadows land.
const CAPTURE_FRAME: int = 30
## The smoke trail the puffs are spaced along: its length, the puff count its
## step and size ramp are spread over, and how far it swings toward where the
## tail came from — 2.6 m times sin 28°, the drift it was shaped at, not `--yaw`.
const TRAIL_M: float = 11.0
const PUFF_RAMP: float = 6.0
const PUFF_STEP_M: float = 2.2 / PUFF_RAMP
const PUFF_SWING_M: float = 2.6 * 0.4695

var _taxi: VehicleBody3D = null
var _camera: Camera3D = null
var _elapsed_s: float = 0.0
var _posed: bool = false
var _frames_after_pose: int = 0


func _ready() -> void:
	get_viewport().transparent_bg = true
	_build_slab()
	_taxi = TAXI.instantiate() as VehicleBody3D
	add_child(_taxi)
	_taxi.global_position = Vector3(0.0, 0.6, 0.0)
	_camera = Camera3D.new()
	add_child(_camera)


func _physics_process(delta: float) -> void:
	if _posed:
		return
	_elapsed_s += delta
	if _elapsed_s < SETTLE_S:
		return
	_pose()
	_posed = true


func _process(_delta: float) -> void:
	if not _posed:
		return
	_frames_after_pose += 1
	if _frames_after_pose != CAPTURE_FRAME:
		return
	# A still scene can go undrawn, and frame_post_draw then never comes: draw it.
	RenderingServer.force_draw(false)
	var out: String = ProjectSettings.globalize_path(_arg(OUT_ARG, DEFAULT_OUT))
	var image: Image = get_viewport().get_texture().get_image()
	var error: Error = image.save_png(out)
	print("icon: wrote %s (%dx%d) err=%d" % [out, image.get_width(), image.get_height(), error])
	get_tree().quit(0 if error == OK else 1)


func _pose() -> void:
	var settled_y: float = _taxi.global_position.y
	_taxi.freeze = true
	_taxi.linear_velocity = Vector3.ZERO
	_taxi.angular_velocity = Vector3.ZERO
	var yaw_deg: float = _arg(YAW_ARG, "34").to_float()
	# Nose right of the travel line (-Z): a rotation about +Y by a negative angle.
	_taxi.global_transform = Transform3D(
		Basis(Vector3.UP, deg_to_rad(-yaw_deg)), Vector3(0.0, settled_y, 0.0)
	)
	var steer_deg: float = _arg(STEER_ARG, "18").to_float()
	for wheel: VehicleWheel3D in _wheels():
		if wheel.use_as_steering:
			wheel.steering = deg_to_rad(steer_deg)
	# The lamp rig writes its lenses every tick from the car; hold the brake lit.
	var mesh: Node = _taxi.get_node("Mesh")
	mesh.set_physics_process(false)
	# The body is the one mesh in the body .glb, found as the rig finds it.
	var found: Array[Node] = mesh.find_children("*", "MeshInstance3D", true, false)
	if not found.is_empty():
		var body := found[0] as MeshInstance3D
		# Brake lit; the roof sign lit. The channels are the rig's.
		body.set_instance_shader_parameter(VehicleLamps.PARAMETER, Vector4(1.0, 0.0, 0.0, 0.0))
		body.set_instance_shader_parameter(
			VehicleLamps.PARAMETER_FRONT, Vector4(0.0, 0.0, 1.0, 0.0)
		)
	_build_smoke(_arg(PUFFS_ARG, "4").to_int())
	_camera.fov = _arg(FOV_ARG, "40").to_float()
	_camera.global_position = _vec(_arg(CAM_ARG, "-2.2,3.4,7.8"))
	_camera.make_current()
	_camera.look_at(_vec(_arg(LOOK_ARG, "-0.2,0.5,0.4")), Vector3.UP)


## Something for the wheels to settle on. Never drawn: the background is the
## icon's other layer.
func _build_slab() -> void:
	var slab := StaticBody3D.new()
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(200.0, 1.0, 200.0)
	shape.shape = box
	shape.position = Vector3(0.0, -0.5, 0.0)
	slab.add_child(shape)
	add_child(slab)


func _build_smoke(puffs: int) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var puff := StandardMaterial3D.new()
	puff.albedo_color = Color(0.96, 0.96, 0.97, 0.85)
	puff.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	puff.shading_mode = BaseMaterial3D.SHADING_MODE_PER_VERTEX
	for wheel: VehicleWheel3D in _wheels():
		if not wheel.use_as_traction:
			continue
		for i: int in range(puffs):
			var back_m: float = 0.7 + i * PUFF_STEP_M
			var r: float = lerpf(0.16, 0.5, float(i) / PUFF_RAMP)
			var sphere := SphereMesh.new()
			sphere.radius = r
			sphere.height = r * 1.7
			sphere.radial_segments = 8
			sphere.rings = 4
			var ball := MeshInstance3D.new()
			ball.mesh = sphere
			ball.material_override = puff
			ball.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(ball)
			var swing: float = PUFF_SWING_M * pow(back_m / TRAIL_M, 2.0)
			ball.global_position = (
				wheel.global_position + Vector3(rng.randf_range(-0.2, 0.2) + swing, r * 0.5, back_m)
			)


func _wheels() -> Array[Node]:
	return _taxi.find_children("*", "VehicleWheel3D", false, false)


func _arg(prefix: String, fallback: String) -> String:
	var given: String = Cmdline.value(prefix)
	return fallback if given.is_empty() else given


func _vec(text: String) -> Vector3:
	var parts: PackedStringArray = text.split(",")
	return Vector3(parts[0].to_float(), parts[1].to_float(), parts[2].to_float())
