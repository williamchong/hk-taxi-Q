## `verify_hud.gd`'s checks of the fare face, the style, the digits and the
## guide. Moved here whole so each file can be read in one piece (`Q319`). Not
## a tool: `verify_hud.gd` extends this and is what runs.
extends "res://tools/verify_hud_minimap.gd"

const StreetPlateScript = preload("res://scripts/ui/street_plate.gd")
const SevenSegmentScript = preload("res://scripts/ui/seven_segment.gd")
const HeadUpFrameScript = preload("res://scripts/ui/head_up_frame.gd")
const FareFaceScript = preload("res://scripts/ui/fare_face.gd")
const FareScript = preload("res://scripts/fares/fare.gd")
const FareSystemScript = preload("res://scripts/fares/fare_system.gd")
const FareTariffScript = preload("res://scripts/fares/fare_tariff.gd")
const StyleComboScript = preload("res://scripts/fares/style_combo.gd")
const SkillProfileScript = preload("res://scripts/fares/skill_profile.gd")
const FareMeterScript = preload("res://scripts/core/fare_meter.gd")
const FareGuideScript = preload("res://scripts/fares/fare_guide.gd")
const FareGuideProfileScript = preload("res://scripts/fares/fare_guide_profile.gd")

## ⚠️ **The paths come from the scripts the game loads, never restated here.** A
## check that names its own path goes green while the game reads a different
## file — the one failure a verify tool cannot be allowed to have.

## `TS115`'s bar, as fractions of the disc's diameter — **the world sign's own
## numbers**, measured off TD's cell by `tools/sign_face_survey.py` and living in
## `hong_kong.yaml` (`0.87`) and `sign_glyphs.py::_NO_ENTRY_BAR_THICKNESS` (`0.187`).
##
## 🔴 **Restated here on purpose, and this is the one place in this file that
## does it.** The rule above is that a check never names its own path, because a
## check that does goes green while the game reads another file. This is the
## opposite situation: those two files are build-time Python and YAML that
## `res://` cannot reach at all, so the HUD's copy in `hud_style.tres` has
## nothing to be graded against unless a third copy states what the first said.
## The check is a **ratchet between two things that must agree**, not a source of
## truth — `clearance_reconcile.py`'s shape. `Q67` is why it is worth having: the
## same two numbers were authored by eye at 0.66 by 0.22 for a year, on the
## region's most-seen sign, and no frame showed it.
const SIGN_BAR_LENGTH: float = 0.87
const SIGN_BAR_THICKNESS: float = 0.187

## Flashes per second the warning may not exceed. Three per second is the
## photosensitive-seizure threshold in WCAG 2.3.1 and is a ceiling rather than a
## preference, so it is asserted rather than left in a comment.
const MAX_BLINK_HZ: float = 3.0


## The palette exists and keeps the one discipline it is written around.
func _check_style() -> void:
	var style: Resource = load(HudStyleScript.PATH)
	if style == null:
		_fail("style", "%s did not load" % HudStyleScript.PATH)
		return

	# 🔴 **One housing (`Q139`).** Every panel is the meter's black box, so the
	# three fields are one value held in three keys — and a tweak to one of them
	# is how the HUD goes back to being two designs, which is what the user saw
	# in the white map beside the dark speed and asked to have fixed.
	var housing: Color = style.plate_field
	if not (housing.is_equal_approx(style.chip_field) and housing.is_equal_approx(style.map_field)):
		_fail("style", "plate_field, chip_field and map_field are not one housing colour")
	elif housing.get_luminance() > 0.2 or housing.a < 1.0:
		_fail("style", "the housing is not dark and opaque (%.2f)" % housing.get_luminance())
	else:
		print("  style: one housing, dark and opaque, under every panel")

	# 🔴 **The speed is the DASHBOARD's and red is the FARE's** (the user's
	# calls): speed was never on a 咪錶, so it is a dial with an amber needle, and
	# the meter's red LED is the fare's (`P3-5a`). An amber that drifts to red spends
	# the one colour the fare has to itself — and the bar's red already means
	# "losing speed", two pixels below the needle.
	var needle: Color = style.dial_needle
	_expect(
		needle.g > needle.r * 0.4 and needle.g < needle.r * 0.85 and needle.b < needle.g,
		"style",
		"the dial's needle is amber, not the fare's red"
	)
	_expect(
		(
			_contrast(needle, housing) >= MIN_CONTRAST
			and _contrast(style.chip_muted, housing) >= MIN_CONTRAST
		),
		"style",
		"and the needle and the ticks both read on the housing"
	)
	# A scale the car can run off the end of pins the needle at the moment it is
	# most worth reading. 140 is `handling.tres`'s `max_speed_kph`, restated
	# because a tuning table is not this check's to load.
	_expect(
		style.dial_full_scale_kph >= 140.0,
		"style",
		"the dial's scale reaches past the car's top speed (%.0f)" % style.dial_full_scale_kph
	)
	_expect(
		(
			style.dial_minor_kph > 0.0
			and is_zero_approx(fmod(style.dial_major_kph, style.dial_minor_kph))
		),
		"style",
		"and every major tick is also a minor one"
	)
	if style.dial_tick_px <= 0.0 or style.speed_size <= 0:
		_fail("style", "the dial has no tick weight, or the numerals no size")

	# 🔴 **The 咪錶's LED (`P3-5a`)**: red, lit off its ghost, and the ghost a
	# face rather than a second reading — a ghost as bright as the housing's
	# ink would read "888.8" behind every fare.
	var lit: Color = style.meter_lit
	_expect(
		lit.r > lit.g * 2.0 and lit.r > lit.b * 2.0,
		"style",
		"the meter's digits are the fare's red"
	)
	_expect(
		_contrast(lit, style.meter_unlit) >= MIN_CONTRAST,
		"style",
		"and a lit segment separates from its ghost"
	)
	_expect(
		_contrast(style.meter_unlit, housing) < MIN_CONTRAST,
		"style",
		"and the ghost stays a face, not a reading"
	)
	if (
		style.meter_digit_px <= 0.0
		or style.meter_segment_px <= 0.0
		or style.meter_cells <= 0
		or style.meter_label_size <= 0
	):
		_fail("style", "the meter has no digit height, segment weight, cell count or label size")
	# The tip's LED shares the meter's face, smaller: both rows must fit one
	# housing, so a tip digit as tall as the fare's is a layout defect.
	_expect(
		(
			style.tip_digit_px > 0.0
			and style.tip_segment_px > 0.0
			and style.tip_digit_px < style.meter_digit_px
		),
		"style",
		"the tip's LED has a digit height and a segment weight, under the meter's"
	)
	# The takings' LED likewise, and never in fewer cells than the fare's: a
	# sum that overflows drops its LEADING digit (`SevenSegment.cells_of`).
	_expect(
		(
			style.total_digit_px > 0.0
			and style.total_segment_px > 0.0
			and style.total_digit_px < style.meter_digit_px
			and style.total_cells >= style.meter_cells
		),
		"style",
		"the total's LED has a digit height and a segment weight under the meter's, and its cells"
	)
	# Its red is the meter's turned down, to tell the row from the tip's. The
	# meter's own red clears its ghost by a hair over `MIN_CONTRAST`, so a
	# dimmer one cannot hold that bar; it holds half, and stays under the lit.
	var total_lit: Color = style.total_lit
	_expect(
		(
			total_lit.r > total_lit.g * 2.0
			and total_lit.r > total_lit.b * 2.0
			and total_lit.get_luminance() < lit.get_luminance()
			and _contrast(total_lit, style.meter_unlit) >= MIN_CONTRAST * 0.5
		),
		"style",
		"the total's digits are a dimmer red than the meter's, and still off their ghost"
	)
	if (
		style.timer_size <= 0
		or style.timer_unit_size <= 0
		or style.timer_unit_gap < 0
		or style.timer_warn_s <= 0.0
	):
		_fail("style", "the timer has no size, or no bar under which it is urgent")
	if style.callout_size_en <= 0 or style.callout_size_zh <= 0 or style.callout_hold_s <= 0.0:
		_fail("style", "the callout has no sizes, or no hold after a fare ends")
	_expect(
		(
			style.callout_caption_size_zh > style.callout_caption_size
			and style.callout_sub_size_zh > style.callout_sub_size
			and style.callout_size_zh > style.callout_size_en
		),
		"style",
		"the Chinese callout sizes are larger than the Latin ones — the Kai thins out"
	)
	# The pips: both legible on the map, the destination the fare's red and
	# the pool's amber a different hue — one colour would make every stand a
	# destination.
	_expect(
		(
			_contrast(style.map_pickup, style.map_field) >= MIN_CONTRAST
			and _contrast(style.map_destination, style.map_field) >= MIN_CONTRAST
		),
		"style",
		"both pips read on the map"
	)
	_expect(
		(
			style.map_destination.r > style.map_destination.g * 2.0
			and style.map_pickup.g > style.map_pickup.r * 0.6
		),
		"style",
		"the destination's pip is red and the pool's is not"
	)
	if style.map_pending_px <= 0.0 or style.map_pin_px <= style.map_pending_px:
		_fail("style", "map_pending_px is 0, or the destination's pin is not larger")
	if style.map_beacon_px <= 0.0:
		_fail("style", "map_beacon_px is 0 — is it missing from the .tres?")
	if style.timer_outline_px <= 0:
		_fail("style", "the bare timer has no outline — it would vanish on a light road")

	# The head-up look (`Q163`): every bare readout casts a dark shadow, and
	# the frame and the vignette exist — a zero here is a key missing from the
	# .tres, and a white shadow is lettering that vanishes on the sky.
	_expect(
		(
			style.float_shadow_px > 0
			and style.float_shadow.a > 0.0
			and style.float_shadow.get_luminance() < 0.2
		),
		"style",
		"every bare readout casts a dark shadow"
	)
	_expect(
		(
			style.frame_ink.a > 0.0
			and style.frame_px > 0.0
			and style.frame_arm_px > 0.0
			and style.map_fade_px > 0.0
			and style.dial_sweep_px > 0.0
			and style.vignette_share > 0.0
			and style.vignette_share < 0.5
		),
		"style",
		"the frame's brackets, the vignette, the scope's fade and the sweep are all drawn"
	)
	var box := Vector2(1920.0, 1080.0)
	var corners: Array[PackedVector2Array] = HeadUpFrameScript.brackets(box, 16.0, 48.0)
	_expect(
		(
			corners.size() == 4
			and corners[0][1] == Vector2(16.0, 16.0)
			and corners[0][2] == Vector2(64.0, 16.0)
			and corners[2][1] == Vector2(1904.0, 1064.0)
			and corners[2][0] == Vector2(1904.0, 1016.0)
		),
		"style",
		"each bracket turns at its corner, inset, with its arms pointing inward"
	)

	# Ink must be readable on its own field. Two numbers, and either can be
	# nudged past the other by someone tuning a colour they liked.
	if _contrast(style.plate_ink, style.plate_field) < MIN_CONTRAST:
		_fail("style", "plate ink is too close in luminance to the plate field")
	if _contrast(style.chip_ink, style.chip_field) < MIN_CONTRAST:
		_fail("style", "chip ink is too close in luminance to the chip field")

	# 🔴 **Green gains, red loses, and a swap renders perfectly.** This is the
	# oldest convention a driver has — the traffic signal, and the car's own
	# brake lamps — and the two colours sit one `.tres` edit apart. Transposed,
	# the bar moves exactly as convincingly and tells the driver the opposite of
	# the truth. No frame catches that; a rule about which channel dominates
	# does.
	#
	# ⚠️ The taxi-red rule this replaced, and why the convention beat it, is in
	# `hud_style.gd`.
	if style.accent.g <= style.accent.r or style.accent.g <= style.accent.b:
		_fail("style", "the gaining half of the bar is not green — green is go")
	elif style.accent_negative.r <= style.accent_negative.g:
		_fail("style", "the losing half of the bar is not red — red is stop")
	else:
		print("  style: the bar gains green and loses red")

	if style.chamfer_px <= 0.0:
		_fail("style", "chamfer_px is 0 — the panels are plain rectangles again")

	# ⚠️ **The bar must be able to say two different things.** It reads
	# acceleration, signed, and if the two hues collapse together then gaining
	# and losing speed render identically — a bar that moves and means nothing,
	# which is what it was before it carried a reading at all.
	if style.accent.is_equal_approx(style.accent_negative):
		_fail("style", "the bar draws the same colour gaining and losing speed")
	elif style.accent_track.a <= 0.0:
		_fail("style", "the bar has no bed, so a reading of zero looks like a dead panel")
	else:
		print("  style: the bar reads two ways and has a bed to read against")

	if style.accel_full_scale_mps2 <= 0.0 or style.accel_smoothing_s <= 0.0:
		_fail("style", "the acceleration bar's scale or smoothing is zero")

	# 🔴 **The wrong-way sign must still be a NO ENTRY.** It is drawn from three
	# numbers quoted off the sign standing on the pole, and every one of them can
	# be tuned in the `.tres` by someone who thinks they are picking a HUD colour.
	# A HUD sign in the wrong red, or with a bar drawn to the wrong proportion, is
	# not a styling choice — it is a different sign, and `Q67` proved that reads
	# as perfectly correct to everyone who looks at it.
	var disc_red: bool = (
		style.warn_disc.r > style.warn_disc.g and style.warn_disc.r > style.warn_disc.b
	)
	var bar_legible: bool = _contrast(style.warn_bar, style.warn_disc) >= MIN_CONTRAST
	if not disc_red:
		_fail("style", "the wrong-way sign is not red — it is a NO ENTRY, not a decoration")
	if not bar_legible:
		_fail("style", "the NO ENTRY bar is not legible against its own disc")
	if disc_red and bar_legible:
		print("  style: the wrong-way sign is a red disc with a legible bar")

	if (
		not is_equal_approx(style.warn_bar_length, SIGN_BAR_LENGTH)
		or not is_equal_approx(style.warn_bar_thickness, SIGN_BAR_THICKNESS)
	):
		_fail(
			"style",
			(
				(
					"the HUD draws NO ENTRY at %.3f x %.3f and the sign on the pole is "
					+ "%.3f x %.3f — see hud_style.gd, and Q67 for why nobody can see this"
				)
				% [
					style.warn_bar_length,
					style.warn_bar_thickness,
					SIGN_BAR_LENGTH,
					SIGN_BAR_THICKNESS
				]
			)
		)
	else:
		print("  style: the HUD's NO ENTRY matches the one on the pole")

	# ⚠️ A sign that does not blink is a sign that has stopped being an alarm, and
	# one that blinks too fast is a hazard rather than a warning about one.
	if style.warn_blink_hz <= 0.0:
		_fail("style", "the wrong-way sign does not blink")
	elif style.warn_blink_hz > MAX_BLINK_HZ:
		_fail(
			"style",
			(
				"the sign blinks at %.1f Hz, over the %.1f Hz photosensitivity ceiling"
				% [style.warn_blink_hz, MAX_BLINK_HZ]
			)
		)
	else:
		print(
			(
				"  style: the sign blinks at %.1f Hz, under the %.1f Hz ceiling"
				% [style.warn_blink_hz, MAX_BLINK_HZ]
			)
		)


## The meter's numerals (`Q139`). A wrong segment table draws a perfectly
## convincing wrong number, which is the worst thing a speedometer can do.
func _check_digits() -> void:
	# 🔴 The whole table, restated in segment LETTERS rather than checked by
	# count: a 4 lit as `abfg` has the right number of segments and is not a 4,
	# and that mutation survived the count. Two copies that must agree, which is
	# this file's `SIGN_BAR_LENGTH` arrangement and for its reason.
	var lights: Dictionary[String, String] = {
		"0": "abcdef",
		"1": "bc",
		"2": "abdeg",
		"3": "abcdg",
		"4": "bcfg",
		"5": "acdfg",
		"6": "acdefg",
		"7": "abc",
		"8": "abcdefg",
		"9": "abcdfg",
		"r": "eg",
		"-": "g",
		" ": "",
	}
	var wrong := PackedStringArray()
	for glyph: String in lights:
		var wanted: int = 0
		for letter: String in lights[glyph]:
			wanted |= 1 << "abcdefg".find(letter)
		if SevenSegmentScript.segments_of(glyph) != wanted:
			wrong.append(glyph)
	_expect(
		wrong.is_empty(), "digits", "every numeral lights its own segments (%s)" % ", ".join(wrong)
	)
	_expect(
		(
			SevenSegmentScript.segments_of("0") & 0b1000000 == 0
			and SevenSegmentScript.segments_of("1") == 0b0000110
		),
		"digits",
		"0 leaves the middle dark and 1 is the two on the right"
	)
	_expect(
		SevenSegmentScript.segments_of("X") == 0,
		"digits",
		"a character no meter has lights nothing"
	)

	# Every segment of every cell is drawn, lit or ghost, and the value is
	# right-aligned: "48" in three cells is ghost, 4, 8.
	var mesh: ArrayMesh = SevenSegmentScript.build(
		"48", 3, 60.0, 8.0, 0.0, Color.WHITE, Color.BLACK
	)
	if mesh == null:
		_fail("digits", "a three-cell display built no mesh — every assertion below is inert")
		return
	var arrays: Array = mesh.surface_get_arrays(0)
	var points: PackedVector2Array = arrays[Mesh.ARRAY_VERTEX]
	var inks: PackedColorArray = arrays[Mesh.ARRAY_COLOR]
	var per_cell: int = 7 * 4 * 3
	_expect(points.size() == per_cell * 3, "digits", "three cells draw all 21 segments")
	var lit_by_cell: Array[int] = [0, 0, 0]
	for index: int in range(0, points.size(), 12):
		if inks[index] == Color.WHITE:
			lit_by_cell[floori(index / float(per_cell))] += 1
	_expect(
		lit_by_cell == [0, 4, 7],
		"digits",
		'"48" is a ghost, then a 4, then an 8 — right-aligned (%s)' % str(lit_by_cell)
	)
	var box: Vector2 = SevenSegmentScript.display_size(3, 60.0, 0.0)
	var inside: bool = true
	for point: Vector2 in points:
		inside = inside and Rect2(Vector2.ZERO, box).grow(0.01).has_point(point)
	_expect(inside, "digits", "and nothing is drawn outside the display's own box")
	_expect(
		SevenSegmentScript.build("1", 0, 60.0, 8.0, 0.0, Color.WHITE, Color.BLACK) == null,
		"digits",
		"no cells, no mesh"
	)

	# The decimal point (`P3-5a`): a mark on the cell before it, not a cell.
	var cells: Array[Array] = SevenSegmentScript.cells_of("29.0", 4)
	_expect(
		cells == [[" ", false], ["2", false], ["9", true], ["0", false]],
		"digits",
		'"29.0" is four cells with the 9 dotted, right-aligned (%s)' % str(cells)
	)
	_expect(
		SevenSegmentScript.cells_of(".5", 2) == [[" ", false], ["5", false]],
		"digits",
		"a dot with no cell before it marks nothing"
	)
	_expect(
		SevenSegmentScript.cells_of("1234.5", 3) == [["3", false], ["4", true], ["5", false]],
		"digits",
		"a value wider than the display keeps its right-hand cells, dot included"
	)
	var dotted: ArrayMesh = SevenSegmentScript.build(
		"29.0", 4, 60.0, 8.0, 0.0, Color.WHITE, Color.BLACK
	)
	var plain: ArrayMesh = SevenSegmentScript.build(
		"290", 4, 60.0, 8.0, 0.0, Color.WHITE, Color.BLACK
	)
	var dotted_points: PackedVector2Array = dotted.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var dotted_inks: PackedColorArray = dotted.surface_get_arrays(0)[Mesh.ARRAY_COLOR]
	var plain_points: PackedVector2Array = plain.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	_expect(
		plain_points.size() == per_cell * 4 and dotted_points.size() == per_cell * 4 + 6,
		"digits",
		"the dot is six vertices after every cell's segments, and none without it"
	)
	var dot_ok: bool = dotted_points.size() == per_cell * 4 + 6
	if dot_ok:
		var cell_w: float = 60.0 * SevenSegmentScript.CELL_ASPECT
		var pitch: float = cell_w + 60.0 * SevenSegmentScript.CELL_GAP
		# The dotted cell is the third (index 2): its right edge and the next's left.
		var gap_from: float = 2.0 * pitch + cell_w
		var gap_to: float = 3.0 * pitch
		for index: int in range(per_cell * 4, dotted_points.size()):
			var point: Vector2 = dotted_points[index]
			dot_ok = (
				dot_ok
				and point.x >= gap_from - 0.01
				and point.x <= gap_to + 0.01
				and point.y >= 60.0 - 8.0 - 0.01
				and dotted_inks[index] == Color.WHITE
			)
	_expect(dot_ok, "digits", "and it sits lit at the foot of the gap after the 9")


# ----------------------------------------------------------- plate tuning ----


## What the fare panels say (`P3-5a`), on synthetic fares: the pickup while
## idle, the destination once hailed, the outcome held after, the clock on
## both sides of its bar, and money as the 咪錶 shows it.
func _check_fare_face() -> void:
	var tariff: Resource = load(FareTariffScript.PATH)
	var style: Resource = load(HudStyleScript.PATH)
	if tariff == null or style == null:
		_fail("face", "%s or the style did not load" % FareTariffScript.PATH)
		return
	if style.callout_sub_size <= 0 or style.callout_caption_size <= 0:
		_fail("face", "callout_sub_size or callout_caption_size is 0 — missing from the .tres?")
	if style.tick_size <= 0 or style.tick_fade_s <= 0.0:
		_fail("face", "the tick has no size or no fade")
	var stand: RefCounted = _stop(
		"Tonnochy Road outside Sun Hung Kai Centre",
		"杜老誌道新鴻基中心外",
		Vector3(100.0, 0.0, 0.0),
		["Sun Hung Kai Centre", "新鴻基中心"],
		["TONNOCHY ROAD", "杜老誌道"]
	)
	var square: RefCounted = _stop(
		"Russell Street (within Times Square)",
		"羅素街（時代廣場內）",
		Vector3(900.0, 0.0, 400.0),
		["Times Square", "時代廣場"],
		["RUSSELL STREET", "羅素街"]
	)
	# No building near it and its edge unnamed: the publisher's description is
	# all there is, and the subtitle is the distance alone.
	var kerb: RefCounted = _stop(
		"Harbour Road (opposite to Great Eagle Centre)", "港灣道（鷹君中心對面）", Vector3.ZERO, [], []
	)
	var idle: int = FareSystemScript.State.IDLE
	var boarding: int = FareSystemScript.State.BOARDING
	var carrying: int = FareSystemScript.State.CARRYING

	var face: RefCounted = FareFaceScript.new(3, "en")
	var zh: RefCounted = FareFaceScript.new(3, "zh")
	face.on_sampled(idle, null, null, 10.0, 0.0)
	_expect(
		face.caption.is_empty() and face.callout.is_empty() and not face.has_target,
		"face",
		"idle with no customer, nothing is said and nothing is pointed at (the user's call)"
	)
	face.on_sampled(idle, null, stand, 10.0, 0.0)
	_expect(
		(
			face.caption.is_empty()
			and face.has_target
			and not face.target_is_destination
			and face.target == stand.point
		),
		"face",
		"idle with a pending customer, the arrow points at the closest one and the box stays down"
	)
	_expect(not face.target_is_destination, "face", "and every pending customer is marked")
	_expect(
		(
			face.meter_text == "0.0"
			and face.total_text == "0.0"
			and face.total_caption == "TOTAL"
			and face.tip_text.is_empty()
			and face.show_total
			and not face.show_timer
		),
		"face",
		"the meter reads nothing yet, the total nothing, no tip, and the clock is down"
	)
	face.on_sampled(idle, null, null, 10.0, 245.7)
	zh.on_sampled(idle, null, null, 10.0, 245.7)
	_expect(
		(
			face.total_text == "245.7"
			and zh.total_text == "245.7"
			and face.total_caption == "TOTAL"
			and zh.total_caption == "合計"
		),
		"face",
		"the session's takings read under the meter as LED digits, the chip in the language"
	)

	var fare: RefCounted = FareScript.new()
	fare.pickup = stand
	fare.destination = square
	fare.meter = FareMeterScript.new(tariff)
	fare.allowance_s = 60.0
	fare.remaining_s = 42.4
	fare.remaining_road_m = 1234.0
	face.on_sampled(boarding, fare, null, 10.0, 0.0)
	_expect(
		(
			face.caption == "PICKING UP"
			and face.callout == "Times Square"
			and face.callout_sub == "RUSSELL STREET"
		),
		"face",
		"boarding: the caption says so, the destination's building, its street, no distance"
	)
	zh.on_sampled(boarding, fare, null, 10.0, 0.0)
	_expect(
		zh.caption == "上客中" and zh.callout == "時代廣場" and zh.callout_sub == "羅素街",
		"face",
		"and in Chinese the same (%s)" % zh.callout
	)
	_expect(
		face.has_target and face.target_is_destination and face.target == square.point,
		"face",
		"and the guide points at the destination, as the destination"
	)
	_expect(
		face.target_is_destination,
		"face",
		"with the pending customers unmarked while someone is aboard"
	)
	_expect(not face.show_timer, "face", "the clock waits for the passenger to board")
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(
		face.caption == "DESTINATION" and face.callout_sub == "RUSSELL STREET  1.2 km",
		"face",
		"carrying: DESTINATION, and the road distance left after the street (%s)" % face.callout_sub
	)
	fare.remaining_road_m = 320.4
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(face.callout_sub == "RUSSELL STREET  320 m", "face", "under a kilometre, in metres")
	fare.destination = kerb
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(
		(
			face.callout == "Harbour Road (opposite to Great Eagle Centre)"
			and face.callout_sub == "320 m"
		),
		"face",
		"with no building and no street name, the description leads and the distance stands alone"
	)
	fare.destination = square
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(
		face.show_timer and face.timer_text == "43" and not face.timer_urgent,
		"face",
		"carrying, 42.4 s left reads 43 — rounded up, not down — and is not urgent"
	)
	_expect(face.meter_text == "29.0", "face", "and the meter shows the flagfall, to one place")
	fare.remaining_s = 10.0
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(face.timer_urgent, "face", "at the bar, the clock is urgent")
	fare.remaining_s = 10.05
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(not face.timer_urgent, "face", "a twentieth past it, not yet")
	fare.meter.advance(2200.0, 0.0)
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(
		face.meter_text == "31.1", "face", "2,200 m reads 31.1 — the first unit past the flagfall"
	)

	# The receipt (`P3-49`): what banked, over the sum that made it — the
	# meter, the time and the skills as one sum (by name they overran the box).
	# 31.1 on the meter from the 2,200 m above; 12.5 of time; two drifts and a
	# speed.
	fare.banked_hkd = 122.88
	fare.time_hkd = 12.5
	fare.awards.append(FareScript.Award.new(FareScript.Skill.DRIFT, 5.0))
	fare.awards.append(FareScript.Award.new(FareScript.Skill.SPEED, 5.0))
	fare.awards.append(FareScript.Award.new(FareScript.Skill.DRIFT, 5.0))
	fare.skills_hkd = 15.0
	fare.tip_hkd = 27.5
	face.on_ended(fare, true)
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(
		(
			face.caption == "DELIVERED · TIP HK$27.5"
			and face.callout == "HK$122.9"
			and (face.callout_sub == "meter 31.1 + time 12.5 + skills 15.0")
		),
		"face",
		"delivered: the callout holds what was banked over the receipt (%s)" % face.callout_sub
	)
	zh.on_ended(fare, true)
	zh.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(
		zh.caption == "已送達 · 小費 HK$27.5" and zh.callout_sub == "咪錶 31.1 + 時間 12.5 + 技巧 15.0",
		"face",
		"and in Chinese (%s)" % zh.callout_sub
	)
	_expect(
		(
			face.award_text(fare.awards[0]) == "+HK$5.0 drift"
			and zh.award_text(fare.awards[1]) == "+HK$5.0 高速行駛"
		),
		"face",
		"a skill flashes as its money and its name"
	)
	var flight: RefCounted = FareScript.Award.new(FareScript.Skill.AIR, 5.0)
	_expect(
		face.award_text(flight) == "+HK$5.0 airborne" and zh.award_text(flight) == "+HK$5.0 凌空飛躍",
		"face",
		"a flight flashes as airborne / 凌空飛躍 (`P3-51`, `Q169`)"
	)
	_expect(
		face.practice_text(flight) == "airborne" and zh.practice_text(fare.awards[0]) == "甩尾",
		"face",
		"a skill with no passenger aboard flashes its name alone, no money"
	)
	# The style combo (`P3-2b`, `Q205`): the user's 車手 over each skill held,
	# in the 成績表's order, a count and never money.
	var combo: RefCounted = StyleComboScript.new(load(SkillProfileScript.PATH))
	combo.hit(FareScript.Skill.SPEED)
	combo.hit(FareScript.Skill.CLOSE_CALL)
	combo.hit(FareScript.Skill.DRIFT)
	combo.hit(FareScript.Skill.SPEED)
	_expect(
		(
			zh.combo_text(combo) == "車手 ×4"
			and face.combo_text(combo) == "COMBO ×4"
			and zh.combo_parts(combo) == "甩尾 ×1 · 高速行駛 ×2 · 險過剃頭 ×1"
			and face.combo_parts(combo) == "drift ×1 · high speed ×2 · hair's-breadth pass ×1"
		),
		"face",
		(
			"a combo reads 車手 ×4 over each skill and its count (%s / %s)"
			% [zh.combo_parts(combo), face.combo_parts(combo)]
		)
	)
	# The live line's skill (the user's call, 2026-11-13): the one that just
	# joined, with ITS count in the combo, not the total's — and the money
	# first only when a passenger paid it, as the flash it replaces said.
	var joined: RefCounted = FareScript.Award.new(FareScript.Skill.SPEED, 5.0)
	_expect(
		(
			zh.combo_skill_text(joined, combo, false) == "高速行駛 ×2"
			and face.combo_skill_text(joined, combo, false) == "high speed ×2"
			and zh.combo_skill_text(joined, combo, true) == "+HK$5.0 高速行駛 ×2"
		),
		"face",
		(
			"the live line names the skill that joined and its own count (%s / %s)"
			% [zh.combo_skill_text(joined, combo, false), zh.combo_skill_text(joined, combo, true)]
		)
	)
	# An early arrival is named in the delivery's caption, since its flash is
	# overwritten by the banked sum in the same call.
	var early_fare: RefCounted = FareScript.new()
	early_fare.meter = FareMeterScript.new(tariff)
	early_fare.meter.advance(2200.0, 0.0)
	early_fare.awards.append(FareScript.Award.new(FareScript.Skill.EARLY, 10.0))
	early_fare.skills_hkd = 10.0
	early_fare.time_hkd = 12.5
	early_fare.tip_hkd = 22.5
	early_fare.banked_hkd = 53.6
	face.on_ended(early_fare, true)
	face.on_sampled(idle, early_fare, stand, 10.0, 122.88)
	_expect(
		(
			face.caption == "DELIVERED · +HK$10.0 early · TIP HK$22.5"
			and face.callout_sub == "meter 31.1 + time 12.5 + skills 10.0"
		),
		"face",
		"an early arrival is named at the door (%s)" % face.caption
	)
	zh.on_ended(early_fare, true)
	zh.on_sampled(idle, early_fare, stand, 10.0, 122.88)
	_expect(
		zh.caption == "已送達 · +HK$10.0 走得快好世界 · 小費 HK$22.5",
		"face",
		"and in Chinese (%s)" % zh.caption
	)
	var bare: RefCounted = FareScript.new()
	bare.pickup = stand
	bare.destination = square
	bare.meter = FareMeterScript.new(tariff)
	_expect(
		face.receipt(bare) == "meter 29.0",
		"face",
		"a fare with no tip is the meter alone (%s)" % face.receipt(bare)
	)
	_expect(
		face.meter_text == "0.0" and face.total_text == "122.9" and not face.show_timer,
		"face",
		"everything but the total resets: the meter reads 0.0, the clock is down"
	)
	_expect(
		face.has_target and not face.target_is_destination and face.target == stand.point,
		"face",
		"and the guide is back on the closest pending customer, ring down"
	)
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(face.caption.begins_with("DELIVERED"), "face", "still held on the third sample")
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(
		face.caption.is_empty() and face.callout.is_empty(),
		"face",
		"and on the fourth the box is down"
	)

	# A bail is said as what it is, over what walked out unpaid: the meter
	# and every skill that had paid.
	fare.banked_hkd = 0.0
	fare.tip_hkd = 0.0
	fare.time_hkd = 0.0
	face.on_ended(fare, false)
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(
		(
			face.caption == "RAN OFF WITHOUT PAYING"
			and face.callout == "HK$0.0"
			and face.callout_sub == "meter 31.1 + skills 15.0 lost"
		),
		"face",
		"bailed says so, over what was lost (%s)" % face.callout_sub
	)
	zh.on_ended(fare, false)
	zh.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(
		zh.caption == "乘客走數" and zh.callout_sub == "咪錶 31.1 + 技巧 15.0 冇收",
		"face",
		"and in Chinese (%s)" % zh.callout_sub
	)
	# A new hail inside the hold wins: the outcome is old news.
	face.on_sampled(boarding, fare, null, 10.0, 122.88)
	_expect(face.caption == "PICKING UP", "face", "and a new hail inside the hold wins")
	face.on_sampled(idle, fare, stand, 10.0, 122.88)
	_expect(face.caption.is_empty(), "face", "with the old notice dropped, not resumed")

	# A penalty (`P3-50`, planned) is an award with negative money: docked on
	# the receipt with a minus, flashed as a deduction.
	var docked: RefCounted = FareScript.Award.new(FareScript.Skill.CRASH, -5.0)
	var bumped: RefCounted = FareScript.Award.new(FareScript.Skill.BUMP, -2.0)
	bare.awards.append(docked)
	bare.skills_hkd = -5.0
	bare.time_hkd = 4.0
	_expect(
		(
			face.receipt(bare) == "meter 29.0 + time 4.0 + skills −5.0"
			and face.award_text(docked) == "−HK$5.0 touching an object (serious)"
			and zh.award_text(docked) == "−HK$5.0 碰及物體（嚴重）"
			and face.award_text(bumped) == "−HK$2.0 touching an object (minor)"
			and zh.award_text(bumped) == "−HK$2.0 碰及物體（輕微）"
		),
		"face",
		"a penalty is docked on the receipt and flashed as a deduction (%s)" % face.receipt(bare)
	)
	# Every skill is named in `exam_sheet.json` (`P3-76`, `Q169`) in both languages: a
	# value appended to `Fare.Skill` with no row in `exam_sheet.json` reads as
	# its key in brackets, and fails here rather than flashing "[skill]". And
	# the Kai draws every Chinese one: the tick sets them in the plate's face,
	# and a glyph it lacks falls back to the theme's, which has no CJK on the
	# web build — 軚 (U+8EDA) is why the drift is still 甩尾. The BARE face,
	# not `load_font_zh`'s: its fallback would answer `has_char` for the Kai.
	var kai: Font = load(str(StreetPlateScript.load_tuning().get("font_zh", ""))) as Font
	if kai == null:
		_fail("face", "the plate's Kai did not load, so no name's glyphs were checked")
	for skill: int in FareScript.Skill.size():
		for named: RefCounted in [face, zh]:
			var said: String = named.skill_name(skill)
			_expect(
				not said.is_empty() and not said.begins_with("["),
				"face",
				"skill %d has a name (%s)" % [skill, said]
			)
		if kai == null:
			continue
		var chinese: String = zh.skill_name(skill)
		for index: int in chinese.length():
			if not kai.has_char(chinese.unicode_at(index)):
				_fail("face", "the Kai has no '%s' for %s" % [chinese[index], chinese])
	_expect(
		(
			zh.skill_name(FareScript.Skill.NEAR_MISS) == "貼身而過"
			and zh.skill_name(FareScript.Skill.CLOSE_CALL) == "險過剃頭"
			and face.skill_name(FareScript.Skill.CLOSE_CALL) == "hair's-breadth pass"
			and zh.skill_name(FareScript.Skill.SPEED) == "高速行駛"
			and zh.skill_name(FareScript.Skill.EARLY) == "走得快好世界"
		),
		"face",
		"a bonus reads as a feat, never a fault with a tier (Q169)"
	)
	# The tip, live, under the meter while carrying and nowhere else: digits
	# for the LED, the chip beside them.
	fare.tip_hkd = 27.5
	face.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(
		face.tip_text == "27.5" and face.tip_caption == "TIP",
		"face",
		"carrying, the tip stands under the meter as LED digits (%s)" % face.tip_text
	)
	_expect(not face.show_total, "face", "and the takings step aside for it")
	zh.on_sampled(carrying, fare, null, 10.0, 0.0)
	_expect(zh.tip_text == "27.5" and zh.tip_caption == "小費", "face", "and in Chinese")
	face.on_sampled(boarding, fare, null, 10.0, 0.0)
	_expect(
		face.tip_text.is_empty() and face.tip_caption.is_empty(), "face", "boarding, no tip yet"
	)
	_expect(face.show_total, "face", "so the takings hold the line until the door shuts")

	_expect(
		(
			FareFaceScript.money(102.5) == "102.5"
			and FareFaceScript.money(29.0) == "29.0"
			and FareFaceScript.seconds(0.2) == "1"
			and FareFaceScript.seconds(0.0) == "0"
			and FareFaceScript.seconds(-1.0) == "0"
			and FareFaceScript.distance(324.9) == "320 m"
			and FareFaceScript.distance(995.0) == "1.0 km"
			and FareFaceScript.flash(2.1) == "+HK$2.1"
		),
		"face",
		"money is HK$ to one place, the clock never reads below zero, distance steps by 10 m"
	)


## The world guide (`Q142`): its table, and how size and colour answer distance.
func _check_guide() -> void:
	var profile: Resource = load(FareGuideProfileScript.PATH)
	if profile == null:
		_fail("guide", "%s did not load" % FareGuideProfileScript.PATH)
		return
	var floors: Dictionary[String, float] = {
		"near_m": profile.near_m,
		"far_m": profile.far_m,
		"arrow_near_m": profile.arrow_near_m,
		"arrow_far_m": profile.arrow_far_m,
		"height_m": profile.height_m,
		"ring_radius_m": profile.ring_radius_m,
		"ring_width_m": profile.ring_width_m,
		"ring_lift_m": profile.ring_lift_m,
		"pulse_hz": profile.pulse_hz,
		"pulse_depth": profile.pulse_depth,
		"ring_alpha": profile.ring_alpha,
		"pointer_height_m": profile.pointer_height_m,
		"pointer_length_m": profile.pointer_length_m,
		"pointer_width_m": profile.pointer_width_m,
		"pointer_bob_m": profile.pointer_bob_m,
		"pointer_bob_hz": profile.pointer_bob_hz,
		"pointer_spin_hz": profile.pointer_spin_hz,
	}
	for key: String in floors:
		if floors[key] <= 0.0:
			_fail("guide", "%s is 0 — is it missing from the .tres?" % key)
	_expect(profile.far_m > profile.near_m, "guide", "far is further than near")
	_expect(
		profile.arrow_near_m > profile.arrow_far_m,
		"guide",
		"the arrow is LARGER near than far (the user's call)"
	)
	var far: Color = profile.far_colour
	var near: Color = profile.near_colour
	_expect(
		far.r > far.g * 2.0 and near.g > near.r * 2.0,
		"guide",
		"red far, green near (the user's call)"
	)
	_expect(profile.ring_width_m < profile.ring_radius_m, "guide", "the ring is a band, not a disc")
	_expect(
		(
			profile.pending_colour.a > 0.0
			and profile.pending_colour.g > profile.pending_colour.b * 2.0
		),
		"guide",
		"the pending customers' rings have a colour, and it is the map's amber, not a blue"
	)
	_expect(
		(
			FareGuideScript.closeness(profile, profile.far_m + 1.0) == 0.0
			and FareGuideScript.closeness(profile, profile.far_m) == 0.0
			and FareGuideScript.closeness(profile, profile.near_m) == 1.0
			and FareGuideScript.closeness(profile, 0.0) == 1.0
		),
		"guide",
		"closeness is 0 at and beyond far, 1 at and inside near"
	)
	var mid: float = (profile.near_m + profile.far_m) * 0.5
	var a: float = FareGuideScript.closeness(profile, mid)
	var b: float = FareGuideScript.closeness(profile, mid - 10.0)
	_expect(is_equal_approx(a, 0.5) and b > a, "guide", "halfway reads 0.5 and closer reads more")
	var arrow: ArrayMesh = FareGuideScript.arrow_mesh(1.0)
	var ring: ArrayMesh = FareGuideScript.ring_mesh(4.0, 0.6)
	var arrow_points: PackedVector3Array = arrow.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var ring_points: PackedVector3Array = ring.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	_expect(
		arrow_points.size() == 9 and arrow_points[0] == Vector3(0.0, 0.0, -0.5),
		"guide",
		"the arrow is three triangles with its nose along -Z"
	)
	var flat: bool = ring_points.size() == 48 * 6
	var banded: bool = flat
	for point: Vector3 in ring_points:
		flat = flat and point.y == 0.0
		var r: float = Vector2(point.x, point.z).length()
		banded = banded and (is_equal_approx(r, 4.0) or is_equal_approx(r, 3.4))
	_expect(flat and banded, "guide", "the ring is flat, 48 segments between radius 3.4 and 4.0")
	_expect(
		profile.pointer_height_m > profile.ring_lift_m,
		"guide",
		"the pointer hangs above its ring, not in the road"
	)
	var pointer: ArrayMesh = FareGuideScript.pointer_mesh(2.0, 1.4, 4)
	var pointer_arrays: Array = pointer.surface_get_arrays(0)
	var pointer_points: PackedVector3Array = pointer_arrays[Mesh.ARRAY_VERTEX]
	var pointer_colours: PackedColorArray = pointer_arrays[Mesh.ARRAY_COLOR]
	var tip_down: bool = pointer_points.size() == 4 * 3 + 2 * 3
	var tips: int = 0
	for point: Vector3 in pointer_points:
		if point == Vector3.ZERO:
			tips += 1
		else:
			tip_down = tip_down and is_equal_approx(point.y, 2.0)
	_expect(
		tip_down and tips == 4 and pointer_colours.size() == pointer_points.size(),
		"guide",
		"the pointer is a capped four-sided spike, tip at its origin pointing down, shaded per face"
	)


## A synthetic stop the way `FareSystem` resolves one: the publisher's
## description, the document's `place` (empty for none) and the graph's road.
static func _stop(
	en: String, zh: String, point: Vector3, place: PackedStringArray, road: PackedStringArray
) -> RefCounted:
	var stop: RefCounted = FareScript.Stop.new()
	stop.region = "test"
	stop.id = en
	var node: Dictionary = {"name": {"en": en, "zh": zh}}
	if place.size() == 2:
		node["place"] = {"en": place[0], "zh": place[1]}
	stop.node = node
	stop.point = point
	if road.size() == 2:
		stop.road_en = road[0]
		stop.road_zh = road[1]
	return stop

# ----------------------------------------------------------------- report ----
