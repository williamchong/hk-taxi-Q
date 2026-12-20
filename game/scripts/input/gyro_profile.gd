class_name GyroProfile
extends Resource
## How the handset's own motion steers and looks, as data (`Q321`).
##
## Three motions, each about its own axis of the screen, so none moves another:
##
##   * ROLL, the handset turned like a steering wheel, steers. Read from
##     gravity, so it is absolute: no drift, nothing to recentre.
##   * A TURN about the screen's own upright looks left and right. Read from
##     the gyroscope's rate, summed, and let back to centre while still.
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
## Roll under this steers nothing: hands are never level.
@export_range(0.0, 20.0, 0.5, "suffix:°") var steer_dead_deg: float
## The steering is the roll's share of the lock to this power; 1 is linear.
@export_range(1.0, 4.0, 0.1) var steer_curve: float
## A screen lying nearer flat than this has no roll to read: the steering and
## the left-right look are nothing there, and come in over `flat_fade_deg`
## above it.
@export_range(0.0, 60.0, 1.0, "suffix:°") var flat_deg: float
@export_range(1.0, 60.0, 1.0, "suffix:°") var flat_fade_deg: float

@export_group("Look")

## Degrees of view for a degree of handset, left and right.
@export_range(0.1, 10.0, 0.1) var look_gain: float
## A turn slower than this is a hand's shake: it looks nowhere, and the view
## comes back to centre while it lasts.
@export_range(0.0, 60.0, 0.5, "suffix:°/s") var look_dead_dps: float
## The seconds a still handset's view takes to close most of the way back to
## straight ahead (a time constant).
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


## Whether every key that divides or raises is set.
func usable() -> bool:
	return (
		steer_lock_deg > steer_dead_deg
		and steer_curve >= 1.0
		and flat_fade_deg > 0.0
		and look_gain > 0.0
		and look_return_s > 0.0
		and look_max_deg > 0.0
		and pitch_gain > 0.0
		and pitch_rest_s > 0.0
	)


## What a handset is doing, read off its sensors as the engine gives them: in
## the SCREEN's frame as it is held, x to its right, y up it, z out of it
## towards the player, `gravity` pointing at the ground and `rate` in rad/s by
## the right hand.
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


## The steering a roll of `roll_deg` gives, -1.0 to 1.0, on a screen `upright`
## enough to read it (`motion().w`).
func steer_from(roll_deg: float, upright: float) -> float:
	var past: float = maxf(absf(roll_deg) - steer_dead_deg, 0.0)
	var share: float = clampf(past / (steer_lock_deg - steer_dead_deg), 0.0, 1.0)
	return signf(roll_deg) * pow(share, steer_curve) * upright


## The view's left-right angle after `delta` more of a turn at `rate_dps`,
## from `yaw_deg`: summed at `look_gain` while the handset turns, let back to
## centre while it is still, and never past `look_max_deg`.
func yaw_after(yaw_deg: float, rate_dps: float, upright: float, delta: float) -> float:
	if absf(rate_dps) * upright <= look_dead_dps:
		return yaw_deg * exp(-delta / look_return_s)
	return clampf(yaw_deg + rate_dps * upright * look_gain * delta, -look_max_deg, look_max_deg)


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
