extends RefCounted
## One parked vehicle on a road a car can drive, read off its `ParkedLayer`
## (`P3-3f`): its footprint along the edge and across each way's lanes.

const ParkedLayer = preload("res://scripts/city/parked_layer.gd")

var layer: ParkedLayer
var index: int = 0
## The footprint's extent along the edge, in metres from its START.
var s_from: float = 0.0
var s_to: float = 0.0
## Across the lanes, in lane widths from lane 0's centre toward the offside,
## for travel along the edge (`x` the near side of the footprint, `y` the
## far) and against it — each corner read at its own point on the road, so
## a taper toward a junction moves the lanes under it.
var across_along: Vector2 = Vector2.ZERO
var across_against: Vector2 = Vector2.ZERO
## One lane's width at its middle, lane centre to lane centre.
var lane_m: float = 0.0
## How much wider of it each kind of car passes for the road's turn there, by
## kind: a car's box keeps its own heading while the lanes bend under its
## corners, so it swings half its length times the sine of the most the road
## turns within that half-length of the footprint (`Q299`, `Q307`).
var swing_m: PackedFloat32Array = []
var source: String = ""
## A knocked car standing here (`Q180`): it stands while that car is knocked,
## and `_unwreck` takes it off on a push, a recovery or a retire.
var wreck: TrafficSystem.Car = null


func standing() -> bool:
	if wreck != null:
		return wreck.live and wreck.knocked
	return layer.is_standing(index)


## Travel metres the footprint spans for a car driving `along` an edge
## `length_m` long: `x` its near end, `y` its far.
func span(along: bool, length_m: float) -> Vector2:
	return Vector2(s_from, s_to) if along else Vector2(length_m - s_to, length_m - s_from)


## Whether a car `half_width` wide in lane position `lane`, driving `along`,
## comes within `clear_m` of the footprint's flank.
func in_lane(along: bool, lane: float, half_width: float, clear_m: float) -> bool:
	var across: Vector2 = across_along if along else across_against
	var room: float = (half_width + clear_m) / lane_m
	return lane + room > across.x and lane - room < across.y
