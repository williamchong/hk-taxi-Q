class_name ChaseCamera
extends SpringArm3D
## Third-person follow camera.
##
## ⚠️ **This IS the `P2-5` deliverable, and said otherwise until `Q98`.** The
## scope note here read "it is NOT the P2-5 deliverable, which owns look-back
## polish, collision tuning and touch gestures" — written at `P0-5b`, before
## `P2-5` ran. But `P2-5`'s deliverable is *"speed-based FOV and look-back, on
## real geometry"*, and `git show 3aca85a` has both already in this file, so the
## task closed review-passed against code it never modified and the note was
## never revisited. The look-back's touch home is `Q320`'s: a drag from the
## taxi pulled down, with a look to either side on the same drag.
##
## Tuning is `ChaseProfile`, in game/tuning/camera.tres. It lived on @export
## defaults here until `Q98`; chase_profile.gd says why that was hard rule 4 in
## name only.

## A typed node export since `P5-21`, which measured `Q119`'s null as a missing
## `node_paths=` attribute on the node line, not as the hand-authored scene.
@export var target: Node3D
@export var camera: Camera3D

## The render layer the car's own meshes go on while a view hides them, and
## which that view's camera leaves out of its cull mask. No other layer user
## takes bit 20 (`GeneratedLayer.FAR_VISUAL_LAYER` is bit 2).
const TARGET_LAYER: int = 1 << 19

@export var profile: ChaseProfile
## The other framings OPTIONS → DISPLAY offers (`Q274`), keyed by
## `ControlOptions.CAMERAS`; `profile` is the near one and stands in for any
## code missing here, so the dev scenes' rigs drive on it whatever was picked.
@export var views: Dictionary[String, ChaseProfile] = {}
## Where the look-back button is read from. A `NodePath` to the `InputRouter`
## autoload rather than its global name, for `VehicleController.input_path`'s
## reason (`Q119`); a rig with no router simply never looks back.
@export var input_path: NodePath = ^"/root/InputRouter"

var _input: Node = null
var _yaw: float = 0.0
## Speed at which the FOV boost is fully applied. Seeded from the profile and
## overridden by a VehicleController target's own HandlingProfile — see
## chase_profile.gd's fov_full_kph for which of those the shipped scenes use.
var _fov_full_kph: float = 0.0
## The framing in force: `profile`, or the one `use_view` picked.
var _view: ChaseProfile = null
## How the driver's look is followed (`Q320`), or null where the table did
## not load: then the rig looks ahead and behind, as before it.
var _look: LookProfile = null
## Where the rig is looking off straight ahead, in degrees: `x` to the right,
## `y` up. Eased onto the router's `look_yaw_deg` and `look_pitch_deg`.
var _looked: Vector2 = Vector2.ZERO


func _ready() -> void:
	_input = get_node_or_null(input_path)
	_look = load(LookProfile.PATH) as LookProfile
	if target == null or camera == null or profile == null:
		push_error("ChaseCamera needs target, camera and profile assigned.")
		set_physics_process(false)
		return

	# The profile ships no defaults, so a .tres missing a key reads as zero. These
	# two render perfectly while being wrong — a rig that never yaws, and a spring
	# arm collapsed into the car — which is why they are caught here and not left
	# to be noticed. vehicle_controller.gd guards its own profile the same way.
	for view: ChaseProfile in [profile] + views.values():
		assert(view.distance > 0.0, "ChaseProfile.distance is zero.")
		assert(view.follow_response > 0.0, "ChaseProfile.follow_response is zero.")
		assert(view.yaw_response > 0.0, "ChaseProfile.yaw_response is zero.")
		assert(view.fov_full_kph > 0.0, "ChaseProfile.fov_full_kph is zero.")
	# The car never blocks its own camera: a mounted anchor is inside its body
	# box.
	if target is CollisionObject3D:
		add_excluded_object((target as CollisionObject3D).get_rid())

	top_level = true
	_fov_full_kph = profile.fov_full_kph
	if target is VehicleController:
		_fov_full_kph = (target as VehicleController).top_speed_kph()
	_view = _profile_of(ControlOptions.camera())
	snap_to_target()


## Frame the car the way the player's pick (`ControlOptions.camera`) names, at
## once where this rig is chasing — a pick under the pause shows in the held
## frame — else from the next `snap_to_target`, under the menu's orbit.
func use_view() -> void:
	_view = _profile_of(ControlOptions.camera())
	if is_physics_processing():
		snap_to_target()


## Put the car back in the frame, for the menu's orbit round it.
func show_target() -> void:
	camera.cull_mask |= TARGET_LAYER


func _profile_of(code: String) -> ChaseProfile:
	return views.get(code, profile)


## A mounted view's whole pose: fixed to the body like a camera bolted to it,
## so it pitches and rolls with the car and the hood holds still in the frame.
## Looking back cuts to a lens on the tail facing the road behind
## (`look_back_m`), as in Forza: easing a turn through the filtered heading
## would make the hood lag the car in every corner.
## ⚠️ In step with the car only while physics interpolation is off: the body
## then draws where the tick put it. Turned on, this must move to `_process`
## and read `get_global_transform_interpolated()`.
func _mounted(look_back: bool) -> Transform3D:
	# To a side the lens turns where it stands (`Q320`); behind is still the cut.
	var turn := Basis(Vector3.UP, PI if look_back else -_look_yaw())
	var tilt := Basis(Vector3.RIGHT, deg_to_rad(_view.pitch_deg))
	var along: float = _view.look_back_m if look_back else -_view.forward_m
	var mount := Transform3D(turn * tilt, Vector3(0.0, _view.height, along))
	return target.global_transform.orthonormalized() * mount


## The point a chase rig hangs off: above the car's origin, and `forward_m` along
## its heading, levelled so a pitching body does not bob the view.
func _anchor() -> Vector3:
	var ahead: Vector3 = -target.global_basis.z
	ahead.y = 0.0
	if ahead.length_squared() > 0.0:
		ahead = ahead.normalized()
	return target.global_position + Vector3.UP * _view.height + ahead * _view.forward_m


## The look to a side this view allows, in radians, to the right positive.
func _look_yaw() -> float:
	return deg_to_rad(clampf(_looked.x, -_view.look_max_deg, _view.look_max_deg))


func _hide_target(hidden: bool) -> void:
	if not hidden:
		show_target()
		return
	# Walked on every hide, not once: some meshes are built after `_ready`, and
	# a snap is rare. Top-level meshes are the trail the car leaves in the
	# world — skid marks, smoke, sparks, the light streak — and stay in frame.
	for found: Node in target.find_children("*", "GeometryInstance3D", true, false):
		var mesh := found as GeometryInstance3D
		if not mesh.top_level:
			mesh.layers = TARGET_LAYER
	camera.cull_mask &= ~TARGET_LAYER


## Jump to the target instead of easing toward it, for a car that was teleported.
##
## `_ready` alone cannot cover the start line: `DriveLevel` is the scene root,
## so its `_ready` places the car *after* this one has read the authored
## transform, and the rig sat 1.5 km away at `f_004` for the first frame.
## `CityStreamer` measures from this rig's camera, so that frame unloaded every
## road chunk the harness had just held under the car, and they streamed back on
## whatever tick the disk allowed — the `f_045` drive parted from itself at tick
## 10 (`P5-9g`). Called by whoever teleports, and deliberately not from
## `VehicleController.place_at`: auto-right uses that too, and a snap there is a
## jolt on screen for a lift of centimetres.
func snap_to_target() -> void:
	_yaw = target.global_rotation.y
	_looked = Vector2.ZERO
	camera.rotation.x = 0.0
	# The whole pose the tick below settles on, not the car's origin alone: that
	# was `profile.height` under the anchor, so every snap eased up for a few
	# ticks, and the streamer measures from this camera.
	spring_length = _view.distance
	if _view.mounted:
		global_transform = _mounted(false)
	else:
		global_position = _anchor()
		global_rotation = Vector3(deg_to_rad(_view.pitch_deg), _yaw, 0.0)
	_hide_target(_view.hide_target)


func _physics_process(delta: float) -> void:
	# Look-back is a yaw flip rather than a second camera: it keeps the spring
	# arm's collision behaviour and costs nothing to hold.
	var look_back: bool = _input != null and _input.look_back
	var desired_yaw: float = target.global_rotation.y + (PI if look_back else 0.0)
	# Exponential rather than constant-rate, which is the whole of `Q98`: the
	# rate is proportional to the error, so a small steering correction barely
	# moves the rig while the look-back flip — a whole PI — still closes
	# promptly. `rotate_toward` gave both the same 401°/s and could express
	# neither. See chase_profile.gd for the arithmetic.
	# ⚠️ The direction of the look-back swing is set by the sign of the residual
	# yaw lag, because angle_difference returns -PI at exactly PI. Turning one way
	# swings the camera one way, which is what you want — but settled and straight
	# that residual is float noise, so two identical presses can swing opposite
	# ways. Harmless, and not worth a bias term that would lie about the frame.
	var yaw_error: float = angle_difference(_yaw, desired_yaw)
	_yaw = wrapf(_yaw + yaw_error * _closed(_view.yaw_response, delta), -PI, PI)

	# The driver's look (`Q320`), on a filter of its own: the one above is tuned
	# for the lag of a chase through a corner, and would make a look feel late.
	if _input != null and _look != null:
		var asked := Vector2(_input.look_yaw_deg, _input.look_pitch_deg)
		_looked = _looked.lerp(asked, _closed(_look.response, delta))
	# Up and down tilts the lens where it is and never the arm, which would
	# swing a chase view down into the road.
	camera.rotation.x = deg_to_rad(_looked.y)

	# Written every tick rather than at _ready, so a live edit to any dial takes
	# effect on the next frame — vehicle_controller.gd states that house rule.
	spring_length = _view.distance
	if _view.mounted:
		# The filtered yaw still runs underneath, so leaving for a chase view
		# swings from where the car points rather than from a stale heading.
		global_transform = _mounted(look_back)
	else:
		global_position = global_position.lerp(_anchor(), _closed(_view.follow_response, delta))
		# A chase view orbits the car on the look: the arm still casts, so a
		# wall beside the car pulls the lens in as one behind it does.
		global_rotation = Vector3(deg_to_rad(_view.pitch_deg), _yaw - _look_yaw(), 0.0)

	var kph: float = 0.0
	if target is VehicleController:
		kph = absf((target as VehicleController).forward_speed_kph())
	var fov: float = _view.fov_base + _view.fov_boost * clampf(kph / _fov_full_kph, 0.0, 1.0)
	if not is_equal_approx(fov, camera.fov):
		camera.fov = fov


## Fraction of a remaining gap a first-order filter closes over `delta` at rate
## `per_second`.
##
## ⚠️ **`1 - exp(-k·dt)`, not `k·dt`.** hud_drive.gd argues this at length for the
## acceleration bar: the linear form is only that curve's first-order
## approximation, it needs a clamp to stay under 1, and its effective time
## constant shortens as frames are dropped. Here delta is a fixed 1/60 so nothing
## drifts — but the two smoothers above are the same filter and there is no
## reason for them to be two different ones.
static func _closed(per_second: float, delta: float) -> float:
	return 1.0 - exp(-per_second * delta)
