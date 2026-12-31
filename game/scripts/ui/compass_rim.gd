class_name CompassRim
extends Control
## The four compass letters on the minimap's ring (`Q361`): N E S W, or 北 東
## 南 西, each where its bearing meets the rim.
##
## The map is heading-up, so the letters travel round the ring as the car
## turns and north is wherever the N is. Each stays upright, as the pins do:
## only its place moves. With north pinned they stand still, N at the top.
##
## Each letter is drawn over a halo in `halo`, the field's own dark, which is
## what breaks the ring behind it: the ring itself is `ScopeDisc`'s and whole.
##
## One node over the ring and outside the field's clip — the rim is where the
## clip has faded to nothing. Redrawn only when the bearing moves.

## The bearings the letters stand on, clockwise from north, in `LETTERS`' order.
const BEARINGS_DEG: PackedFloat32Array = [0.0, 90.0, 180.0, 270.0]
const LETTERS_EN: PackedStringArray = ["N", "E", "S", "W"]
const LETTERS_ZH: PackedStringArray = ["北", "東", "南", "西"]
## How far the bearing moves before the letters are drawn again, in radians:
## under a third of a pixel at the rim of the shipped slot.
const REDRAW_RAD: float = 0.002

## The ring the letters stand on, `(x, y, r)`, in this node's own pixels.
var ring: Vector3 = Vector3.ZERO
var letter_px: int = 0
## North's ink, and the other three's.
var ink_north: Color = Color.WHITE
var ink: Color = Color.WHITE
var halo: Color = Color.BLACK
var halo_px: int = 0
var letters: PackedStringArray = LETTERS_EN
## The face, or null for the theme's.
var face: Font = null

## How far the map is turned (`MinimapProjection.turn`), and how far it was
## when the letters were last drawn.
var _turn: float = 0.0
var _drawn_turn: float = 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


## The four letters in `language` (`Locale`), in `BEARINGS_DEG`'s order.
static func letters_in(language: String) -> PackedStringArray:
	return Locale.pick(LETTERS_ZH, LETTERS_EN, language)


## Letter the ring in `language`, set in `lettering` or, with none, the theme's.
func letter(language: String, lettering: Font) -> void:
	letters = letters_in(language)
	face = lettering
	queue_redraw()


## Turn the ring for a car whose nose is along `forward`.
func follow(forward: Vector3, heading_up: bool) -> void:
	_turn = MinimapProjection.turn(forward, heading_up)
	if absf(angle_difference(_turn, _drawn_turn)) > REDRAW_RAD:
		queue_redraw()


## Where letter `index` stands: its centre, on the ring.
func point(index: int) -> Vector2:
	return MinimapProjection.compass_point(ring, BEARINGS_DEG[index], _turn)


func _draw() -> void:
	_drawn_turn = _turn
	var font: Font = face if face != null else get_theme_default_font()
	# Every halo first, so one letter's never lies over another's ink.
	for haloed: bool in [true, false]:
		for index: int in letters.size():
			var text: String = letters[index]
			var box: Vector2 = font.get_string_size(
				text, HORIZONTAL_ALIGNMENT_LEFT, -1.0, letter_px
			)
			var rise: float = (font.get_ascent(letter_px) - font.get_descent(letter_px)) * 0.5
			var at: Vector2 = point(index) + Vector2(-box.x * 0.5, rise)
			if haloed:
				draw_string_outline(
					font, at, text, HORIZONTAL_ALIGNMENT_LEFT, -1.0, letter_px, halo_px, halo
				)
			else:
				var colour: Color = ink_north if index == 0 else ink
				draw_string(font, at, text, HORIZONTAL_ALIGNMENT_LEFT, -1.0, letter_px, colour)
