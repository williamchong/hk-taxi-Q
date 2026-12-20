extends "res://tools/verify_tool.gd"

## Looking round and the handset's motion (`Q320`, `Q321`), driven by synthetic
## fingers, keys and sensor readings: the router's look, the gyro's sums and
## the camera that follows them.
##
## `verify_input.gd`'s sibling, apart from it for its size (`Q319`), and built
## the same way: no region, a router of its own under the root, its `_input`
## and `_physics_process` called directly, and nothing named by `class_name`.
## Its header's warnings hold here, the first above all: **this tool CAN print
## `ok` having checked nothing**, so only `tools/check.sh` reads it.
##
## The sensors are fed through the engine's own `Input.set_gravity` and
## `set_gyroscope`, which a desk keeps; the first gyro check says so if not.

const RouterScript = preload("res://scripts/input/input_router.gd")
const TouchProfileScript = preload("res://scripts/input/touch_profile.gd")
const SettingsScript = preload("res://scripts/core/settings.gd")
const ControlOptionsScript = preload("res://scripts/input/control_options.gd")
const LookProfileScript = preload("res://scripts/input/look_profile.gd")
const GyroProfileScript = preload("res://scripts/input/gyro_profile.gd")
const ChaseCameraScript = preload("res://scripts/camera/chase_camera.gd")

const TICK: float = 1.0 / 60.0
const FINGER_A: int = 0
const FINGER_B: int = 1
const FINGER_C: int = 2
## Standard gravity, for a handset's sensor readings.
const G: float = 9.80665
## The check's own options file, as `verify_input.gd` has its own.
const SETTINGS_PATH: String = "user://verify_look_settings.cfg"
const WATCHDOG_S: float = 30.0

var _router: Node = null
var _touch: Resource = null
var _look: Resource = null
var _gyro: Resource = null


func _init() -> void:
	_run.call_deferred()
	_start_watchdog.call_deferred("verify_look", WATCHDOG_S)


func _run() -> void:
	await process_frame

	_touch = load(TouchProfileScript.PATH)
	_look = load(LookProfileScript.PATH)
	_gyro = load(GyroProfileScript.PATH)
	_expect(
		_look != null and _look.usable(), "look", "%s loads, every key set" % LookProfileScript.PATH
	)
	_expect(
		_gyro != null and _gyro.usable(), "gyro", "%s loads, every key set" % GyroProfileScript.PATH
	)
	if _touch == null or _look == null or _gyro == null:
		_fail("load", "a table did not load; nothing below was checked")
		_finish("verify_look")
		return
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS_PATH))
	SettingsScript.use_file(SETTINGS_PATH)
	# A relative, slid wheel, as `verify_input.gd`'s checks are.
	SettingsScript.set_anchor("relative")
	SettingsScript.set_wheel("slide")
	_router = RouterScript.new()
	_router.name = "LookRouterUnderTest"
	get_root().add_child(_router)
	# Two frames, for the zones' rects to resolve (`verify_input.gd`).
	await process_frame
	await process_frame

	_check_keys()
	_check_drag()
	_check_mouse()
	await _check_look_pause()
	_check_gyro_sums()
	# The roll's checks with the roll steering, then the turn's with the turn
	# (`Q330`): one key of the table, put back as it shipped.
	var by_turn: bool = _gyro.steer_by_turn
	_gyro.steer_by_turn = false
	_check_gyro_steer()
	await _check_gyro_look()
	_gyro.steer_by_turn = true
	_check_turn_steer()
	_gyro.steer_by_turn = by_turn
	await _check_camera()

	DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS_PATH))
	SettingsScript.use_file(SettingsScript.PATH)
	_router.queue_free()
	_finish("verify_look")


# ------------------------------------------------------------------ look ----


## The look keys (`Q320`): each asks for `key_deg` to its side, and both
## together look behind.
func _check_keys() -> void:
	_tick()
	_expect(
		is_zero_approx(_router.look_yaw_deg) and not _router.look_back,
		"look",
		"nothing held looks straight ahead"
	)
	Input.action_press(&"look_right")
	_tick()
	_expect(
		is_equal_approx(_router.look_yaw_deg, _look.key_deg) and not _router.look_back,
		"look",
		"the right look key asks for key_deg to the right"
	)
	Input.action_press(&"look_left")
	_tick()
	_expect(
		is_zero_approx(_router.look_yaw_deg) and _router.look_back,
		"look",
		"both look keys together look behind"
	)
	Input.action_release(&"look_right")
	_tick()
	_expect(
		is_equal_approx(_router.look_yaw_deg, -_look.key_deg) and not _router.look_back,
		"look",
		"the left look key asks for key_deg to the left"
	)
	Input.action_release(&"look_left")
	_tick()


## The look drag (`Q320`): from the column between the zones, relative to
## where it landed; down for behind on two bars. A look never steers and a
## driving thumb never looks.
func _check_drag() -> void:
	var column: Rect2 = _router.look_column()
	var steer_zone: Rect2 = _zone("SteerZone")
	var drive_zone: Rect2 = _zone("DriveZone")
	_expect(
		(
			column.has_area()
			and not column.intersects(steer_zone)
			and not column.intersects(drive_zone)
		),
		"look",
		"the look column stands between the two thumb zones, in neither"
	)
	# Where the taxi is drawn: the middle of the screen.
	var taxi: Vector2 = column.get_center()
	var half := Vector2(_look.drag_travel_px * 0.5, 0.0)
	_press(FINGER_C, taxi)
	_expect(
		is_zero_approx(_router.look_yaw_deg),
		"look",
		"a finger landing on the taxi looks nowhere yet"
	)
	_move(FINGER_C, taxi + half)
	_expect(
		is_equal_approx(_router.look_yaw_deg, _look.drag_deg * 0.5),
		"look",
		"dragged half its travel to the right, the view is half drag_deg to the right"
	)
	_expect(
		is_zero_approx(_steer()) and is_zero_approx(_router.accelerate),
		"look",
		"a look drag steers nothing and presses no pedal"
	)
	_move(FINGER_C, taxi - half * 20.0)
	_expect(
		is_equal_approx(_router.look_yaw_deg, -minf(_look.drag_deg, _look.max_deg)),
		"look",
		"a drag past its travel stops at drag_deg, left as right"
	)
	# Down for behind, on two bars.
	_move(FINGER_C, taxi + Vector2(0.0, _look.back_enter_px - 1.0))
	var before_bar: bool = _router.look_back
	_move(FINGER_C, taxi + Vector2(0.0, _look.back_enter_px))
	var at_bar: bool = _router.look_back
	_move(FINGER_C, taxi + Vector2(0.0, _look.back_leave_px))
	var held_between: bool = _router.look_back
	_move(FINGER_C, taxi + Vector2(0.0, _look.back_leave_px - 1.0))
	_expect(
		not before_bar and at_bar and held_between and not _router.look_back,
		"look",
		"dragged down to back_enter_px it looks behind, and holds until back under back_leave_px"
	)
	# A second finger in the column must not take the drag's origin.
	_move(FINGER_C, taxi + half)
	_press(FINGER_B, taxi + Vector2(0.0, 40.0))
	_expect(
		is_equal_approx(_router.look_yaw_deg, _look.drag_deg * 0.5),
		"look",
		"a second finger in the column leaves the first one's look where it is"
	)
	_lift(FINGER_B, taxi)
	# Both thumbs drive under a look: three fingers, three jobs.
	var steer_home: Vector2 = steer_zone.get_center()
	var drive_home: Vector2 = drive_zone.get_center()
	_press(FINGER_A, steer_home)
	_move(FINGER_A, steer_home + Vector2(_touch.steer_travel_px, 0.0))
	_press(FINGER_B, drive_home)
	_move(FINGER_B, drive_home + Vector2(0.0, -_touch.drive_travel_px))
	_expect(
		(
			is_equal_approx(_steer(), 1.0)
			and is_equal_approx(_router.accelerate, 1.0)
			and is_equal_approx(_router.look_yaw_deg, _look.drag_deg * 0.5)
		),
		"look",
		"both thumbs drive at full while a third finger holds a look"
	)
	_lift(FINGER_A, steer_home)
	_lift(FINGER_B, drive_home)
	_roll()
	_lift(FINGER_C, taxi)
	_expect(
		is_zero_approx(_router.look_yaw_deg) and not _router.look_back,
		"look",
		"lifted, the look asks for straight ahead again"
	)
	# A thumb in its own zone is a thumb, however far it is dragged.
	_press(FINGER_A, steer_home)
	_move(FINGER_A, taxi)
	_expect(
		is_zero_approx(_router.look_yaw_deg),
		"look",
		"a steering thumb dragged over the taxi does not look"
	)
	_lift(FINGER_A, taxi)
	_roll()
	# Outside the column and outside both zones is nowhere: above the steering
	# zone, where the HUD's own top row is.
	var above := Vector2(steer_home.x, steer_zone.position.y * 0.5)
	_press(FINGER_C, above)
	_move(FINGER_C, above + half)
	_expect(
		not column.has_point(above) and is_zero_approx(_router.look_yaw_deg),
		"look",
		"a finger landing above a thumb zone, outside the column, does not look"
	)
	_lift(FINGER_C, above)
	# The pause button is in the column on a handset's table: a stand-in for
	# it on the taxi, so this holds whichever table the run reads.
	var real_pause: Control = _router._pause_spot
	var pause := Control.new()
	get_root().add_child(pause)
	pause.position = taxi - Vector2(48.0, 48.0)
	pause.size = Vector2(96.0, 96.0)
	_router._pause_spot = pause
	_press(FINGER_C, taxi)
	_move(FINGER_C, taxi + half)
	_expect(
		is_zero_approx(_router.look_yaw_deg),
		"look",
		"a finger landing on the pause button does not look"
	)
	_lift(FINGER_C, taxi)
	_router._pause_spot = real_pause
	pause.free()


## A desk's mouse is the same drag (`Q320`), from anywhere, the steering zone
## included; the mouse a touch screen invents for each finger is not.
func _check_mouse() -> void:
	var home: Vector2 = _zone("SteerZone").get_center()
	var half := Vector2(_look.drag_travel_px * 0.5, 0.0)
	_mouse_button(home, true, 0)
	_mouse_move(home + half)
	_expect(
		is_equal_approx(_router.look_yaw_deg, _look.drag_deg * 0.5) and is_zero_approx(_steer()),
		"look",
		"a mouse dragged on the left button looks, from anywhere, and steers nothing"
	)
	_mouse_button(home, false, 0)
	_mouse_move(home + half * 2.0)
	_expect(is_zero_approx(_router.look_yaw_deg), "look", "a released mouse looks nowhere")
	# On a handset every thumb would turn the view.
	_mouse_button(home, true, InputEvent.DEVICE_ID_EMULATION)
	_mouse_move(home + half * 2.0)
	_expect(
		is_zero_approx(_router.look_yaw_deg),
		"look",
		"a touch screen's invented mouse does not look"
	)
	_mouse_button(home, false, InputEvent.DEVICE_ID_EMULATION)


## Held into a pause, the drag is let go with the thumbs: the paused tree
## never delivers its lift.
func _check_look_pause() -> void:
	var taxi: Vector2 = _router.look_column().get_center()
	_press(FINGER_C, taxi)
	_move(FINGER_C, taxi + Vector2(_look.drag_travel_px, _look.back_enter_px))
	var looked: bool = _router.look_back and not is_zero_approx(_router.look_yaw_deg)
	paused = true
	await process_frame
	paused = false
	_tick()
	_expect(
		looked and not _router.look_back and is_zero_approx(_router.look_yaw_deg),
		"look",
		"a look held into a pause is let go by the time it resumes"
	)
	_lift(FINGER_C, taxi)


# ------------------------------------------------------------------ gyro ----


## A handset's gravity reading, in its screen's frame: rolled `roll_deg`
## clockwise as the player sees it, its top edge tipped `tip_deg` away.
func _gravity(roll_deg: float, tip_deg: float) -> Vector3:
	var roll: float = deg_to_rad(roll_deg)
	var tip: float = deg_to_rad(tip_deg)
	return Vector3(sin(roll) * cos(tip), -cos(roll) * cos(tip), -sin(tip)) * G


## A screen-frame reading as iOS hands it over, in the device's own frame,
## for a handset held with its top to the player's right (`side` 1) or left
## (-1): the screen's up is the device's right or left.
func _in_device(reading: Vector3, side: int) -> Vector3:
	return Vector3(-reading.y * side, reading.x * side, reading.z)


## A turn to the RIGHT about the screen's upright at `dps`, as a gyroscope
## reads it on a handset held level: by the right hand, negative about y.
func _turning(dps: float) -> Vector3:
	return Vector3(0.0, -deg_to_rad(dps), 0.0)


## The sums a handset's motion is read with (`Q321`), with no sensor: the roll,
## the turn and the tip each come out of their own axis and no other.
func _check_gyro_sums() -> void:
	var level: Vector4 = _gyro.motion(_gravity(0.0, 0.0), Vector3.ZERO)
	_expect(
		is_zero_approx(level.x) and is_zero_approx(level.z) and is_equal_approx(level.w, 1.0),
		"gyro",
		"a handset held upright and level reads no roll, no tip, and is upright"
	)
	var held: Vector4 = _gyro.motion(_gravity(20.0, 40.0), Vector3.ZERO)
	_expect(
		absf(held.x - 20.0) < 0.001 and absf(held.z - 40.0) < 0.001,
		"gyro",
		"rolled 20 clockwise and tipped back 40, it reads both, each on its own"
	)
	_expect(
		absf(_gyro.motion(_gravity(-20.0, 40.0), Vector3.ZERO).x + 20.0) < 0.001,
		"gyro",
		"rolled the other way it reads the other sign"
	)
	# The wheel's own turning, about the screen's normal, is no look.
	var rolling: Vector4 = _gyro.motion(_gravity(20.0, 40.0), Vector3(0.0, 0.0, -2.0))
	_expect(
		is_zero_approx(rolling.y),
		"gyro",
		"turning the wheel has no rate about the screen's upright"
	)
	var turning: Vector4 = _gyro.motion(_gravity(0.0, 40.0), _turning(30.0))
	_expect(
		absf(turning.y - 30.0) < 0.001 and is_zero_approx(turning.x),
		"gyro",
		"a turn to the right about the screen's upright reads as one, and rolls nothing"
	)
	# The upright follows the roll: turned about it while rolled, the same.
	var rolled_up := Vector3(-sin(deg_to_rad(30.0)), cos(deg_to_rad(30.0)), 0.0)
	var both: Vector4 = _gyro.motion(_gravity(30.0, 0.0), rolled_up * -deg_to_rad(30.0))
	_expect(
		absf(both.y - 30.0) < 0.001,
		"gyro",
		"the upright is found from gravity, so a rolled handset's turn reads whole"
	)
	var flat: Vector4 = _gyro.motion(_gravity(20.0, 90.0 - _gyro.flat_deg * 0.5), Vector3.ZERO)
	_expect(
		is_zero_approx(flat.w) and is_zero_approx(_gyro.steer_from(20.0, flat.w)),
		"gyro",
		"a handset lying nearer flat than flat_deg steers nothing"
	)
	var half_lock: float = _gyro.steer_from(_gyro.steer_lock_deg * 0.5, 1.0)
	_expect(
		(
			is_zero_approx(_gyro.steer_from(_gyro.steer_dead_deg, 1.0))
			and is_equal_approx(_gyro.steer_from(_gyro.steer_lock_deg, 1.0), 1.0)
			and is_equal_approx(_gyro.steer_from(-_gyro.steer_lock_deg * 2.0, 1.0), -1.0)
			and half_lock > 0.0
			and half_lock < 1.0
		),
		"gyro",
		"the roll steers from its dead zone to full lock at steer_lock_deg, either way"
	)
	_expect(
		(
			is_zero_approx(_gyro.pitch_from(30.0 - _gyro.pitch_dead_deg, 30.0))
			and _gyro.pitch_from(20.0 - _gyro.pitch_dead_deg, 30.0) > 0.0
			and is_equal_approx(_gyro.pitch_from(-60.0, 30.0), _gyro.pitch_up_max_deg)
			and is_equal_approx(_gyro.pitch_from(89.0, 0.0), -_gyro.pitch_down_max_deg)
		),
		"gyro",
		"the top edge brought towards the player looks up past the dead zone, to a limit each way"
	)
	var summed: float = _gyro.yaw_after(0.0, 30.0, 1.0, 0.5)
	_expect(
		(
			is_equal_approx(summed, 30.0 * _gyro.look_gain * 0.5)
			and absf(_gyro.yaw_after(summed, 0.0, 1.0, _gyro.look_return_s * 10.0)) < 0.01
			and is_equal_approx(_gyro.yaw_after(0.0, 9000.0, 1.0, 1.0), _gyro.look_max_deg)
		),
		"gyro",
		"a turn sums at look_gain, a still handset's view comes back, and it stops at look_max_deg"
	)
	# Never still (`Q329`): shaken at twice the dead band, the view comes back.
	var shaken: float = 40.0
	var shake_dps: float = _gyro.look_dead_dps * 2.0
	for step: int in int(_gyro.look_return_s * 600.0):
		shaken = _gyro.yaw_after(shaken, shake_dps if step % 2 == 0 else -shake_dps, 1.0, TICK)
	_expect(
		absf(shaken) <= shake_dps * _gyro.look_gain * TICK + 0.01,
		"gyro",
		"a handset shaken over the dead band still comes back to straight ahead (%.2f)" % shaken
	)
	var low: Resource = _gyro.tuned(ControlOptionsScript.SENSE_LOW, ControlOptionsScript.SENSE_LOW)
	var high: Resource = _gyro.tuned(
		ControlOptionsScript.SENSE_HIGH, ControlOptionsScript.SENSE_HIGH
	)
	_expect(
		(
			_gyro.tuned(ControlOptionsScript.NORMAL, ControlOptionsScript.NORMAL) == _gyro
			and low.steer_lock_deg > _gyro.steer_lock_deg
			and high.steer_lock_deg < _gyro.steer_lock_deg
			and is_equal_approx(low.steer_lock_deg, _gyro.steer_lock_low_deg)
			and is_equal_approx(high.steer_lock_deg, _gyro.steer_lock_high_deg)
			and is_equal_approx(low.steer_turn_lock_deg, _gyro.steer_turn_lock_low_deg)
			and is_equal_approx(high.steer_turn_lock_deg, _gyro.steer_turn_lock_high_deg)
			and _gyro.steer_turn_lock_low_deg > _gyro.steer_turn_lock_deg
			and _gyro.steer_turn_lock_high_deg < _gyro.steer_turn_lock_deg
			and is_equal_approx(low.look_gain, _gyro.look_gain * _gyro.look_low_scale)
			and is_equal_approx(high.look_gain, _gyro.look_gain * _gyro.look_high_scale)
			and is_equal_approx(high.pitch_gain, _gyro.pitch_gain * _gyro.look_high_scale)
			and _gyro.look_low_scale < 1.0
			and _gyro.look_high_scale > 1.0
			and is_equal_approx(low.look_max_deg, _gyro.look_max_deg)
		),
		"gyro",
		"NORMAL is the table itself; LOW asks more roll and looks less far, HIGH the reverse"
	)
	_expect(
		(
			ControlOptionsScript.resolve_sense("HIGH", "low") == ControlOptionsScript.SENSE_HIGH
			and ControlOptionsScript.resolve_sense("", "low") == ControlOptionsScript.SENSE_LOW
			and ControlOptionsScript.resolve_sense("loud", "") == ControlOptionsScript.NORMAL
		),
		"gyro",
		"a sensitivity is the flag's, else the saved pick, else NORMAL"
	)
	_expect(
		(
			ControlOptionsScript.resolve_gyro("on", false, false)
			and not ControlOptionsScript.resolve_gyro("off", true, true)
			and ControlOptionsScript.resolve_gyro("", true, true)
			and not ControlOptionsScript.resolve_gyro("", true, false)
			and not ControlOptionsScript.resolve_gyro("", false, true)
		),
		"gyro",
		"a flag beats the pick, and a saved pick is off on a device with no sensor"
	)


## The router under a handset's turn where the turn steers (`Q330`): the
## look's own motion, summed degree for degree to the lock and held, alone or
## with the look on, at each sensitivity and in either frame.
func _check_turn_steer() -> void:
	var lock: float = _gyro.steer_turn_lock_deg
	var once: float = _gyro.steer_turn_after(0.0, 30.0, 1.0, 0.1)
	_expect(
		(
			absf(once - 3.0) < 0.001
			and is_zero_approx(_gyro.steer_turn_after(0.0, _gyro.steer_turn_dead_dps, 1.0, 1.0))
			and is_equal_approx(_gyro.steer_turn_after(0.0, 9000.0, 1.0, 1.0), lock)
			and is_equal_approx(_gyro.steer_turn_after(0.0, -9000.0, 1.0, 1.0), -lock)
			and _gyro.steer_turn_after(lock, 0.0, 1.0, 1.0) > lock * 0.9
			and (
				absf(_gyro.steer_turn_after(lock, 0.0, 1.0, _gyro.steer_turn_return_s * 10.0))
				< 0.01
			)
		),
		"gyro",
		"the steering's turn sums a degree for a degree, stops at the lock, and is held a second"
	)
	_router.use_gyro(true, false)
	Input.set_gravity(_gravity(0.0, 30.0))
	Input.set_gyroscope(_turning(lock * 1.2 / 0.5))
	for step: int in 30:
		_tick()
	_expect(
		is_equal_approx(_steer(), 1.0) and not _router.steer_from_keys,
		"gyro",
		"the turn steering, a turn to the right past steer_turn_lock_deg is full right lock"
	)
	_expect(
		is_zero_approx(_router.look_yaw_deg) and is_zero_approx(_router.look_pitch_deg),
		"gyro",
		"and with the look off it moves no view"
	)
	Input.set_gyroscope(Vector3.ZERO)
	for step: int in 60:
		_tick()
	_expect(_steer() > 0.9, "gyro", "held still for a second, the bend is held (%.2f)" % _steer())
	Input.set_gravity(_gravity(_gyro.steer_lock_deg, 30.0))
	_tick()
	_expect(_steer() > 0.9 and _steer() < 1.0, "gyro", "and a roll moves the wheel nowhere")
	Input.set_gravity(_gravity(0.0, 30.0))
	Input.set_gyroscope(_turning(-lock * 2.4 / 0.5))
	for step: int in 30:
		_tick()
	_expect(is_equal_approx(_steer(), -1.0), "gyro", "turned back and on to the left, full left")
	Input.set_gyroscope(Vector3.ZERO)
	_router.recentre_handset()
	_tick()
	_expect(is_zero_approx(_steer()), "gyro", "recentred, the present hold is the wheel's centre")
	# A tap on the handset's mark, in the wheel's place, is the same recentre
	# (`Q331`); the zone round it still takes no thumb and recentres nothing.
	var mark: Rect2 = _router.handset_mark()
	_router._gyro_turn_deg = lock
	var beside: Vector2 = mark.get_center() + Vector2(mark.size.x * 0.5 + 8.0, 0.0)
	_press(FINGER_A, beside)
	var kept: bool = _router._gyro_turn_deg > lock * 0.9
	_lift(FINGER_A, beside)
	_press(FINGER_A, mark.get_center())
	_expect(
		(
			mark.has_area()
			and kept
			and is_zero_approx(_router._gyro_turn_deg)
			and _router.steer_touch().is_empty()
		),
		"gyro",
		"a tap on the handset's mark recentres, and one beside it does nothing"
	)
	_lift(FINGER_A, mark.get_center())
	_router._gyro_turn_deg = lock
	_router.use_gyro(false, false)
	_router.use_gyro(true, true)
	_tick()
	_expect(is_zero_approx(_steer()), "gyro", "switched off and on, the wheel starts at centre")
	Input.set_gyroscope(_turning(20.0))
	for step: int in 30:
		_tick()
	_expect(
		_steer() > 0.3 and _router.look_yaw_deg > 15.0,
		"gyro",
		(
			"both on, one turn to the right steers right and looks right (%.2f, %.1f)"
			% [_steer(), _router.look_yaw_deg]
		)
	)
	Input.set_gyroscope(Vector3.ZERO)
	for step: int in int(_gyro.look_return_s * 600.0):
		_tick()
	_expect(
		_steer() > 0.2 and absf(_router.look_yaw_deg) < 0.01,
		"gyro",
		"held there, the view comes back and the wheel does not"
	)
	# The sensitivities: one summed turn at each.
	_router.use_gyro(true, false)
	_router._gyro_turn_deg = _gyro.steer_turn_lock_high_deg
	_tick()
	var normal: float = _steer()
	_router.tune_gyro(ControlOptionsScript.SENSE_HIGH, ControlOptionsScript.NORMAL)
	_tick()
	var high: float = _steer()
	_router.tune_gyro(ControlOptionsScript.SENSE_LOW, ControlOptionsScript.NORMAL)
	_tick()
	var low: float = _steer()
	_router.tune_gyro(ControlOptionsScript.NORMAL, ControlOptionsScript.NORMAL)
	_expect(
		high > 0.99 and low < normal and normal < high,
		"gyro",
		(
			"one turn is full lock at HIGH, less at NORMAL and less again at LOW (%.2f, %.2f, %.2f)"
			% [high, normal, low]
		)
	)
	# The device's own frame (iOS): a turn is a turn in either landscape.
	_router.read_device_frame(true)
	for side: int in [1, -1]:
		_router.use_gyro(false, false)
		_router.use_gyro(true, false)
		Input.set_gravity(_in_device(_gravity(0.0, 30.0), side))
		Input.set_gyroscope(_in_device(_turning(lock * 1.2 / 0.5), side))
		for step: int in 30:
			_tick()
		_expect(
			is_equal_approx(_steer(), 1.0),
			"gyro",
			(
				"device frame, top to the %s: a turn to the right is right lock"
				% ("right" if side == 1 else "left")
			)
		)
	Input.set_gyroscope(Vector3.ZERO)
	_router.use_gyro(false, false)
	_router.read_device_frame(false)


## The router under a handset's roll (`Q321`), fed through the engine's own
## sensor setters: off it does nothing, on it steers as a stick does, a held
## key still has the wheel, and the steering zone takes no thumb.
func _check_gyro_steer() -> void:
	var steer_home: Vector2 = _zone("SteerZone").get_center()
	var full_right: Vector3 = _gravity(_gyro.steer_lock_deg, 30.0)
	Input.set_gravity(full_right)
	Input.set_gyroscope(Vector3.ZERO)
	_tick()
	_expect(
		is_zero_approx(_steer()) and is_zero_approx(_router.look_yaw_deg),
		"gyro",
		"with both switches off a rolled handset steers nothing"
	)
	_expect(
		Input.get_gravity().is_equal_approx(full_right),
		"gyro",
		"the engine keeps the gravity it is set, so the checks below are fed"
	)

	_router.use_gyro(true, false)
	_tick()
	_expect(
		(
			is_equal_approx(_steer(), 1.0)
			and not _router.steer_from_keys
			and not _router.steer_from_thumb
		),
		"gyro",
		"switched on, a roll of steer_lock_deg is full right lock, read as a stick is"
	)
	_expect(
		is_equal_approx(_router.steer_for(1.0, false, TICK), 1.0),
		"gyro",
		"and the car is handed it as it reads, neither ramped nor slewed"
	)
	Input.set_gravity(_gravity(-_gyro.steer_lock_deg, 30.0))
	_tick()
	_expect(is_equal_approx(_steer(), -1.0), "gyro", "rolled the other way it is full left lock")
	_expect(
		is_zero_approx(_router.look_yaw_deg) and is_zero_approx(_router.look_pitch_deg),
		"gyro",
		"gyro steer alone looks nowhere"
	)
	Input.action_press(&"steer_right")
	_tick()
	_expect(is_equal_approx(_steer(), 1.0), "gyro", "a held steering key beats the handset's roll")
	Input.action_release(&"steer_right")
	Input.set_gravity(_gravity(0.0, 30.0))
	_press(FINGER_A, steer_home)
	_move(FINGER_A, steer_home + Vector2(_touch.steer_travel_px, 0.0))
	_expect(
		is_zero_approx(_steer()) and _router.steer_touch().is_empty() and _router.gyro_steers(),
		"gyro",
		"while the handset steers, the steering zone takes no thumb"
	)
	_lift(FINGER_A, steer_home)
	Input.set_gravity(_gravity(20.0, 90.0))
	_tick()
	_expect(is_zero_approx(_steer()), "gyro", "a handset lying flat steers nothing")
	# Switched on under a thumb that is steering, the thumb lets go.
	_router.use_gyro(false, false)
	Input.set_gravity(_gravity(0.0, 30.0))
	_press(FINGER_A, steer_home)
	_move(FINGER_A, steer_home + Vector2(_touch.steer_travel_px, 0.0))
	var thumbed: bool = is_equal_approx(_steer(), 1.0)
	_router.use_gyro(true, false)
	_tick()
	_expect(
		(
			thumbed
			and is_zero_approx(_steer())
			and _router.steer_touch().is_empty()
			and is_zero_approx(_router.wheel_position())
		),
		"gyro",
		"switched on under a steering thumb, the thumb lets go and its wheel is centred"
	)
	_lift(FINGER_A, steer_home)
	_router.use_gyro(false, false)
	_check_device_frame()
	_check_recentre()
	_check_sense()


## The recentre (`Q329`): however the handset is held is centre, for the view
## and the wheel; the wheel's to a lock at most, and level again once the roll
## is switched off. Its button's place takes no look drag while it is up.
func _check_recentre() -> void:
	var lock: float = _gyro.steer_lock_deg
	_router.use_gyro(true, true)
	Input.set_gyroscope(Vector3.ZERO)
	Input.set_gravity(_gravity(20.0, 30.0))
	_tick()
	var steering: bool = _steer() > 0.0
	_router._gyro_yaw_deg = 50.0
	Input.set_gravity(_gravity(20.0, 10.0))
	_tick()
	var looking: bool = _router.look_yaw_deg > 1.0 and _router.look_pitch_deg > 0.0
	_router.recentre_handset()
	_tick()
	_expect(
		(
			steering
			and looking
			and is_zero_approx(_steer())
			and is_zero_approx(_router.look_yaw_deg)
			and is_zero_approx(_router.look_pitch_deg)
		),
		"gyro",
		"recentred, a rolled, turned and tipped hold steers nothing and looks straight and level"
	)
	Input.set_gravity(_gravity(20.0 + lock, 10.0))
	_tick()
	var right: bool = is_equal_approx(_steer(), 1.0)
	Input.set_gravity(_gravity(20.0 - lock, 10.0))
	_tick()
	_expect(
		right and is_equal_approx(_steer(), -1.0),
		"gyro",
		"and a lock's roll either side of that hold is full lock"
	)
	Input.set_gravity(_gravity(lock * 2.0, 10.0))
	_tick()
	_router.recentre_handset()
	_tick()
	_expect(
		is_equal_approx(_steer(), 1.0),
		"gyro",
		"recentred two locks over, the centre moves one lock and no further"
	)
	_router.use_gyro(false, true)
	_router.use_gyro(true, true)
	Input.set_gravity(_gravity(0.0, 10.0))
	_tick()
	_expect(
		is_zero_approx(_steer()),
		"gyro",
		"the roll switched off and on, level is the wheel's centre again"
	)
	# The button's place, stood on the taxi as the pause's stand-in is.
	var taxi: Vector2 = _router.look_column().get_center()
	var real_spot: Control = _router._recentre_spot
	var spot := Control.new()
	get_root().add_child(spot)
	spot.position = taxi - Vector2(48.0, 48.0)
	spot.size = Vector2(96.0, 96.0)
	_router._recentre_spot = spot
	_press(FINGER_C, taxi)
	_move(FINGER_C, taxi + Vector2(_look.drag_travel_px * 0.5, 0.0))
	var held_off: bool = is_zero_approx(_router.look_yaw_deg)
	_lift(FINGER_C, taxi)
	_router.use_gyro(false, false)
	_press(FINGER_C, taxi)
	_move(FINGER_C, taxi + Vector2(_look.drag_travel_px * 0.5, 0.0))
	_expect(
		held_off and _router.look_yaw_deg > 0.0,
		"gyro",
		"a finger on the recentre button does not look; with no motion read, the place is the drag's"
	)
	_lift(FINGER_C, taxi)
	_router._recentre_spot = real_spot
	spot.free()


## The router at the player's sensitivities (`Q329`): HIGH's lock is full
## lock, LOW's is NORMAL's roll short of it, and NORMAL is the table again.
func _check_sense() -> void:
	_router.use_gyro(true, false)
	Input.set_gyroscope(Vector3.ZERO)
	Input.set_gravity(_gravity(_gyro.steer_lock_high_deg, 30.0))
	_tick()
	var normal: float = _steer()
	_router.tune_gyro(ControlOptionsScript.SENSE_HIGH, ControlOptionsScript.NORMAL)
	_tick()
	var high: float = _steer()
	_router.tune_gyro(ControlOptionsScript.SENSE_LOW, ControlOptionsScript.NORMAL)
	_tick()
	var low: float = _steer()
	_router.tune_gyro(ControlOptionsScript.NORMAL, ControlOptionsScript.NORMAL)
	_tick()
	_expect(
		(
			is_equal_approx(high, 1.0)
			and low < normal
			and normal < high
			and is_equal_approx(_steer(), normal)
		),
		"gyro",
		(
			"one roll is full lock at HIGH, less at NORMAL and less again at LOW (%.2f, %.2f, %.2f)"
			% [high, normal, low]
		)
	)
	_router.use_gyro(false, false)


## The router on an engine that gives the sensors in the device's own frame
## (iOS, `Q321`): either landscape steers and looks as the screen's frame
## does, and a roll past a quarter turn keeps its side.
func _check_device_frame() -> void:
	_router.read_device_frame(true)
	_router.use_gyro(true, true)
	for side: int in [1, -1]:
		var held: String = "top to the %s" % ("right" if side == 1 else "left")
		# Off and on: the look starts from straight ahead on each side.
		_router.use_gyro(true, false)
		_router.use_gyro(true, true)
		Input.set_gyroscope(Vector3.ZERO)
		Input.set_gravity(_in_device(_gravity(0.0, 30.0), side))
		_tick()
		_expect(
			is_zero_approx(_steer()),
			"gyro",
			"device frame, %s: a level landscape hold steers nothing" % held
		)
		Input.set_gravity(_in_device(_gravity(_gyro.steer_lock_deg, 30.0), side))
		_tick()
		var right: bool = is_equal_approx(_steer(), 1.0)
		Input.set_gravity(_in_device(_gravity(-_gyro.steer_lock_deg, 30.0), side))
		_tick()
		_expect(
			right and is_equal_approx(_steer(), -1.0),
			"gyro",
			"device frame, %s: a clockwise roll is right lock and the other left" % held
		)
		Input.set_gravity(_in_device(_gravity(100.0, 30.0), side))
		_tick()
		_expect(
			is_equal_approx(_steer(), 1.0),
			"gyro",
			"device frame, %s: rolled past a quarter turn the lock keeps its side" % held
		)
		Input.set_gravity(_in_device(_gravity(0.0, 30.0), side))
		Input.set_gyroscope(_in_device(_turning(30.0), side))
		_tick()
		_expect(
			_router.look_yaw_deg > 0.0 and is_zero_approx(_steer()),
			"gyro",
			"device frame, %s: a turn to the right looks right and steers nothing" % held
		)
	Input.set_gyroscope(Vector3.ZERO)
	_router.use_gyro(false, false)
	_router.read_device_frame(false)


## The router under a handset's turn and tip (`Q321`): alone, the thumbs steer
## as ever; with gyro steer on too, a roll moves no view and a turn steers
## nothing.
func _check_gyro_look() -> void:
	var steer_home: Vector2 = _zone("SteerZone").get_center()
	_router.use_gyro(false, true)
	Input.set_gravity(_gravity(_gyro.steer_lock_deg, 30.0))
	_tick()
	_expect(is_zero_approx(_steer()), "gyro", "gyro look alone does not steer on a roll")
	_press(FINGER_A, steer_home)
	_move(FINGER_A, steer_home + Vector2(_touch.steer_travel_px, 0.0))
	_expect(is_equal_approx(_steer(), 1.0), "gyro", "and the steering thumb steers under it")
	_lift(FINGER_A, steer_home)
	_roll()

	_router.use_gyro(true, true)
	_router._forget_handset_look()
	Input.set_gravity(_gravity(0.0, 30.0))
	_tick()
	# The wheel turned to its lock over half a second, about the screen's normal.
	Input.set_gyroscope(Vector3(0.0, 0.0, -deg_to_rad(_gyro.steer_lock_deg) / 0.5))
	for step: int in 30:
		Input.set_gravity(_gravity(_gyro.steer_lock_deg * float(step + 1) / 30.0, 30.0))
		_tick()
	_expect(
		(
			is_equal_approx(_steer(), 1.0)
			and is_zero_approx(_router.look_yaw_deg)
			and is_zero_approx(_router.look_pitch_deg)
		),
		"gyro",
		"both on, the wheel turned to its lock steers to it and moves the view nowhere"
	)
	Input.set_gravity(_gravity(0.0, 30.0))
	Input.set_gyroscope(_turning(20.0))
	for step: int in 30:
		_tick()
	# Summed and let back on each of the 30 ticks: a geometric sum.
	var kept: float = exp(-TICK / _gyro.look_return_s)
	var turned: float = 20.0 * _gyro.look_gain * TICK * (1.0 - pow(kept, 30.0)) / (1.0 - kept)
	_expect(
		absf(_router.look_yaw_deg - turned) < 0.01 and turned > 15.0 and is_zero_approx(_steer()),
		"gyro",
		"both on, a turn about the upright looks to the right at look_gain and steers nothing"
	)
	Input.set_gyroscope(Vector3.ZERO)
	for step: int in int(_gyro.look_return_s * 600.0):
		_tick()
	_expect(
		absf(_router.look_yaw_deg) < 0.01,
		"gyro",
		"held still, the view comes back to straight ahead"
	)
	# Tipped: the rest is the hold it started at, so this is a look up.
	Input.set_gravity(_gravity(0.0, 15.0))
	_tick()
	_expect(
		absf(_router.look_pitch_deg - (15.0 - _gyro.pitch_dead_deg) * _gyro.pitch_gain) < 0.2,
		"gyro",
		"the top edge brought 15 degrees towards the player looks up by that, less the dead zone"
	)
	_expect(is_zero_approx(_steer()), "gyro", "and a tip steers nothing")
	Input.set_gravity(_gravity(0.0, -50.0))
	_tick()
	_expect(
		is_equal_approx(_router.look_pitch_deg, _gyro.pitch_up_max_deg),
		"gyro",
		"the look up stops at pitch_up_max_deg"
	)
	# A drag and the handset sum, and stop at the look table's limit.
	var taxi: Vector2 = _router.look_column().get_center()
	_router._gyro_yaw_deg = _gyro.look_max_deg
	Input.set_gyroscope(_turning(20.0))
	_press(FINGER_C, taxi)
	_move(FINGER_C, taxi + Vector2(_look.drag_travel_px, 0.0))
	_expect(
		is_equal_approx(_router.look_yaw_deg, _look.max_deg),
		"gyro",
		"a drag and the handset's turn together stop at the look table's max_deg"
	)
	_lift(FINGER_C, taxi)
	# The handset is moved to read the pause menu: the drive resumes level.
	paused = true
	await process_frame
	paused = false
	Input.set_gyroscope(Vector3.ZERO)
	_tick()
	_expect(
		is_zero_approx(_router.look_yaw_deg) and is_zero_approx(_router.look_pitch_deg),
		"gyro",
		"after a pause the handset's look starts again from straight ahead and level"
	)

	# A tick with no gravity read holds the look, and teaches the rest nothing.
	_router._forget_handset_look()
	Input.set_gravity(_gravity(0.0, 30.0))
	_tick()
	Input.set_gravity(_gravity(0.0, 15.0))
	_tick()
	var held_pitch: float = _router.look_pitch_deg
	var held_rest: float = _router._gyro_rest_deg
	Input.set_gravity(Vector3.ZERO)
	_tick()
	_expect(
		(
			held_pitch > 0.0
			and is_equal_approx(_router.look_pitch_deg, held_pitch)
			and is_equal_approx(_router._gyro_rest_deg, held_rest)
		),
		"gyro",
		"a tick with no gravity read holds the look up and leaves the resting tip alone"
	)
	# Switched off and on, the look starts level at the hold it finds.
	_router.use_gyro(true, false)
	_router.use_gyro(true, true)
	Input.set_gravity(_gravity(0.0, 15.0))
	_tick()
	_expect(
		is_zero_approx(_router.look_pitch_deg),
		"gyro",
		"switched off and on again, the look is level at however the handset is held"
	)
	_router.use_gyro(false, false)
	Input.set_gravity(Vector3.ZERO)
	Input.set_gyroscope(Vector3.ZERO)
	_tick()
	_expect(
		is_zero_approx(_steer()) and is_zero_approx(_router.look_yaw_deg),
		"gyro",
		"switched off again, the handset does nothing"
	)


# ---------------------------------------------------------------- camera ----


## The camera under a look (`Q320`): a chase view orbits the car to the side
## asked, a mounted one turns its lens no further than its own limit, the lens
## alone tilts, and with nothing asked the rig stands where it always did.
func _check_camera() -> void:
	var target := Node3D.new()
	get_root().add_child(target)
	target.rotation.y = 0.5
	var rig: SpringArm3D = ChaseCameraScript.new()
	var lens := Camera3D.new()
	rig.add_child(lens)
	rig.target = target
	rig.camera = lens
	rig.profile = load("res://tuning/camera.tres")
	rig.input_path = _router.get_path()
	get_root().add_child(rig)
	rig._view = rig.profile
	rig.snap_to_target()
	_router.look_yaw_deg = 0.0
	_router.look_pitch_deg = 0.0
	_router.look_back = false
	rig._physics_process(TICK)
	var arm_pitch: float = deg_to_rad(rig.profile.pitch_deg)
	_expect(
		(
			is_equal_approx(rig.global_rotation.y, 0.5)
			and is_equal_approx(rig.global_rotation.x, arm_pitch)
			and is_zero_approx(lens.rotation.x)
		),
		"camera",
		"with no look asked the chase rig faces the car's heading at its own pitch"
	)
	_router.look_yaw_deg = 90.0
	rig._physics_process(TICK)
	var first: float = angle_difference(rig.global_rotation.y, 0.5)
	_expect(
		first > 0.0 and first < deg_to_rad(90.0) * 0.5,
		"camera",
		"a look asked for is eased onto, never jumped to"
	)
	_settle(rig)
	# Looking right, the lens faces the car's right: its own -Z along the car's +X.
	var facing: Vector3 = -rig.global_basis.z
	facing.y = 0.0
	_expect(
		facing.normalized().dot(target.global_basis.x) > 0.999,
		"camera",
		"looking 90 to the right, a chase view faces the car's right-hand side"
	)
	_router.look_yaw_deg = -_look.max_deg
	_router.look_pitch_deg = 12.0
	_settle(rig)
	var turned_left: float = angle_difference(0.5, rig.global_rotation.y)
	_expect(
		absf(turned_left - deg_to_rad(rig.profile.look_max_deg)) < 0.001,
		"camera",
		"a chase view turns as far as its own look_max_deg to the left"
	)
	_expect(
		(
			absf(lens.rotation.x - deg_to_rad(12.0)) < 0.001
			and is_equal_approx(rig.global_rotation.x, arm_pitch)
		),
		"camera",
		"a look up tilts the lens and leaves the arm's pitch alone"
	)
	# A mounted view turns where it stands, to its own smaller limit.
	var hood: Resource = load("res://tuning/camera_hood.tres")
	rig._view = hood
	rig.snap_to_target()
	_expect(is_zero_approx(lens.rotation.x), "camera", "a snap looks straight ahead again")
	_router.look_yaw_deg = _look.max_deg
	_router.look_pitch_deg = 0.0
	_settle(rig)
	facing = -rig.global_basis.z
	var turned: float = rad_to_deg(
		atan2(facing.dot(target.global_basis.x), facing.dot(-target.global_basis.z))
	)
	_expect(
		hood.look_max_deg < _look.max_deg and absf(turned - hood.look_max_deg) < 0.5,
		"camera",
		"the hood's lens turns right no further than the hood's own look_max_deg"
	)
	var stood: Vector3 = target.global_transform * Vector3(0.0, hood.height, -hood.forward_m)
	_expect(
		rig.global_position.distance_to(stood) < 0.001,
		"camera",
		"and stays where it is mounted while it turns"
	)
	for view: String in ["camera", "camera_far", "camera_hood", "camera_bumper"]:
		var table: Resource = load("res://tuning/%s.tres" % view)
		_expect(table.look_max_deg > 0.0, "camera", "%s.tres has a look_max_deg" % view)
	# In the tree's own tick: a spring arm places its child each step, and the
	# lens's tilt has to outlast that, since it is what the frame is drawn from.
	rig._view = rig.profile
	rig.snap_to_target()
	_router.set_physics_process(false)
	_router.look_yaw_deg = 0.0
	_router.look_pitch_deg = 12.0
	for step: int in 30:
		await physics_frame
	var tilted: Vector3 = lens.global_basis.z
	_expect(
		absf(rad_to_deg(asin(-tilted.y)) - (rig.profile.pitch_deg + 12.0)) < 0.5,
		"camera",
		"ticked by the tree, the lens looks 12 degrees above the arm's own pitch"
	)
	_router.look_pitch_deg = 0.0
	_router.set_physics_process(true)
	rig.free()
	target.free()


## Ten seconds of ticks: the rig's filters are closed by then.
func _settle(rig: SpringArm3D) -> void:
	for step: int in 600:
		rig._physics_process(TICK)


# --------------------------------------------------------------- helpers ----
#
# `verify_input.gd`'s, and for its reasons: the router's `_input` is called
# directly, so the events invented here stay out of the real queue.


func _zone(zone_name: String) -> Rect2:
	var control := _router.find_child(zone_name, true, false) as Control
	if control == null:
		_fail("zones", "the router built no %s" % zone_name)
		return Rect2()
	return control.get_global_rect()


func _mouse_button(at: Vector2, pressed: bool, device: int) -> void:
	var event := InputEventMouseButton.new()
	event.device = device
	event.button_index = MOUSE_BUTTON_LEFT
	event.position = at
	event.pressed = pressed
	_router._input(event)
	_tick()


func _mouse_move(to: Vector2) -> void:
	var event := InputEventMouseMotion.new()
	event.position = to
	_router._input(event)
	_tick()


func _press(index: int, at: Vector2) -> void:
	_send(index, at, true)


func _lift(index: int, at: Vector2) -> void:
	_send(index, at, false)


func _send(index: int, at: Vector2, pressed: bool) -> void:
	var event := InputEventScreenTouch.new()
	event.index = index
	event.position = at
	event.pressed = pressed
	_router._input(event)
	_tick()


func _move(index: int, to: Vector2) -> void:
	var event := InputEventScreenDrag.new()
	event.index = index
	event.position = to
	_router._input(event)
	_tick()


func _tick() -> void:
	_router._physics_process(TICK)


## A second at the limiter with no thumb down: a wheel left turned is back at
## centre (`Q238`).
func _roll() -> void:
	_router.steer_for(1.0, false, 1.0)
	_tick()


func _steer() -> float:
	return _router.steer
