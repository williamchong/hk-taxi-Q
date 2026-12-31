class_name Hud
extends CanvasLayer
## The player's HUD: how fast, what street, and the fare (`P3-24`, `P3-5a`).
##
## Two readouts, the minimap (`P3-44`) and the fare's three panels ship — the
## 咪錶 top-right, the tip clock top-left, the bilingual callout top-centre —
## and one slot stays reserved for `P3-2b`'s fare combo (`Q138`). The fare
## panels are painted from `FareFace`, which decides every string;
## `hud_fares.gd` only puts them in their rects.
##
## **This file is the node and the layout; each area is a part in a script of
## its own** (`Q319`): `hud_street.gd` the plate and the wrong-way sign,
## `hud_drive.gd` the dial and the acceleration bar, `hud_fares.gd` the fare's
## panels and the combo, `hud_clock.gd` 特更's clock, all built with
## `hud_kit.gd`. `_build` adds them in the order they draw; a part is a
## `RefCounted` this node holds, never a node, so the tree is the widgets alone.
## The slot is laid out and checked **now**, empty, because a HUD that grows
## into whatever space is left is how the touch controls end up under the speed.
##
## **Everything positional comes from `tuning/hud_layout.tres`**, including the
## rects `P2-4` will put thumbs on, and `tools/verify_hud.gd` asserts nothing
## here sits under one. See `hud_layout.gd` for why that contract is written by
## the task that is not building the second half of it — and for why a thumb and
## a tap zone are two different rects.
##
## ⚠️ **Below the dev chrome, deliberately.** `DebugHud` is layer 127, frame
## counter included; this is 10. When someone turns on the debug overlay to
## diagnose something, the diagnosis wins the corner. The two do not fight for
## the top-left because this HUD does not use it for anything it needs to read.
##
## ⚠️ **`--hud=off` exists for `P3-9` before it exists for screenshots.**
## `GAME_DESIGN.md` says the player should navigate by memory and `P3-9`'s
## acceptance test is a drive with the direction arrow disabled. A permanent
## street plate is not a direction aid — it says where you are, not where you
## are going — but it is closer to one than that test's premise assumes, so the
## test needs to be able to switch it off. A clean frame for art review is the
## second reason and would not on its own have justified the flag.

## The pause was tapped (`Q165`); `Main` pauses the tree and opens the menu.
signal pause_pressed

## Chooses whether the HUD draws. `--hud=off` for `P3-9` and for art frames.
const HUD_ARG: String = "--hud="

## `--minimap=off` takes the map alone (`Q136`). `GAME_DESIGN.md`'s acceptance
## test disables the minimap and the arrow and says nothing about the speed or
## the plate, so the map cannot share `--hud=off`'s switch.
const MINIMAP_ARG: String = "--minimap="

var _layout: HudLayout = null
var _style: HudStyle = null
var _tracking: StreetTrackerProfile = null
var _wrong_way: WrongWayProfile = null
var _mapping: MinimapProfile = null
var _graph: RoadGraph = null
## The car this HUD reads, handed in by `Main` (`P5-24`) — the ancestor that
## holds both `World` and `GUI` is the one that knows which car is in play.
## Until then this took the first car in the group, which is a sibling reaching
## across the World / GUI boundary. Null draws the plate empty and the speed at
## rest, never a crash; a level change hands in the next car.
var vehicle: VehicleController = null
## The car the speed filter was last seeded for, so a hand-over reseeds it once.
var _followed: VehicleController = null

## The parts (`Q319`), each a script of its own holding its nodes and its
## state: the plate and the wrong-way sign, the dashboard, the fare's panels
## and 特更's clock. Null until `_build`, and for good on a
## HUD that declined to exist.
var _street_part: HudStreet = null
var _drive_part: HudDrive = null
var _fare_part: HudFares = null
var _clock_part: HudClock = null
## The reserved, empty slots. Outlined under the dev overlay so the space this
## HUD holds for `P3-2b`'s fare combo can be SEEN rather than taken on trust
## from a `.tres`, and invisible in every shipped frame.
var _slots: Array[ChamferPanel] = []
## Null under `--minimap=off`, and where there is no city to map.
var _minimap: Minimap = null

## The fare loop this HUD reads, handed in by `Main` like the car. Null, or a
## system that is not `usable()`, hides the three fare panels.
var fares: FareSystem = null:
	set(value):
		fares = value
		if _fare_part != null:
			_fare_part.fares = value

## The game clock, handed in by `Main` like the car (`Q162`). Read only in a
## shift; null, or free mode, hides the clock.
var clock: DayClock = null
## Whether the drive can pause (`Main`'s answer: not under `--menu=off`), and
## so whether the pause button shows.
var pausable: bool = true:
	set(value):
		pausable = value
		if _pause_button != null:
			_pause_button.visible = value
		if _fare_part != null:
			_fare_part.meter_tap.visible = value
var _pause_button: PauseButton = null


func _ready() -> void:
	layer = 10
	# ⚠️ **`set_process(false)` before every early return, and it is not
	# belt-and-braces.** `queue_free()` is deferred: the node survives to the end
	# of the frame and `_process` runs once more on it, against labels `_build`
	# never created. `--hud=off` therefore crashed on `_speed_value.text` with
	# the HUD apparently working perfectly in every other run — and Godot exits
	# **0** on a script error, so only `drive.sh`'s own stderr grep caught it.
	if not _wanted() or not _load_layout():
		set_process(false)
		# Freed rather than parked. `DebugHud` keeps itself alive because two
		# scripts hold a reference to that singleton and a freed autoload turns
		# their calls into runtime errors; nothing holds a reference to this.
		queue_free()
		return

	_graph = RoadGraph.shared()
	_build()
	_street_part.attach_readout()


func _exit_tree() -> void:
	if _street_part != null:
		_street_part.detach_readout()


## The layout, or false having said why. Split out of `_ready` so the two ways
## this HUD declines to exist share one teardown.
func _load_layout() -> bool:
	_layout = HudLayout.for_device()
	if _layout == null:
		push_warning("hud: the layout did not load; no HUD this run")
		return false
	_style = load(HudStyle.PATH) as HudStyle
	if _style == null:
		push_warning("hud: %s did not load; no HUD this run" % HudStyle.PATH)
		return false
	_tracking = load(StreetTrackerProfile.PATH) as StreetTrackerProfile
	if _tracking == null:
		push_warning("hud: %s did not load; no HUD this run" % StreetTrackerProfile.PATH)
		return false
	_wrong_way = load(WrongWayProfile.PATH) as WrongWayProfile
	if _wrong_way == null:
		push_warning("hud: %s did not load; no HUD this run" % WrongWayProfile.PATH)
		return false
	_mapping = load(MinimapProfile.PATH) as MinimapProfile
	if _mapping == null:
		push_warning("hud: %s did not load; no HUD this run" % MinimapProfile.PATH)
		return false
	return true


## `--hud=off` turns it off; anything else, including nothing, leaves it on.
##
## ⚠️ **Headless is not a reason to skip it here**, unlike `DebugHud`. A verify
## tool that instantiates a drive scene should still get a HUD that built its
## nodes, because "the HUD failed to build" is exactly the kind of thing a
## headless check should be able to notice. Nothing is rasterised either way.
func _wanted() -> bool:
	return not Cmdline.off(HUD_ARG)


func _build() -> void:
	# What the parts share: the tables, the language and the faces (`Q319`).
	var kit := HudKit.new(_style, _layout, _graph)

	# One root Control so the safe-area inset is applied once rather than per
	# slot. Everything below anchors inside it.
	var root: Control = HudLayout.safe_root(self)

	# The glass every bare readout below sits on (`Q163`): first, so it draws
	# under them all.
	var frame: HeadUpFrame = HeadUpFrame.styled(_style)
	frame.bleed = HudLayout.insets(root)
	root.add_child(frame)
	if HudLayout.is_touch():
		# The thumbs' sticks (`Q204`): over the glass, under every readout.
		root.add_child(TouchSticks.make(_style, _layout))

	# ---- the minimap, and the street name's home ----
	#
	# One component with the street name (the user's call, `Q136`): the map over
	# the union of the two rects, the name in a strip along its bottom. Anchored
	# as the PLATE's rect is — to the bottom edge, with the speed — not as the
	# map's own would be, which spans the middle and would float off the baseline
	# on a tall window. Skipped where there is no city: an empty panel is worse
	# than nothing.
	var mapped: bool = not Cmdline.off(MINIMAP_ARG)
	if mapped and _graph != null and not _graph.is_empty():
		_minimap = Minimap.new()
		_minimap.name = "Minimap"
		_minimap.setup(_mapping, _style, _graph, _layout.minimap.size, _layout.street_plate.size.y)
		_minimap.letter(kit.language, kit.font_hei)
		_layout.place(root, _minimap, _layout.street_plate)
		_layout.offsets(_minimap, _layout.minimap.merge(_layout.street_plate), _layout.street_plate)
	_street_part = HudStreet.new(kit, _tracking, _wrong_way, _graph)
	_street_part.build_plate(root, _minimap)
	_drive_part = HudDrive.new(kit)
	_drive_part.build(root)
	_street_part.build_warning(root)
	_fare_part = HudFares.new(kit, self, _graph, _minimap)
	_fare_part.fares = fares
	_fare_part.build(root, pausable, pause_pressed.emit)
	_clock_part = HudClock.new(kit)
	_clock_part.build(root)

	# ---- the pause ----
	#
	# A control that takes a tap (`Q165`), as the meter is: a phone has no Esc. It
	# says it was pressed and nothing more; `Main` owns what a pause is.
	_pause_button = PauseButton.new()
	_pause_button.name = "Pause"
	_pause_button.style = _style
	_pause_button.visible = pausable
	_pause_button.pressed.connect(pause_pressed.emit)
	_layout.place(root, _pause_button, _layout.pause)

	# ---- the handset's recentre ----
	#
	# The second control that takes a tap (`Q329`), by the pause. It shows
	# itself while the handset's motion is read and tells the router itself.
	var recentre := RecentreButton.new()
	recentre.name = "Recentre"
	recentre.style = _style
	_layout.place(root, recentre, _layout.recentre)

	# ---- the reserved slots ----
	#
	# ⚠️ Built as named, empty Controls rather than left out, and **outlined under
	# the dev overlay**. A slot that exists only as a rect in a `.tres` is a slot
	# the next task has to take on trust; one that can be switched on and looked
	# at is one anybody can check. Invisible — and free — in every shipped frame.
	var reserved: Dictionary[String, Rect2] = _layout.reserved_slots()
	for slot_name: String in reserved:
		var slot := ChamferPanel.new()
		slot.name = slot_name
		slot.chamfer_px = _style.chamfer_px
		slot.fill = _style.slot_fill
		slot.edge = _style.slot_edge
		slot.edge_px = _style.slot_edge_px
		_layout.place(root, slot, reserved[slot_name])
		_slots.append(slot)
	_show_slots()
	DebugHud.view_changed.connect(_show_slots)


## The reserved slots follow the dev overlay's readouts: off in every shipped
## frame, on when someone is asking where the space went.
func _show_slots() -> void:
	var showing: bool = DebugHud.shows_readouts()
	for slot: ChamferPanel in _slots:
		slot.visible = showing


func _physics_process(delta: float) -> void:
	if _drive_part != null:
		_drive_part.update_accel(delta, car())


## ⚠️ **The acceleration bar is driven from `_physics_process`, not here.** See
## `HudDrive.update_accel`; `linear_velocity` only changes on a physics tick, so a
## render-rate differentiator divides a real change by the wrong interval.
func _process(delta: float) -> void:
	var driven: VehicleController = car()
	_drive_part.update(delta, driven)
	_street_part.update(delta, driven)
	# ⚠️ Every frame, unlike the two above, and it is the one thing here that has
	# to be. The monitor is sampled at `STREET_HZ` with everything else, but the
	# blink is an animation: gating it at 5 Hz would quantise a 2 Hz square wave
	# onto 200 ms steps and make the alarm stutter rather than pulse.
	_street_part.update_warning(delta)
	_fare_part.update(delta)
	_clock_part.update(delta, clock)
	# The map and the needle, every frame and off one look at the car: both are
	# motion, and a needle stepped at the numerals' 10 Hz ticks like a clock.
	# Each is a transform, so nothing is redrawn (`minimap.gd`, `speed_dial.gd`)
	# — but the dial's sweep, which redraws when it moves half a degree, and
	# the map's compass letters, when its bearing moves (`compass_rim.gd`).
	if driven == null:
		return
	_drive_part.show_kph(driven.speed_kph)
	if _minimap != null:
		var placed: Transform3D = driven.global_transform
		_minimap.follow(placed.origin, -placed.basis.z)


## `is_instance_valid` rather than a null check: on a scene change the car this
## followed is freed and the stale reference still reads as non-null. The same
## trap `debug_hud.gd::_process` documents.
## Public since `Q319`: the fare's part asks it at each sample.
func car() -> VehicleController:
	if not is_instance_valid(vehicle):
		vehicle = null
	if vehicle != _followed:
		_followed = vehicle
		# ⚠️ A fresh car is not a continuation of the old one's velocity. Without
		# this the first sample after a respawn or a scene change differentiates
		# across the gap and pins the bar hard over for a filter time-constant.
		if _drive_part != null:
			_drive_part.reseed(vehicle)
	return vehicle
