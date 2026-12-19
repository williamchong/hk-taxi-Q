class_name HudFares
extends RefCounted
## The HUD's fare: the 咪錶, the tip clock, the callout, the tick and the style
## combo, and the fare's marks on the map. Moved out of `hud.gd` (`Q319`) with
## its members; `Hud` builds it, holds it, forwards its own `fares` here and
## calls `update` from `_process`. The fare panels are painted from `FareFace`,
## which decides every string; this file only puts them in their rects.

## How far the route's start must move along its edge before the map's line
## is rebuilt, in metres: under half a pixel at any span the map is drawn at.
const ROUTE_STEP_M: float = 0.5

## The fare loop this HUD reads, handed in by `Main` like the car. Null, or a
## system that is not `usable()`, hides the three fare panels.
var fares: FareSystem = null:
	set(value):
		_unfollow_fares()
		fares = value
		_follow_fares()
## The 咪錶 as a second way into the pause (the user's ask): a bare button over
## the housing, since a thumb finds the meter before the two small bars.
var meter_tap: PauseButton = null

var _kit: HudKit = null
var _style: HudStyle = null
var _layout: HudLayout = null
var _language: String = Locale.DEFAULT
## The HUD this is a part of, asked whether it has a car (`Hud.car`).
var _hud: Hud = null
var _graph: RoadGraph = null
## Null under `--minimap=off`, and where there is no city to map.
var _minimap: Minimap = null
## The route last handed to the map (`_paint_route`): its edges and where on
## the first it started.
var _route_edges: PackedInt32Array = PackedInt32Array()
var _route_from_t: float = 0.0

## What the fare panels say (`fare_face.gd`); rebuilt when a system arrives.
var _face: FareFace = null
var _meter_panel: ChamferPanel = null
var _meter: SevenSegment = null
## The session's takings, a third LED under the meter's with its chip (the
## user's calls: a total beside the current fare, and on the meter's display);
## the row gives the tip its place while carrying.
var _total_row: HBoxContainer = null
var _total: SevenSegment = null
var _total_caption: Label = null
## The tip as it stands, a second LED under the meter's while carrying
## (`P3-49`), with its chip; the row hides between fares.
var _tip_row: HBoxContainer = null
var _tip_caption: Label = null
var _tip: SevenSegment = null
## The tip clock: bare numerals in the middle of the frame, no housing (the
## user's call), outlined so they read on any road.
var _timer_box: HBoxContainer = null
var _timer_value: Label = null
var _callout_panel: ChamferPanel = null
## A caption saying what the box is, the place, and the road under it, in one
## language.
var _caption: Label = null
var _callout: Label = null
var _callout_sub: Label = null
## The meter's tick, flashed under the clock and faded out (the user's call).
var _tick: Label = null
var _tick_s: float = 0.0
## The style combo (`P3-2b`, `Q205`), split in two (the user's call,
## 2026-11-13): the live line in the tick's row — the skill that just joined
## and its count, small, beside 車手 ×N with the gap's bar under it — and the
## summary of every skill it holds under the meter, in the `award` slot. The
## final total is held then faded in both once it ends.
var _combo_panel: ChamferPanel = null
var _combo_parts: Label = null
var _combo_live: ChamferPanel = null
var _combo_skill: Label = null
var _combo_value: Label = null
var _combo_bar: ColorRect = null
## Whether the flash in the tick's row is a skill's, which a combo's live line
## replaces at once; a meter tick or a delivery is not, and the line waits.
var _tick_yields: bool = false
## Seconds the ended combo stays up; the last `tick_fade_s` of them fade.
var _combo_fade_s: float = 0.0


func _init(kit: HudKit, hud: Hud, graph: RoadGraph, minimap: Minimap) -> void:
	_kit = kit
	_style = kit.style
	_layout = kit.layout
	_language = kit.language
	_hud = hud
	_graph = graph
	_minimap = minimap


## Every fare panel onto `root`, hidden. `pausable` and `on_pause` are the
## HUD's: the 咪錶 is a second way into the pause.
func build(root: Control, pausable: bool, on_pause: Callable) -> void:
	# ---- the fare: the 咪錶, the tip clock and the callout ----
	#
	# Top is the fare (`Q138`). Deliberately plain (`P3-5a`'s brief): the
	# reserved rects are taken as they are, and nothing here is laid out.
	# All three hide until a usable `FareSystem` is handed in.
	_meter_panel = _kit.housing("Meter", root, _layout.meter)
	# The rows in a stack as wide as the widest, centred in the housing, so the
	# two small LEDs can end where the fare's does — a meter's columns line up.
	var meter_lines := VBoxContainer.new()
	meter_lines.name = "Stack"
	meter_lines.mouse_filter = Control.MOUSE_FILTER_IGNORE
	meter_lines.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	meter_lines.add_theme_constant_override(&"separation", 0)
	HudKit.new_lines(_meter_panel, 0).add_child(meter_lines)
	var meter_row: HBoxContainer = HudKit.new_row(meter_lines, "Row", roundi(_style.plate_pad.y))
	meter_row.alignment = BoxContainer.ALIGNMENT_END
	var currency: Label = HudKit.new_label("Currency", _style.meter_label_size, _style.chip_muted)
	currency.text = "HK$"
	currency.size_flags_vertical = Control.SIZE_SHRINK_END
	meter_row.add_child(currency)
	# The LED (`Q139`): the fare's red, and the one place it is spent.
	_meter = _kit.seven_segment(
		"Digits", _style.meter_digit_px, _style.meter_segment_px, _style.meter_cells
	)
	meter_row.add_child(_meter)
	# The tip, live: the one number on the meter the driver can move at the
	# wheel, on the same LED in the same red (the user's call), smaller.
	# The tip and the takings take turns on one line under the fare (the
	# user's ask), each ending where the fare's digits do.
	var sub_row: HBoxContainer = HudKit.new_row(meter_lines, "SubRow", roundi(_style.plate_pad.y))
	sub_row.alignment = BoxContainer.ALIGNMENT_END
	_tip_row = HudKit.new_row(sub_row, "TipRow", roundi(_style.plate_pad.y))
	_tip_row.visible = false
	_tip_caption = HudKit.new_label("TipCaption", _style.meter_label_size, _style.chip_muted)
	_tip_caption.size_flags_vertical = Control.SIZE_SHRINK_END
	_tip_row.add_child(_tip_caption)
	_tip = _kit.seven_segment(
		"TipDigits", _style.tip_digit_px, _style.tip_segment_px, _style.meter_cells
	)
	_tip_row.add_child(_tip)
	# The takings on the same LED again (the user's ask), in cells of their
	# own: a session outruns the fare's five.
	_total_row = HudKit.new_row(sub_row, "TotalRow", roundi(_style.plate_pad.y))
	_total_caption = HudKit.new_label("TotalCaption", _style.meter_label_size, _style.chip_muted)
	_total_caption.size_flags_vertical = Control.SIZE_SHRINK_END
	_total_row.add_child(_total_caption)
	_kit.in_hei([currency, _tip_caption, _total_caption])
	_total = _kit.seven_segment(
		"TotalDigits", _style.total_digit_px, _style.total_segment_px, _style.total_cells
	)
	# The one LED off the meter's red: dimmer, to be told from the tip's.
	_total.lit = _style.total_lit
	_total_row.add_child(_total)
	# The housing takes a tap as the pause button does (the user's ask): a
	# `PauseButton` with no style draws nothing, and the panel's own filter is
	# held at IGNORE by `ChamferPanel._ready`.
	meter_tap = PauseButton.new()
	meter_tap.name = "PauseTap"
	meter_tap.set_anchors_preset(Control.PRESET_FULL_RECT)
	meter_tap.visible = pausable
	meter_tap.pressed.connect(on_pause)
	_meter_panel.add_child(meter_tap)

	_timer_box = HBoxContainer.new()
	_timer_box.name = "Timer"
	_timer_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_timer_box.alignment = BoxContainer.ALIGNMENT_CENTER
	_timer_box.add_theme_constant_override(&"separation", _style.timer_unit_gap)
	_timer_box.visible = false
	_layout.place(root, _timer_box, _layout.timer)
	_timer_value = _kit.outlined(HudKit.new_label("Value", _style.timer_size, _style.chip_ink))
	_timer_value.size_flags_vertical = Control.SIZE_SHRINK_END
	_timer_box.add_child(_timer_value)
	var seconds: Label = _kit.outlined(
		HudKit.new_label("Unit", _style.timer_unit_size, _style.chip_muted)
	)
	seconds.text = Locale.pick("秒", "s left", _language)
	_kit.in_hei([seconds])
	# Both on their feet, then the unit lifted by the difference of the two
	# descents: bottoms alone would hang it off the number's descender line.
	var foot := MarginContainer.new()
	foot.name = "UnitFoot"
	foot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	foot.size_flags_vertical = Control.SIZE_SHRINK_END
	var lift: float = (
		_timer_value.get_theme_font(&"font").get_descent(_style.timer_size)
		- seconds.get_theme_font(&"font").get_descent(_style.timer_unit_size)
	)
	foot.add_theme_constant_override(&"margin_bottom", maxi(roundi(lift), 0))
	foot.add_child(seconds)
	_timer_box.add_child(foot)

	# The place over the road (`Q142`), in one language (`Locale`).
	var chinese: bool = _language == Locale.CHINESE
	_callout_panel = _kit.bare("Callout", root, _layout.callout)
	var callout_lines: VBoxContainer = HudKit.new_lines(
		_callout_panel, _kit.sized(_style.callout_line_gap_zh, _style.callout_line_gap)
	)
	_caption = HudKit.new_label(
		"Caption",
		_kit.sized(_style.callout_caption_size_zh, _style.callout_caption_size),
		_style.chip_muted
	)
	_style.shade(_caption)
	callout_lines.add_child(_caption)
	_callout = HudKit.new_label(
		"Place", _kit.sized(_style.callout_size_zh, _style.callout_size_en), _style.plate_ink
	)
	callout_lines.add_child(_style.shade(_callout))
	_callout_sub = HudKit.new_label(
		"Road", _kit.sized(_style.callout_sub_size_zh, _style.callout_sub_size), _style.chip_muted
	)
	callout_lines.add_child(_style.shade(_callout_sub))
	_kit.in_hei([_caption])
	if chinese and _kit.font_zh != null:
		_callout.add_theme_font_override(&"font", _kit.font_zh)
		_callout_sub.add_theme_font_override(&"font", _kit.font_zh)

	# The tick: "+HK$2.1" under the clock as a unit begins, bare like the
	# clock, faded over `tick_fade_s`. Its alpha is driven in `update`. Its
	# face is set per flash (`_flash`): a skill flashes its 黃紙 item (`Q169`),
	# and the theme's face has no CJK glyph of its own to draw it in.
	_tick = _kit.outlined(HudKit.new_label("Tick", _style.tick_size, _style.chip_ink))
	_tick.visible = false
	_layout.place(root, _tick, _layout.tick)

	# ---- the style combo (`P3-2b`, `Q205`) ----
	#
	# The live line where the skill flashed (the user's call, reversing
	# `Q138`'s "nothing in the middle" for this one line): what is happening
	# now goes where the eye already is. The total on top in the gain's green
	# with the gap's bar under it, and the skill that joined in a row of its
	# own below, small in the chip's ink (the user's call, 2026-11-16). The
	# stack hangs from the row's top, so the total stays in the tick's row
	# and only the skill runs under it.
	var sub_size: int = _kit.sized(_style.callout_sub_size_zh, _style.callout_sub_size)
	_combo_live = _kit.bare("ComboLive", root, _layout.tick)
	var live_lines: VBoxContainer = HudKit.new_lines(_combo_live, 0)
	live_lines.alignment = BoxContainer.ALIGNMENT_BEGIN
	_combo_value = _kit.outlined(HudKit.new_label("Total", _style.tick_size, _style.accent))
	live_lines.add_child(_combo_value)
	_combo_bar = ColorRect.new()
	_combo_bar.name = "Gap"
	_combo_bar.color = _style.accent
	_combo_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_combo_bar.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	live_lines.add_child(_combo_bar)
	_combo_skill = _kit.outlined(HudKit.new_label("Skill", sub_size, _style.chip_ink))
	live_lines.add_child(_combo_skill)
	# The summary under the meter, in the slot `Q138` reserved for it: a
	# record to glance at, one small line, so it no longer reads as money.
	_combo_panel = _kit.bare("Combo", root, _layout.award)
	_combo_parts = HudKit.new_label("Skills", sub_size, _style.chip_ink)
	HudKit.new_lines(_combo_panel, 0).add_child(_style.shade(_combo_parts))
	for label: Label in [_combo_skill, _combo_value, _combo_parts]:
		HudKit.set_face(label, _kit.font_flash)


## The tick's fade and the ended combo's, every frame.
func update(delta: float) -> void:
	_update_tick(delta)
	_update_combo(delta)


## Let go of the system this HUD was reading, if it is still there to let go of.
func _unfollow_fares() -> void:
	if not is_instance_valid(fares):
		return
	if fares.sampled.is_connected(_on_fare_sampled):
		fares.sampled.disconnect(_on_fare_sampled)
		fares.delivered.disconnect(_on_fare_delivered)
		fares.bailed.disconnect(_on_fare_bailed)
		fares.meter_changed.disconnect(_on_meter_changed)
		fares.skilled.disconnect(_on_fare_skilled)
		fares.practised.disconnect(_on_fare_practised)
		fares.combo_changed.disconnect(_on_combo_changed)
		fares.combo_ended.disconnect(_on_combo_ended)
		fares.pickups_changed.disconnect(_on_pickups_changed)


## Read the new system: its pool onto the map, its samples into the face.
##
## ⚠️ **Signal-driven, never polled.** Under `--fares=off` the system frees
## itself in its own `_ready`, before `Main` hands it here, so a `_process`
## that reached into it would be reading a freed node by the second frame.
## Everything this reads from it is read inside one of its own signals, where
## it is alive by definition, or right here, where it still is.
func _follow_fares() -> void:
	_face = null
	if _meter_panel == null or not is_instance_valid(fares) or not fares.usable():
		_paint_fares()
		return
	_face = FareFace.new(ceili(_style.callout_hold_s * fares.sample_hz()), _language)
	fares.sampled.connect(_on_fare_sampled)
	fares.delivered.connect(_on_fare_delivered)
	fares.bailed.connect(_on_fare_bailed)
	fares.meter_changed.connect(_on_meter_changed)
	fares.skilled.connect(_on_fare_skilled)
	fares.practised.connect(_on_fare_practised)
	fares.combo_changed.connect(_on_combo_changed)
	fares.combo_ended.connect(_on_combo_ended)
	fares.pickups_changed.connect(_on_pickups_changed)
	_on_pickups_changed()


## The waiting customers onto the map: a handful, re-pinned whenever the loop
## draws a new one or one boards (`FareSystem.pickups_changed`).
func _on_pickups_changed() -> void:
	if _minimap != null:
		var points := PackedVector3Array()
		for stop: Fare.Stop in fares.pickups():
			points.append(stop.point)
		_minimap.set_pickups(points)
	_on_fare_sampled()


## The legal route to the destination onto the map (`P3-46`): the fare's own
## `route`, read here inside the sample it was written in; none with no
## target, before the hail, and where the car's edge reaches nothing.
##
## Walked and rebuilt only when it moved: the same edges from a start under
## `ROUTE_STEP_M` further along is the line already drawn, and a parked car's
## `Hit.t` jitters in its last bits every sample.
func _paint_route() -> void:
	var fare: Fare = null
	if _face.has_target and _face.target_is_destination and is_instance_valid(fares):
		fare = fares.fare
	if fare == null or fare.destination == null or fare.route == null or not fare.route.found:
		_route_edges = PackedInt32Array()
		_minimap.set_route(PackedVector2Array())
		return
	if fare.route.edges == _route_edges:
		var moved_m: float = (
			absf(fare.route_from_t - _route_from_t) * _graph.plan_length_of(_route_edges[0])
		)
		if moved_m < ROUTE_STEP_M:
			return
	_route_edges = fare.route.edges
	_route_from_t = fare.route_from_t
	_minimap.set_route(
		MinimapMesh.route_points(_graph, fare.route, fare.route_from_t, fare.destination.t)
	)


func _on_fare_delivered(fare: Fare) -> void:
	_face.on_ended(fare, true)
	# What was banked, meter and tip as one, in the gain's green.
	_flash(FareFace.flash(fare.banked_hkd), _style.accent, _kit.font_hei)


## A unit began: the tick, in the chip's ink. The first is the flagfall.
func _on_meter_changed(_hkd: float, delta_hkd: float) -> void:
	if delta_hkd > 0.0:
		_flash(FareFace.flash(delta_hkd), _style.chip_ink, _kit.font_hei)


## A skill paid (`P3-49`): the money and its name, in the gain's green, so a
## tip is seen being earned and not only counted at the door. Inside a combo
## it is the live line's skill instead.
func _on_fare_skilled(_fare: Fare, award: Fare.Award) -> void:
	if fares.combo.shown():
		_join_live(award, true)
		return
	_flash(_face.award_text(award), _award_ink(award), _kit.font_flash)
	_tick_yields = true


## A skill performed with no passenger aboard: its name alone, in the same
## ink, so a stunt can be practised between fares — nothing is paid.
func _on_fare_practised(award: Fare.Award) -> void:
	if fares.combo.shown():
		_join_live(award, false)
		return
	_flash(_face.practice_text(award), _award_ink(award), _kit.font_flash)
	_tick_yields = true


## A bonus that joined a combo big enough to show. `FareSystem._award` emits
## `combo_changed` BEFORE `skilled` / `practised`, so the counts read here
## already hold this award; a penalty has cleared the combo by then, so it
## never lands here and flashes in red.
func _join_live(award: Fare.Award, paid: bool) -> void:
	_paint_live(fares.combo, _face.combo_skill_text(award, fares.combo, paid), _style.accent)
	_size_gap_bar()


func _award_ink(award: Fare.Award) -> Color:
	return _style.accent if award.hkd >= 0.0 else _style.accent_negative


## Show `text` under the clock in `face` and start it fading: `_kit.font_flash`
## for a line that names a skill or a penalty, `_kit.font_hei` for a sum alone.
func _flash(text: String, ink: Color, face: Font) -> void:
	_tick.text = text
	HudKit.set_face(_tick, face)
	# Cut to the box, like the callout: "−HK$5.0 touching an object (serious)"
	# is the longest thing flashed here, and the box is its bound.
	StreetPlate.shrink_to(_tick, _style.tick_size, _layout.tick.size.x)
	_tick.add_theme_color_override(&"font_color", ink)
	_tick.modulate = Color.WHITE
	_tick.visible = true
	_tick_s = _style.tick_fade_s
	_tick_yields = false
	_combo_live.visible = false


## Fade the tick out: alpha follows the time left, and the label hides at the
## end rather than sitting invisible in the tree.
func _update_tick(delta: float) -> void:
	if not _tick.visible:
		return
	_tick_s -= delta
	if _tick_s <= 0.0:
		_tick.visible = false
		_place_live()
		return
	_tick.modulate = Color(
		1.0, 1.0, 1.0, clampf(_tick_s / maxf(_style.tick_fade_s, 0.001), 0.0, 1.0)
	)


## A skill joined the combo: the summary, the gap's bar full. Up only once the
## combo is big enough to be one (`StyleCombo.shown`); the live line is
## painted by the award that follows (`_join_live`).
func _on_combo_changed(combo: StyleCombo) -> void:
	if not combo.shown():
		return
	_paint_combo(combo)
	_combo_bar.visible = true
	_combo_fade_s = 0.0


## The combo is over: its total held alone in the live line, in green when the
## gap ran out and in the penalty's red when a hit broke it, beside the summary,
## both then faded. Too small a combo just goes.
func _on_combo_ended(combo: StyleCombo, broken: bool) -> void:
	if not combo.shown():
		_combo_panel.visible = false
		_combo_live.visible = false
		return
	_paint_combo(combo)
	_combo_bar.visible = false
	_paint_live(combo, "", _style.accent_negative if broken else _style.accent)
	_combo_fade_s = _style.callout_hold_s


## The live line: the total in `ink` over `skill_text` small in a row of its
## own, the skill cut to the row's width; no skill once the combo has ended.
func _paint_live(combo: StyleCombo, skill_text: String, ink: Color) -> void:
	_combo_value.text = _face.combo_text(combo)
	# The one write here Godot does not skip on an equal value.
	if _combo_value.get_theme_color(&"font_color") != ink:
		_combo_value.add_theme_color_override(&"font_color", ink)
	_combo_skill.text = skill_text
	_combo_skill.visible = not skill_text.is_empty()
	if _combo_skill.visible:
		StreetPlate.shrink_to(
			_combo_skill,
			_kit.sized(_style.callout_sub_size_zh, _style.callout_sub_size),
			_layout.tick.size.x
		)
	_combo_live.modulate = Color.WHITE
	_place_live()


## The live line is up while the combo shows, unless a flash that does not
## yield — a meter tick, a delivery — holds the row; it comes back as that
## flash fades (`_update_tick`). A skill's flash gives way at once.
func _place_live() -> void:
	if _tick.visible and _tick_yields:
		_tick.visible = false
	_combo_live.visible = _combo_panel.visible and not _tick.visible


## The gap's bar under the total, as wide as the total's text at a full gap.
func _size_gap_bar() -> void:
	_combo_bar.custom_minimum_size = Vector2(
		HudKit.text_px(_combo_value) * fares.combo.remaining_share(), _style.accent_px
	)


func _paint_combo(combo: StyleCombo) -> void:
	_combo_parts.text = _face.combo_parts(combo)
	StreetPlate.shrink_to(
		_combo_parts,
		_kit.sized(_style.callout_sub_size_zh, _style.callout_sub_size),
		_layout.award.size.x
	)
	_combo_panel.modulate = Color.WHITE
	_combo_panel.visible = true


## The ended combo's hold and fade. A running one has no fade: its bar is the
## loop's, set at each sample.
func _update_combo(delta: float) -> void:
	if _combo_fade_s <= 0.0:
		return
	_combo_fade_s -= delta
	if _combo_fade_s <= 0.0:
		_combo_panel.visible = false
		_combo_live.visible = false
		return
	_combo_panel.modulate = Color(
		1.0, 1.0, 1.0, clampf(_combo_fade_s / maxf(_style.tick_fade_s, 0.001), 0.0, 1.0)
	)
	_combo_live.modulate = _combo_panel.modulate


func _on_fare_bailed(fare: Fare) -> void:
	_face.on_ended(fare, false)


## One sample of the loop, at its 5 Hz: the face decides and the panels are
## painted.
func _on_fare_sampled() -> void:
	# The loop scanned from ITS car; this HUD points nowhere while it has none
	# (a handover window, `Hud.vehicle`'s doc), as it did when it scanned itself.
	var present: bool = _hud.car() != null
	var nearest: Fare.Stop = fares.pending if present else null
	_face.on_sampled(fares.state, fares.fare, nearest, _style.timer_warn_s, fares.earned_hkd)
	if _minimap != null and present:
		_minimap.withhold(fares.withheld)
	# The gap's bar at the loop's 5 Hz: it stands still while a skill is in
	# progress, which only the loop knows.
	if _combo_bar.visible and fares.combo.live():
		_size_gap_bar()
	_paint_fares()


## The face onto the three panels and the map. Every write is guarded on what
## is already shown: `Label.text` is a reshape and `visible` a re-composite,
## and this runs for the whole session.
func _paint_fares() -> void:
	if _meter_panel == null:
		return
	if _face == null:
		_meter_panel.visible = false
		_timer_box.visible = false
		_callout_panel.visible = false
		_tick.visible = false
		if _minimap != null:
			_minimap.set_target(Vector3.ZERO, false)
			_minimap.set_route(PackedVector2Array())
			_minimap.set_beacon(Vector3.ZERO, false, _style.map_destination)
			_minimap.show_pending(false)
		return
	if not _meter_panel.visible:
		_meter_panel.visible = true
	_meter.text = _face.meter_text
	var tipping: bool = not _face.tip_text.is_empty()
	if _tip_row.visible != tipping:
		_tip_row.visible = tipping
	if tipping:
		_tip.text = _face.tip_text
		if _tip_caption.text != _face.tip_caption:
			_tip_caption.text = _face.tip_caption
	if _total_row.visible != _face.show_total:
		_total_row.visible = _face.show_total
	if _face.show_total:
		_total.text = _face.total_text
		if _total_caption.text != _face.total_caption:
			_total_caption.text = _face.total_caption

	if _timer_box.visible != _face.show_timer:
		_timer_box.visible = _face.show_timer
	if _face.show_timer:
		if _timer_value.text != _face.timer_text:
			_timer_value.text = _face.timer_text
		var ink: Color = _style.meter_lit if _face.timer_urgent else _style.chip_ink
		if _timer_value.get_theme_color(&"font_color") != ink:
			_timer_value.add_theme_color_override(&"font_color", ink)

	var saying: bool = not _face.caption.is_empty()
	if _callout_panel.visible != saying:
		_callout_panel.visible = saying
	if saying:
		if _caption.text != _face.caption:
			_caption.text = _face.caption
		# Each line on its own guard: carrying, the road line changes every ten
		# metres and the place does not, and a refit reshapes the label.
		# Cut to the box, like the plate's lettering: a building's name can run
		# to forty characters, and the box is the worst case, not a suggestion.
		var room: float = _layout.callout.size.x - _style.plate_pad.x * 2.0
		var place: String = StreetPlate.substitute(_face.callout, _kit.substitutions)
		if _callout.text != place:
			_callout.text = place
			StreetPlate.shrink_to(
				_callout, _kit.sized(_style.callout_size_zh, _style.callout_size_en), room
			)
		var road: String = StreetPlate.substitute(_face.callout_sub, _kit.substitutions)
		if _callout_sub.text != road:
			_callout_sub.text = road
			StreetPlate.shrink_to(
				_callout_sub, _kit.sized(_style.callout_sub_size_zh, _style.callout_sub_size), room
			)

	if _minimap != null:
		_minimap.set_target(_face.target, _face.has_target and _face.target_is_destination)
		_paint_route()
		var beacon_ink: Color = (
			_style.map_destination if _face.target_is_destination else _style.map_pickup
		)
		_minimap.set_beacon(_face.target, _face.has_target, beacon_ink)
		_minimap.show_pending(not _face.target_is_destination)
