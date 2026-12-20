class_name ControlOptions
extends RefCounted
## The player's picks that change how a drive handles or runs (`Q223`): the
## touch steering's response, whether the thumbs' controls stand still (`Q239`),
## whether the wheel is spun or slid (`Q251`), which thumb steers, how large
## the thumbs' controls are (`Q276`), whether the handset's motion steers or
## looks (`Q321`), and a phone's frame cap — and the drive's camera, though it
## is no control.
##
## ⚠️ **A dev flag beats a saved option**, as `Locale.language()` reads
## `--lang=` first: a scripted touch run must steer the same on every machine
## whatever was last picked in the menu on it, so `drive.sh` names both flags.
## The frame cap's flag is the engine's own `--max-fps` (`apply_frame_cap`).

## `--touch-steer=gentle|normal|sharp`.
const STEER_ARG: String = "--touch-steer="
## `--touch-side=left|right`: the side of the screen the STEERING thumb is on.
## Left is the scheme as first shipped, the pedals under the right thumb.
const SIDE_ARG: String = "--touch-side="

## `--touch-anchor=relative|fixed`: where the thumbs' controls stand (`Q239`).
const ANCHOR_ARG: String = "--touch-anchor="
## `--touch-wheel=spin|slide`: how the steering thumb turns the wheel (`Q251`).
const WHEEL_ARG: String = "--touch-wheel="
## `--camera-view=far|near|hood|bumper`: the drive's framing (`Q274`).
const CAMERA_ARG: String = "--camera-view="
## `--touch-size=small|normal|large`: the thumbs' controls' size (`Q276`).
const SIZE_ARG: String = "--touch-size="
## `--touch-handbrake=left|right|auto`: the side of the pedals the touch
## handbrake stands (`Q293`). `auto` is the default whatever was saved, so a
## scripted run reads the same on every machine.
const HANDBRAKE_ARG: String = "--touch-handbrake="
const HANDBRAKE_AUTO: String = "auto"
## `--gyro-steer=on|off` and `--gyro-look=on|off`: whether the handset's own
## motion steers, and whether it looks round (`Q321`). `on` holds where no
## sensor is too, so a desk frame and a check can ask for either.
const GYRO_STEER_ARG: String = "--gyro-steer="
const GYRO_LOOK_ARG: String = "--gyro-look="
const ON: String = "on"
const OFF: String = "off"
## `--gyro-steer-sense=low|normal|high` and `--gyro-look-sense=`: how much of
## the handset's motion is a full lock, and a look (`Q329`). Each a row of
## `gyro.tres`.
const GYRO_STEER_SENSE_ARG: String = "--gyro-steer-sense="
const GYRO_LOOK_SENSE_ARG: String = "--gyro-look-sense="
const SENSE_LOW: String = "low"
const SENSE_HIGH: String = "high"

const GENTLE: String = "gentle"
const NORMAL: String = "normal"
const SHARP: String = "sharp"
## In the order the menu offers them.
const STEERINGS: PackedStringArray = [GENTLE, NORMAL, SHARP]
## The handset's sensitivities, in the order the menu offers them.
const SENSES: PackedStringArray = [SENSE_LOW, NORMAL, SENSE_HIGH]
## Each control stands where its thumb lands and reads from there (`Q83`), the
## scheme as first shipped; or it stays at its rest and reads from its middle,
## so a thumb put down off-centre is already steering or on a pedal.
const RELATIVE: String = "relative"
const FIXED: String = "fixed"
const ANCHORS: PackedStringArray = [RELATIVE, FIXED]
## The wheel turns with the thumb's angle round its middle, the rim keeping up
## with the finger; or with the thumb's sideways offset alone, at any height.
## One or the other wherever the controls stand, never a switch between the two
## mid-stroke (`Q251`, reversing `Q243`'s).
const SPIN: String = "spin"
const SLIDE: String = "slide"
const WHEELS: PackedStringArray = [SPIN, SLIDE]
## Forza's ladder, outside in, in the order the menu offers them (`Q274`): two
## chase views — one further back and higher (`camera_far.tres`), the chase as
## first shipped (`camera.tres`) — then two fixed to the body: over the hood,
## and at the bumper with the car out of the frame. No cockpit or driver's
## view: the taxi has no interior.
const CAMERA_FAR: String = "far"
const CAMERA_NEAR: String = "near"
const CAMERA_HOOD: String = "hood"
const CAMERA_BUMPER: String = "bumper"
const CAMERAS: PackedStringArray = [CAMERA_FAR, CAMERA_NEAR, CAMERA_HOOD, CAMERA_BUMPER]
## The thumbs' controls' sizes (`Q276`).
const SIZE_SMALL: String = "small"
const SIZE_NORMAL: String = "normal"
const SIZE_LARGE: String = "large"
## In the order the menu offers them; each a factor in `touch.tres`.
const SIZES: PackedStringArray = [SIZE_SMALL, SIZE_NORMAL, SIZE_LARGE]
## Points to the inch on a phone's browser: a CSS pixel is about one, which
## the browser's `devicePixelRatio` (`screen_get_scale`) turns into screen
## pixels. Its own DPI is the desk's 96 times that ratio, which no phone is.
const WEB_POINTS_PER_IN: float = 160.0
const SIDE_LEFT: String = "left"
const SIDE_RIGHT: String = "right"
const MAX_FPS_SETTING: String = "application/run/max_fps"

## The cap the engine booted with, read at the first apply; -1 before it.
static var _boot_cap: int = -1
## The cap in force when the pause took the frame rate (`hold_frames`), 0 for
## none; -1 while nothing holds it.
static var _held_cap: int = -1


## The steering response this run drives with: one of `STEERINGS`.
static func steering() -> String:
	return resolve_steering(Cmdline.value(STEER_ARG), Settings.steering())


## Whether the thumbs swap sides this run: steering under the right thumb, the
## pedals under the left.
static func steer_on_right() -> bool:
	return resolve_steer_on_right(Cmdline.value(SIDE_ARG), Settings.steer_on_right())


## Where the thumbs' controls stand this run: one of `ANCHORS`.
static func anchor() -> String:
	return resolve_anchor(Cmdline.value(ANCHOR_ARG), Settings.anchor())


## `flag`, else `saved`, else FIXED (the user's call, 2026-11-18): the first
## that names one.
static func resolve_anchor(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in ANCHORS:
			return asked
	return FIXED


## How the steering thumb turns the wheel this run: one of `WHEELS`.
static func wheel() -> String:
	return resolve_wheel(Cmdline.value(WHEEL_ARG), Settings.wheel())


## The camera this run drives with: one of `CAMERAS`.
static func camera() -> String:
	return resolve_camera(Cmdline.value(CAMERA_ARG), Settings.camera())


## `flag`, else `saved`, else NEAR, the view as first shipped.
static func resolve_camera(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in CAMERAS:
			return asked
	return CAMERA_NEAR


## `flag`, else `saved`, else SPIN (the user's call, `Q251`).
static func resolve_wheel(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in WHEELS:
			return asked
	return SPIN


## `flag`, else `saved`, else NORMAL: the first that names a response. Apart
## from the readers so a check can ask without a command line.
static func resolve_steering(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in STEERINGS:
			return asked
	return NORMAL


## Whether the touch handbrake stands right of the pedals this run (`Q293`).
static func handbrake_on_right() -> bool:
	var table: TouchProfile = load(TouchProfile.PATH) as TouchProfile
	var inward: bool = table == null or table.handbrake_side == TouchProfile.INWARD
	return resolve_handbrake_on_right(
		Cmdline.value(HANDBRAKE_ARG), Settings.handbrake_side(), steer_on_right(), inward
	)


## `flag`, else `saved`, where either names a side — `auto` stops at the
## default — else `touch.tres`' side: towards the steering thumb (`inward`),
## or away from it.
static func resolve_handbrake_on_right(
	flag: String, saved: String, steer_right: bool, inward: bool
) -> bool:
	for asked: String in [flag.to_lower(), saved]:
		if asked == HANDBRAKE_AUTO:
			break
		if asked == SIDE_RIGHT:
			return true
		if asked == SIDE_LEFT:
			return false
	return steer_right == inward


## Whether this device has the sensors the gyro options read: a phone's own
## build. The engine reads none in a browser (4.8's web export has no sensor
## code), so the web build never offers them (`Q321`).
static func has_motion_sensors() -> bool:
	return OS.has_feature("android") or OS.has_feature("ios")


## Whether the handset's roll steers this run (`Q321`).
static func gyro_steer() -> bool:
	return resolve_gyro(Cmdline.value(GYRO_STEER_ARG), Settings.gyro_steer(), has_motion_sensors())


## Whether the handset's turn and tip look round this run (`Q321`).
static func gyro_look() -> bool:
	return resolve_gyro(Cmdline.value(GYRO_LOOK_ARG), Settings.gyro_look(), has_motion_sensors())


## How much roll is a full lock this run: one of `SENSES` (`Q329`).
static func gyro_steer_sense() -> String:
	return resolve_sense(Cmdline.value(GYRO_STEER_SENSE_ARG), Settings.gyro_steer_sense())


## How far the handset's turn and tip look this run: one of `SENSES`.
static func gyro_look_sense() -> String:
	return resolve_sense(Cmdline.value(GYRO_LOOK_SENSE_ARG), Settings.gyro_look_sense())


## `flag`, else `saved`, else NORMAL: the first that names a sensitivity.
static func resolve_sense(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in SENSES:
			return asked
	return NORMAL


## `flag` where it says on or off, else `saved` where there is a sensor to
## read: a pick carried to a device without one is off, never a dead control.
static func resolve_gyro(flag: String, saved: bool, sensors: bool) -> bool:
	match flag.to_lower():
		ON:
			return true
		OFF:
			return false
	return saved and sensors


## `flag` where it names a side, else `saved`.
static func resolve_steer_on_right(flag: String, saved: bool) -> bool:
	match flag.to_lower():
		SIDE_RIGHT:
			return true
		SIDE_LEFT:
			return false
	return saved


## The size the thumbs' controls are this run: one of `SIZES`.
static func touch_size() -> String:
	return resolve_touch_size(Cmdline.value(SIZE_ARG), Settings.touch_size())


## `flag`, else `saved`, else NORMAL: the first that names a size.
static func resolve_touch_size(flag: String, saved: String) -> String:
	for asked: String in [flag.to_lower(), saved]:
		if asked in SIZES:
			return asked
	return SIZE_NORMAL


## The physical height of the screen in inches, held as the game holds it
## (the shorter side, landscape), or 0 where it is not a phone or does not
## say: a desk's thumbs are a mouse, and a scripted run's frames must not
## depend on the screen it ran on (`Q27`). `TouchProfile.size_for` reads it.
static func screen_height_in() -> float:
	if not caps_frames():
		return 0.0
	var screen: Vector2i = DisplayServer.screen_get_size()
	var pixels: float = float(mini(screen.x, screen.y))
	var per_in: float = float(DisplayServer.screen_get_dpi())
	if OS.has_feature("web"):
		per_in = WEB_POINTS_PER_IN * DisplayServer.screen_get_scale()
	if pixels <= 0.0 or per_in <= 0.0:
		return 0.0
	return pixels / per_in


## Whether this run takes a frame cap at all: a phone, the app or its browser.
## A desk is uncapped (`SETTINGS.md`) and stays so.
static func caps_frames() -> bool:
	return Handset.is_phone(OS.has_feature)


## The caps a screen refreshing at `refresh_hz` is offered, fastest first:
## `Settings.FRAME_CAPS`, and 120 above them where the screen shows it
## (`Q223`). A screen that does not say (-1, a browser) is not offered it.
## Pure, so a check can ask about a screen it does not have.
static func caps_for(refresh_hz: float) -> PackedInt32Array:
	var caps: PackedInt32Array = Settings.FRAME_CAPS.duplicate()
	# A hertz under: a 120 Hz panel may report 119.88.
	if refresh_hz >= float(Settings.FRAME_CAP_FAST) - 1.0:
		caps.insert(0, Settings.FRAME_CAP_FAST)
	return caps


## The caps this device's screen is offered.
static func frame_caps() -> PackedInt32Array:
	return caps_for(DisplayServer.screen_get_refresh_rate())


## The saved cap as this device's screen can show it.
static func frame_cap() -> int:
	return Settings.frame_cap(frame_caps())


## Set the saved cap on a phone: `Main` at boot, the options menu on a change.
## The engine's own `--max-fps` beats it, like every flag over a saved option:
## `--max-fps 120` is the handset's headroom gauge (`P2-6`, `perf_recorder.gd`).
## ⚠️ The engine consumes that flag, so no argument list holds it: it is read
## off the cap the engine booted with, against the project's — so a flag that
## names the project's own 60 is not seen as one.
static func apply_frame_cap() -> void:
	# A pick made under the pause is saved and lands on `release_frames`.
	if not caps_frames() or _held_cap >= 0:
		return
	if _boot_cap < 0:
		_boot_cap = Engine.max_fps
	if _boot_cap == int(ProjectSettings.get_setting_with_override(MAX_FPS_SETTING)):
		Engine.max_fps = frame_cap()


## The cap a pause draws at (`Q165`): `pause_cap`, never above `running`, the
## cap in force — a pause may only slow the frames. 0 is no cap, on either
## side: a `pause_cap` of 0 holds nothing. Pure, so a check can ask.
static func held_cap(running: int, pause_cap: int) -> int:
	if pause_cap <= 0 or (running > 0 and running <= pause_cap):
		return running
	return pause_cap


## Slow the frames while the pause is up (`Q165`): nothing under it moves but
## the water and a blinker, and a phone left on it never sleeps. Every run, a
## desk's uncapped one most of all.
static func hold_frames(pause_cap: int) -> void:
	if _held_cap >= 0:
		return
	_held_cap = Engine.max_fps
	Engine.max_fps = held_cap(_held_cap, pause_cap)


## The pause is over: the cap it found, then the saved one, which the pause's
## own DISPLAY page may have changed. A desk and a `--max-fps` boot keep the
## first — `apply_frame_cap` leaves both alone.
static func release_frames() -> void:
	if _held_cap < 0:
		return
	Engine.max_fps = _held_cap
	_held_cap = -1
	apply_frame_cap()
