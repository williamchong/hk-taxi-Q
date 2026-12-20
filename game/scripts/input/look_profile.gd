class_name LookProfile
extends Resource
## How the driver looks round while driving, as data (`Q320`): how far a key,
## a stick or a drag turns the view, and how fast the camera follows it.
##
## One look on every device: `InputRouter` turns whichever is in use into an
## angle (`look_yaw_deg`, `look_pitch_deg`) and `ChaseCamera` eases onto it.
## Steering is the car's whatever the camera shows.
##
## No defaults (`Q119`): the numbers live only in `game/tuning/look.tres`, and
## why each is what it is in the sidecar beside it.

const PATH: String = "res://tuning/look.tres"

## The angle a held look key, or a stick at its end, turns the view to the
## side. A key is all or nothing: the camera's `response` is what eases it.
@export_range(10.0, 170.0, 1.0, "suffix:°") var key_deg: float
## The angle a drag at its full travel turns the view.
@export_range(10.0, 170.0, 1.0, "suffix:°") var drag_deg: float
## How far sideways a drag goes for `drag_deg`, in canvas units.
@export_range(20.0, 600.0, 1.0, "suffix:px") var drag_travel_px: float
## How far DOWN a drag goes to look behind, and the smaller distance it comes
## back under to stop: two bars, so a thumb resting on one does not flicker.
@export_range(20.0, 600.0, 1.0, "suffix:px") var back_enter_px: float
@export_range(10.0, 600.0, 1.0, "suffix:px") var back_leave_px: float
## The furthest any of them, summed with the gyro's, turns the view to a side.
## Behind is `look_back`'s, a press or a drag down, never an angle here.
@export_range(10.0, 170.0, 1.0, "suffix:°") var max_deg: float
## How fast the camera closes on the look asked for, in 1/s: the same
## first-order filter as `ChaseProfile.yaw_response`, and apart from it because
## that one is tuned for the lag of a chase through a corner.
@export_range(0.5, 60.0, 0.1, "suffix:1/s") var response: float


## Whether every key is set: a zero travel divides, and a zero response is a
## camera that never looks.
func usable() -> bool:
	return (
		key_deg > 0.0
		and drag_deg > 0.0
		and drag_travel_px > 0.0
		and back_enter_px > back_leave_px
		and back_leave_px > 0.0
		and max_deg > 0.0
		and response > 0.0
	)
