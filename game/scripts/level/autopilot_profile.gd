class_name AutopilotProfile
extends Resource
## The scripted driver's numbers (`Q328`): how far ahead it looks, how hard it
## corners and brakes, and when it gives a stretch up. The rationale for each
## value is in `tuning/autopilot.md`; what each *is* is here.
##
## No `@export` declares a default, on `WrongWayProfile`'s convention: a missing
## key reads as zero, and `Autopilot` refuses to drive on a zero.

const PATH: String = "res://tuning/autopilot.tres"

## The lap's stops in order, each `region/fare id`, driven round and round. A
## stop whose region is not resident is left out.
@export var lap: PackedStringArray
## Metres between the points the route is laid down as.
@export var sample_m: float
## How far ahead the car steers at: this many seconds of travel, held between
## the two bars below in metres.
@export var lookahead_s: float
@export var lookahead_min_m: float
@export var lookahead_max_m: float
## Steering asked for a radian of bearing to that point; 1 is full lock.
@export var steer_gain: float
## The sideways acceleration a bend is taken at, and the braking a bend ahead is
## slowed for, both in g.
@export var lateral_g: float
@export var brake_g: float
## The fastest and the slowest the route is driven, and the speed a stop is
## passed at.
@export var top_kph: float
@export var min_kph: float
@export var arrive_kph: float
## Samples either side a bend's radius is read over.
@export var curve_span: int
## Throttle and brake asked for a metre a second off the speed wanted.
@export var throttle_gain: float
@export var brake_gain: float
## A bearing to the point ahead past this, in degrees, is driven at `min_kph`.
@export var sharp_deg: float
## How far ahead along the route the car's place on it is looked for.
@export var track_m: float
## The car this far off the route plans a new one from where it is.
@export var replan_off_m: float
## A stop this near, along the route, is reached.
@export var arrive_m: float
## Less than `stuck_move_m` covered in `stuck_s` is a car that is stuck: it is
## put back on the road as RESET CAR puts it.
@export var stuck_s: float
@export var stuck_move_m: float
## How long a stuck car backs up before it tries again; stuck a second time
## without getting away, it is reset.
@export var back_up_s: float
## On the fares route, the times the car may stick on the way to one customer
## before that customer is left for another.
@export var stuck_tries: int
## A parked vehicle standing this near a point of the route, centre to lane
## centre, is passed a lane further out, the move eased over `pass_lead_m`
## either side.
@export var parked_clear_m: float
@export var pass_lead_m: float
## A post standing this near a point of the route, centre to lane centre, is
## passed the same way: one in the lane stops the car dead.
@export var post_clear_m: float
## A moving vehicle within `follow_look_m`, ahead and inside `follow_half_m` of
## the car's line, is slowed for so as to stop `follow_gap_m` short of its
## centre; stood behind one for `wait_max_s`, the car is stuck after all.
@export var follow_look_m: float
@export var follow_half_m: float
@export var follow_gap_m: float
@export var wait_max_s: float
## Seconds between two looks at the vehicles ahead, and the least between two
## plans made for a car off its route.
@export var follow_every_s: float
@export var replan_every_s: float


## Whether every key is set (`TuningTable`), the lap has two stops, and the
## bounds are the right way round.
func usable() -> bool:
	var required: Dictionary[String, float] = {
		"lap": float(lap.size()),
		"curve_span": float(curve_span),
		"stuck_tries": float(stuck_tries),
		"sample_m": sample_m,
		"lookahead_s": lookahead_s,
		"lookahead_min_m": lookahead_min_m,
		"lookahead_max_m": lookahead_max_m,
		"steer_gain": steer_gain,
		"lateral_g": lateral_g,
		"brake_g": brake_g,
		"top_kph": top_kph,
		"min_kph": min_kph,
		"arrive_kph": arrive_kph,
		"throttle_gain": throttle_gain,
		"brake_gain": brake_gain,
		"sharp_deg": sharp_deg,
		"track_m": track_m,
		"replan_off_m": replan_off_m,
		"replan_every_s": replan_every_s,
		"arrive_m": arrive_m,
		"stuck_s": stuck_s,
		"stuck_move_m": stuck_move_m,
		"back_up_s": back_up_s,
		"parked_clear_m": parked_clear_m,
		"pass_lead_m": pass_lead_m,
		"post_clear_m": post_clear_m,
		"follow_look_m": follow_look_m,
		"follow_half_m": follow_half_m,
		"follow_gap_m": follow_gap_m,
		"follow_every_s": follow_every_s,
		"wait_max_s": wait_max_s,
	}
	if TuningTable.any_zero(self, required, "Autopilot", "nothing is driven"):
		return false
	return (
		lap.size() >= 2
		and lookahead_max_m >= lookahead_min_m
		and top_kph >= min_kph
		and arrive_kph >= min_kph
	)
