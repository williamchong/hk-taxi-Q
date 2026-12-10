class_name TouchSticks
extends Control
## The thumbs' sticks on a touch screen (`Q204`, the user's ask, reversing
## `Q97`'s "no visible touch chrome").
##
## At rest, a faint hint where each thumb goes: a sideways track with ◀ ▶ for
## steering, an upright one with ▲ ▼ for the pedals. Under a thumb, the same
## track stands where the finger LANDED — both thumbs are relative (`Q83`) — and
## fills from there to the finger, clamped at the travel `touch.tres` gives, so
## the player sees how hard they are steering and pressing.
##
## 🔴 **The wheel shows where the steering IS, not where the thumb is**
## (`Q238`): a lifted thumb leaves it turned at its rest, and it comes back as
## the car rolls. Its position, before the steering's curve (`Q251`), so a
## wheel spun at a steady pace turns at that pace. 🔴 **Under a thumb the wheel
## HANGS from it**: the thumb is on its twelve o'clock and its middle is a
## radius below (`InputRouter.wheel_centre`), so a thumb that goes on round the
## rim turns it and one that slides along the top does what it always did. The pedals still stand where
## their thumb landed.
##
## 🔴 **Steering draws its sideways travel only and the pedals their upright
## travel only.** The steering thumb's other axis drives nothing, and a stick
## that drew it would teach a gesture that is not there. The driving thumb's
## sideways one is the handbrake's (`Q291`): under that thumb, in every look, a
## pad stands beside the pedals with an arrow to it and the brake symbol on it,
## filled in the brake's red while the handbrake is pulled, by any input.
##
## One node and ONE draw, a vertex-coloured mesh as `HeadUpFrame` is; rebuilt
## only on a frame where a thumb moved.

## Points around a circle.
const ROUND: int = 24
## The track's share of its stick's ink: the travel faint, the push solid.
const TRACK_SHARE: float = 0.35
## `HudStyle.touch_look`: the bare tracks, or a car's controls — a wheel for
## the steering thumb, and pedals or a lever for the driving one. Every look
## reads the same thumbs the same way; only the drawing differs.
const LOOK_TRACKS: String = "tracks"
const LOOK_WHEEL_PEDALS: String = "wheel_pedals"
const LOOK_WHEEL_LEVER: String = "wheel_lever"
## A spun wheel's arrows (`Q251`): each an arc round the rim from this far off
## twelve o'clock to `SPIN_ARROW_TO_DEG`, its head pointing on round.
const SPIN_ARROW_FROM_DEG: float = 12.0
const SPIN_ARROW_TO_DEG: float = 48.0
## The straight bars each arc is drawn in.
const SPIN_ARROW_STEPS: int = 4
## Which side of the pedals their slide arrows stand: -1 the left, 1 the right.
const SLIDE_ARROW_SIDES: Array[float] = [-1.0, 1.0]
## The least turn of the wheel worth a redraw, as a share of its lock.
const WHEEL_TURN_STEP: float = 1.0 / 256.0
## The brake symbol on the handbrake pad: its ring's radius as a share of the
## pad's width, and how far round each bracket either side of it runs.
const PAD_RING_SHARE: float = 0.2
const PAD_BRACKET_DEG: float = 50.0
## The least change of the pedals' push worth a redraw: a pixel of the
## accelerator's level at most, and a pad's half-held trigger drifts by less.
const PUSH_STEP: float = 1.0 / 128.0

var style: HudStyle = null
## The current car's wheel, drawn under the steering thumb; null draws a bare rim.
var wheel: SteeringWheelLook = null
## Where each hint stands: the middle of its thumb's rest, placed by the
## layout's own placer so it moves with the safe area and the scale.
var _steer_home: Control = null
var _drive_home: Control = null
var _router: Node = null
## What was drawn last — both thumbs, and the steer and push the router read off
## them, which it writes a physics step after the points move — so an idle frame
## costs a comparison and no mesh.
var _steer_drawn := PackedVector2Array()
var _drive_drawn := PackedVector2Array()
var _values_drawn := Vector2.ZERO
## The side the steering is turned, -1, 0 or 1, from any input: its wheel arrow
## is lit.
var _turn_drawn: float = 0.0
## Whether the wheel was drawn spun (`Q251`): a pick over the pause changes it.
var _spins_drawn: bool = true
## The travels and the wheel's radius drawn last: a CONTROL SIZE picked on the
## pause (`Q276`) changes them with no thumb down, and the sticks must follow.
var _size_drawn: Vector3 = Vector3.ZERO
## The handbrake pad drawn last, and whether it was drawn pulled.
var _pad_drawn := Rect2()
var _handbrake_drawn: bool = false
var _mesh: ArrayMesh = null


## The sticks for `layout`, in `hud_style`, full-rect over the safe root.
static func make(hud_style: HudStyle, layout: HudLayout) -> TouchSticks:
	var sticks := TouchSticks.new()
	sticks.name = "TouchSticks"
	sticks.style = hud_style
	var car: CarSpec = load(CarSpec.PATH) as CarSpec
	if car != null:
		sticks.wheel = car.steering_wheel
	sticks.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sticks.set_anchors_preset(Control.PRESET_FULL_RECT)
	sticks._steer_home = _home(sticks, layout, layout.steer_rest(), "SteerHome")
	sticks._drive_home = _home(sticks, layout, layout.drive_rest(), "DriveHome")
	return sticks


static func _home(parent: Control, layout: HudLayout, rest: Rect2, home_name: String) -> Control:
	var home := Control.new()
	home.name = home_name
	home.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layout.place(parent, home, rest)
	return home


func _ready() -> void:
	# By path: an autoload's identifier does not exist under a `--script` tool.
	_router = get_node_or_null(^"/root/InputRouter")


func _process(_delta: float) -> void:
	if _router == null:
		return
	var steer: PackedVector2Array = _router.steer_touch()
	var drive: PackedVector2Array = _router.drive_touch()
	var values := Vector2(
		# Snapped to a 256th of the drawn wheel's lock: a standing car's jitter
		# returns it by less than a pixel a frame, and each would be a mesh.
		snappedf(_router.wheel_position(), WHEEL_TURN_STEP),
		# The pedals the car is given, from a thumb, a key or a pad alike: a
		# touch HUD shown beside a keyboard lights as the keys press.
		snappedf(_router.accelerate - _router.brake_reverse, PUSH_STEP)
	)
	var steer_side: float = signf(_router.steer)
	var spins: bool = _router.wheel_spins()
	var travel: Vector2 = _router.travel_px()
	var sized := Vector3(travel.x, travel.y, _router.wheel_radius_px())
	var pad: Rect2 = _router.handbrake_pad()
	# Only where it is drawn: a key's press with no pad would rebuild the same mesh.
	var pulled: bool = _router.handbrake and pad.has_area()
	if (
		steer != _steer_drawn
		or drive != _drive_drawn
		or values != _values_drawn
		or steer_side != _turn_drawn
		or spins != _spins_drawn
		or sized != _size_drawn
		or pad != _pad_drawn
		or pulled != _handbrake_drawn
	):
		_steer_drawn = steer
		_drive_drawn = drive
		_values_drawn = values
		_turn_drawn = steer_side
		_spins_drawn = spins
		_size_drawn = sized
		_pad_drawn = pad
		_handbrake_drawn = pulled
		queue_redraw()


func _draw() -> void:
	if style == null or _router == null:
		return
	var travel: Vector2 = _router.travel_px()
	var points := PackedVector2Array()
	var colours := PackedColorArray()
	var to_local: Transform2D = get_global_transform().affine_inverse()
	var steer: PackedVector2Array = _steer_drawn
	var drive: PackedVector2Array = _drive_drawn
	var steer_at: Vector2 = to_local * steer[0] if steer.size() == 2 else _centre(_steer_home)
	var drive_at: Vector2 = to_local * drive[0] if drive.size() == 2 else _centre(_drive_home)
	match style.touch_look:
		LOOK_WHEEL_PEDALS, LOOK_WHEEL_LEVER:
			if steer.size() == 2:
				steer_at = to_local * _router.wheel_centre()
			_wheel(points, colours, steer_at, _values_drawn.x, steer.size() == 2)
			var push: float = _values_drawn.y
			if style.touch_look == LOOK_WHEEL_PEDALS:
				_pedals(points, colours, drive_at, travel.y, push, drive.size() == 2)
			else:
				_lever(points, colours, drive_at, travel.y, push, drive.size() == 2)
		_:
			_stick(points, colours, Vector2.RIGHT, travel.x, steer, steer_at, to_local)
			_stick(points, colours, Vector2.UP, travel.y, drive, drive_at, to_local)
	if _pad_drawn.has_area():
		var pad: Rect2 = to_local * _pad_drawn
		_handbrake_pad(points, colours, pad, drive_at, _router.handbrake_side())
	if points.is_empty():
		return
	_mesh = CanvasMesh.of(points, colours)
	draw_mesh(_mesh, null)


func _centre(home: Control) -> Vector2:
	return home.position + home.size * 0.5


## One stick along `axis`: a track `travel` each way, a ring where the thumb
## landed, a knob where it is, and the stretch between them filled. With no
## thumb down, the faint hint with its two chevrons. `home` is where the thumb
## landed, or the hint's place while it is up.
func _stick(
	points: PackedVector2Array,
	colours: PackedColorArray,
	axis: Vector2,
	travel: float,
	touch: PackedVector2Array,
	home: Vector2,
	to_local: Transform2D
) -> void:
	var held: bool = touch.size() == 2
	var ink: Color = style.touch_live if held else style.touch_hint
	var origin: Vector2 = home
	var width: float = style.touch_px
	var radius: float = width * 2.5
	var track := Color(ink, ink.a * TRACK_SHARE)
	_bar(points, colours, origin - axis * travel, origin + axis * travel, width, track)
	_ring(points, colours, origin, radius, width * 0.5, ink)
	if not held:
		for side: float in [-1.0, 1.0]:
			_chevron(points, colours, origin + axis * side * travel, axis * side, radius, ink)
		return
	var reach: float = clampf((to_local * touch[1] - origin).dot(axis), -travel, travel)
	var knob: Vector2 = origin + axis * reach
	_bar(points, colours, origin, knob, width, ink)
	_disc(points, colours, knob, radius, ink)


## A steering wheel round the thumb: rim, three spokes and the stripe at the
## top that shows how far it has turned, and a small arrow either side of it —
## curved round the rim's top on a spun wheel, out sideways on a slid one
## (`Q251`). The arrow on the side the steering is turned, by any input, is in
## `HudStyle.touch_turn`.
func _wheel(
	points: PackedVector2Array, colours: PackedColorArray, at: Vector2, turn: float, held: bool
) -> void:
	var ink: Color = style.touch_live if held else style.touch_hint
	var width: float = style.touch_px
	var radius: float = _router.wheel_radius_px()
	var spin: float = deg_to_rad(_router.wheel_lock_deg()) * turn
	_ring(points, colours, at, radius, width, ink)
	# Kept under a thumb too (`Q228`): the arrows are what teach the gesture.
	# The one on the side the steering is turned is lit, as a pedal's is.
	for side: float in [-1.0, 1.0]:
		var paint: Color = style.touch_turn if side == _turn_drawn else ink
		if _spins_drawn:
			_curved_arrow(points, colours, at, radius + width * 4.0, side, width, paint)
		else:
			var tip: Vector2 = at + Vector2(side * (radius + width * 4.0), 0.0)
			_chevron(points, colours, tip, Vector2(side, 0.0), width * 2.0, paint)
	if wheel == null:
		return
	# The car's own wheel (`CarSpec.steering_wheel`): its horn pad, its spokes.
	var hub: float = radius * wheel.hub_share
	_disc(points, colours, at, hub, Color(ink, ink.a * TRACK_SHARE))
	_ring(points, colours, at, hub, width * 0.5, ink)
	for spoke_deg: float in wheel.spokes_deg:
		var out := Vector2.from_angle(deg_to_rad(spoke_deg) + spin)
		_bar(points, colours, at + out * hub, at + out * radius, width * wheel.spoke_share, ink)
	if wheel.top_stripe:
		# A racing wheel's stripe at twelve o'clock.
		var top: float = -PI * 0.5 + spin
		var a: Vector2 = at + Vector2.from_angle(top - 0.14) * (radius + width * 0.5)
		var b: Vector2 = at + Vector2.from_angle(top + 0.14) * (radius + width * 0.5)
		_bar(points, colours, a, b, width * 2.2, Color(ink, minf(ink.a * 1.6, 1.0)))


## An arrow round a circle of `radius` about `at`, clockwise for `side` 1 and
## anticlockwise for -1: an arc off twelve o'clock and a head on its end.
static func _curved_arrow(
	points: PackedVector2Array,
	colours: PackedColorArray,
	at: Vector2,
	radius: float,
	side: float,
	width: float,
	ink: Color
) -> void:
	var from: float = deg_to_rad(SPIN_ARROW_FROM_DEG)
	var to: float = deg_to_rad(SPIN_ARROW_TO_DEG)
	# Bearings off twelve o'clock, which is a quarter turn back from `from_angle`'s 0.
	var last: Vector2 = _arc(
		points, colours, at, radius, side * from - PI * 0.5, side * to - PI * 0.5, width, ink
	)
	var tangent: Vector2 = Vector2.RIGHT.rotated(side * to) * side
	# A bar's width on, so the head sits clear of the arc's square end.
	_chevron(points, colours, last + tangent * width, tangent, width * 2.0, ink)


## Two pedals either side of the thumb: the accelerator above it, tall and
## narrow, the brake below it, wide — slide up onto the one, down onto the
## other. The pressed one fills as far as it is pushed, as a level growing
## away from the thumb: green up the accelerator, red down the brake (`Q228`).
## A long arrow beside each pedal, from the thumb's ring, says which way to
## slide, and takes its pedal's colour while the thumb is that way.
func _pedals(
	points: PackedVector2Array,
	colours: PackedColorArray,
	at: Vector2,
	travel: float,
	push: float,
	held: bool
) -> void:
	var ink: Color = style.touch_live if held else style.touch_hint
	var width: float = style.touch_px
	var gap: float = width * 2.0
	var gas := Rect2(
		at + Vector2(-travel * 0.22, -gap - travel * 0.85), Vector2(travel * 0.44, travel * 0.85)
	)
	var brake := Rect2(at + Vector2(-travel * 0.36, gap), Vector2(travel * 0.72, travel * 0.5))
	_pedal(points, colours, gas, push, true, 4, ink, style.touch_go)
	_pedal(points, colours, brake, -push, false, 3, ink, style.touch_stop)
	_ring(points, colours, at, width * 1.6, width * 0.5, ink)
	# Beside the pedals, not in line with them: a stack with a chevron on each
	# end read as two buttons, and a new player tapped them. In the sticks' ink
	# like the wheel's.
	var head: float = width * 2.0
	var go: Color = style.touch_go if push > 0.0 else ink
	var stop: Color = style.touch_stop if push < 0.0 else ink
	for side: float in SLIDE_ARROW_SIDES:
		var x: float = at.x + side * (brake.size.x * 0.5 + width * 3.0)
		_slide_arrow(points, colours, Vector2(x, at.y - gap), gas.position.y, head, go)
		_slide_arrow(points, colours, Vector2(x, at.y + gap), brake.end.y, head, stop)


## The handbrake pad (`Q291`): a faint face, filled in the brake's red while
## the handbrake is pulled, outlined, with the brake symbol — a ring in two
## brackets — on it, and an arrow out from the pedals' thumb to its near edge.
func _handbrake_pad(
	points: PackedVector2Array, colours: PackedColorArray, pad: Rect2, at: Vector2, side: float
) -> void:
	var ink: Color = style.touch_live
	var width: float = style.touch_px
	# A pedal's face, with no ridges, filled whole while pulled.
	var amount: float = 1.0 if _handbrake_drawn else 0.0
	_pedal(points, colours, pad, amount, true, 0, ink, style.touch_stop)
	var middle: Vector2 = pad.get_center()
	var ring: float = pad.size.x * PAD_RING_SHARE
	_ring(points, colours, middle, ring, width * 0.5, ink)
	var reach: float = deg_to_rad(PAD_BRACKET_DEG)
	for bracket: float in [0.0, PI]:
		_arc(
			points, colours, middle, ring * 1.6, bracket - reach, bracket + reach, width * 0.5, ink
		)
	var near: float = pad.position.x if side > 0.0 else pad.end.x
	var head: float = width * 1.6
	var tip := Vector2(near - side * width, at.y)
	var from: Vector2 = at + Vector2(side * width * 3.0, 0.0)
	var towards := Vector2(side, 0.0)
	_bar(points, colours, from, tip - towards * head, head * 0.4, ink)
	_chevron(points, colours, tip - towards * head * 0.6, towards, head, ink)


## An arc of `radius` round `at` from the angle `from` to `to` (radians, 0 at
## three o'clock, clockwise on screen), in `SPIN_ARROW_STEPS` straight bars.
## Returns where it ends.
static func _arc(
	points: PackedVector2Array,
	colours: PackedColorArray,
	at: Vector2,
	radius: float,
	from: float,
	to: float,
	width: float,
	ink: Color
) -> Vector2:
	var last := Vector2.ZERO
	for i: int in SPIN_ARROW_STEPS + 1:
		var on: Vector2 = (
			at + Vector2.from_angle(lerpf(from, to, float(i) / SPIN_ARROW_STEPS)) * radius
		)
		if i > 0:
			_bar(points, colours, last, on, width, ink)
		last = on
	return last


## A straight arrow from `from` up or down to the height `to_y`, its head's
## tip there.
static func _slide_arrow(
	points: PackedVector2Array,
	colours: PackedColorArray,
	from: Vector2,
	to_y: float,
	head: float,
	ink: Color
) -> void:
	var towards := Vector2(0.0, signf(to_y - from.y))
	var tip := Vector2(from.x, to_y)
	_bar(points, colours, from, tip - towards * head, head * 0.4, ink)
	_chevron(points, colours, tip - towards * head * 0.6, towards, head, ink)


## The part of a pedal `amount` (0 to 1) of the way pressed: the whole width,
## and that share of the height from the edge the thumb is at — the bottom of
## the accelerator (`rising`), the top of the brake.
static func level_box(box: Rect2, amount: float, rising: bool) -> Rect2:
	var tall: float = box.size.y * clampf(amount, 0.0, 1.0)
	var top: float = box.end.y - tall if rising else box.position.y
	return Rect2(Vector2(box.position.x, top), Vector2(box.size.x, tall))


## One pedal: a faint face, its `level_box` filled in `paint`, outlined, and
## ridged — the rubber's ridges are what say "pedal" and not "button", and over
## the fill they are a scale to read it against.
func _pedal(
	points: PackedVector2Array,
	colours: PackedColorArray,
	box: Rect2,
	amount: float,
	rising: bool,
	ridges: int,
	ink: Color,
	paint: Color
) -> void:
	var width: float = style.touch_px
	_fill(points, colours, box, Color(ink, ink.a * TRACK_SHARE * 0.5))
	var level: Rect2 = level_box(box, amount, rising)
	if level.has_area():
		_fill(points, colours, level, paint)
	_outline(points, colours, box, width * 0.6, ink)
	var ridge := Color(0.0, 0.0, 0.0, ink.a * 0.5)
	var inset: float = box.size.x * 0.2
	for i: int in ridges:
		var y: float = box.position.y + box.size.y * (i + 1) / (ridges + 1)
		var left := Vector2(box.position.x + inset, y)
		_bar(points, colours, left, Vector2(box.end.x - inset, y), width * 0.4, ridge)


## A throttle lever: a slot the length of the travel each way, the handle where
## the thumb is, forward to go and back to brake.
func _lever(
	points: PackedVector2Array,
	colours: PackedColorArray,
	at: Vector2,
	travel: float,
	push: float,
	held: bool
) -> void:
	var ink: Color = style.touch_live if held else style.touch_hint
	var width: float = style.touch_px
	var slot := Rect2(at + Vector2(-width, -travel), Vector2(width * 2.0, travel * 2.0))
	_fill(points, colours, slot, Color(0.0, 0.0, 0.0, ink.a * 0.5))
	_outline(points, colours, slot, width * 0.5, ink)
	var handle: Vector2 = at + Vector2(0.0, -push * travel)
	if held:
		_bar(points, colours, at, handle, width * 2.0, Color(ink, ink.a * 0.6))
	_bar(
		points,
		colours,
		handle - Vector2(width * 3.5, 0.0),
		handle + Vector2(width * 3.5, 0.0),
		width * 2.4,
		ink
	)
	_disc(points, colours, handle, width * 1.6, ink)
	for side: float in [-1.0, 1.0]:
		var tip: Vector2 = at + Vector2(0.0, side * (travel + width * 3.0))
		_chevron(points, colours, tip, Vector2(0.0, side), width * 1.8, ink)


static func _fill(
	points: PackedVector2Array, colours: PackedColorArray, box: Rect2, ink: Color
) -> void:
	var y: float = box.position.y + box.size.y * 0.5
	_bar(points, colours, Vector2(box.position.x, y), Vector2(box.end.x, y), box.size.y, ink)


static func _outline(
	points: PackedVector2Array, colours: PackedColorArray, box: Rect2, width: float, ink: Color
) -> void:
	var corners: Array[Vector2] = [
		box.position,
		Vector2(box.end.x, box.position.y),
		box.end,
		Vector2(box.position.x, box.end.y)
	]
	for i: int in 4:
		var from: Vector2 = corners[i]
		var to: Vector2 = corners[(i + 1) % 4]
		var along: Vector2 = (to - from).normalized() * width * 0.5
		_bar(points, colours, from - along, to + along, width, ink)


static func _bar(
	points: PackedVector2Array,
	colours: PackedColorArray,
	from: Vector2,
	to: Vector2,
	width: float,
	ink: Color
) -> void:
	var along: Vector2 = to - from
	if along.length() < 0.5:
		return
	var side: Vector2 = along.orthogonal().normalized() * width * 0.5
	points.append_array([from + side, to + side, to - side, from + side, to - side, from - side])
	for _i: int in 6:
		colours.append(ink)


static func _disc(
	points: PackedVector2Array, colours: PackedColorArray, at: Vector2, radius: float, ink: Color
) -> void:
	for i: int in ROUND:
		var a: float = TAU * i / ROUND
		var b: float = TAU * (i + 1) / ROUND
		points.append_array(
			[at, at + Vector2.from_angle(a) * radius, at + Vector2.from_angle(b) * radius]
		)
		colours.append_array([ink, ink, ink])


static func _ring(
	points: PackedVector2Array,
	colours: PackedColorArray,
	at: Vector2,
	radius: float,
	width: float,
	ink: Color
) -> void:
	for i: int in ROUND:
		var a := Vector2.from_angle(TAU * i / ROUND)
		var b := Vector2.from_angle(TAU * (i + 1) / ROUND)
		var a_out: Vector2 = at + a * (radius + width)
		var a_in: Vector2 = at + a * radius
		var b_out: Vector2 = at + b * (radius + width)
		var b_in: Vector2 = at + b * radius
		points.append_array([a_in, a_out, b_out, a_in, b_out, b_in])
		for _j: int in 6:
			colours.append(ink)


## A filled arrowhead at `tip`, pointing along `towards`.
static func _chevron(
	points: PackedVector2Array,
	colours: PackedColorArray,
	tip: Vector2,
	towards: Vector2,
	size_px: float,
	ink: Color
) -> void:
	var back: Vector2 = tip - towards * size_px
	var side: Vector2 = towards.orthogonal() * size_px * 0.8
	points.append_array([tip + towards * size_px * 0.6, back + side, back - side])
	colours.append_array([ink, ink, ink])
