class_name GyroProfile
extends Resource
## How the handset's own motion steers and looks, as data (`Q321`).
##
## Three motions, each about its own axis of the screen, so none moves another:
##
##   * ROLL, the handset turned like a steering wheel, steers where
##     `steer_by_turn` is off. Read from gravity, so it is absolute: no drift.
##   * A TURN about the screen's own upright looks left and right. Read from
##     the gyroscope's rate, summed, and let back to centre on every tick.
##     Where `steer_by_turn` is on it steers too (`Q330`), on a sum of its own
##     that is held and not let back, so one motion is both.
##   * A TIP of the top edge towards or away looks up and down. Read from
##     gravity against a resting angle learned slowly, so each hold is level.
##
## The sums are `motion()`'s, fed plain vectors, so `verify_look.gd` grades
## them with no sensor.
##
## No defaults (`Q119`): the numbers live only in `game/tuning/gyro.tres`, and
## why each is what it is in the sidecar beside it.

const PATH: String = "res://tuning/gyro.tres"

@export_group("Steer")

## The roll that is full lock.
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_lock_deg: float
## Roll under this steers nothing: hands are never level. And a summed turn
## under it, where the turn steers.
@export_range(0.0, 20.0, 0.5, "suffix:°") var steer_dead_deg: float
## The steering is the roll's share of the lock, or the turn's, to this power;
## 1 is linear.
@export_range(1.0, 4.0, 0.1) var steer_curve: float
## A screen lying nearer flat than this has no roll to read: the steering and
## the left-right look are nothing there, and come in over `flat_fade_deg`
## above it.
@export_range(0.0, 60.0, 1.0, "suffix:°") var flat_deg: float
@export_range(1.0, 60.0, 1.0, "suffix:°") var flat_fade_deg: float

@export_group("Steer by turn")

## Whether the steering reads the TURN about the screen's upright, the look's
## own motion (`Q330`), and not the roll.
@export var steer_by_turn: bool
## The turn that is full lock, and the same under the player's LOW and HIGH.
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_turn_lock_deg: float
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_turn_lock_low_deg: float
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_turn_lock_high_deg: float
## A turn slower than this is the sensor's own drift and is not summed.
@export_range(0.0, 20.0, 0.1, "suffix:°/s") var steer_turn_dead_dps: float
## The seconds the summed turn takes to close most of the way back to centre
## (a time constant): long, so a bend is held, and finite, so a drift goes.
@export_range(0.5, 600.0, 0.5, "suffix:s") var steer_turn_return_s: float

@export_group("Look")

## Degrees of view for a degree of handset, left and right.
@export_range(0.1, 10.0, 0.1) var look_gain: float
## A turn slower than this is a hand's shake: it looks nowhere.
@export_range(0.0, 60.0, 0.5, "suffix:°/s") var look_dead_dps: float
## The seconds the view takes to close most of the way back to straight ahead
## (a time constant), on every tick: a handset is never still in a corner.
@export_range(0.05, 10.0, 0.05, "suffix:s") var look_return_s: float
## The furthest the handset alone turns the view to a side.
@export_range(10.0, 170.0, 1.0, "suffix:°") var look_max_deg: float

@export_group("Pitch")

## Degrees of view for a degree of handset, up and down.
@export_range(0.1, 10.0, 0.1) var pitch_gain: float
## A tip smaller than this, off the resting angle, looks nowhere.
@export_range(0.0, 30.0, 0.5, "suffix:°") var pitch_dead_deg: float
## The hard limits of the view, up and down.
@export_range(0.0, 60.0, 1.0, "suffix:°") var pitch_up_max_deg: float
@export_range(0.0, 60.0, 1.0, "suffix:°") var pitch_down_max_deg: float
## The seconds the resting angle takes to follow the handset (a time
## constant): long, so a look up holds, and finite, so a new grip is level.
@export_range(0.5, 60.0, 0.5, "suffix:s") var pitch_rest_s: float

@export_group("Sensitivity")

## The roll that is full lock under the player's LOW and HIGH
## (`ControlOptions.SENSES`); NORMAL is `steer_lock_deg`.
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_lock_low_deg: float
@export_range(5.0, 90.0, 1.0, "suffix:°") var steer_lock_high_deg: float
## What the look's two gains are multiplied by under LOW and HIGH; NORMAL is
## the gains as they stand.
@export_range(0.1, 4.0, 0.05) var look_low_scale: float
@export_range(0.1, 4.0, 0.05) var look_high_scale: float


## Whether every key that divides or raises is set.
func usable() -> bool:
	return (
		steer_lock_deg > steer_dead_deg
		and steer_lock_low_deg > steer_dead_deg
		and steer_lock_high_deg > steer_dead_deg
		and steer_turn_lock_deg > steer_dead_deg
		and steer_turn_lock_low_deg > steer_dead_deg
		and steer_turn_lock_high_deg > steer_dead_deg
		and steer_turn_return_s > 0.0
		and look_low_scale > 0.0
		and look_high_scale > 0.0
		and steer_curve >= 1.0
		and flat_fade_deg > 0.0
		and look_gain > 0.0
		and look_return_s > 0.0
		and look_max_deg > 0.0
		and pitch_gain > 0.0
		and pitch_rest_s > 0.0
	)


## This table at the player's two sensitivities, each one of
## `ControlOptions.SENSES`: the lock's roll and the lock's turn for the
## steering, and both gains for the look. Itself where both are NORMAL, else a
## copy.
func tuned(steer_sense: String, look_sense: String) -> GyroProfile:
	var look_scale: float = _by_sense(look_sense, look_low_scale, 1.0, look_high_scale)
	var lock_deg: float = _by_sense(
		steer_sense, steer_lock_low_deg, steer_lock_deg, steer_lock_high_deg
	)
	var turn_lock_deg: float = _by_sense(
		steer_sense, steer_turn_lock_low_deg, steer_turn_lock_deg, steer_turn_lock_high_deg
	)
	if (
		is_equal_approx(lock_deg, steer_lock_deg)
		and is_equal_approx(turn_lock_deg, steer_turn_lock_deg)
		and is_equal_approx(look_scale, 1.0)
	):
		return self
	var copy: GyroProfile = duplicate() as GyroProfile
	copy.steer_lock_deg = lock_deg
	copy.steer_turn_lock_deg = turn_lock_deg
	copy.look_gain = look_gain * look_scale
	copy.pitch_gain = pitch_gain * look_scale
	return copy


static func _by_sense(sense: String, low: float, normal: float, high: float) -> float:
	match sense:
		ControlOptions.SENSE_LOW:
			return low
		ControlOptions.SENSE_HIGH:
			return high
	return normal


## Which landscape a handset is held in, for an engine that reads its sensors
## in the DEVICE's own frame, x to the right of its portrait screen and y to
## its top, whichever way the screen is turned: Godot 4.8 on iOS (`Q321`).
## 1 with the handset's top to the player's right, -1 to the left; `side` is
## the last answer, 0 before any.
##
## The landscape with the ground down the picture, since nobody plays the
## other. Kept until the handset is nearer the other landscape than either
## portrait, so a roll past a quarter turn does not swap the lock's side.
static func side_after(side: int, gravity: Vector3) -> int:
	if side == 0:
		return -1 if gravity.x < 0.0 else 1
	return -side if -gravity.x * side > absf(gravity.y) else side


## A reading in the device's own frame, turned into the screen's as it is
## held in landscape `side` (`side_after`), which is the frame `motion` reads.
static func to_screen(reading: Vector3, side: int) -> Vector3:
	return Vector3(reading.y * side, -reading.x * side, reading.z)


## What a handset is doing, read off its sensors in the screen's frame: in
## the SCREEN's frame as it is held, x to its right, y up it, z out of it
## towards the player, `gravity` pointing at the ground and `rate` in rad/s by
## the right hand. Android's engine gives them so; iOS's does not, and the
## router turns them first (`to_screen`).
##
## Returns, in degrees: `x` the roll, clockwise as the player sees it; `y` the
## rate of the turn about the screen's upright, to the RIGHT positive, per
## second; `z` how far the top edge is tipped away (0 upright, 90 lying face
## up). And in `w`, how upright the screen is for reading the first two, 0 to
## 1 (`flat_deg`): a screen lying flat has no upright to turn about.
##
## The upright is gravity laid in the screen's plane, so it is square to the
## screen's normal at any tip: a pure roll has no rate about it, and a pure
## turn rolls nothing.
func motion(gravity: Vector3, rate: Vector3) -> Vector4:
	var held: float = gravity.length()
	if is_zero_approx(held):
		return Vector4.ZERO
	var in_plane: float = Vector2(gravity.x, gravity.y).length()
	var tip_deg: float = rad_to_deg(atan2(-gravity.z, in_plane))
	if is_zero_approx(in_plane):
		return Vector4(0.0, 0.0, tip_deg, 0.0)
	var from_flat_deg: float = rad_to_deg(asin(clampf(in_plane / held, 0.0, 1.0)))
	var upright: float = clampf((from_flat_deg - flat_deg) / flat_fade_deg, 0.0, 1.0)
	var up := Vector3(-gravity.x, -gravity.y, 0.0) / in_plane
	return Vector4(
		rad_to_deg(atan2(gravity.x, -gravity.y)), -rad_to_deg(rate.dot(up)), tip_deg, upright
	)


## The steering a roll of `off_deg` gives, or under `steer_by_turn` a summed
## turn of it (`steer_turn_after`), -1.0 to 1.0, on a screen `upright` enough
## to read it (`motion().w`).
func steer_from(off_deg: float, upright: float) -> float:
	var past: float = maxf(absf(off_deg) - steer_dead_deg, 0.0)
	var lock_deg: float = steer_turn_lock_deg if steer_by_turn else steer_lock_deg
	var share: float = clampf(past / (lock_deg - steer_dead_deg), 0.0, 1.0)
	return signf(off_deg) * pow(share, steer_curve) * upright


## The turn the steering reads after `delta` more at `rate_dps`, from
## `turn_deg` (`Q330`): the look's own motion, summed degree for degree, never
## past the lock, so a handset turned beyond it answers as soon as it comes
## back. Let back over `steer_turn_return_s`, which is long: a bend is held
## where the look's glance is not.
func steer_turn_after(turn_deg: float, rate_dps: float, upright: float, delta: float) -> float:
	return _summed(
		turn_deg,
		rate_dps * upright,
		delta,
		steer_turn_return_s,
		steer_turn_dead_dps,
		1.0,
		steer_turn_lock_deg
	)


## The view's left-right angle after `delta` more of a turn at `rate_dps`,
## from `yaw_deg`: let back towards centre on every tick, summed at
## `look_gain` while the handset turns faster than a shake, and never past
## `look_max_deg`.
##
## The return is not kept for a still handset (`Q329`): hands working a corner
## are never under `look_dead_dps`, so a view that waited for stillness kept
## whatever the sum was left at.
func yaw_after(yaw_deg: float, rate_dps: float, upright: float, delta: float) -> float:
	return _summed(
		yaw_deg, rate_dps * upright, delta, look_return_s, look_dead_dps, look_gain, look_max_deg
	)


## A summed rate after `delta` more at `rate_dps`: let back over `return_s`
## first, then, over `dead_dps`, summed at `gain` and held within `limit`.
static func _summed(
	sum_deg: float,
	rate_dps: float,
	delta: float,
	return_s: float,
	dead_dps: float,
	gain: float,
	limit: float
) -> float:
	var eased: float = sum_deg * exp(-delta / return_s)
	if absf(rate_dps) <= dead_dps:
		return eased
	return clampf(eased + rate_dps * gain * delta, -limit, limit)


## The resting tip after `delta` more at `tip_deg`: it follows the handset
## over `pitch_rest_s`.
func rest_after(rest_deg: float, tip_deg: float, delta: float) -> float:
	return lerpf(tip_deg, rest_deg, exp(-delta / pitch_rest_s))


## The view's up-down angle, up positive, for a handset tipped `tip_deg`
## against a rest of `rest_deg`: the top edge brought TOWARDS the player looks
## up, as a window held up to the towers would.
func pitch_from(tip_deg: float, rest_deg: float) -> float:
	var off: float = rest_deg - tip_deg
	var past: float = signf(off) * maxf(absf(off) - pitch_dead_deg, 0.0)
	return clampf(past * pitch_gain, -pitch_down_max_deg, pitch_up_max_deg)
