extends Node
## The single source of player intent.
##
## Architectural rule (docs/ARCHITECTURE.md): no gameplay script reads raw
## input events. Everything reads this action set instead. That is what keeps
## touch, gamepad and keyboard from leaking into vehicle and UI code — and it is
## why the raw touch events below are handled *here*, in the one script the rule
## exempts, rather than in an overlay node that pushes values in.
##
## Sampled in _physics_process, not _process: Godot runs every physics step
## before idle processing, so a vehicle polling from _physics_process would
## otherwise read a sample one render frame stale — a guaranteed extra 16.7 ms
## of input latency, doubling whenever the render rate drops below the physics
## tick. Autoloads are the first children of root, so this runs before any
## gameplay node in the same tick.
##
## **Touch is two relative thumbs, and four of six actions** (`Q83`, `Q97`).
## The left zone steers; the right zone is one bipolar longitudinal axis,
## `accelerate` above the touch origin and `brake_reverse` below, and a pad
## beside it is the `handbrake` (`Q291`). A drag from the taxi, in the column
## between the zones, looks round, and down for `look_back` (`Q320`). `horn`
## has no touch home yet (`Q178`): the handset prices the gesture.
##
## **And the handset's own motion, where the player asks** (`Q321`): its turn
## steers (`Q330`; its roll where `gyro.tres` says so) and its turn and tip
## look, each switched on its own
## (`ControlOptions.gyro_steer`, `gyro_look`). The sensors are read here, as
## every raw input is.

## Steering, -1.0 (full left) to 1.0 (full right), as the device reads it: a key
## is 0 or 1 here. The car asks `steer_for()`, which shapes a key into a linear
## input first (`Q210`); this is the raw reading, for anything that wants it.
var steer: float = 0.0
## Whether the steering came last from a key, which `steer_for()` shapes, rather
## than a stick or a thumb, which it passes through (`Q210`). The input METHOD,
## never the device: a key press sets it, a stick past its dead zone or a
## steering thumb clears it. True until either, so a run driven through
## `Input.action_press` (`driver.gd`, the skidpad) steers as a key does; the
## skidpad's `--steer=analog` clears it.
var steer_from_keys: bool = true
## Whether the steering came last from a thumb, which `steer_for()` slews at
## speed (`TouchProfile.steer_attack_at_top_s`) where a stick passes through as
## it reads. Read only while `steer_from_keys` is false: set while a steering
## thumb is down, which clears that, and cleared by a key or a stick; the
## skidpad's `--steer=touch` sets it.
var steer_from_thumb: bool = false
## Throttle, 0.0 to 1.0.
var accelerate: float = 0.0
## Brake / reverse, 0.0 to 1.0.
var brake_reverse: float = 0.0
var handbrake: bool = false
var look_back: bool = false
## Where the driver looks, in degrees off straight ahead (`Q320`): to the
## RIGHT positive, and UP positive. A held key, a stick, a drag and the
## handset's motion summed, and held to `look.tres`'s `max_deg`; the camera
## eases onto it (`ChaseCamera`). Behind is `look_back`, never an angle here,
## and the up-down look is the handset's alone (`Q321`).
var look_yaw_deg: float = 0.0
var look_pitch_deg: float = 0.0
## The taxi's horn (`Q178`): held, so `TaxiHorn` sounds it on the press.
var horn: bool = false

## Forces full throttle whenever the brake is released. ⚠️ **No longer the touch
## default — `Q83` reversed it.** Touch drives the throttle for real, on the
## positive half of thumb 1's vertical axis, and pays no extra thumb rest for it
## because `brake_reverse` is the negative half of that same axis.
##
## Kept as the accessibility and one-handed option. Nothing sets it, so the
## `false` below is shipped behaviour on every scheme rather than a placeholder.
var auto_accelerate: bool = false

## A scripted driver's steering, throttle and brake (`Q328`, `Autopilot`),
## published in place of the devices' while one drives: x, y and z. As a stick
## reads, so `steer_for` neither shapes nor slews it.
var _script_axes: Vector3 = Vector3.ZERO
var _scripted: bool = false

# 🔴 **The driving thumb's sideways axis is the handbrake's** (`Q291`): slid
# onto the pad beside the pedals it pulls it, with a larger distance to enter
# than to leave (`TouchProfile.handbrake_*`), and nothing else may be put on
# that axis — the one part of the scheme a player learns by muscle memory.
# `look_back` is a drag down in the column between the zones (`Q320`); the
# steering thumb's vertical axis is still READ AND DISCARDED.

## Turns the mouse into a single synthetic finger. `--touch=mouse`; anything
## else, including nothing, leaves it off.
##
## ⚠️ **A development aid with a hard limit: one finger.** It can exercise the
## steering thumb or the driving thumb, never both at once, so it cannot see any
## defect that lives in the interaction between them — a zone claiming the wrong
## finger, or one thumb's release zeroing the other's axis. `verify_input.gd`
## covers the two-finger cases because this cannot, and `P0-3b`'s handset is
## still what settles whether the scheme is usable.
##
## Off by default, so shipped behaviour on every platform is unchanged. The
## alternative was `input_devices/pointing/emulate_touch_from_mouse` in
## `project.godot`, which would have changed desktop behaviour for everyone and
## collided with `free_look_camera.gd`'s mouse capture in the preview scenes.
const TOUCH_ARG: String = HudLayout.TOUCH_ARG

## ⚠️ **`Cmdline` is a `class_name`, and that is what makes naming it here safe.**
## The reader this replaced lived on the `DebugHud` autoload, and an autoload
## identifier does not exist for a `--script` tool: naming one here made this
## whole script uncompilable outside a running game, `verify_input.gd` then
## failed to build the router, aborted mid-function and never reached its own
## `quit()` — a hang, not a failure — so it was reached by path. A `class_name`
## resolves out of the class cache the import writes, which every tool has.

## The index a mouse-as-finger reports as. Negative because real touch indices
## start at 0, so no arrangement of fingers can collide with it.
const _MOUSE_INDEX: int = -2


## One thumb: which zone it may land in, and where it is now.
##
## ⚠️ **`origin` is where the finger LANDED, not the middle of the zone** —
## unless the player asked for controls that stand still (`fixed`, `Q239`). Both
## thumbs are relative (`Q83`) — that is what lets the rests stay fingertip-
## sized instead of needing a slider's travel area, which measured out at 20 px
## of clearance against the HUD.
class Thumb:
	extends RefCounted

	## The invisible Control that resolves this thumb's zone on the real screen.
	var zone: Control = null
	## This thumb's rest, where its control is drawn while it is up; and whether
	## the control stays there (`ControlOptions.FIXED`, `Q239`): the thumb is
	## then read from the rest's middle, wherever in the zone it landed.
	var home: Control = null
	var fixed: bool = false
	## The finger currently claiming this thumb, or -1 for none.
	var index: int = -1
	var origin: Vector2 = Vector2.ZERO
	var current: Vector2 = Vector2.ZERO

	func is_down() -> bool:
		return index != -1

	## Travel from the touch origin, in design units.
	func offset() -> Vector2:
		return current - origin

	## Claims this thumb for `finger` at `at`, and reports whether it took it.
	## Refuses where the thumb is already held: a second finger landing in a zone
	## that is already driving must not move the origin out from under the first.
	func claim(finger: int, at: Vector2) -> bool:
		if is_down() or zone == null or not zone.get_global_rect().has_point(at):
			return false
		index = finger
		origin = home.get_global_rect().get_center() if fixed and home != null else at
		current = at
		return true

	## Releases `finger` if it is the one holding this thumb.
	##
	## ⚠️ **`is_down()` first, because the "no finger" sentinel shares an integer
	## space with the finger indices.** Nothing reaches this with -1 today — real
	## indices start at 0 and the synthetic mouse is forced to `_MOUSE_INDEX` for
	## exactly this reason — but without the guard an unheld thumb would report
	## that it had released a finger it never had.
	func release(finger: int) -> bool:
		if not is_down() or index != finger:
			return false
		index = -1
		origin = Vector2.ZERO
		current = Vector2.ZERO
		return true

	## Follows `finger` to `at`. ⚠️ **No bounds check, and that is the point.**
	## A thumb sweeps an arc and may leave the rectangle it was claimed in
	## (`Q83`); the zone says where a finger is *claimed*, not where it is
	## confined. Clamping here would make full lock unreachable from a thumb that
	## landed near its zone's edge.
	func drag(finger: int, at: Vector2) -> bool:
		if index != finger:
			return false
		current = at
		return true


## The table as shipped, and `_touch` the copy this run reads, sized to the
## player's CONTROL SIZE and the screen (`Q276`) on `refresh_options`.
var _touch_table: TouchProfile = null
var _touch: TouchProfile = null
## The steering thumb's curve: a slid wheel's is the player's pick of
## `_touch`'s three (`Q223`), a spun wheel's its own `spin_curve`;
## read when the zones are built and on `refresh_options`, never per tick.
var _steer_curve: float = 1.0
## The touch wheel's position, -1.0 to 1.0, before its curve (`Q238`). Carried
## between touches: a lifted thumb leaves it where it was, `steer_for` returns
## it to centre as the car rolls, and a thumb landing again takes it up from
## there. Zero whenever anything but a thumb steers.
var _wheel: float = 0.0
## Where the wheel was as the steering thumb landed: its spin or slide adds
## to this. Zero on a slid fixed wheel, which is where the thumb is on it.
var _wheel_at_landing: float = 0.0
## Whether the steering thumb spins the wheel or slides across it (`Q251`), the
## player's pick: read on `refresh_options`, like the curve.
var _spin: bool = true
## How far round the wheel's middle a relative spinning thumb has gone since
## it landed on its twelve o'clock, in degrees, clockwise positive
## (`_go_round`). Not wrapped: a thumb that has been right round has turned it
## 360.
var _bearing_deg: float = 0.0
## A fixed spun wheel's push (`Q251`), read only while fixed and spun: where
## the thumb landed, and the way the rim moves clockwise under it there — up
## on the wheel's left, right along its top — so a straight stroke along it
## turns the wheel, from where it was, by its length.
var _landed_at: Vector2 = Vector2.ZERO
var _push_along: Vector2 = Vector2.RIGHT
## Landed outside the rim, the push is read as the rim moves under it there: a
## thumb twice as far out turns the wheel half as fast, as going round does.
## Inside, it is the thumb's own length, so a stroke up the wheel's left side
## reaches the lock.
var _push_scale: float = 1.0
## And the same wheel turned round its hub: each move's angle round it as a
## length along the drawn rim, summed, so a thumb going round keeps turning it
## where the straight push would fold back on itself.
var _round_px: float = 0.0
## The layer the zones stand on, kept so `rebuild_zones` can retire it.
var _zones: CanvasLayer = null
## The keyboard's input assist (`Q210`), or null when it did not load — then a
## key passes through as it reads, which is a car tuned against a linear input
## driven by a binary one, so it is an error, not a warning.
var _keys: KeyboardSteerProfile = null
## The key's shaped steering, carried between ticks: the ramp's own state.
var _key_steer: float = 0.0
var _steer_thumb: Thumb = Thumb.new()
var _drive_thumb: Thumb = Thumb.new()
## The handbrake pad (`Q291`): which way it stands from the driving thumb, -1
## left or 1 right, set as the zones are built so it follows a swap (`Q223`);
## whether the driving thumb is slid onto it; and the second finger holding it,
## or -1. Both let go with the driving thumb: the pad stands only under it.
var _pad_side: float = 0.0
var _pad_by_thumb: bool = false
var _pad_finger: int = -1
var _mouse_is_down: bool = false
## Whether `--touch=mouse` was passed. Resolved once: a command line does not
## change while the game runs.
var _mouse_is_a_finger: bool = false
## The look tables (`Q320`, `Q321`), or null where one did not load: then
## nothing looks, or no motion is read, and the rest drives on. `_gyro` is
## `_gyro_table` at the player's two sensitivities (`tune_gyro`, `Q329`).
var _look: LookProfile = null
var _gyro_table: GyroProfile = null
var _gyro: GyroProfile = null
## The finger dragging the view, or -1; where it landed and where it is; and
## whether it is far enough down to look behind (two bars, `back_enter_px`).
var _look_finger: int = -1
var _look_origin: Vector2 = Vector2.ZERO
var _look_current: Vector2 = Vector2.ZERO
var _look_behind: bool = false
## The pause button's place, which takes no look drag: a tap there is a pause.
## And the recentre button's (`Q329`), while the handset's motion is read.
var _pause_spot: Control = null
var _recentre_spot: Control = null
## The player's two motion picks, read on `refresh_options`.
var _gyro_steers: bool = false
var _gyro_looks: bool = false
## The handset's left-right look, summed from its turning; and the resting
## tip its up-down look is read against, unknown until a first sample.
var _gyro_yaw_deg: float = 0.0
var _gyro_rest_deg: float = 0.0
var _gyro_rest_known: bool = false
## The handset's roll as last read, and the roll that is the wheel's centre:
## level until the player recentres on another (`recentre_handset`, `Q329`).
var _gyro_roll_deg: float = 0.0
var _gyro_zero_deg: float = 0.0
## The handset's turn as the steering reads it (`GyroProfile.steer_by_turn`,
## `Q330`): summed on its own, apart from the look's, and held.
var _gyro_turn_deg: float = 0.0
## Whether the engine hands the sensors over in the device's own frame, not
## the screen's as it is held: Godot 4.8 on iOS, which asks a window its app
## delegate never holds for the screen's turn (`Q321`). And the landscape the
## handset is then held in (`GyroProfile.side_after`), 0 before a sample.
var _gyro_device_frame: bool = OS.has_feature("ios")
var _gyro_side: int = 0


func _ready() -> void:
	_keys = load(KeyboardSteerProfile.PATH) as KeyboardSteerProfile
	if _keys == null or not _keys.usable():
		push_error("input: %s did not load or has a zero ramp" % KeyboardSteerProfile.PATH)
		_keys = null
	_look = load(LookProfile.PATH) as LookProfile
	if _look == null or not _look.usable():
		push_error("input: %s did not load or has a zero key" % LookProfile.PATH)
		_look = null
	_gyro_table = load(GyroProfile.PATH) as GyroProfile
	if _gyro_table == null or not _gyro_table.usable():
		push_error("input: %s did not load or has a zero key" % GyroProfile.PATH)
		_gyro_table = null
	_gyro = _gyro_table
	_build_zones()
	_mouse_is_a_finger = Cmdline.value(TOUCH_ARG).to_lower() == "mouse"


## A paused tree sends this no input, so a finger lifted over the pause menu
## would never be released and the thumb would hold its last steer or throttle
## into the resume. Both are let go as the pause starts: the player's thumbs
## land afresh after it.
func _notification(what: int) -> void:
	if what != NOTIFICATION_PAUSED:
		return
	_steer_thumb.release(_steer_thumb.index)
	_drive_thumb.release(_drive_thumb.index)
	_release_pad()
	_release_look()
	_mouse_is_down = false
	# And a held key ramps afresh after it, never from where the pause found it.
	_key_steer = 0.0
	_wheel = 0.0
	# The handset was moved to read the menu: the drive resumes looking ahead,
	# level at however it is held then, and the wheel at centre on that hold.
	_forget_handset_look()
	_gyro_turn_deg = 0.0


## Resolve the two touch zones onto the real screen, as Controls.
##
## 🔴 **The geometry comes from `hud_layout.tres` and is placed by
## `HudLayout`'s own placer**, never re-derived here. The zones have to land in
## the same frame the layout reserves — same anchor rule, same safe-area inset —
## or a thumb rest that the HUD is keeping clear and the zone it sits inside
## disagree by the width of a notch. That is invisible at a desk and wrong on
## exactly one device.
##
## ⚠️ **Controls rather than arithmetic.** Anchors mean the engine re-resolves
## every zone on a rotation or a window resize, and `get_global_rect()` is then
## the answer; a cached rect would be a second copy of the layout with its own
## staleness. They are `MOUSE_FILTER_IGNORE` and never drawn here, so this
## costs no draw call; the HUD draws the sticks over them (`TouchSticks`, `Q204`).
##
## ⚠️ **A CanvasLayer of its own, not the HUD's.** `--hud=off` frees the HUD
## outright (`hud.gd`), and a touch layer parented to it would take the
## player's steering with it — including on `P3-9`'s no-arrow acceptance drive,
## which is a *driving* test that turns the HUD off.
func _build_zones() -> void:
	var layout: HudLayout = HudLayout.for_device()
	_touch_table = load(TouchProfile.PATH) as TouchProfile
	if layout == null or _touch_table == null:
		# Warned rather than fatal: keyboard and gamepad are unaffected and the
		# game is still playable, which is the honest state to leave a desktop
		# run in. On a handset it is fatal in practice, and the warning is what
		# says so.
		push_warning(
			"input: no touch zones this run; the layout or %s did not load" % TouchProfile.PATH
		)
		_touch_table = null
		_touch = null
		return
	refresh_options()

	# First, before any root is inset: the menu, the HUD and these zones all lay
	# out in the frame the table is written in (`Q204`). The desk table's is the
	# project's own, so this is a no-op there.
	layout.apply_scale(get_tree())

	var canvas := CanvasLayer.new()
	canvas.name = "TouchZones"
	add_child(canvas)
	_zones = canvas

	# The same root the HUD builds, from the same function: the zones have to
	# resolve in the frame the rests were reserved in, and that frame is the root
	# as much as it is the inset.
	var root: Control = HudLayout.safe_root(canvas)

	_steer_thumb.zone = _zone(layout, root, "SteerZone", layout.steer_zone())
	_drive_thumb.zone = _zone(layout, root, "DriveZone", layout.drive_zone())
	_steer_thumb.home = _rest(layout, root, "SteerRest", layout.steer_rest())
	_drive_thumb.home = _rest(layout, root, "DriveRest", layout.drive_rest())
	_pause_spot = (
		_rest(layout, root, "PauseSpot", layout.pause) if layout.pause.has_area() else null
	)
	_recentre_spot = (
		_rest(layout, root, "RecentreSpot", layout.recentre) if layout.recentre.has_area() else null
	)
	_place_pad()


## Read the player's steering pick again (`ControlOptions`): the options menu
## changed it, at boot or over a paused drive.
func refresh_options() -> void:
	# From each thumb's next landing: one that is down keeps the origin it has.
	var fixed: bool = ControlOptions.anchor() == ControlOptions.FIXED
	_steer_thumb.fixed = fixed
	_drive_thumb.fixed = fixed
	_spin = ControlOptions.wheel() == ControlOptions.SPIN
	if _touch_table != null:
		# Sized afresh from the table, never from the last copy: a pick made
		# twice must not compound (`Q276`). At 1 the table itself, as before.
		var size: float = _touch_table.size_for(
			ControlOptions.touch_size(), ControlOptions.screen_height_in()
		)
		_touch = _touch_table if is_equal_approx(size, 1.0) else _touch_table.scaled(size)
		_steer_curve = _touch.curve_for(ControlOptions.steering(), _spin)
	_place_pad()
	tune_gyro(ControlOptions.gyro_steer_sense(), ControlOptions.gyro_look_sense())
	use_gyro(ControlOptions.gyro_steer(), ControlOptions.gyro_look())


## The handbrake pad's side, the player's pick or `touch.tres`' (`Q293`). A
## pad held on the old side lets go: it is no longer under the finger.
func _place_pad() -> void:
	var side: float = 1.0 if ControlOptions.handbrake_on_right() else -1.0
	if side != _pad_side:
		_release_pad()
	_pad_side = side


## Build the zones afresh: the thumbs swapped sides (`Q223`). Both thumbs are
## let go first, since a finger held in a zone that has moved is in neither.
## Freed at once, not queued: the new layer takes the old one's name.
func rebuild_zones() -> void:
	_steer_thumb.release(_steer_thumb.index)
	_drive_thumb.release(_drive_thumb.index)
	_release_pad()
	_release_look()
	_mouse_is_down = false
	if is_instance_valid(_zones):
		_zones.free()
	_zones = null
	_steer_thumb.zone = null
	_drive_thumb.zone = null
	_steer_thumb.home = null
	_drive_thumb.home = null
	_pause_spot = null
	_recentre_spot = null
	_wheel = 0.0
	_build_zones()


func _zone(layout: HudLayout, root: Control, zone_name: String, design: Rect2) -> Control:
	var zone := Control.new()
	zone.name = zone_name
	zone.mouse_filter = Control.MOUSE_FILTER_IGNORE
	# Out to the glass on the edges the zone reaches: a thumb landing in the
	# notch's strip still steers (`Q204`).
	layout.place_to_glass(root, zone, design)
	return zone


## A thumb's rest, placed as the HUD places the hint it draws there, so a fixed
## control reads from the middle of its own drawing.
func _rest(layout: HudLayout, root: Control, rest_name: String, design: Rect2) -> Control:
	var rest := Control.new()
	rest.name = rest_name
	rest.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layout.place(root, rest, design)
	return rest


## The steering thumb's landing point and where it is now, in canvas units, or
## an empty array while it is up. For the HUD's sticks, which draw it (`Q204`).
func steer_touch() -> PackedVector2Array:
	return _thumb_points(_steer_thumb)


## The same for the driving thumb.
func drive_touch() -> PackedVector2Array:
	return _thumb_points(_drive_thumb)


static func _thumb_points(thumb: Thumb) -> PackedVector2Array:
	if not thumb.is_down():
		return PackedVector2Array()
	return PackedVector2Array([thumb.origin, thumb.current])


## The handbrake pad beside the pedals (`Q291`), in canvas units, for the
## sticks to draw and a second finger to land in: from `handbrake_enter_px`
## out to its width on `_pad_side`, as tall as the pedals' travel both ways.
## An empty rect while the driving thumb is up, when there is no pad.
func handbrake_pad() -> Rect2:
	if _touch == null or not _drive_thumb.is_down():
		return Rect2()
	var near: float = _drive_thumb.origin.x + _pad_side * _touch.handbrake_enter_px
	var far: float = near + _pad_side * _touch.handbrake_width_px
	var travel: float = _touch.drive_travel_px
	return Rect2(
		Vector2(minf(near, far), _drive_thumb.origin.y - travel),
		Vector2(_touch.handbrake_width_px, travel * 2.0)
	)


## Which way the pad stands from the driving thumb: -1 left, 1 right.
func handbrake_side() -> float:
	return _pad_side


func _release_pad() -> void:
	_pad_by_thumb = false
	_pad_finger = -1


func _release_look() -> void:
	_look_finger = -1
	_look_behind = false


## Whether the handset steers and whether its turn and tip look
## (`Q321`), the player's two picks as `refresh_options` reads them. Neither
## without the table.
func use_gyro(steers: bool, looks: bool) -> void:
	steers = steers and _gyro != null
	looks = looks and _gyro != null
	if steers and not _gyro_steers:
		# The steering zone takes no touch from here: a thumb on it lets go,
		# and its wheel with it.
		_steer_thumb.release(_steer_thumb.index)
		_wheel = 0.0
	if looks != _gyro_looks:
		_forget_handset_look()
	if not steers:
		# Level is the wheel's centre again when the roll next steers, and
		# the hold it is switched on in when the turn does.
		_gyro_zero_deg = 0.0
		_gyro_turn_deg = 0.0
	_gyro_steers = steers
	_gyro_looks = looks


## The handset's motion at the player's two sensitivities, each one of
## `ControlOptions.SENSES` (`Q329`): `gyro.tres` itself at NORMAL.
func tune_gyro(steer_sense: String, look_sense: String) -> void:
	if _gyro_table == null:
		return
	_gyro = _gyro_table.tuned(steer_sense, look_sense)
	_gyro_zero_deg = clampf(_gyro_zero_deg, -_gyro.steer_lock_deg, _gyro.steer_lock_deg)
	_gyro_turn_deg = clampf(_gyro_turn_deg, -_gyro.steer_turn_lock_deg, _gyro.steer_turn_lock_deg)


## However the handset is held now is centre (`Q329`, the user's ask): the
## view straight ahead and level at the next sample, and, where the roll
## steers, the present roll the wheel's centre, to a lock's worth at most.
## Where the turn steers, its sum is dropped: the present hold is the centre.
func recentre_handset() -> void:
	_forget_handset_look()
	_gyro_turn_deg = 0.0
	if _gyro_steers:
		_gyro_zero_deg = clampf(_gyro_roll_deg, -_gyro.steer_lock_deg, _gyro.steer_lock_deg)


## Whether the handset's motion is read at all, and so whether there is
## anything to recentre.
func reads_handset() -> bool:
	return _gyro_steers or _gyro_looks


## Straight ahead and level, at however the handset is held at its next sample.
func _forget_handset_look() -> void:
	_gyro_yaw_deg = 0.0
	_gyro_rest_known = false
	look_pitch_deg = 0.0


## Read the sensors as an engine that gives them in the device's own frame
## does, or as one that gives the screen's: the platform's answer is the
## default, and this is `verify_look`'s way to grade the other at a desk.
func read_device_frame(device: bool) -> void:
	_gyro_device_frame = device
	_gyro_side = 0


## Where the handset's mark stands while the handset steers (`Q331`), on the
## screen: the wheel's place at the steering thumb's rest, and what a tap
## recentres on. Empty before the zones are built.
func handset_mark() -> Rect2:
	if _touch == null or _steer_thumb.home == null:
		return Rect2()
	var half: Vector2 = Vector2.ONE * _touch.wheel_radius_px
	return Rect2(_steer_thumb.home.get_global_rect().get_center() - half, half * 2.0)


## Whether the handset is steering (`Q321`): the sticks then draw no
## steering control, since the zone takes no thumb.
func gyro_steers() -> bool:
	return _gyro_steers


## Where a finger may land to drag the view (`Q320`): the column between the
## two thumb zones, top to bottom, the taxi in the middle of it — and not the
## pause button. Empty where the zones are not built.
func look_column() -> Rect2:
	if _steer_thumb.zone == null or _drive_thumb.zone == null:
		return Rect2()
	var one: Rect2 = _steer_thumb.zone.get_global_rect()
	var other: Rect2 = _drive_thumb.zone.get_global_rect()
	var left: float = minf(one.end.x, other.end.x)
	var right: float = maxf(one.position.x, other.position.x)
	var screen: Rect2 = get_viewport().get_visible_rect()
	return Rect2(left, screen.position.y, right - left, screen.size.y)


## Takes `finger` for the view where it may land (`anywhere` for a desk's
## mouse), and reports whether it did. One finger at a time, like a thumb.
func _claim_look(finger: int, at: Vector2, anywhere: bool) -> bool:
	if _look == null or _look_finger != -1:
		return false
	if not anywhere:
		if not look_column().has_point(at):
			return false
		if _pause_spot != null and _pause_spot.get_global_rect().has_point(at):
			return false
		if (
			reads_handset()
			and _recentre_spot != null
			and _recentre_spot.get_global_rect().has_point(at)
		):
			return false
	_look_finger = finger
	_look_origin = at
	_look_current = at
	_look_behind = false
	return true


## The steering the touch wheel gives, -1.0 to 1.0, under a thumb or left by
## one: the wheel's position through its curve (`_steer_curve`). It stays
## where a lifted thumb left it and comes back as the car rolls (`Q238`); 0
## while anything but a thumb steers.
func wheel_turn() -> float:
	if _touch == null:
		return 0.0
	return _touch.shape(_wheel, _steer_curve)


## How far round the drawn wheel is, -1.0 to 1.0 of its lock: its position,
## before the curve (`Q251`). The curve is the steering's, as a car's rack can
## be, never the wheel's: drawn through it, a wheel spun at a steady pace would
## creep and then race under the finger.
func wheel_position() -> float:
	return _wheel


## The middle of the wheel the steering thumb is on, in canvas units, for the
## sticks to draw it at: a radius below where the thumb landed, so the thumb is
## on its twelve o'clock (`Q238`); or, fixed, the rest's own middle (`Q239`).
## Means nothing while no thumb is down: the sticks ask only under one.
func wheel_centre() -> Vector2:
	if _touch == null or _steer_thumb.fixed:
		return _steer_thumb.origin
	return _steer_thumb.origin + Vector2(0.0, _touch.wheel_radius_px)


## Whether the steering thumb spins the wheel, or slides across it (`Q251`):
## the sticks' arrows say which.
func wheel_spins() -> bool:
	return _spin


## The radius the wheel is drawn at, which is the one a thumb is read on.
func wheel_radius_px() -> float:
	return _touch.wheel_radius_px if _touch != null else 0.0


## The degrees the drawn wheel turns at full lock: the angle a thumb goes round
## it for one, so the rim keeps up with the finger.
func wheel_lock_deg() -> float:
	return _touch.spin_lock_deg if _touch != null else 0.0


## How far each thumb may travel, for the sticks to draw: steer, then drive.
func travel_px() -> Vector2:
	if _touch == null:
		return Vector2.ZERO
	return Vector2(_touch.steer_travel_px, _touch.drive_travel_px)


## The one place in the project that reads raw input events.
##
## ⚠️ **Not marked handled.** The zones cover most of the lower screen and every
## Control in this project is `MOUSE_FILTER_IGNORE`, so swallowing events here
## would buy nothing and would silently break any UI that later wants a button.
func _input(event: InputEvent) -> void:
	# Before the touch guard: a desk without touch zones still has keys and sticks.
	_note_steer_method(event)
	if _touch == null:
		return

	var touch := event as InputEventScreenTouch
	if touch != null:
		_finger(touch.index, touch.position, touch.pressed)
		return

	var drag := event as InputEventScreenDrag
	if drag != null:
		_drag(drag.index, drag.position)
		return

	_mouse(event)


## Which input method steered last (`steer_from_keys`). Pressed past the
## action's dead zone only, so a stick resting off centre does not take the
## steering away from a player on the keys.
func _note_steer_method(event: InputEvent) -> void:
	# Pointer motion and touch arrive at hundreds a second and never steer here.
	if not (event is InputEventKey or event is InputEventJoypadMotion):
		return
	if not (event.is_action_pressed(&"steer_left") or event.is_action_pressed(&"steer_right")):
		return
	steer_from_keys = not event is InputEventJoypadMotion
	steer_from_thumb = false
	_wheel = 0.0


## The steering the car drives on (`Q210`): a stick's or a thumb's as it reads,
## and a key's shaped into a linear input — ramped from centre to full over the
## keyboard table's seconds, slower as the car nears its limiter
## (`speed_share`, its share of the limiter), and at `attack_s` when the car
## asks for the quick ramp (`quick`: drift mode, or a countersteer). Letting go,
## or easing to a smaller input on the same side, is not shaped: the car's own
## release ramp returns the wheel. A reversal ramps the whole way, as the car's
## rack did when it carried this ramp. Called once per physics tick, by the
## player's car alone: the ramp's state is the router's.
##
## A thumb is slewed at speed and never shaped (`steer_from_thumb`): it reads
## as it is at rest, and toward the limiter it may add lock no faster than the
## touch table's seconds to full, on the square of `speed_share` as the key's
## ramp is. Easing off and the quick ramp pass through.
##
## And a wheel a thumb let go of comes back here (`_return_wheel`, `Q238`): this
## is the one place the router is told the car's speed.
func steer_for(speed_share: float, quick: bool, delta: float) -> float:
	_return_wheel(speed_share, delta)
	var slewed: bool = steer_from_thumb and not steer_from_keys and _touch != null and not quick
	if not slewed and (not steer_from_keys or _keys == null):
		_key_steer = steer
		return steer
	if absf(steer) <= absf(_key_steer):
		# Easing off is the car's release. Across centre, only down to the new
		# magnitude: the rest of the way is a reversal, and that ramps.
		_key_steer = steer if steer * _key_steer >= 0.0 else signf(_key_steer) * absf(steer)
	if slewed:
		var slew_s: float = _touch.steer_attack_at_top_s * speed_share * speed_share
		# Under a tick to full there is nothing to slew.
		_key_steer = move_toward(_key_steer, steer, delta / slew_s) if slew_s > delta else steer
		return _key_steer
	var seconds: float = (
		_keys.attack_s
		if quick
		else lerpf(_keys.attack_s, _keys.attack_at_top_s, speed_share * speed_share)
	)
	if quick:
		_key_steer = move_toward(_key_steer, steer, delta / seconds)
		return _key_steer
	# The slow ramp moves the progress linearly and the input is its power
	# (`curve`); carried as the input, so a switch to or from the quick ramp
	# never jumps.
	var progress: float = _progress_of(_key_steer)
	progress = move_toward(progress, _progress_of(steer), delta / seconds)
	_key_steer = signf(progress) * pow(absf(progress), _keys.curve)
	return _key_steer


## Bring a wheel no thumb is holding back toward centre (`Q238`): in proportion
## to the car's speed, so it holds at a standstill and is all but at once at
## pace, where lifting the thumb is how a turn or a catch is ended. Linear in
## the wheel's position, so the steering itself falls away on the curve.
func _return_wheel(speed_share: float, delta: float) -> void:
	if _touch == null or _steer_thumb.is_down() or is_zero_approx(_wheel):
		return
	if _touch.steer_return_at_top_s <= 0.0:
		_wheel = 0.0
	else:
		_wheel = move_toward(_wheel, 0.0, delta * speed_share / _touch.steer_return_at_top_s)
	steer = wheel_turn()


## The steering thumb moved from `from` to `to`: keep how far round the
## wheel's middle it is (`Q251`): an angle on a relative wheel, a length along
## the rim on a fixed one. A slid wheel reads the thumb's sideways offset.
func _go_round(from: Vector2, to: Vector2) -> void:
	if not _spin:
		return
	# The whole move, not its two ends: a flick across the wheel between two
	# events reads as half a turn, either way round. ⚠️ A move the hub
	# swallows is not made up afterwards — a thumb drawn through it has the
	# wheel where it was, and goes round from there.
	var centre: Vector2 = wheel_centre()
	var nearest: Vector2 = Geometry2D.get_closest_point_to_segment(centre, from, to)
	if nearest.distance_to(centre) < _touch.wheel_hub_px:
		return
	if _steer_thumb.fixed:
		# The move's angle round the hub, as a length along the drawn rim, so
		# a steady circle of any size turns the wheel at the finger's pace.
		# Within `round_floor_px` its length along the rim instead, read as if
		# at the floor: an angle so close to the hub would jump.
		var mid: Vector2 = (from + to) * 0.5
		if mid.distance_to(centre) >= _touch.round_floor_px:
			_round_px += (from - centre).angle_to(to - centre) * _touch.wheel_radius_px
		else:
			_round_px += (
				(to - from).dot(push_along(mid, centre))
				* _touch.wheel_radius_px
				/ _touch.round_floor_px
			)
		return
	# Screen Y runs down, so a positive angle here is clockwise on the glass.
	_bearing_deg += rad_to_deg((from - centre).angle_to(to - centre))


## The way the rim moves clockwise under a thumb at `at` on a wheel round
## `centre`: square to the spoke out to it. Along the top, on the hub or at
## twelve o'clock exactly, that is to the right, as a slide is.
func push_along(at: Vector2, centre: Vector2) -> Vector2:
	var spoke: Vector2 = at - centre
	if spoke.length() < _touch.wheel_hub_px:
		return Vector2.RIGHT
	return spoke.normalized().rotated(PI * 0.5)


## The wheel the thumb that is down has, from where it was at the landing.
## Slid: the thumb's sideways offset, whatever its height (`Q243`). Spun and
## relative: its angle round the wheel's middle, full lock at
## `spin_lock_deg`, so the rim keeps up with the finger. Spun and fixed: its
## straight push from where it landed or its way round the hub, whichever has
## gone further, `push_travel_px` to full lock — a stroke straight up the
## wheel's left reaches the lock, which going round could not, and a circle
## round it keeps turning, which the straight push could not.
func _thumb_wheel() -> float:
	var turned: float
	if _spin and _steer_thumb.fixed:
		var pushed: float = (_steer_thumb.current - _landed_at).dot(_push_along) * _push_scale
		var along: float = pushed if absf(pushed) >= absf(_round_px) else _round_px
		turned = _touch.push_share(along)
	elif _spin:
		turned = _bearing_deg / _touch.spin_lock_deg
	else:
		turned = _touch.steer_share(_steer_thumb.offset().x)
	return clampf(_wheel_at_landing + turned, -1.0, 1.0)


## The slow ramp's progress that gives `input`, the inverse of its `curve`.
func _progress_of(input: float) -> float:
	return signf(input) * pow(absf(input), 1.0 / _keys.curve)


## The keyboard's input assist, for the skidpad's `--sweep=keyboard_steer.…`.
func keyboard_profile() -> KeyboardSteerProfile:
	return _keys


## The touch table as this run reads it, for the skidpad's `--sweep=touch.…`:
## the shipped one at NORMAL, a sized copy otherwise (`Q276`), which the next
## `refresh_options` replaces.
func touch_profile() -> TouchProfile:
	return _touch


## `--touch=mouse` only: one synthetic finger, pressed and dragged by the left
## button.
##
## ⚠️ **The flag is read once in `_ready`, never here.** A command line does not
## change while the game runs, and re-reading it would put a `PackedStringArray`
## copy and a `String` allocation on the mouse-motion path — which fires at the
## pointer's poll rate, several hundred times a second, on the one scheme this
## branch is not even for.
func _mouse(event: InputEvent) -> void:
	if not _mouse_is_a_finger:
		_mouse_looks(event)
		return

	var button := event as InputEventMouseButton
	if button != null and button.button_index == MOUSE_BUTTON_LEFT:
		_mouse_is_down = button.pressed
		_finger(_MOUSE_INDEX, button.position, button.pressed)
		return

	var motion := event as InputEventMouseMotion
	if motion != null and _mouse_is_down:
		_drag(_MOUSE_INDEX, motion.position)


## A desk's mouse drags the view as a finger does, from anywhere, on the left
## button (`Q320`): one gesture on both. ⚠️ Never the mouse a touch screen
## invents for each finger (`DEVICE_ID_EMULATION`): every thumb would look.
func _mouse_looks(event: InputEvent) -> void:
	if event.device == InputEvent.DEVICE_ID_EMULATION:
		return
	var button := event as InputEventMouseButton
	if button != null and button.button_index == MOUSE_BUTTON_LEFT:
		if button.pressed:
			_claim_look(_MOUSE_INDEX, button.position, true)
		elif _look_finger == _MOUSE_INDEX:
			_release_look()
		return
	var motion := event as InputEventMouseMotion
	if motion != null and _look_finger == _MOUSE_INDEX:
		_look_current = motion.position


## A finger arriving or leaving.
##
## ⚠️ **The steering zone is offered the finger first and a claim is exclusive**,
## so the two zones cannot both follow one touch even where the rects overlap.
## They do not overlap today — 800 design units apart on opposite edges — and
## the ordering is what keeps that a fact about the `.tres` rather than a fact
## the input code depends on.
func _finger(index: int, at: Vector2, pressed: bool) -> void:
	if not pressed:
		# Both are asked: a finger holds at most one, and which one is not worth
		# tracking separately when the answer is a comparison.
		_steer_thumb.release(index)
		if _drive_thumb.release(index):
			_release_pad()
		elif index == _pad_finger:
			_pad_finger = -1
		if index == _look_finger:
			_release_look()
		return
	# No steering thumb while the handset steers (`Q321`): its zone holds the
	# handset's mark, and a tap on that recentres (`Q331`).
	if _gyro_steers and handset_mark().has_point(at):
		recentre_handset()
		return
	if not _gyro_steers and _steer_thumb.claim(index, at):
		# A slid fixed wheel is where the thumb is on it, whatever it was left
		# at; every other, a fixed spun one included, takes the wheel up from
		# where it is (`Q251`).
		_wheel_at_landing = 0.0 if _steer_thumb.fixed and not _spin else _wheel
		_bearing_deg = 0.0
		_landed_at = at
		_push_along = push_along(at, wheel_centre())
		_push_scale = (
			_touch.wheel_radius_px / maxf(at.distance_to(wheel_centre()), _touch.wheel_radius_px)
		)
		_round_px = 0.0
		return
	if _drive_thumb.claim(index, at):
		return
	# Only once the driving thumb holds: a pad finger with no pedals under the
	# other thumb is a pedal thumb landing, which the zone has just refused.
	if _pad_finger == -1 and handbrake_pad().has_point(at):
		_pad_finger = index
		return
	# Last: a zone or the pad has refused it, so this is no driving finger.
	_claim_look(index, at, false)


func _drag(index: int, at: Vector2) -> void:
	var was: Vector2 = _steer_thumb.current
	if _steer_thumb.drag(index, at):
		_go_round(was, at)
		return
	if _drive_thumb.drag(index, at):
		return
	if index == _look_finger:
		_look_current = at


## A scripted driver takes the three axes from the next tick, until
## `release_script`: steering -1 to 1, throttle and brake 0 to 1.
func drive_by_script(steer_to: float, accelerate_to: float, brake_to: float) -> void:
	_script_axes = Vector3(steer_to, accelerate_to, brake_to)
	_scripted = true


## The devices have the car again.
func release_script() -> void:
	_scripted = false


func _physics_process(delta: float) -> void:
	steer = Input.get_axis(&"steer_left", &"steer_right")
	accelerate = Input.get_action_strength(&"accelerate")
	brake_reverse = Input.get_action_strength(&"brake_reverse")

	# 🔴 **Touch OVERRIDES the action map per axis; it does not replace it.**
	# `driver.gd` drives every scripted run through `Input.action_press`
	# (`--hold=accelerate@0.3+12.7`), so a router that computed these from touch
	# state unconditionally would read zero through every regression drive in
	# the repo — including `Q81`'s wrong-way route, which is the only evidence
	# that layer has. Per axis, and only while that axis's own finger is down.
	#
	# ⚠️ **And the touch values are merged HERE rather than fed through
	# `Input.action_press(action, strength)`**, which would have needed no
	# changes below. The action map cannot carry them: `project.godot` gives all
	# four axis actions `"deadzone": 0.2`, and `get_action_strength` returns 0
	# beneath it — so the first fifth of every thumb's travel would vanish, on a
	# control whose whole design is that small travel is available (`Q97`).
	if _steer_thumb.is_down():
		# From where the wheel was as the thumb landed (`Q238`): centre,
		# unless it landed on a wheel a standing car was still holding.
		_wheel = _thumb_wheel()
		steer = wheel_turn()
		steer_from_keys = false
		steer_from_thumb = true
	elif not is_zero_approx(_wheel):
		# The thumb lifted and the wheel is where it left it; `steer_for`
		# brings it back as the car rolls. A key or a stick takes the steering
		# and the wheel with it.
		if is_zero_approx(steer) and steer_from_thumb and not steer_from_keys:
			steer = wheel_turn()
		else:
			_wheel = 0.0
	if _drive_thumb.is_down():
		# One bipolar axis split into the two the vehicle reads (`Q83`), and
		# centre is coast — which is the lift-off `P0-5b/c/d` requires in order
		# to park the car at all.
		var longitudinal: float = _touch.drive_from(_drive_thumb.offset().y)
		accelerate = maxf(longitudinal, 0.0)
		brake_reverse = maxf(-longitudinal, 0.0)
		# Sideways onto the pad, whatever its height: the pedals keep reading.
		var onto_pad: float = _drive_thumb.offset().x * _pad_side
		var bar: float = _touch.handbrake_leave_px if _pad_by_thumb else _touch.handbrake_enter_px
		_pad_by_thumb = onto_pad >= bar

	if auto_accelerate and is_zero_approx(brake_reverse):
		accelerate = 1.0

	var moved := Vector4.ZERO
	if _gyro_steers or _gyro_looks:
		var gravity: Vector3 = Input.get_gravity()
		var rate: Vector3 = Input.get_gyroscope()
		if _gyro_device_frame:
			_gyro_side = GyroProfile.side_after(_gyro_side, gravity)
			gravity = GyroProfile.to_screen(gravity, _gyro_side)
			rate = GyroProfile.to_screen(rate, _gyro_side)
		moved = _gyro.motion(gravity, rate)
		_gyro_roll_deg = moved.x
	# The turn the steering reads is summed on every tick it is on, a key held
	# or not, so the wheel is where the handset is when the key lifts (`Q330`).
	if _gyro_steers and _gyro.steer_by_turn and moved != Vector4.ZERO:
		_gyro_turn_deg = _gyro.steer_turn_after(_gyro_turn_deg, moved.y, moved.w, delta)
	# The handset steers where nothing else is: a held key or a stick pushed
	# over still has the wheel (`Q321`). As it reads, like a stick: `steer_for`
	# shapes a key and slews a thumb, and this is neither.
	if _gyro_steers and is_zero_approx(steer):
		var roll_deg: float = wrapf(moved.x - _gyro_zero_deg, -180.0, 180.0)
		steer = _gyro.steer_from(_gyro_turn_deg if _gyro.steer_by_turn else roll_deg, moved.w)
		steer_from_keys = false
		steer_from_thumb = false

	if _scripted:
		steer = _script_axes.x
		accelerate = _script_axes.y
		brake_reverse = _script_axes.z
		steer_from_keys = false
		steer_from_thumb = false
		_wheel = 0.0

	# Held state, not `is_action_just_pressed`, which the engine documents as
	# unreliable in `_physics_process`; the controller ramps from the bool (Q83).
	handbrake = Input.is_action_pressed(&"handbrake") or _pad_by_thumb or _pad_finger != -1
	_sample_look(moved, delta)
	horn = Input.is_action_pressed(&"horn")


## Where the driver looks this tick (`Q320`): the two look keys or the stick,
## a drag, and the handset's turn, summed; and behind on the button, both keys
## together, or a drag pulled down. `moved` is the handset's motion this tick
## (`GyroProfile.motion`), zeros where it is not read.
func _sample_look(moved: Vector4, delta: float) -> void:
	var left: bool = Input.is_action_pressed(&"look_left")
	var right: bool = Input.is_action_pressed(&"look_right")
	look_back = Input.is_action_pressed(&"look_back") or (left and right)
	var yaw: float = 0.0
	if _look != null:
		yaw = Input.get_axis(&"look_left", &"look_right") * _look.key_deg
		if _look_finger != -1:
			var dragged: Vector2 = _look_current - _look_origin
			yaw += clampf(dragged.x / _look.drag_travel_px, -1.0, 1.0) * _look.drag_deg
			var bar: float = _look.back_leave_px if _look_behind else _look.back_enter_px
			_look_behind = dragged.y >= bar
			look_back = look_back or _look_behind
	if not _gyro_looks:
		look_pitch_deg = 0.0
	elif moved != Vector4.ZERO:
		# All zeros is a tick with no gravity read (`GyroProfile.motion`): the
		# look stays where the last sample left it, and no rest is learned from it.
		# The turn is summed and the tip is read against a rest: `motion` has
		# both square to the roll, so a rolled wheel turns neither (`Q321`).
		# Where the turn steers too, this sum is the glance and that one the
		# wheel (`Q330`).
		_gyro_yaw_deg = _gyro.yaw_after(_gyro_yaw_deg, moved.y, moved.w, delta)
		if not _gyro_rest_known:
			_gyro_rest_deg = moved.z
			_gyro_rest_known = true
		_gyro_rest_deg = _gyro.rest_after(_gyro_rest_deg, moved.z, delta)
		look_pitch_deg = _gyro.pitch_from(moved.z, _gyro_rest_deg)
	if _gyro_looks:
		yaw += _gyro_yaw_deg
	var most: float = _look.max_deg if _look != null else 0.0
	look_yaw_deg = clampf(yaw, -most, most)
