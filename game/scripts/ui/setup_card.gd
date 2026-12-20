class_name SetupCard
extends Control
## One pick's tile on the first drive's setup page (`Q322`): its picture, the
## keyline that says it is the current one or the focused one, and a strip at
## the foot left clear for its name.
##
## Drawn, never a texture, for `GuideCard`'s reasons: the bundle ships no UI
## textures and a render of the city could not be committed. A few flat
## strokes in the HUD's palette (`HudStyle`).
##
## `kind` names the picture; `KINDS` is the closed set `verify_menu` holds
## `MenuSetup`'s tiles to, so a tile naming a picture that does not exist
## fails the check rather than drawing an empty one.

const KINDS: PackedStringArray = [
	"wheel_spin",
	"wheel_slide",
	"tilt",
	"side_left",
	"side_right",
	"camera_far",
	"camera_near",
	"camera_hood",
	"camera_bumper"
]

## The stroke of every outline, in design pixels.
const STROKE: float = 3.0
## How far the tilted handset is rolled, in degrees.
const TILT_DEG: float = 16.0
## Half the angle of a lens's cone of sight, in degrees.
const CONE_DEG: float = 16.0

var kind: String = ""
var style: HudStyle = null
## The strip at the foot the tile's name stands in; the picture keeps off it.
var foot_px: float = 0.0
## The pick in force: the keyline in the dial's amber, as a current choice's
## words are (`MenuWidgets._mark_current`).
var current: bool = false:
	set(value):
		current = value
		queue_redraw()
## Under the pointer or the focus: the keyline in the brush's red.
var lit: bool = false:
	set(value):
		lit = value
		queue_redraw()

## The picture's box this draw: the tile less its foot.
var _box: Rect2 = Rect2()


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _draw() -> void:
	if style == null:
		return
	var frame := Rect2(Vector2.ZERO, size).grow(-STROKE)
	draw_rect(frame, style.accent_track, true)
	if lit:
		draw_rect(frame, style.brush_stroke, false, STROKE * 2.0)
	elif current:
		draw_rect(frame, style.dial_needle, false, STROKE * 2.0)
	else:
		draw_rect(frame, style.plate_edge, false, STROKE)
	_box = Rect2(frame.position, Vector2(frame.size.x, frame.size.y - foot_px))
	match kind:
		"wheel_spin":
			_draw_spin()
		"wheel_slide":
			_draw_slide()
		"tilt":
			_draw_tilt()
		"side_left":
			_draw_side(false)
		"side_right":
			_draw_side(true)
		"camera_far":
			_draw_camera(Vector2(0.1, 0.2), false)
		"camera_near":
			_draw_camera(Vector2(0.24, 0.3), false)
		"camera_hood":
			_draw_camera(Vector2(0.6, 0.42), true)
		"camera_bumper":
			_draw_camera(Vector2(0.86, 0.7), true)


# -------------------------------------------------------------- pictures ----


## A steering wheel turned by going round it: the rim, three spokes, and an
## arc with an arrowhead at each end over the top.
func _draw_spin() -> void:
	var centre: Vector2 = _at(0.5, 0.56)
	var radius: float = _box.size.y * 0.3
	_wheel(centre, radius)
	_turn_arc(centre, radius * 1.4, deg_to_rad(-140.0), deg_to_rad(-40.0))


## A wheel slid sideways: the rail, the thumb's knob on it, an arrow each way.
func _draw_slide() -> void:
	var centre: Vector2 = _at(0.5, 0.52)
	var half: float = _box.size.x * 0.34
	var ink: Color = style.plate_ink
	draw_line(
		centre - Vector2(half, 0.0), centre + Vector2(half, 0.0), style.chip_muted, STROKE * 2.0
	)
	var head: float = _box.size.y * 0.2
	_arrow(centre - Vector2(half, 0.0), Vector2.LEFT, head, ink)
	_arrow(centre + Vector2(half, 0.0), Vector2.RIGHT, head, ink)
	draw_circle(centre, _box.size.y * 0.16, style.accent, true, -1.0, true)
	draw_arc(centre, _box.size.y * 0.16, 0.0, TAU, 32, ink, STROKE, true)


## The handset rolled like a wheel: its outline tipped, an arc with an
## arrowhead at each end over it.
func _draw_tilt() -> void:
	var centre: Vector2 = _at(0.5, 0.58)
	var half := Vector2(_box.size.x * 0.27, _box.size.y * 0.2)
	draw_set_transform(centre, deg_to_rad(TILT_DEG))
	_handset(Rect2(-half, half * 2.0))
	draw_set_transform(Vector2.ZERO)
	_turn_arc(centre, _box.size.y * 0.42, deg_to_rad(-125.0), deg_to_rad(-55.0))


## The handset as held, the wheel under one thumb and the pedals under the
## other: `on_right` puts the wheel right.
func _draw_side(on_right: bool) -> void:
	var half := Vector2(_box.size.x * 0.36, _box.size.y * 0.3)
	var centre: Vector2 = _at(0.5, 0.5)
	_handset(Rect2(centre - half, half * 2.0))
	var away: float = half.x * 0.52
	var wheel_at: Vector2 = centre + Vector2(away if on_right else -away, half.y * 0.2)
	draw_circle(wheel_at, half.y * 0.52, style.accent, true, -1.0, true)
	_wheel(wheel_at, half.y * 0.52)
	# The pedals: two bars, the brake the shorter.
	var pedals: Vector2 = centre + Vector2(-away if on_right else away, half.y * 0.2)
	var bar := Vector2(half.x * 0.16, half.y * 0.8)
	for offset: float in [-0.7, 0.7]:
		var at: Vector2 = pedals + Vector2(bar.x * offset * 1.4, 0.0)
		draw_rect(Rect2(at - bar * 0.5, bar), style.chip_muted, true)


## The taxi from its side, nose right, and the lens at `lens` of the box
## looking the way it drives; `mounted` is a lens on the car, drawn smaller
## with no stalk of sight back to it.
func _draw_camera(lens: Vector2, mounted: bool) -> void:
	var ground: float = _box.position.y + _box.size.y * 0.84
	draw_line(
		Vector2(_box.position.x + STROKE * 2.0, ground),
		Vector2(_box.end.x - STROKE * 2.0, ground),
		style.chip_muted,
		STROKE
	)
	var length: float = _box.size.x * 0.4
	var nose: float = _box.position.x + _box.size.x * 0.88
	_taxi_side(Vector2(nose - length, ground), length)
	var at: Vector2 = _at(lens.x, lens.y)
	var ink: Color = style.dial_needle
	# The cone of sight: ahead from a lens on the car, at the car from one
	# that follows it.
	var cab := Vector2(nose - length * 0.5, ground - length * 0.3)
	var along: Vector2 = Vector2.RIGHT if mounted else (cab - at).normalized()
	var reach: float = _box.size.x * (0.1 if mounted else 0.2)
	for side: float in [-1.0, 1.0]:
		var ray: Vector2 = along.rotated(deg_to_rad(CONE_DEG) * side) * reach
		draw_line(at, at + ray, ink, STROKE * 0.7, true)
	draw_circle(at, _box.size.y * 0.07, ink, true, -1.0, true)


# --------------------------------------------------------------- strokes ----


## A point of the picture's box, each axis 0 to 1.
func _at(x: float, y: float) -> Vector2:
	return _box.position + _box.size * Vector2(x, y)


## A steering wheel: the rim and three spokes.
func _wheel(centre: Vector2, radius: float) -> void:
	var ink: Color = style.plate_ink
	draw_arc(centre, radius, 0.0, TAU, 40, ink, STROKE * 1.4, true)
	for degrees: float in [180.0, 0.0, 90.0]:
		draw_line(centre, centre + Vector2.from_angle(deg_to_rad(degrees)) * radius, ink, STROKE)
	draw_circle(centre, radius * 0.2, ink, true, -1.0, true)


## An arc round `centre` from `from` to `to`, an arrowhead at each end
## pointing on round it: the turn both ways.
func _turn_arc(centre: Vector2, radius: float, from: float, to: float) -> void:
	var ink: Color = style.dial_needle
	draw_arc(centre, radius, from, to, 24, ink, STROKE, true)
	var head: float = _box.size.y * 0.16
	_arrow(
		centre + Vector2.from_angle(from) * radius,
		-Vector2.from_angle(from).orthogonal(),
		head,
		ink
	)
	_arrow(centre + Vector2.from_angle(to) * radius, Vector2.from_angle(to).orthogonal(), head, ink)


## A handset on its side: the body and the glass inside it.
func _handset(body: Rect2) -> void:
	draw_rect(body, style.scrim, true)
	draw_rect(body, style.plate_ink, false, STROKE)
	draw_rect(body.grow(-STROKE * 2.5), style.chip_muted, false, STROKE * 0.5)


## The taxi from its side: the red body from `tail` on the ground to the nose
## `length` on, the silver cabin, the roof sign and two wheels.
func _taxi_side(tail: Vector2, length: float) -> void:
	var wheel: float = length * 0.1
	var body := Rect2(tail + Vector2(0.0, -length * 0.3), Vector2(length, length * 0.2))
	draw_rect(body, style.map_marker, true)
	var roof: float = body.position.y - length * 0.16
	draw_colored_polygon(
		PackedVector2Array(
			[
				Vector2(tail.x + length * 0.14, body.position.y),
				Vector2(tail.x + length * 0.26, roof),
				Vector2(tail.x + length * 0.62, roof),
				Vector2(tail.x + length * 0.78, body.position.y)
			]
		),
		style.map_marker_edge
	)
	draw_rect(
		Rect2(Vector2(tail.x + length * 0.38, roof - length * 0.06), length * Vector2(0.14, 0.06)),
		style.dial_needle,
		true
	)
	for along: float in [0.2, 0.8]:
		draw_circle(
			tail + Vector2(length * along, -wheel), wheel, style.plate_ink, true, -1.0, true
		)


## A solid arrowhead pointing `along`, `length` from base to tip, centred.
func _arrow(at: Vector2, along: Vector2, length: float, ink: Color) -> void:
	var across: Vector2 = along.orthogonal()
	var tip: Vector2 = at + along * length * 0.5
	var base: Vector2 = at - along * length * 0.5
	draw_colored_polygon(
		PackedVector2Array([tip, base + across * length * 0.55, base - across * length * 0.55]), ink
	)
