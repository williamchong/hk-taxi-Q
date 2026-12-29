class_name TrafficFollow
extends RefCounted
## Following (`Q173`, `Q300`): the gap to the car, tram or taxi ahead on a car's
## path, and the speed it can still stop from.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## Bumper to bumper to the nearest car ahead, or INF where none is within
## `look_m`. Three readings, the least wins:
##
## - **On the car's own path** — ahead on its edge its way, or anywhere on the
##   edge it turns into — by the straight line between the two, which is never
##   longer than the road between them, so a bend cannot hide the car ahead.
## - **At the mouth**: a car already turning into the same edge holds this one
##   at the end of its straight run until it is through — the merge.
## - **In the plan cone** — another car within `follow_heading_deg` of its
##   heading and its width of its line, but one stood abreast before a merge
##   that this car leads (`TrafficPriority.leads_abreast`). The player is
##   `_taxi_gap`'s.
static func _gap_ahead(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	var profile: TrafficProfile = system.profile
	var forward: Vector3 = -car.pose.basis.z
	var origin: Vector3 = car.pose.origin
	var best: float = INF
	var follow_cos: float = cos(deg_to_rad(profile.follow_heading_deg))
	var reach: float = profile.look_m + car.half_length + TrafficSystem.FAR_SLACK_M
	for id: int in system._ids_near(origin, reach + system._longest_half_m):
		var other: TrafficSystem.Car = system.cars[id]
		if other == car or not other.live:
			continue
		# Most of what is left is still streets away: refused on one axis, before
		# the distance is worked out. `FAR_SLACK_M` keeps the test below its answer.
		var beyond: float = reach + other.half_length
		var there: Vector3 = other.pose.origin
		if absf(there.x - origin.x) > beyond or absf(there.z - origin.z) > beyond:
			continue
		var apart: float = RoadGraph.plan_distance(origin, other.pose.origin)
		if apart > profile.look_m + other.half_length + car.half_length:
			continue
		if other.knocked:
			# Off its lane at any heading: in the way wherever it stands across the
			# car's path, as the taxi is.
			best = _nearer(
				system,
				best,
				_gap_to(
					system,
					origin,
					forward,
					car,
					other.pose.origin,
					other.half_length,
					other.half_width
				),
				id
			)
			continue
		if (
			_on_path(car, other)
			or _coming_over(car, other)
			or TrafficPriority.turns_brush(system, car, other)
		):
			# Ahead on its own road it is no farther than the road says: a car out
			# at a part-lane past a parked row, measured across to the one in the
			# lane beside, stood half a metre up its flank.
			if _leads_on_edge(car, other):
				apart = minf(apart, other.s - car.s)
			best = _nearer(system, best, apart - car.half_length - other.half_length, id)
			continue
		if _merging(car, other):
			best = _nearer(system, best, TrafficShared.to_give_way_m(car) + profile.gap_m, id)
			continue
		var heading: Vector3 = -other.pose.basis.z
		if forward.x * heading.x + forward.z * heading.z < follow_cos:
			continue
		var gap: float = _gap_to(
			system, origin, forward, car, other.pose.origin, other.half_length, other.half_width
		)
		if gap < best and TrafficPriority.leads_abreast(system, car, other):
			continue
		best = _nearer(system, best, gap, id)
	if is_instance_valid(system.trams):
		# A tram `_gap_to` would find is within `look_m` ahead and the two
		# half-widths across: no farther than their sum on either axis.
		var tram_reach: float = (
			profile.look_m + car.half_width + system.trams.half_width + TrafficSystem.FAR_SLACK_M
		)
		for tram: TramSystem.Tram in system.trams.trams:
			if not tram.live:
				continue
			var there: Vector3 = tram.pose.origin
			if absf(there.x - origin.x) > tram_reach or absf(there.z - origin.z) > tram_reach:
				continue
			var heading: Vector3 = -tram.pose.basis.z
			if forward.x * heading.x + forward.z * heading.z < follow_cos:
				continue
			best = _nearer(
				system,
				best,
				_gap_to(
					system,
					origin,
					forward,
					car,
					tram.pose.origin,
					system.trams.half_length,
					system.trams.half_width
				),
				-1
			)
	return best


## The lesser of `best` and `gap`, car `id` (-1 for a tram) the `_blocker` where
## it is `gap`.
static func _nearer(system: TrafficSystem, best: float, gap: float, id: int) -> float:
	if gap >= best:
		return best
	system._blocker = id
	return gap


## Bumper to the taxi in `car`'s cone, whatever its heading, or INF. Apart from
## `_gap_ahead` only so that the horn knows who is in the way.
static func _taxi_gap(system: TrafficSystem, car: TrafficSystem.Car) -> float:
	if not is_instance_valid(system.vehicle):
		return INF
	# The taxi measured as the library's first kind: a saloon either way.
	var player: AABB = system._extents[0]
	return _gap_to(
		system,
		car.pose.origin,
		-car.pose.basis.z,
		car,
		system.vehicle.global_position,
		player.size.z * 0.5,
		player.size.x * 0.5
	)


## Whether `other` is ahead of `car` in the lane `car` will drive: a car in the
## next lane over is passed, not followed.
static func _on_path(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	if not car.turning and other.edge == car.edge and other.along == car.along:
		if other.turning:
			return TrafficShared.same_lane(car.lane, other.lane_out)
		return (
			other.s > car.s
			and (
				TrafficShared.same_lane(car.lane, other.lane)
				or _moving_onto(car, other)
				or _bound_for_one_lane(car, other)
			)
		)
	if car.next_edge < 0:
		return false
	if other.edge == car.next_edge and other.along == car.next_along and not other.turning:
		return TrafficShared.same_lane(car.next_lane, other.lane)
	# Both turning into one lane, off this edge or another: the one nearer its
	# join leads — two approaches can run together on one stage.
	return (
		car.turning
		and other.turning
		and other.next_edge == car.next_edge
		and other.next_along == car.next_along
		and TrafficShared.same_lane(car.next_lane, other.next_lane)
		and other.turn_len - other.turn_u < car.turn_len - car.turn_u
	)


## Whether `car` and `other`, on one road in two lanes, leave it for one lane of
## the same road: the one behind follows the one ahead from here, and they
## reach the mouth in file. Abreast, the first to turn swept the other's nose
## (Wan Chai's e618, two lanes one way, into e341's one; `Q300`).
static func _bound_for_one_lane(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		car.next_edge >= 0
		and other.next_edge == car.next_edge
		and other.next_along == car.next_along
		and TrafficShared.same_lane(car.next_lane, other.next_lane)
	)


## Whether `car`, part way across to another lane, is moving onto `other`'s:
## it follows that lane's car from the moment it leaves its own, not from
## three-quarters of the way over.
static func _moving_onto(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		not is_equal_approx(car.lane, roundf(car.lane))
		and TrafficShared.same_lane(
			car.lane - car.shift * (1.0 - TrafficSystem.SAME_LANE), other.lane
		)
	)


## Whether `other` is ahead of `car` on its edge, its way, neither in a turn:
## the two are then `other.s - car.s` apart along the road.
static func _leads_on_edge(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		not car.turning
		and not other.turning
		and other.edge == car.edge
		and other.along == car.along
		and other.s > car.s
	)


## Whether `other` comes the other way down `car`'s road, out over the centre
## line round a parked vehicle, ahead of it: `car` stops short and lets it by.
static func _coming_over(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		other.over_centre
		and not car.turning
		and not other.turning
		and other.edge == car.edge
		and other.along != car.along
		and car.length_m - other.s > car.s
	)


## Whether `other`, off another edge or another lane of `car`'s own, is turning
## into the lane `car` is about to join — a merge `car` waits at the mouth for.
## A car ahead in `car`'s own lane is followed, not waited for; two lanes of one
## road into a road with one are a merge like any other (`Q300`).
static func _merging(car: TrafficSystem.Car, other: TrafficSystem.Car) -> bool:
	return (
		not car.turning
		and car.next_edge >= 0
		and other.turning
		and other.next_edge == car.next_edge
		and other.next_along == car.next_along
		and TrafficShared.same_lane(car.next_lane, other.next_lane)
		and not (
			other.edge == car.edge
			and other.along == car.along
			and TrafficShared.same_lane(car.lane, other.lane)
		)
	)


static func _gap_to(
	system: TrafficSystem,
	origin: Vector3,
	forward: Vector3,
	car: TrafficSystem.Car,
	at: Vector3,
	half_length: float,
	half_width: float
) -> float:
	if absf(at.y - origin.y) > TrafficSystem.LEVEL_APART_M:
		return INF
	var dx: float = at.x - origin.x
	var dz: float = at.z - origin.z
	var ahead: float = dx * forward.x + dz * forward.z
	if ahead <= 0.0 or ahead > system.profile.look_m:
		return INF
	var across: float = absf(dx * forward.z - dz * forward.x)
	if across > car.half_width + half_width:
		return INF
	return ahead - car.half_length - half_length
