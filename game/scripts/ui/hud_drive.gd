class_name HudDrive
extends RefCounted
## The HUD's dashboard: the dial, the numerals under it and the acceleration
## bar. Moved out of `hud.gd` (`Q319`) with its members; `Hud` builds it, holds
## it and drives it — `update_accel` on the physics tick, `update` and
## `show_kph` from `_process`.

## Speed is sampled faster — it is a number that genuinely changes every frame —
## but still not per frame, because the last digit of an integer kph readout
## strobes unreadably when it is redrawn at 60 Hz.
const SPEED_HZ: float = 10.0

var _style: HudStyle = null
var _layout: HudLayout = null
var _speed_value: Label = null
## The dial round the numerals. Its needle is driven every frame.
var _dial: SpeedDial = null
## The chip itself, kept so its bar can be driven every frame.
var _speed_chip: AccentBar = null
var _speed_accum_s: float = 0.0
var _shown_speed: String = ""
## Smoothed longitudinal acceleration in m/s², and the last speed it was
## differentiated from, in m/s.
var _accel_mps2: float = 0.0
var _last_speed_ms: float = 0.0


func _init(kit: HudKit) -> void:
	_style = kit.style
	_layout = kit.layout


func build(root: Control) -> void:
	# ---- speed: the dashboard ----
	#
	# The cab's other instrument (`Q139`): a dial's ticks and an amber needle
	# over printed numerals, with the acceleration bar along the bottom. NOT the
	# 咪錶's LED — a meter shows the fare, and the one top-right does.
	_speed_chip = AccentBar.new()
	_speed_chip.name = "Speed"
	_speed_chip.chamfer_px = _style.chamfer_px
	# No housing (`Q163`): the dial and its numerals float, and the chip
	# draws only the acceleration bar.
	_speed_chip.fill = Color.TRANSPARENT
	_speed_chip.edge = Color.TRANSPARENT
	_speed_chip.accent = _style.accent
	_speed_chip.accent_negative = _style.accent_negative
	_speed_chip.accent_track = _style.accent_track
	_speed_chip.accent_px = _style.accent_px
	_layout.place(root, _speed_chip, _layout.speed)

	_dial = SpeedDial.new()
	_dial.name = "Dial"
	_dial.full_scale_kph = _style.dial_full_scale_kph
	_dial.major_kph = _style.dial_major_kph
	_dial.minor_kph = _style.dial_minor_kph
	_dial.tick_px = _style.dial_tick_px
	_dial.ink = _style.chip_muted
	_dial.needle = _style.dial_needle
	_dial.sweep_px = _style.dial_sweep_px
	SpeedDial.fit(_dial, _style.dial_inset_px)
	_speed_chip.add_child(_dial)

	# The numerals sit low in the chip, inside the arc's open side.
	var speed_lines: VBoxContainer = HudKit.new_lines(_speed_chip, _style.speed_line_tighten)
	speed_lines.alignment = BoxContainer.ALIGNMENT_END
	speed_lines.offset_bottom = -_style.accent_px * 2.0

	_speed_value = _style.shade(HudKit.new_label("Value", _style.speed_size, _style.chip_ink))
	_speed_value.text = "0"
	speed_lines.add_child(_speed_value)

	var unit: Label = _style.shade(
		HudKit.new_label("Unit", _style.speed_unit_size, _style.chip_muted)
	)
	unit.text = "km/h"
	speed_lines.add_child(unit)


## The needle, every frame (`Hud._process`).
func show_kph(kph: float) -> void:
	_dial.show_kph(kph)


## A new car was handed in, or none: seed the differentiator from it.
func reseed(vehicle: VehicleController) -> void:
	# ⚠️ A fresh car is not a continuation of the old one's velocity. Without
	# this the first sample after a respawn or a scene change differentiates
	# across the gap and pins the bar hard over for a filter time-constant.
	_last_speed_ms = 0.0 if vehicle == null else vehicle.speed_kph / 3.6


## Drive the chip's bar from how hard the car is gaining or losing speed.
##
## **Acceleration, and deliberately not engine revs.** A rev counter is what an
## MT driver reads this bar as, but this car has no gearbox: `VehicleWheel3D`
## publishes `get_rpm()` and without gearing it is proportional to road speed,
## so a rev bar would be the number directly above it drawn a second way. What
## the driver cannot already see is whether the car is *gaining* — the bar is
## empty at a steady 80 kph, fills under power, and swings the other way under
## braking.
##
## 🔴 **On the physics tick, because that is the only tick the input changes
## on.** Physics and rendering both run at 60 Hz and are *not* phase-locked, and
## nothing interpolates between them — so differentiating in `_process` gave
## some frames no velocity change at all and the next frame two ticks' worth,
## roughly doubling the variance of a signal this file already has to filter
## hard. `main.tscn` puts `GUI` after `World`, so the car's own `_physics_process`
## has already written `speed_kph` when this reads it.
##
## ⚠️ **`car.speed_kph`, never `forward_speed_kph()`.** `vehicle_controller.gd`
## caches the first for exactly this reason — "everything that wants the car's
## speed wants the same number in the same tick" — and the second recomputes a
## dot product and a global basis per call.
func update_accel(delta: float, car: VehicleController) -> void:
	if car == null or delta <= 0.0:
		return
	var speed_ms: float = car.speed_kph / 3.6
	var raw: float = (speed_ms - _last_speed_ms) / delta
	_last_speed_ms = speed_ms

	# ⚠️ **`1 - exp(-dt/tau)`, not `dt/tau`.** The linear form is that curve's
	# first-order approximation and it is 4.7% low at 60 fps, 9% at 30 and 19%
	# at 15 — so the effective time constant *shortens* as frames are dropped
	# and the bar gets jumpier exactly when the game is struggling, which is the
	# opposite of what a smoothing filter is for. The exact form also needs no
	# clamp: it is in [0, 1) for every non-negative delta.
	var follow: float = 1.0 - exp(-delta / maxf(_style.accel_smoothing_s, 0.001))
	_accel_mps2 = lerpf(_accel_mps2, raw, follow)

	var fill: float = clampf(_accel_mps2 / maxf(_style.accel_full_scale_mps2, 0.001), -1.0, 1.0)
	# Assigned only on a visibly different reading: the setter queues a redraw,
	# and the threshold is one pixel of the bar's own half-reach rather than a
	# chosen constant, so it stays sub-pixel whatever the chip is resized to.
	var step: float = 1.0 / maxf(_layout.speed.size.x * 0.5, 1.0)
	if absf(fill - _speed_chip.accent_fill) < step:
		return
	_speed_chip.accent_fill = fill


func update(delta: float, car: VehicleController) -> void:
	_speed_accum_s += delta
	if _speed_accum_s < 1.0 / SPEED_HZ:
		return
	_speed_accum_s = 0.0

	if car == null:
		return
	# `forward_speed_kph` is signed — negative reversing. Shown as a magnitude
	# with an R, because "-12" is a reading nobody takes off a speedometer.
	var speed: float = car.speed_kph
	# Guarded on the rendered STRING, not on the magnitude. Keying on the
	# rounded integer alone let a sign flip between two samples of equal speed
	# — −12 to +12 — compare equal and leave the readout saying `R 12` while
	# driving forward.
	var shown: int = roundi(absf(speed))
	var text: String = ("R %d" % shown) if speed < -1.0 else str(shown)
	if text == _shown_speed:
		return
	# Assigned only on a change: setting `Label.text` is a TextServer reshape,
	# and this is a node that runs for the whole session.
	_shown_speed = text
	_speed_value.text = text
