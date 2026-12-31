extends RefCounted
## One car.

## Counts every change of any car's `edge` or `next_edge`, so the system
## knows when its cars-by-road index (`_cars_on`) is out of date.
static var road_changes: int = 0

## Its place in the fleet: the earlier of two cars waiting on each other
## goes first.
var id: int = 0
var live: bool = false
## Spawns this car has had, so a reader can tell a respawn from a move.
var lives: int = 0
var kind: int = 0
## Its index among its kind's drawn instances; -1 while it is hidden.
var slot: int = -1
## Whether it is a taxi, and whether its roof sign is lit for hire.
var taxi: bool = false
var for_hire: bool = false
var edge: int = -1:
	set(value):
		if value != edge:
			edge = value
			road_changes += 1
var along: bool = true
var length_m: float = 0.0
## Metres travelled from the edge's entry end.
var s: float = 0.0
var speed: float = 0.0
var cruise_mps: float = 0.0
var next_edge: int = -1:
	set(value):
		if value != next_edge:
			next_edge = value
			road_changes += 1
var next_along: bool = true
## The junction's inside roads the next turn crosses, `(edge, along)`.
var via: Array[Vector2i] = []
## The ones the turn just finished crossed, for the verify tool's arc check.
var crossed: Array[Vector2i] = []
## The lane the car stands in, the one it moves to for its turn, and the one
## it joins the next road in (0 the nearside, fractional mid-change).
var lane: float = 0.0
var lane_out: float = 0.0
var next_lane: float = 0.0
## Whether the car is out of its turn's lane to pass a parked vehicle.
var passing: bool = false
## Whether it stands out past its own lanes on a two-way road, toward or
## over the centre line, so a car coming the other way stops for it.
var over_centre: bool = false
## Whether the car has re-picked its move on this edge for want of a gap.
var replanned: bool = false
## Which way the next turn turns: 1 left, -1 right, 0 straight on.
var turn_side: int = 0
## The way it is moving across the lanes: 1 toward the nearside (left), -1
## toward the offside, 0 not — its indicator. Off the goal, not the move, so
## a car waiting to pull out shows where it is going.
var shift: int = 0
## The side of the turn just finished, still winked until the car is
## `held_until_m` travel metres into the road it joined (`wink_hold_m`).
var held_side: int = 0
var held_until_m: float = 0.0
## Whether the road the next move joins has a lane clear of parked
## vehicles at its mouth.
var join_clear: bool = true
## Where the straight run ends and the turn begins, in travel metres.
var leave_m: float = 0.0
## Travel metres into the next edge the turn ends at.
var join_m: float = 0.0
var turning: bool = false
var turn_u: float = 0.0
var turn_len: float = 0.0
## The length of the turn ahead, and what it was measured for
## (`TrafficPriority.turn_length`): it is asked every tick short of the line.
var turn_ahead_m: float = 0.0
var turn_ahead_of: int = 0
## The lane from its tail on as another road's turn reads it, with its
## directions and box, and what for (`TrafficPriority._lane_way`).
var lane_way: PackedVector2Array = []
var lane_way_dirs: PackedVector2Array = []
var lane_way_bounds: Rect2
var lane_way_of: int = 0
## The turn ahead and the road past it in plan points, and what for
## (`TrafficPriority._through`).
var through: PackedVector2Array = []
var through_of: int = 0
## The road's heights under the turn, `(share of the way, height)`; empty where
## the curve's own are kept (a knocked car's curve back to its lane).
var turn_heights := PackedVector2Array()
## The turn's `TrafficTurns.turn_curve`.
var curve: PackedVector3Array
var pose: Transform3D
## How far the car is drawn turned off its road's heading while it moves
## across the lanes, in radians about up (`Q244`). Drawn only: `pose` keeps
## the road's heading, which is what every rule reads.
var steer: float = 0.0
## How far the car is drawn nose-up on the road's grade, in radians about
## its own right. Drawn only, as `steer`: `pose` stays upright.
var pitch: float = 0.0
## The lanes it has moved across since its steer was last read, toward the
## offside positive: `_change_lane` adds to it, `_steer` takes it.
var lanes_moved: float = 0.0
## The pose its body and its instance were last written at: a car standing
## at a light is not written again.
var posed_at: Transform3D
var half_length: float = 0.0
var half_width: float = 0.0
var held: TrafficSystem.Held = TrafficSystem.Held.NONE
## The car this one cannot move for, by `id`: the one it gives way to, else the
## one ahead it has closed up on; -1 for none. Read whatever its light shows,
## so a ring of cars is one through a red too (`Q305`).
var waits_on: int = -1
## Slowing or standing: the brake lamps (`vehicle_body.gdshader`).
var braking: bool = false
## Seconds until this car may sound its horn again.
var horn_wait: float = 0.0
## How cross it is with the taxi, 0 to `horn_temper_max`, as of `temper_at_s`.
var temper: float = 0.0
var temper_at_s: float = 0.0
## Seconds it has stood behind the taxi with no light to wait for.
var taxi_stood_s: float = 0.0
## The livery `ParkedRoster` drew, alpha 1 to apply or 0 for none.
var livery: Color
## The lamp bits last written, so a car is written only when they change.
var written: int = -1
## How whole it is drawn (`Q214`): 1 opaque, 0 gone. A car placed in view
## fades in from 0; one leaving in view fades out to 0 and is then retired.
var fade: float = 1.0
var leaving: bool = false
## Seconds it has been out of view past `retire_m`.
var unseen_s: float = 0.0
var body: AnimatableBody3D
var shape: CollisionShape3D
## What `near_cars` hands the near miss, made once like a parked one's (`Q175`).
var obstacle: Dictionary
## Travel metres on the road it joined by until its tail is a length past
## the join — its path's reach — and out of the junction: until then it is
## still in it, on its last turn's curve.
var joined_until_m: float = 0.0
## Its turn through the junction in plan points, and the tick it was read on.
var path: PackedVector3Array = []
var path_tick: int = -1
## That path as `TrafficTurns.plans_cross` reads it, made when the path is:
## its plan points, each stretch's direction and the box round them.
var plan: PackedVector2Array = []
var plan_dirs: PackedVector2Array = []
var plan_bounds: Rect2
## The speed its rules last gave it to make for, whether they have been read
## since it was placed or knocked, and the seconds driven on that answer
## since (`Q219`): a far car out of view reads its rules every
## `thin_every`th tick and drives on the answer between.
var target_mps: float = 0.0
var answered: bool = false
var answer_age_s: float = 0.0
## Its kind's kerb mass (`parked.tres` `masses_kg`): 0 is a car the taxi
## cannot push.
var mass_kg: float = 0.0
## Knocked by the taxi (`Q180`): off its lane, moved by `_slide` and not
## `_drive`, at its own plan velocity and spin (rad/s about up).
var knocked: bool = false
var slide: Vector3 = Vector3.ZERO
var spin: float = 0.0
## How far round its wheels are, 0 to 1 a turn (`Q279`): the instance's
## colour alpha, which `vehicle_wheel.gdshaderinc` turns them by.
var wheel_turn: float = 0.0
## Seconds since the knock, for its driver's reaction; seconds stood still.
var knocked_s: float = 0.0
var still_s: float = 0.0
## Seconds stood since the knock without driving on (`strand_clear_s`).
var stranded_s: float = 0.0
## The edge its footprint stands on as a parked vehicle once it has settled,
## or -1.
var wreck_edge: int = -1
## A slot of the routed fleet (`P3-78`): it spawns only on a route, as the
## route's kind, from its slot in each routed kind's `MultiMesh` by kind index.
var routed: bool = false
## The route it keeps to and the index of the stop it is bound for or stands
## at; null once it has left its route, when it wanders.
var route: BusRoutes.Route = null
var stop_index: int = -1
## The search toward that stop; null once it has none left, or when it was
## placed standing at one.
var goal: RoadRouter.GoalTree = null
## Seconds left standing at its stop.
var dwell_left: float = 0.0
## A kerbside stop for a passenger (`kerb_stop_kinds`, the user's call
## 2026-11-06): where on this road its front pulls up, in travel metres, INF
## for none, and seconds left standing there.
var kerb_m: float = INF
var kerb_left: float = 0.0
