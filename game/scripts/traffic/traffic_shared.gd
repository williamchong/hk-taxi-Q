class_name TrafficShared
extends RefCounted
## The arithmetic several of `TrafficSystem`'s parts ask (`Q345`): a stopping
## speed, whether a light stops a car, whether two cars share a lane, how far a
## car is from its give-way line, and a turn's line off the graph. Moved verbatim
## out of `traffic_follow.gd`, `traffic_give_way.gd` and `traffic_pose.gd`, where
## each sat in the part that asked it first and the others reached across: pose
## called plan and plan called pose, follow called give-way and give-way called
## follow. This part calls no other part.

## Under this a car or a tram is stopped, for the counters.
const STOPPED_MPS: float = 0.1
## A stop point is aimed this far short of, so float slack never carries a car
## a hair over it.
const STOP_SHORT_M: float = 0.3
## A car this far above or below is on another level, not ahead. One number for
## the cars, the trams and the taxi at a stop line: each kept its own copy.
const LEVEL_APART_M: float = 3.0


## The speed a car can still stop from in `distance_m` at `brake_mps2`.
static func stopping_speed(distance_m: float, brake_mps2: float) -> float:
	return sqrt(2.0 * brake_mps2 * maxf(distance_m, 0.0))


## Whether a car `distance_m` short of its stop point at `speed` must stop for
## `light`: red and red-and-amber always; amber only where it can stop at
## `brake_mps2` — one that cannot goes through. The system passes the HARD rate.
static func must_stop(
	light: SignalController.Light, distance_m: float, speed: float, brake_mps2: float
) -> bool:
	match light:
		SignalController.Light.RED, SignalController.Light.RED_AMBER:
			return true
		SignalController.Light.AMBER:
			return distance_m >= speed * speed / (2.0 * brake_mps2)
	return false


## Two lane positions close enough that one car is behind the other: under
## `SAME_LANE`, so a car part way through a change is in both.
static func same_lane(one: float, two: float) -> bool:
	return absf(one - two) < TrafficSystem.SAME_LANE


## Travel metres from `car`'s front to the line it gives way at — where its
## turn begins — negative once its front is past it.
static func to_give_way_m(car: TrafficSystem.Car) -> float:
	return car.leave_m - car.s - car.half_length


static func _edge_m(travel_m: float, length_m: float, along: bool) -> float:
	return travel_m if along else length_m - travel_m


static func _travel_dir(
	system: TrafficSystem, edge: int, travel_m: float, length_m: float, along: bool
) -> Vector3:
	var graph: RoadGraph = system.graph
	var a: Vector3 = graph.point_at(
		edge, _edge_m(maxf(travel_m - 0.5, 0.0), length_m, along) / length_m
	)
	var b: Vector3 = graph.point_at(
		edge, _edge_m(minf(travel_m + 0.5, length_m), length_m, along) / length_m
	)
	var dir := Vector3(b.x - a.x, 0.0, b.z - a.z)
	return dir.normalized() if dir.length_squared() > 0.0 else Vector3.FORWARD


## The `TrafficTurns.turn_curve` `car`'s next move drives, leaving its road at
## lane position `lane` — where it is as the turn starts, or the turn's lane
## when read ahead of it — and joining the next in its join lane.
static func _turn_curve(
	system: TrafficSystem, car: TrafficSystem.Car, lane: float
) -> PackedVector3Array:
	var graph: RoadGraph = system.graph
	var next_length: float = graph.plan_length_of(car.next_edge)
	var p0: Vector3 = graph.lane_at(
		car.edge, _edge_m(car.leave_m, car.length_m, car.along), car.along, lane
	)
	var p2: Vector3 = graph.lane_at(
		car.next_edge,
		_edge_m(car.join_m, next_length, car.next_along),
		car.next_along,
		car.next_lane
	)
	var into: Vector3 = _travel_dir(system, car.edge, car.leave_m, car.length_m, car.along)
	var out: Vector3 = _travel_dir(system, car.next_edge, car.join_m, next_length, car.next_along)
	return TrafficTurns.turn_curve(p0, into, p2, out)
