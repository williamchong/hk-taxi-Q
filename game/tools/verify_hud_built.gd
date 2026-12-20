## The built HUD: `hud.gd` and its parts stood up and painted (`Q319`).
## A part of `verify_hud.gd`, which extends this script and holds the header;
## the faces and the map it checks alone are in the scripts this one extends.
##
## The rest of `verify_hud` grades the tables and the classes that DECIDE —
## `FareFace`, `StreetTracker`, `WrongWayMonitor` — and until this part it
## built no `Hud`, so the code that puts their answers on the glass ran under
## no check: a mutation in each of `hud_drive.gd`, `hud_clock.gd`,
## `hud_street.gd` and `hud_fares.gd` passed the tool.
##
## Needs no built region. The streets are two made here and handed to the HUD
## as the shared graph; the car is a stub the checks place; the fare loop and
## the clock are the game's own, never in the tree, their state set by hand
## and their signals emitted. The HUD's time is stepped by hand with its own
## processing off, so every sample rate and dwell is counted and none is waited
## for.
##
## ⚠️ One process reads one set of flags, so `check.sh` runs the tool again
## under each flag that changes what is built — `FLAGGED` — and such a run
## grades the built HUD alone: the touch table's HUD with the thumbs' sticks,
## `--minimap=off`'s plate standing alone, and `--hud=off` building nothing.
## The language is whichever this machine picks, and the checks read it.
extends "res://tools/verify_hud_faces.gd"

## 🔴 Loaded when the run reaches it, never `preload`ed, and `Hud` is never
## named as a type: `hud.gd` and `hud_street.gd` name the `DebugHud` autoload,
## which is in scope only once the tree's first frame has registered it.
const HUD_PATH: String = "res://scripts/ui/hud.gd"
const DRIVE_PATH: String = "res://scripts/ui/hud_drive.gd"
const STREET_PATH: String = "res://scripts/ui/hud_street.gd"
const CLOCK_PATH: String = "res://scripts/ui/hud_clock.gd"
const RoadGraphScript = preload("res://scripts/city/road_graph.gd")
const CityManifestScript = preload("res://scripts/city/city_manifest.gd")
const VehicleScript = preload("res://scripts/vehicle/vehicle_controller.gd")
const DayClockScript = preload("res://scripts/world/day_clock.gd")
const ShiftProfileScript = preload("res://scripts/world/shift_profile.gd")
const FareProfileScript = preload("res://scripts/fares/fare_profile.gd")
const LocaleScript = preload("res://scripts/core/locale.gd")
const DialScript = preload("res://scripts/ui/speed_dial.gd")
const CmdlineScript = preload("res://scripts/core/cmdline.gd")

## The two streets, 200 m apart so neither is in reach from the other: one
## two-way, one one-way along +x.
const TWO_WAY_Z: float = 0.0
const ONE_WAY_Z: float = 200.0
const TWO_WAY: PackedStringArray = ["HENNESSY ROAD", "軒尼詩道"]
const ONE_WAY: PackedStringArray = ["LOCKHART ROAD", "駱克道"]
const LANE_M: float = 3.5
## The flags `check.sh` hands a second run, one each: the HUD's own.
const FLAGGED: PackedStringArray = ["--touch=on", "--minimap=off", "--hud=off"]
const ALONG: Vector3 = Vector3(1.0, 0.0, 0.0)
## Over the shipped `wrong_way.tres` `min_kph`, in m/s.
const PACE: float = 10.0

## Held for the run: `RoadGraph.shared()` keeps a weak reference only.
var _streets: RoadGraph = null


## The car the HUD reads, with none of a car's own work: the checks set where
## it is, which way it points and how fast it says it goes.
class StubCar:
	extends VehicleScript

	func _ready() -> void:
		freeze = true

	func _physics_process(_delta: float) -> void:
		pass

	func _integrate_forces(_state: PhysicsDirectBodyState3D) -> void:
		pass


func _check_built() -> void:
	# Autoloads register on the first frame.
	await process_frame
	var hud_script := load(HUD_PATH) as GDScript
	if hud_script == null:
		_fail("built", "%s did not load" % HUD_PATH)
		_finish("verify_hud")
		return
	# The widths and clearances a built region publishes, flat: with neither
	# table the graph warns that it was handed a stale bundle.
	var manifest: CityManifest = CityManifestScript.new()
	manifest.lane_width_m = LANE_M
	for id: int in [1, 2]:
		manifest.carriageway_half_width_m[id] = PackedFloat32Array([LANE_M, LANE_M])
		manifest.carriageway_clear_width_m[id] = PackedFloat32Array([LANE_M * 2.0, LANE_M * 2.0])
	_streets = (
		RoadGraphScript
		. from_document(
			{
				"edges":
				[
					_street(1, TWO_WAY_Z, "both", TWO_WAY),
					_street(2, ONE_WAY_Z, "forward", ONE_WAY),
				],
				"nodes": [],
				"turn_restrictions": [],
			},
			manifest
		)
	)
	RoadGraphScript._shared = weakref(_streets)

	var car := StubCar.new()
	root.add_child(car)
	var hud: Variant = hud_script.new()
	hud.vehicle = car
	root.add_child(hud)
	await process_frame
	await _check_built_hud(hud, car)
	if is_instance_valid(hud):
		hud.queue_free()
	car.queue_free()
	await process_frame
	_finish("verify_hud")


## Every check on the HUD `_check_built` stood up, which frees it after.
func _check_built_hud(hud: Variant, car: StubCar) -> void:
	if CmdlineScript.off(_constant(HUD_PATH, "HUD_ARG")):
		# `_ready` declined and freed it: gone a frame on, with no frame's
		# processing run on a HUD that built nothing.
		await process_frame
		_expect(not is_instance_valid(hud), "built", "--hud=off builds no HUD and leaves none")
		return
	if not _expect_built(hud):
		return
	hud.set_process(false)
	hud.set_physics_process(false)
	var safe: Control = hud.get_node("Safe")

	_check_built_speed(hud, safe, car)
	_check_built_street(hud, safe, car)
	_check_built_wrong_way(hud, safe, car)
	_check_built_clock(hud, safe)
	_check_built_fares(hud, safe)
	await _check_built_recentre(safe)
	await _check_built_pause(hud, safe)


static func _street(id: int, z_m: float, direction: String, names: PackedStringArray) -> Dictionary:
	return {
		"id": id,
		"polyline": [[-500.0, 0.0, z_m], [500.0, 0.0, z_m]],
		"direction": direction,
		"elevation_level": 0,
		"width_m": LANE_M * 2.0,
		"lanes": 2,
		"road_name": {"en": names[0], "zh": names[1]},
	}


## Whether `check.sh` handed this run one of `FLAGGED`.
static func _flagged() -> bool:
	for flag: String in FLAGGED:
		if CmdlineScript.has(flag):
			return true
	return false


## The HUD's own clock, advanced by hand: `seconds` in steps of `step_s`.
func _run(hud: Variant, seconds: float, step_s: float = 0.05) -> void:
	for step: int in roundi(seconds / step_s):
		hud._physics_process(step_s)
		hud._process(step_s)


func _put(car: StubCar, z_m: float, facing: Vector3, speed_mps: float) -> void:
	car.global_transform = Transform3D(Basis.looking_at(facing, Vector3.UP), Vector3(0.0, 0.0, z_m))
	car.linear_velocity = facing * speed_mps
	car.speed_kph = speed_mps * 3.6


## The widgets `_build` names, each where the table puts it and at its size.
func _expect_built(hud: Variant) -> bool:
	var safe: Control = hud.get_node_or_null("Safe") if is_instance_valid(hud) else null
	if safe == null or hud.is_queued_for_deletion():
		_fail("built", "the HUD built itself on two streets and a car")
		return false
	var layout: HudLayout = hud._layout
	var placed: Dictionary[String, Rect2] = {
		"Speed": layout.speed,
		"Meter": layout.meter,
		"Timer": layout.timer,
		"Callout": layout.callout,
		"Tick": layout.tick,
		"ComboLive": layout.tick,
		"Combo": layout.award,
		"Clock": layout.clock,
		"WrongWay": layout.wrong_way,
		"Pause": layout.pause,
		"Recentre": layout.recentre,
	}
	var reserved: Dictionary[String, Rect2] = layout.reserved_slots()
	placed.merge(reserved)
	var missing: PackedStringArray = []
	var missized: PackedStringArray = []
	for widget: String in placed:
		var control: Control = safe.get_node_or_null(widget)
		if control == null:
			missing.append(widget)
		elif not control.size.is_equal_approx(placed[widget].size):
			missized.append("%s %s for %s" % [widget, control.size, placed[widget].size])
	_expect(
		missing.is_empty() and missized.is_empty(),
		"built",
		(
			"%d widgets stand in the safe root, each the size of its rect in the table (missing %s, missized %s)"
			% [placed.size(), missing, missized]
		)
	)
	var hidden: int = 0
	for slot: String in reserved:
		var panel: Control = safe.get_node_or_null(slot)
		hidden += int(panel != null and not panel.visible)
	_expect(
		hidden == reserved.size(), "built", "the %d reserved slots draw nothing" % reserved.size()
	)
	var mapped: bool = not CmdlineScript.off(_constant(HUD_PATH, "MINIMAP_ARG"))
	var map: Control = safe.get_node_or_null("Minimap")
	var plate: Control = safe.get_node_or_null("StreetPlate")
	_expect(
		(map != null) == mapped and (plate != null) != mapped,
		"built",
		(
			"with streets there is a map, the street's name in its strip"
			if mapped
			else "--minimap=off draws no map, and the street's name on a plate of its own"
		)
	)
	var touch: bool = HudLayoutScript.is_touch()
	_expect(
		(
			(safe.get_node_or_null("TouchSticks") != null) == touch
			and (
				layout.resource_path
				== (HudLayoutScript.TOUCH_PATH if touch else HudLayoutScript.PATH)
			)
		),
		"built",
		(
			"%s, on its own table"
			% ("a touch screen draws the thumbs' sticks" if touch else "a desk draws no sticks")
		)
	)
	return missing.is_empty() and (map != null) == mapped


## The dashboard (`hud_drive.gd`): the numerals, the needle and the bar.
func _check_built_speed(hud: Variant, safe: Control, car: StubCar) -> void:
	var value: Label = safe.get_node("Speed").find_child("Value", true, false)
	var dial: Control = safe.get_node("Speed/Dial")
	var bar: AccentBar = safe.get_node("Speed")
	var style: HudStyle = hud._style
	var sample_s: float = 1.0 / float(_constant(DRIVE_PATH, "SPEED_HZ"))

	_put(car, TWO_WAY_Z, ALONG, 42.0 / 3.6)
	_run(hud, sample_s * 0.5, sample_s * 0.5)
	_expect(value.text == "0", "speed", "under a sample's time the numerals wait (%s)" % value.text)
	_run(hud, sample_s, sample_s * 0.5)
	_expect(value.text == "42", "speed", "42 kph reads 42 (%s)" % value.text)
	var needle: Polygon2D = dial._needle
	_expect(
		is_equal_approx(
			rad_to_deg(needle.rotation), DialScript.angle_deg(42.0, style.dial_full_scale_kph)
		),
		"speed",
		"and the needle stands at 42 on the dial's scale"
	)
	car.speed_kph = -12.0
	_run(hud, sample_s * 2.0, sample_s)
	_expect(value.text == "R 12", "speed", "reversing at 12 reads R 12 (%s)" % value.text)

	# The bar: a speed rising a full scale's worth each second fills it, and
	# the same falling fills it the other way.
	car.speed_kph = 0.0
	hud._drive_part.reseed(car)
	bar.accent_fill = 0.0
	var gain_kph: float = style.accel_full_scale_mps2 * 3.6 * 0.05
	for step: int in 40:
		car.speed_kph += gain_kph
		hud._physics_process(0.05)
	var rising: float = bar.accent_fill
	for step: int in 40:
		car.speed_kph -= gain_kph
		hud._physics_process(0.05)
	_expect(
		rising > 0.5 and bar.accent_fill < -0.5,
		"speed",
		(
			"the bar fills with the car's gain and the other way with its loss (%.2f, %.2f)"
			% [rising, bar.accent_fill]
		)
	)


## The street plate (`hud_street.gd`): both names written, one shown, and the
## tracker's dwell reaching the glass.
func _check_built_street(hud: Variant, safe: Control, car: StubCar) -> void:
	var map: Minimap = safe.get_node_or_null("Minimap")
	var strip: Control = map.strip if map != null else safe.get_node("StreetPlate")
	var english: Label = strip.find_child("English", true, false)
	var chinese: Label = strip.find_child("Chinese", true, false)
	var in_chinese: bool = LocaleScript.language() == LocaleScript.CHINESE
	var sample_s: float = 1.0 / float(_constant(STREET_PATH, "STREET_HZ"))

	_put(car, TWO_WAY_Z, ALONG, PACE)
	_run(hud, sample_s * 2.0)
	_expect(
		strip.visible and english.text == TWO_WAY[0] and chinese.text == TWO_WAY[1],
		"street",
		(
			"the street under the car is on the plate in both languages (%s, %s)"
			% [english.text, chinese.text]
		)
	)
	_expect(
		chinese.visible == in_chinese and english.visible != in_chinese,
		"street",
		"and one of them shows, this run's (%s)" % LocaleScript.language()
	)

	_put(car, ONE_WAY_Z, ALONG, PACE)
	_run(hud, sample_s)
	_expect(
		english.text == TWO_WAY[0],
		"street",
		"one sample on the next street is under the dwell: the plate holds"
	)
	_run(hud, hud._tracking.dwell_s + sample_s)
	_expect(
		english.text == ONE_WAY[0] and chinese.text == ONE_WAY[1],
		"street",
		"past the dwell the plate changes (%s)" % english.text
	)


## The wrong-way sign (`hud_street.gd`): raised by the monitor, blinking, and
## stood down when the car is gone.
func _check_built_wrong_way(hud: Variant, safe: Control, car: StubCar) -> void:
	var sign: Control = safe.get_node("WrongWay")
	var style: HudStyle = hud._style
	var raise_s: float = hud._wrong_way.raise_s
	var clear_s: float = hud._wrong_way.clear_s
	var half_s: float = 0.5 / style.warn_blink_hz
	var step_s: float = half_s / 4.0

	_put(car, ONE_WAY_Z, ALONG, PACE)
	_run(hud, raise_s + clear_s + 1.0)
	_expect(not sign.visible, "wrong way", "with the one-way street, no sign")

	_put(car, ONE_WAY_Z, -ALONG, PACE)
	var lit: int = 0
	var dark: int = 0
	var flips: int = 0
	var was: bool = false
	# Past the raise, then two whole periods counted.
	_run(hud, raise_s + 0.4)
	for step: int in 16:
		_run(hud, step_s, step_s)
		lit += int(sign.visible)
		dark += int(not sign.visible)
		flips += int(step > 0 and sign.visible != was)
		was = sign.visible
	_expect(
		lit == 8 and dark == 8 and flips >= 3,
		"wrong way",
		(
			"against it at speed the sign is up half of each blink (%d lit, %d dark, %d flips)"
			% [lit, dark, flips]
		)
	)

	hud.vehicle = null
	_run(hud, clear_s + 1.0)
	_expect(not sign.visible, "wrong way", "the car gone, the sign stands down and nothing is read")
	hud.vehicle = car
	_put(car, ONE_WAY_Z, ALONG, PACE)
	_run(hud, clear_s + 1.0)


## 特更's clock (`hud_clock.gd`): hidden outside a shift, the hour and the
## handover inside one.
func _check_built_clock(hud: Variant, safe: Control) -> void:
	var panel: Control = safe.get_node("Clock")
	var hour: Label = panel.find_child("Hour", true, false)
	var handover: Label = panel.find_child("Handover", true, false)
	var sample_s: float = 1.0 / float(_constant(CLOCK_PATH, "CLOCK_HZ"))
	var shift: ShiftProfile = load(ShiftProfileScript.PATH) as ShiftProfile
	if shift == null:
		_fail("clock", "%s did not load" % ShiftProfileScript.PATH)
		return

	_run(hud, sample_s * 2.0)
	_expect(not panel.visible, "clock", "no clock handed in, none drawn")

	var clock: DayClock = DayClockScript.new()
	clock.mode = DayClockScript.Mode.SHIFT
	clock._shift = shift
	hud.clock = clock
	_run(hud, sample_s * 2.0)
	var opens: String = DayClockScript.clock_text(shift.opens_h)
	var closes: String = DayClockScript.clock_text(shift.closes_h)
	_expect(
		panel.visible and hour.text == opens and handover.text.ends_with(closes),
		"clock",
		(
			"a shift not yet driven reads its opening hour, and when it ends (%s, %s)"
			% [hour.text, handover.text]
		)
	)
	clock._shift_s = 100.0
	clock.elapsed_s = 50.0
	_run(hud, sample_s * 2.0)
	var midday: String = DayClockScript.clock_text(shift.hour_at(0.5))
	_expect(
		hour.text == midday, "clock", "half the shift driven reads %s (%s)" % [midday, hour.text]
	)
	clock._closed = true
	_run(hud, sample_s * 2.0)
	_expect(
		not handover.text.contains(closes) and not handover.text.is_empty(),
		"clock",
		"closed, the caption says the last fare and no hour (%s)" % handover.text
	)

	clock.mode = DayClockScript.Mode.FREE
	_run(hud, sample_s * 2.0)
	_expect(not panel.visible, "clock", "free mode hides it again")
	hud.clock = null
	clock.free()


## The fare's panels (`hud_fares.gd`): every string is a `FareFace`'s, so each
## state is read off a second face fed what the HUD's own was.
func _check_built_fares(hud: Variant, safe: Control) -> void:
	var style: HudStyle = hud._style
	var meter_panel: Control = safe.get_node("Meter")
	var meter: SevenSegment = meter_panel.find_child("Digits", true, false)
	var tip_row: Control = meter_panel.find_child("TipRow", true, false)
	var tip: SevenSegment = meter_panel.find_child("TipDigits", true, false)
	var total_row: Control = meter_panel.find_child("TotalRow", true, false)
	var total: SevenSegment = meter_panel.find_child("TotalDigits", true, false)
	var timer: Control = safe.get_node("Timer")
	var timer_value: Label = timer.get_node("Value")
	var callout: Control = safe.get_node("Callout")
	var caption: Label = callout.find_child("Caption", true, false)
	var place: Label = callout.find_child("Place", true, false)
	var road: Label = callout.find_child("Road", true, false)
	var tick: Label = safe.get_node("Tick")
	var combo_panel: Control = safe.get_node("Combo")
	var combo_parts: Label = combo_panel.find_child("Skills", true, false)

	_expect(
		not meter_panel.visible and not timer.visible and not callout.visible,
		"fares",
		"no fare loop handed in, no fare panel drawn"
	)

	var profile: FareProfile = load(FareProfileScript.PATH) as FareProfile
	var tariff: FareTariff = load(FareTariffScript.PATH) as FareTariff
	var skills: SkillProfile = load(SkillProfileScript.PATH) as SkillProfile
	if profile == null or tariff == null or skills == null:
		_fail("fares", "the fare profile, tariff or skills did not load")
		return
	var stand: Fare.Stop = _stop(
		"Stand", "的士站", Vector3(40.0, 0.0, ONE_WAY_Z), [], PackedStringArray(ONE_WAY)
	)
	var square: Fare.Stop = _stop(
		"Square",
		"廣場",
		Vector3(300.0, 0.0, TWO_WAY_Z),
		["Times Square", "時代廣場"],
		PackedStringArray(TWO_WAY)
	)
	var fares: FareSystem = FareSystemScript.new()
	fares._profile = profile
	fares._usable = true
	fares.combo = StyleComboScript.new(skills)
	fares.pending = stand
	fares.earned_hkd = 123.4
	hud.fares = fares
	var language: String = LocaleScript.language()
	var face: FareFace = FareFaceScript.new(
		ceili(style.callout_hold_s * fares.sample_hz()), language
	)

	# Idle: the meter, the takings under it, no clock.
	face.on_sampled(fares.state, null, stand, style.timer_warn_s, fares.earned_hkd)
	_expect(
		(
			meter_panel.visible
			and meter.text == face.meter_text
			and total_row.visible == face.show_total
			and total.text == face.total_text
			and not timer.visible
			and callout.visible != face.caption.is_empty()
		),
		"fares",
		(
			"idle: the meter and the day's takings as the face has them (%s, %s)"
			% [meter.text, total.text]
		)
	)

	# Carrying: the destination called out, the clock running, the tip.
	var fare: Fare = FareScript.new()
	fare.pickup = stand
	fare.destination = square
	fare.meter = FareMeterScript.new(tariff)
	fare.allowance_s = 60.0
	fare.remaining_s = 42.4
	fare.remaining_road_m = 1234.0
	fare.tip_hkd = 12.5
	fares.fare = fare
	fares.state = FareSystemScript.State.CARRYING
	fares.sampled.emit()
	face.on_sampled(fares.state, fare, stand, style.timer_warn_s, fares.earned_hkd)
	_expect(
		(
			callout.visible
			and caption.text == face.caption
			and place.text == face.callout
			and road.text == face.callout_sub
			and not face.callout.is_empty()
		),
		"fares",
		(
			"carrying: the callout is the face's caption, place and road (%s / %s / %s)"
			% [caption.text, place.text, road.text]
		)
	)
	_expect(
		(
			timer.visible
			and face.show_timer
			and timer_value.text == face.timer_text
			and timer_value.get_theme_color(&"font_color") == style.chip_ink
		),
		"fares",
		"the clock shows the face's seconds in the calm ink (%s)" % timer_value.text
	)
	_expect(
		(
			meter.text == face.meter_text
			and tip_row.visible != face.tip_text.is_empty()
			and (face.tip_text.is_empty() or tip.text == face.tip_text)
			and total_row.visible == face.show_total
		),
		"fares",
		(
			"the meter reads the flagfall, the tip and the total as the face shows them (%s)"
			% meter.text
		)
	)
	fare.remaining_s = style.timer_warn_s * 0.5
	fares.sampled.emit()
	face.on_sampled(fares.state, fare, stand, style.timer_warn_s, fares.earned_hkd)
	_expect(
		(
			face.timer_urgent
			and timer_value.text == face.timer_text
			and timer_value.get_theme_color(&"font_color") == style.meter_lit
		),
		"fares",
		"under the warning the clock turns the meter's red (%s)" % timer_value.text
	)

	# A meter tick flashes its sum and fades.
	fares.meter_changed.emit(31.1, 2.1)
	_expect(
		tick.visible and tick.text == FareFaceScript.flash(2.1),
		"fares",
		"a meter tick flashes its sum (%s)" % tick.text
	)
	_run(hud, style.tick_fade_s * 0.5)
	var fading: float = tick.modulate.a
	_run(hud, style.tick_fade_s)
	_expect(
		fading > 0.0 and fading < 1.0 and not tick.visible,
		"fares",
		"and fades over tick_fade_s, then is gone (%.2f half way)" % fading
	)

	# The combo: shown from the table's count, its skills listed.
	for hit: int in skills.combo_show_min:
		fares.combo.hit(FareScript.Skill.DRIFT)
	fares.combo_changed.emit(fares.combo)
	_expect(
		combo_panel.visible and combo_parts.text == face.combo_parts(fares.combo),
		"fares",
		"a combo at the table's count lists its skills (%s)" % combo_parts.text
	)
	fares.combo.clear()
	fares.combo_ended.emit(fares.combo, true)
	_expect(not combo_panel.visible, "fares", "and a combo ended under that count clears the row")

	# Delivered: the banked sum flashes in the accent.
	fare.banked_hkd = 88.5
	fares.state = FareSystemScript.State.IDLE
	fares.fare = null
	fares.delivered.emit(fare)
	_expect(
		(
			tick.visible
			and tick.text == FareFaceScript.flash(88.5)
			and tick.get_theme_color(&"font_color") == style.accent
		),
		"fares",
		"a delivery flashes the banked sum in the accent (%s)" % tick.text
	)
	fares.sampled.emit()
	face.on_ended(fare, true)
	face.on_sampled(fares.state, null, stand, style.timer_warn_s, fares.earned_hkd)
	_expect(
		not timer.visible and caption.text == face.caption and place.text == face.callout,
		"fares",
		"and the clock goes with the fare, the callout the face's notice (%s)" % caption.text
	)

	# The loop taken away: every panel goes, and its signals reach nothing.
	hud.fares = null
	fares.meter_changed.emit(33.2, 2.1)
	_expect(
		not meter_panel.visible and not callout.visible and not tick.visible,
		"fares",
		"the fare loop taken away, the panels go and its signals paint nothing"
	)
	fares.free()


## The handset's recentre (`Q329`): up only while the router reads the
## handset's motion, and a tap on it is the router's recentre.
func _check_built_recentre(safe: Control) -> void:
	var button: Control = safe.get_node("Recentre")
	var router: Node = root.get_node_or_null("InputRouter")
	if router == null or router._gyro == null:
		_fail("recentre", "the run has the game's own InputRouter and its gyro table")
		return
	button.call("follow")
	var down: bool = not button.visible
	router.use_gyro(false, true)
	button.call("follow")
	var up: bool = button.visible
	router._gyro_yaw_deg = 40.0
	await _tap(button)
	_expect(
		down and up and is_zero_approx(router._gyro_yaw_deg),
		"recentre",
		"the recentre is up only while the handset's motion is read, and a tap recentres the view"
	)
	router.use_gyro(false, false)
	button.call("follow")
	router._gyro_yaw_deg = 40.0
	await _tap_at(_centre(button))
	_expect(
		not button.visible and is_equal_approx(router._gyro_yaw_deg, 40.0),
		"recentre",
		"switched off it is gone, and a tap where it was recentres nothing"
	)
	router._gyro_yaw_deg = 0.0


## The pause (`hud.gd`): the button and the meter's tap say so once each, by a
## tap, and both go where the drive cannot pause.
func _check_built_pause(hud: Variant, safe: Control) -> void:
	var button: Control = safe.get_node("Pause")
	var presses: Array[int] = [0]
	hud.pause_pressed.connect(func() -> void: presses[0] += 1)
	await _tap(button)
	_expect(presses[0] == 1, "pause", "a tap on the pause says so once (%d)" % presses[0])
	var meter_tap: Control = safe.get_node("Meter/PauseTap")
	hud.pausable = false
	_expect(
		not button.visible and not meter_tap.visible,
		"pause",
		"a drive that cannot pause shows no pause, on the button or the meter"
	)
	await _tap_at(_centre(button))
	_expect(presses[0] == 1, "pause", "and a tap where it was says nothing")
