class_name HudStreet
extends RefCounted
## The HUD's street: the plate and what is written on it, the wrong-way sign,
## and the dev overlay's raw-against-shown readout. Moved out of `hud.gd`
## (`Q319`) with its members; `Hud` builds it, holds it and calls `update` and
## `update_warning` from its own `_process`.

## How often the road graph is asked what is under the car.
##
## Not every frame. `nearest_edge` is budgeted at 1 ms and would be affordable
## per frame, but a street name changes on the scale of a 50-150 m block and
## there is nothing to buy by asking 60 times a second. At 5 Hz and 100 kph a
## sample is 5.5 m apart, which is far finer than the thing being measured.
const STREET_HZ: float = 5.0

var _kit: HudKit = null
var _style: HudStyle = null
var _layout: HudLayout = null
var _language: String = Locale.DEFAULT
var _tracker: StreetTracker = null
var _monitor: WrongWayMonitor = null
var _graph: RoadGraph = null
## Null under `--minimap=off`, and where there is no city to map.
var _minimap: Minimap = null
## The standalone plate: null where the minimap carries the name instead.
var _plate: ChamferPanel = null
var _plate_en: Label = null
var _plate_zh: Label = null
## What the lettering sits in and what is shown once there is a street: the
## standalone plate, or the minimap's strip where there is a map.
var _plate_host: Control = null
## Kept so the plate can be re-cut to each new name.
var _plate_lines: VBoxContainer = null
## The wrong-way sign. Hidden in every ordinary frame.
var _warning: NoEntryIcon = null
var _readout: Label = null

var _street_accum_s: float = 0.0
## Where the blink is in its own cycle, in seconds. Reset when the sign comes
## down so the next raise starts LIT — otherwise an alarm can be born dark and
## appear to arrive up to half a period late, which is the half of the cycle it
## can least afford.
var _blink_s: float = 0.0


func _init(
	kit: HudKit, tracking: StreetTrackerProfile, wrong_way: WrongWayProfile, graph: RoadGraph
) -> void:
	_kit = kit
	_style = kit.style
	_layout = kit.layout
	_language = kit.language
	_tracker = StreetTracker.new(tracking)
	_monitor = WrongWayMonitor.new(wrong_way)
	_graph = graph


## The name's home and its two lines: the strip of `minimap` where there is a
## map, the standalone plate where there is none.
func build_plate(root: Control, minimap: Minimap) -> void:
	_minimap = minimap
	if _minimap != null:
		_plate_host = _minimap.strip
	else:
		# ---- the street plate, alone ----
		#
		# Under `--minimap=off`, and on a clone with no city: the name bare,
		# cut to its box by `_fit_plate`.
		# Hidden until there is a street, which without a city is never.
		_plate = _kit.bare("StreetPlate", root, _layout.street_plate)
		_plate_host = _plate

	_plate_lines = HudKit.new_lines(_plate_host, 0)

	# One language on the plate too (the user's call, `Q142`): the other line
	# is built and hidden, so the tracker still writes both and the language
	# switch is one flag.
	_plate_en = _style.shade(HudKit.new_label("English", _style.plate_size_en, _style.plate_ink))
	_plate_en.visible = _language == Locale.ENGLISH
	_plate_lines.add_child(_plate_en)

	_plate_zh = _style.shade(HudKit.new_label("Chinese", _style.plate_size_zh, _style.plate_ink))
	_plate_zh.visible = _language == Locale.CHINESE
	if _kit.font_zh != null:
		# Overridden on this label alone. The English line keeps the theme's
		# Noto Sans on purpose — a real Hong Kong plate carries a Latin
		# grotesque above a Chinese Kai, so two typefaces is the accurate
		# answer rather than an inconsistency to tidy up.
		_plate_zh.add_theme_font_override(&"font", _kit.font_zh)
	_plate_lines.add_child(_plate_zh)


func build_warning(root: Control) -> void:
	# ---- the wrong way: the CITY refusing ----
	#
	# NO ENTRY, the 179 plates of it already standing out there, blinking at the
	# top of the frame. No panel behind it and no lettering on it — see
	# `no_entry_icon.gd` for why a disc is admissible in a UI of cut polygons, and
	# `hud_layout.gd::wrong_way` for why an alarm may share a band that a standing
	# readout was refused.
	_warning = NoEntryIcon.styled(_style, "WrongWay")
	_warning.visible = false
	_layout.place(root, _warning, _layout.wrong_way)


## The dev overlay's readout, made once the HUD has built.
func attach_readout() -> void:
	# Registered with the dev overlay rather than drawn here: the raw-versus-
	# displayed comparison is a diagnostic, and `DebugHud` already owns where
	# diagnostics go and what they look like.
	_readout = Label.new()
	_readout.name = "HudReadout"
	DebugHud.attach_readout(_readout)


## Called as the HUD leaves the tree.
func detach_readout() -> void:
	# A label parented to the autoload outlives this scene and would otherwise
	# stack up one per scene change. `debug_hud.gd::attach_readout` says so.
	if _readout != null:
		DebugHud.detach_readout(_readout)
		_readout = null


## Cut the plate to the name on it, about the centre of its reserved box.
##
## A street sign is made to fit its lettering. Drawing every name in one
## fixed-width slab is what made this read as a dialog: `SHARP STREET` sat in
## the middle of a plate sized for `CROSS HARBOUR TUNNEL`, with the white doing
## nothing on either side of it.
##
## ⚠️ **Clamped to the reserved width**, so a long name cannot grow the plate
## out of the box `verify_hud.gd` grades — the reservation stays the worst case
## rather than becoming a suggestion. The `Label`s wrap inside it if one ever
## does exceed it.
##
## ⚠️ **The speed deliberately does NOT do this.** An instrument has a fixed
## bezel; a readout whose panel resized as the car passed 100 kph would twitch
## at exactly the moment it is being read.
##
## ⚠️ **In the minimap's strip it is the LETTERING that is cut, not the box**:
## the strip is the map's width whatever the name, so a name too long for it —
## `CENTRAL-WAN CHAI BYPASS TUNNEL` is 30 characters — is set smaller, each line
## on its own, and every other name is set at the style's size.
func _fit_plate() -> void:
	# Both homes set a name too long for the box smaller; the strip's margin is
	# the plate's vertical pad, the standalone plate's its horizontal one.
	var in_strip: bool = _minimap != null
	var pad: float = _style.plate_pad.y if in_strip else _style.plate_pad.x
	var room: float = _layout.street_plate.size.x - pad * 2.0
	StreetPlate.shrink_to(_plate_en, _style.plate_size_en, room)
	StreetPlate.shrink_to(_plate_zh, _style.plate_size_zh, room)
	if in_strip:
		return
	var box: Rect2 = _layout.street_plate
	var wanted: Vector2 = _plate_lines.get_combined_minimum_size() + _style.plate_pad * 2.0
	var width: float = minf(wanted.x, box.size.x)
	var height: float = minf(wanted.y, box.size.y)

	# Grows away from whichever edge the layout pinned it to, so the plate keeps
	# the screen edge it is aligned against however long the name is — and so
	# moving it in the `.tres` needs no code change here, which is the whole
	# point of the layout being data.
	#
	# ⚠️ **The anchor comes from the FULL rect, not the shrunk one.** `HudLayout.axis`
	# picks its edge by which third of the screen the box falls in, and a plate
	# cut down to a short name can land in a different third than the slot it
	# was placed in — which would re-pin it to the opposite edge mid-drive.
	var horizontal: Vector2 = HudLayout.axis(box.position.x, box.end.x, _layout.design_size.x)
	_layout.offsets(
		_plate,
		Rect2(
			box.position.x + (box.size.x - width) * horizontal.x, box.end.y - height, width, height
		),
		_layout.street_plate
	)


func update(delta: float, car: VehicleController) -> void:
	_street_accum_s += delta
	if _street_accum_s < 1.0 / STREET_HZ:
		return
	var elapsed: float = _street_accum_s
	_street_accum_s = 0.0

	if car == null or _graph == null or _graph.is_empty():
		# 🔴 **Not a bare return.** Freezing the monitor here left a sign that
		# happened to be up blinking for ever on a scene change, with the car that
		# earned it already freed — the latched siren `wrong_way_monitor.gd` is
		# written against, through the one door its miss rule does not cover.
		_monitor.stand_down(elapsed)
		return

	# One heading, read once: `nearest_edge` resolves a two-way edge against it and
	# the monitor judges the nose by it, and they must be the same vector.
	var heading: Vector3 = -car.global_transform.basis.z
	var hit: RoadGraph.Hit = _graph.nearest_edge(car.global_position, heading)
	# Fed the same `Hit` the plate is, so the warning costs no second query on a
	# path budgeted at 1 ms. ⚠️ **The heading raises the sign and the velocity can
	# only withhold it** — reversing while pointed the legal way is not something
	# a NO ENTRY has anything useful to say about. `wrong_way_monitor.gd` is
	# written around that and records why it was built the other way round first.
	_monitor.sample(hit.one_way, hit.forward, heading, car.linear_velocity, elapsed)
	# `elapsed` and not `delta`: the tracker's dwell is in seconds of real time,
	# and feeding it one frame's worth per sample would stretch a 0.6 s dwell to
	# 3 s at 5 Hz. The bug this avoids looks like "the plate is slow", which is
	# indistinguishable from the dwell simply being too long.
	_tracker.sample(hit.edge_id, hit.road_name_en, hit.road_name_zh, elapsed)
	# Driven from here rather than from `Hud._process`: every value it reports is
	# sampled at `STREET_HZ`, so rebuilding it per frame would reshape three
	# identical lines 55 times a second — the cost `HudDrive.update` guards
	# against, paid on the overlay that is on precisely when someone is
	# measuring.
	_update_readout(hit)

	if not _tracker.has_street():
		return
	if not _plate_host.visible:
		_plate_host.visible = true
	if _plate_en.text != _tracker.street_en:
		_plate_en.text = _tracker.street_en
		_plate_zh.text = StreetPlate.substitute(_tracker.street_zh, _kit.substitutions)
		_fit_plate()


## The raw graph answer beside the displayed one, and the change count.
##
## The raw side is what makes a wrong plate reportable rather than a feeling:
## `street_tracker.gd` records why `changes` is the number that grades this, and
## the comparison here is how a drive is checked against it.
func _update_readout(hit: RoadGraph.Hit) -> void:
	if _readout == null or not DebugHud.shows_readouts():
		return
	var raw: String = hit.road_name_en if not hit.road_name_en.is_empty() else "(unnamed)"
	var law: String = "one-way" if hit.one_way else "two-way"
	# Both lines describe the same miss, so they are decided in one place: two
	# guards on `edge_id` are two chances to disagree about what a miss looks like.
	if hit.edge_id < 0:
		raw = "(no edge)"
		law = "no edge"
	# ⚠️ The monitor's raw angle beside its verdict, for the same reason the raw
	# street name sits beside the shown one: `Q62` leaves no published truth to
	# grade either against, so what makes a wrong answer reportable is the input
	# it was reached from. `raises` against streets-driven is the number a drive
	# is checked on — see `wrong_way_monitor.gd`.
	var angle: String = ("%.0f deg" % _monitor.angle_deg) if _monitor.has_angle() else "--"
	_readout.text = (
		(
			"street  shown %s (e%d)\n        raw   %s (e%d)\n        changes %d"
			+ "\nway     %s (%s, %s), raises %d"
		)
		% [
			_tracker.street_en,
			_tracker.edge_id,
			raw,
			hit.edge_id,
			_tracker.changes,
			"WRONG" if _monitor.wrong_way else "ok",
			law,
			angle,
			_monitor.raises,
		]
	)


## Blink the sign while the monitor says the car is going the wrong way.
##
## ⚠️ **Blinked by toggling `visible`, not by animating `modulate`.** An alpha
## ramp queues a `_draw` on every frame for the whole session on a node that is
## invisible in almost all of them; `visible` re-composites and redraws nothing,
## and the sign's geometry never changes.
##
## The duty cycle is square and half-on, which is what an alarm looks like, and
## `warn_blink_hz` is capped by `verify_hud.gd` well under the photosensitivity
## threshold rather than left to taste. See `hud_style.gd`.
func update_warning(delta: float) -> void:
	var lit: bool = false
	if _monitor.wrong_way:
		var period: float = 1.0 / maxf(_style.warn_blink_hz, 0.001)
		_blink_s = fmod(_blink_s + delta, period)
		lit = _blink_s < period * 0.5
	else:
		_blink_s = 0.0

	# Assigned only on a change, like every other write in this file: a node that
	# runs for the whole session should not touch the scene tree 60 times a
	# second to say nothing.
	if _warning.visible != lit:
		_warning.visible = lit
