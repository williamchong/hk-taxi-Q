class_name FareProfile
extends Resource
## The fare loop's radii, dwells, bars and rates (`P3-1a`, `Q141`): what each
## number *is*. Why each has the value it has is `tuning/fares.md` beside the
## `.tres`. The money the meter runs on is `FareTariff`, a separate table,
## because one is Transport Department's and the other is ours.
##
## 🔴 **No `@export` here declares a default**, on `WrongWayProfile`'s
## convention: a default is a second copy of the tuning table, and a second copy
## drifts. A missing key reads as zero, and `FareSystem` refuses to run on a
## zero radius, bar or rate rather than fall back to a literal.

## Path to the shipped table, so `fare_system.gd` and `verify_fares.gd` cannot
## load two different files.
const PATH: String = "res://tuning/fares.tres"

## How close to a pickup's stop point the car must be to hail, in metres of
## plan distance.
@export var hail_radius_m: float
## How long the car must stay inside that radius after the hail before the
## passenger is aboard, in seconds. Leaving during it cancels the hail.
@export var board_s: float
## How close to the destination's stop point the car must be to deliver, in
## metres of plan distance.
@export var deliver_radius_m: float
## Below this the car counts as stopped, for both the hail and the delivery,
## in km/h.
@export var stop_below_kph: float
## The shortest legal route a destination may be drawn at, in metres.
@export var min_trip_m: float
## The speed the allowance is priced at over the legal route, in km/h.
@export var par_kph: float
## What each second left on the allowance at delivery pays as a tip, in HK$.
@export var tip_hkd_per_s: float
## How often the loop samples the car against the graph, in hertz.
@export var sample_hz: float
## How many customers wait at once: the pickups drawn, each with its
## destination, and replaced as one boards or falls behind.
@export var live_pickups: int
## Plan metres from the car within which a new customer is placed (`Q203`).
@export var place_m: float
## Plan metres from the car past which the farthest waiting customer is
## removed for a new one placed near it. Over `place_m`, or a customer placed
## at the edge would be removed on the next turn.
@export var retire_m: float
## The share of draws — a waiting customer and a destination alike — taken
## from the street spots rather than the published stands and PUDO points.
## 0 draws none: the off switch.
@export var street_share: float
## How far round the car the parked roster is asked for bodies each tick
## (`P3-2a`): the look distance at the car's speed plus a bus's half-length
## and the car's own, never under a car length — an obstacle that is
## alongside or ahead in the path is always inside it, so no live approach is
## dropped — and never past the look at top speed.
@export var near_radius_min_m: float
@export var near_radius_max_m: float
## Half the longest parked vehicle's length, a bus's, in metres.
@export var near_parked_half_m: float
