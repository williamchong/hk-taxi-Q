class_name HudClock
extends RefCounted
## 特更's clock on the HUD (`Q162`). Moved out of `hud.gd` (`Q319`) with its
## members; `Hud` builds it, holds it and hands `update` the clock `Main` gave
## it.

## How often the shift's clock is read: a game minute is a third of a second
## at the shipped length, so 4 Hz never skips one a player could notice.
const CLOCK_HZ: float = 4.0

var _kit: HudKit = null
var _style: HudStyle = null
var _layout: HudLayout = null
var _language: String = Locale.DEFAULT
var _clock_panel: ChamferPanel = null
var _clock_value: Label = null
var _clock_caption: Label = null
var _clock_accum_s: float = 0.0


func _init(kit: HudKit) -> void:
	_kit = kit
	_style = kit.style
	_layout = kit.layout
	_language = kit.language


func build(root: Control) -> void:
	# ---- 特更's clock: the hour, and when the day ends ----
	#
	# The time of day and the handover beside it (`Q162`, the user's ask: when
	# the day ends, never a countdown). The housing's ink, not the meter's red:
	# red is the fare's (`Q139`). Hidden outside a shift.
	_clock_panel = _kit.bare("Clock", root, _layout.clock)
	var clock_lines: VBoxContainer = HudKit.new_lines(_clock_panel, 0)
	_clock_value = _style.shade(HudKit.new_label("Hour", _style.speed_size, _style.chip_ink))
	clock_lines.add_child(_clock_value)
	_clock_caption = HudKit.new_label(
		"Handover",
		_kit.sized(_style.callout_caption_size_zh, _style.meter_label_size),
		_style.chip_muted
	)
	_kit.in_hei([_clock_caption])
	clock_lines.add_child(_style.shade(_clock_caption))


## 特更's clock onto its panel, at `CLOCK_HZ`: the hour while the shift
## runs with the handover's hour under it, and once it has closed the closing
## hour over the last fare. Hidden outside a shift.
func update(delta: float, clock: DayClock) -> void:
	_clock_accum_s += delta
	if _clock_accum_s < 1.0 / CLOCK_HZ:
		return
	_clock_accum_s = 0.0
	var hour: float = clock.hour_now() if is_instance_valid(clock) else NAN
	var shown: bool = not is_nan(hour)
	if _clock_panel.visible != shown:
		_clock_panel.visible = shown
	if not shown:
		return
	var value: String = DayClock.clock_text(hour)
	var caption: String = (
		Locale.pick("最後一程", "LAST FARE", _language)
		if clock.is_closed()
		else Locale.pick("交更 ", "SHIFT ENDS ", _language) + DayClock.clock_text(clock.closes_h())
	)
	if _clock_value.text != value:
		_clock_value.text = value
	if _clock_caption.text != caption:
		_clock_caption.text = caption
