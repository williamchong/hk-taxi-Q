class_name Autopilot
extends Node
## The taxi driven by itself (`Q328`): round a lap (`LAP`), so a frame log on
## a handset or a lap in `check.sh` is the same drive every time and needs no
## thumbs, or from customer to destination (`FARES`), as the fare loop deals
## them.
##
## **Inert unless asked.** `DriveLevel` builds one only under `--autopilot=`,
## in any build: the phone's is the one a lap is wanted on.
##
## It drives as a player does, through `InputRouter` (`drive_by_script`), so the
## car, its tyres and every reader of the action set are the shipped ones. The
## route is `RoadRouter`'s, laid down in the nearside lane (`RoadGraph.lane_at`)
## and planned afresh from wherever the car is: at each stop, when the car is
## off it, and after a reset.
##
## ⚠️ **Legal where the law reaches, the player's network where it does not.**
## With two regions no legal route joined the Convention Centre's line and
## Times Square either way (1,501 m on the player's), so a lap on the legal
## profile alone had no second stop.
##
## ⚠️ **It reads no signal and gives way to nothing.** It sees the parked
## vehicles, which stand in the nearside lane it drives, and the posts that
## stand in it (`PropBatch.POSTS_GROUP`) — the route moves a lane out past
## each — and the car, bus or tram straight ahead, which it slows for and waits
## behind (`FareSystem.obstacles_near`, what the near miss reads).
## A car that stops making ground backs up once, and is then put back on the
## road as RESET CAR puts it, and counted. This is a test driver, never the
## traffic's.

const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const ParkedLayer = preload("res://scripts/city/parked_layer.gd")
const ParkedRoster = preload("res://scripts/city/parked_roster.gd")
const PropBatch = preload("res://scripts/city/prop_batch.gd")

const ARG: String = "--autopilot="
## One route: `AutopilotProfile.lap`, round and round.
const LAP: String = "lap"
## The other route: whoever is waiting nearest, then where they are going,
## stopping for each as a player must, for as long as the run lasts.
const FARES: String = "fares"
const INPUT: NodePath = ^"/root/InputRouter"
const GRAVITY_MPS2: float = 9.81
const KPH: float = 3.6
## The side of a plan cell the posts are kept by, in metres.
const POST_CELL_M: float = 4.0

## Set by `DriveLevel` before this enters the tree: the level, and the route
## `--autopilot=` named.
var level: DriveLevel = null
var route_name: String = ""

## Laps finished, stops reached, resets taken and metres covered, for the
## report and for `verify_autopilot`.
var laps: int = 0
var stops_reached: int = 0
var recoveries: int = 0
var driven_m: float = 0.0
## Metres of route passed: ground made toward a stop, where `driven_m` is
## ground covered at all.
var route_m: float = 0.0

var _profile: AutopilotProfile = null
var _input: Node = null
var _graph: RoadGraph = null
## The legal network, and the player's for a stop the law cannot reach.
var _router: RoadRouter = null
var _player_router: RoadRouter = null
## Routes planned on the player's network: stretches that may run against a
## one-way.
var unlawful_plans: int = 0
## The lap's stops, an edge and a place along it each.
var _stop_edges: PackedInt32Array = PackedInt32Array()
var _stop_ts: PackedFloat32Array = PackedFloat32Array()
var _next_stop: int = 0
## On `FARES`: the stop made for, whether the car is stood at it, for how long,
## and the pickups no route reached or no hail answered.
var _on_fares: bool = false
var _goal: Fare.Stop = null
var _holding: bool = false
var _held_s: float = 0.0
var _refused: Array[Fare.Stop] = []
## Times the car has stuck on the way to `_goal`: at `stuck_tries` a customer
## is left for another, since the same route would be planned again.
var _stuck_tries: int = 0
## The route to the next stop and the speed each point of it is passed at.
var _path: PackedVector3Array = PackedVector3Array()
var _limit_mps: PackedFloat32Array = PackedFloat32Array()
## The point of `_path` the car is at.
var _at: int = 0
var _was_at: Vector3 = Vector3.ZERO
var _stuck_from: Vector3 = Vector3.ZERO
var _stuck_for_s: float = 0.0
## The speed the vehicle ahead allows, read every `follow_every_s`, and how long
## the car has stood behind one.
var _lead_mps: float = INF
## Where that vehicle is, and the ones waited out since the last stop: each
## is passed a lane out like a parked one, and no longer waited behind.
var _lead_at: Vector3 = Vector3.ZERO
var _waited_out: PackedVector3Array = PackedVector3Array()
var _follow_in_s: float = 0.0
## Every post's place by plan cell, and how many bodies they were read off:
## read again when that number changes.
var _posts: Dictionary[Vector2i, PackedVector3Array] = {}
var _post_bodies: int = -1
## Seconds until the car may be planned for again for being off its route: a
## car that stays off it is not planned for on every tick.
var _replan_in_s: float = 0.0
var _waited_s: float = 0.0
## Seconds of backing up left, and whether the last stop was already backed
## away from: the next is a reset.
var _backing_s: float = 0.0
var _backed: bool = false
var _lap_s: float = 0.0
## Stops in a row no route was found to: a lap of them and the drive is given up.
var _unrouted: int = 0
var _driving: bool = false


## What `--autopilot=` asks for, lower case, or "" where it is absent.
static func asked() -> String:
	return Cmdline.value(ARG).to_lower()


func _ready() -> void:
	_profile = load(AutopilotProfile.PATH) as AutopilotProfile
	_input = get_node_or_null(INPUT)
	if _profile == null or not _profile.usable():
		_give_up("%s is missing or refused; nothing is driven" % AutopilotProfile.PATH)
		return
	if level == null or level.vehicle == null or _input == null:
		_give_up("no level, car or InputRouter; nothing is driven")
		return
	_on_fares = route_name == FARES
	if route_name != LAP and not _on_fares:
		_give_up("%s%s is not a route; %s and %s are" % [ARG, route_name, LAP, FARES])
		return
	_graph = RoadGraph.shared()
	_router = RoadRouter.new(_graph, RoadRouter.Profile.legal())
	_player_router = RoadRouter.new(_graph, RoadRouter.Profile.player())
	if _on_fares:
		if not is_instance_valid(level.fares) or not level.fares.usable():
			_give_up("no fare loop to drive for; --fares=off leaves none")
			return
		level.fares.delivered.connect(_on_fare_ended.bind("delivered"))
		level.fares.bailed.connect(_on_fare_ended.bind("bailed"))
		print("autopilot: fares")
		return
	_read_stops()
	if _stop_edges.size() < 2:
		_give_up("fewer than two of the lap's stops are in the resident regions")
		return
	# Each stop's search now, at the boot, and not as a long frame mid-lap.
	for index: int in _stop_edges.size():
		_router.prepare(_stop_edges[index], _stop_ts[index])
		_player_router.prepare(_stop_edges[index], _stop_ts[index])
	print("autopilot: a lap of %d stops" % _stop_edges.size())


func _give_up(why: String) -> void:
	push_error("autopilot: " + why)
	_let_go()
	set_physics_process(false)


func _let_go() -> void:
	if _driving and _input != null:
		_input.call(&"release_script")
	_driving = false


func _exit_tree() -> void:
	_let_go()


## The lap's stops off each region's fare nodes, those of a resident region.
func _read_stops() -> void:
	var resident: PackedStringArray = _graph.resident_regions()
	for stop: String in _profile.lap:
		var parts: PackedStringArray = stop.split("/")
		if parts.size() != 2 or not resident.has(parts[0]):
			continue
		var fares: Dictionary = GeneratedFares.load_fares(GeneratedFares.path(parts[0]))
		var node: Dictionary = GeneratedFares.node_by_id(fares, parts[1])
		var edge: int = _graph.edge_id_in(parts[0], int(node.get("nearest_edge", -1)))
		if node.is_empty() or edge < 0:
			push_warning("autopilot: no stop %s on the road graph" % stop)
			continue
		_stop_edges.append(edge)
		_stop_ts.append(float(node.get("edge_t", 0.0)))


func _physics_process(delta: float) -> void:
	var car: VehicleController = level.vehicle
	if car.parked:
		_let_go()
		_path.clear()
		_backing_s = 0.0
		return
	var here: Vector3 = car.global_position
	var forward: Vector3 = _flat(-car.global_transform.basis.z)
	if not _driving:
		_driving = true
		_was_at = here
		_stuck_from = here
	driven_m += RoadGraph.plan_distance(_was_at, here)
	_was_at = here
	_lap_s += delta
	_replan_in_s -= delta
	if _on_fares and not _aim_at_fare(car, here, delta):
		return
	if _path.is_empty() and not _plan(here, forward):
		_input.call(&"drive_by_script", 0.0, 0.0, 0.0)
		return
	_track(here)
	if _reached() and _on_fares:
		stops_reached += 1
		_waited_out.clear()
		_holding = true
		_path.clear()
		return
	if _reached():
		_arrive()
		_plan(here, forward)
	elif _replan_in_s <= 0.0 and RoadGraph.plan_distance(here, _path[_at]) > _profile.replan_off_m:
		_replan_in_s = _profile.replan_every_s
		_plan(here, forward)
	if _backing_s > 0.0:
		_backing_s -= delta
		_input.call(&"drive_by_script", 0.0, 0.0, 1.0)
		if _backing_s <= 0.0:
			_path.clear()
		return
	_follow_in_s -= delta
	if _follow_in_s <= 0.0:
		_follow_in_s = _profile.follow_every_s
		_lead_mps = _lead_speed(here, forward)
	if _stuck(here, delta):
		_path.clear()
		_stuck_tries += 1
		if _leaves_customer():
			_refused.append(_goal)
		if not _backed:
			_backed = true
			_backing_s = _profile.back_up_s
			return
		_backed = false
		recoveries += 1
		level.recover()
		return
	if _path.is_empty():
		return
	_steer(car, here, forward)


## Steer at the point ahead and hold the speed the route allows here.
func _steer(car: VehicleController, here: Vector3, forward: Vector3) -> void:
	# Signed: the brake is also reverse, and a car rolling back read as a fast
	# one would be braked into rolling back faster.
	var speed_mps: float = car.forward_speed_kph() / KPH
	var ahead_m: float = clampf(
		absf(speed_mps) * _profile.lookahead_s, _profile.lookahead_min_m, _profile.lookahead_max_m
	)
	var aim: int = mini(_at + ceili(ahead_m / _profile.sample_m), _path.size() - 1)
	var to: Vector3 = _flat(_path[aim] - here)
	# To the right positive, as `InputRouter.steer` is: the car's right is +X.
	var right: Vector3 = forward.cross(Vector3.UP)
	var bearing: float = atan2(to.dot(right), to.dot(forward))
	var wanted_mps: float = minf(_limit_mps[_at], _lead_mps)
	if absf(bearing) > deg_to_rad(_profile.sharp_deg):
		wanted_mps = minf(wanted_mps, _profile.min_kph / KPH)
	var short_mps: float = wanted_mps - speed_mps
	(
		_input
		. call(
			&"drive_by_script",
			clampf(bearing * _profile.steer_gain, -1.0, 1.0),
			clampf(short_mps * _profile.throttle_gain, 0.0, 1.0),
			clampf(-short_mps * _profile.brake_gain, 0.0, 1.0) if speed_mps > 0.0 else 0.0,
		)
	)


## The car's place on the route: the nearest point from where it was, forward.
func _track(here: Vector3) -> void:
	var last: int = mini(_at + ceili(_profile.track_m / _profile.sample_m), _path.size() - 1)
	var best: float = INF
	var from: int = _at
	for index: int in range(from, last + 1):
		var apart: float = RoadGraph.plan_distance_sq(here, _path[index])
		if apart < best:
			best = apart
			_at = index
	route_m += float(_at - from) * _profile.sample_m


func _reached() -> bool:
	return float(_path.size() - 1 - _at) * _profile.sample_m <= _profile.arrive_m


func _arrive() -> void:
	stops_reached += 1
	_waited_out.clear()
	var home: bool = _next_stop == 0
	_next_stop = (_next_stop + 1) % _stop_edges.size()
	# Stop 0 is where a lap ends; reached first of all, it is where one begins.
	if not home:
		return
	if stops_reached < 2:
		_lap_s = 0.0
		return
	laps += 1
	print(
		(
			"autopilot: lap %d in %.1f s, %.0f m, %d resets and %d unlawful plans so far"
			% [laps, _lap_s, driven_m, recoveries, unlawful_plans]
		)
	)
	_lap_s = 0.0


## On `FARES`: choose the stop to make for, and stand where there is none, the
## passenger is boarding or the car is at it. False where the car stands.
func _aim_at_fare(car: VehicleController, here: Vector3, delta: float) -> bool:
	var fares: FareSystem = level.fares
	var want: Fare.Stop = _fare_goal(fares, here)
	if want != _goal:
		_goal = want
		_stuck_tries = 0
		_holding = false
		_held_s = 0.0
		_path.clear()
	if _goal != null and not _holding:
		_holding = RoadGraph.plan_distance(here, _goal.point) <= _profile.arrive_m
	if _goal != null and not _holding and fares.state != FareSystem.State.BOARDING:
		return true
	# The brake is also reverse: off it once the car is still.
	var rolling: bool = car.forward_speed_kph() > 0.0
	_input.call(&"drive_by_script", 0.0, 0.0, 1.0 if rolling else 0.0)
	_stuck_from = here
	_stuck_for_s = 0.0
	_held_s += delta
	# No customer left that was not given up: the car is wedged where every
	# route out sticks. Back on the road, and all of them are asked again.
	if _goal == null and not _refused.is_empty() and _held_s > _profile.stuck_s:
		_refused.clear()
		_held_s = 0.0
		recoveries += 1
		level.recover()
	if not _holding:
		return false
	# Stood at a pickup that never hails: it is not one, on to another.
	if fares.state == FareSystem.State.IDLE and _held_s > _profile.stuck_s:
		_refused.append(_goal)
	return false


## Whether the customer made for is given up: the car has stuck `stuck_tries`
## times on the way. A passenger's destination is not given up for that.
func _leaves_customer() -> bool:
	return (
		_on_fares
		and _goal != null
		and _stuck_tries >= _profile.stuck_tries
		and level.fares.state == FareSystem.State.IDLE
		and not _refused.has(_goal)
	)


## The destination while carrying, the stop already made for while boarding,
## and else the nearest customer the loop would take and a route has reached.
func _fare_goal(fares: FareSystem, here: Vector3) -> Fare.Stop:
	if fares.state == FareSystem.State.CARRYING:
		return null if _refused.has(fares.fare.destination) else fares.fare.destination
	if fares.state == FareSystem.State.BOARDING:
		return _goal
	var waiting: Array[Fare.Stop] = fares.pickups()
	# The loop's own scan, as of its last sample: never a second one a tick.
	var withheld: PackedInt32Array = fares.withheld
	var nearest: Fare.Stop = null
	var nearest_m: float = INF
	for index: int in waiting.size():
		var stop: Fare.Stop = waiting[index]
		if stop.edge < 0 or withheld.has(index) or _refused.has(stop):
			continue
		var far_m: float = RoadGraph.plan_distance(here, stop.point)
		if far_m < nearest_m:
			nearest_m = far_m
			nearest = stop
	return nearest


func _on_fare_ended(fare: Fare, how: String) -> void:
	_refused.clear()
	print(
		(
			"autopilot: fare %s after %.1f s, %.0f m, HK$%.1f banked, %d resets so far"
			% [how, _lap_s, driven_m, fare.banked_hkd, recoveries]
		)
	)
	_lap_s = 0.0


## Whether the car has stopped making ground.
func _stuck(here: Vector3, delta: float) -> bool:
	if RoadGraph.plan_distance(here, _stuck_from) > _profile.stuck_move_m:
		_stuck_from = here
		_stuck_for_s = 0.0
		_waited_s = 0.0
		_backed = false
		return false
	# Standing behind a vehicle is a wait, not a jam, until it has gone on long
	# enough to be one.
	if _lead_mps < _profile.min_kph / KPH and _waited_s < _profile.wait_max_s:
		_waited_s += delta
		return false
	_stuck_for_s += delta
	if _stuck_for_s < _profile.stuck_s:
		return false
	_stuck_for_s = 0.0
	if _waited_s > 0.0:
		_waited_out.append(_lead_at)
	_waited_s = 0.0
	return true


## The fastest the moving vehicle straight ahead allows: its own speed this
## way, and what can still be braked off in the room behind it. INF with the
## road ahead clear. Parked vehicles are the route's to pass, not waited for.
func _lead_speed(here: Vector3, forward: Vector3) -> float:
	var right: Vector3 = forward.cross(Vector3.UP)
	var allowed: float = INF
	var near: Array[Dictionary] = FareSystem.obstacles_near(
		get_tree(), here, _profile.follow_look_m, 0.0
	)
	for obstacle: Dictionary in near:
		if not obstacle.has("velocity"):
			continue
		var at: Vector3 = (obstacle["transform"] as Transform3D).origin
		if _is_waited_out(at):
			continue
		var away: Vector3 = at - here
		var ahead_m: float = away.dot(forward)
		if ahead_m <= 0.0 or absf(away.dot(right)) > _profile.follow_half_m:
			continue
		var room_m: float = maxf(ahead_m - _profile.follow_gap_m, 0.0)
		var its_mps: float = maxf((obstacle["velocity"] as Vector3).dot(forward), 0.0)
		var its_cap: float = its_mps + sqrt(2.0 * _profile.brake_g * GRAVITY_MPS2 * room_m)
		if its_cap < allowed:
			allowed = its_cap
			_lead_at = at
	return allowed


func _is_waited_out(at: Vector3) -> bool:
	for point: Vector3 in _waited_out:
		if RoadGraph.plan_distance(point, at) <= _profile.parked_clear_m:
			return true
	return false


## The route from where the car is to the next stop, and its speeds. False
## where the car is on no road, or no stop of the lap can be reached.
func _plan(here: Vector3, forward: Vector3) -> bool:
	_path.clear()
	_at = 0
	var hit: RoadGraph.Hit = _graph.nearest_edge(here, forward)
	if not hit.hit():
		return false
	var facing: RoadRouter.Facing = (
		RoadRouter.Facing.ALONG if hit.along else RoadRouter.Facing.AGAINST
	)
	if _on_fares:
		if _plan_to(hit, facing, _goal.edge, _goal.t):
			return true
		# No way there from here, a destination's included: the car stands,
		# and with nothing else to make for is put back on the road.
		_refused.append(_goal)
		return false
	while _unrouted < _stop_edges.size():
		if _plan_to(hit, facing, _stop_edges[_next_stop], _stop_ts[_next_stop]):
			_unrouted = 0
			return true
		# No way there from here, or already on it: on to the stop after.
		_unrouted += 1
		_next_stop = (_next_stop + 1) % _stop_edges.size()
	_give_up("no stop of the lap can be reached from edge %d" % hit.edge_id)
	return false


## The route to one place, legal where there is one and the player's where
## there is not. False with no way there, or the car already on it.
func _plan_to(hit: RoadGraph.Hit, facing: RoadRouter.Facing, edge: int, t: float) -> bool:
	var route: RoadRouter.Route = _router.route(hit.edge_id, hit.t, edge, t, facing)
	if not route.found:
		route = _player_router.route(hit.edge_id, hit.t, edge, t, facing)
		unlawful_plans += 1 if route.found else 0
	if not route.found or route.edges.is_empty():
		return false
	_path.clear()
	_lay(route, hit.t, t)
	if _path.size() < 2:
		return false
	_set_speeds()
	return true


## The route as points in the nearside lane, `sample_m` apart, a lane further
## out past each parked vehicle and each post in the lane, easing over
## `pass_lead_m` either side.
func _lay(route: RoadRouter.Route, from_t: float, to_t: float) -> void:
	var edges := PackedInt32Array()
	var along_m := PackedFloat32Array()
	var ways := PackedByteArray()
	var last: int = route.edges.size() - 1
	for index: int in route.edges.size():
		var edge: int = route.edges[index]
		var along: bool = route.forward[index] == 1
		var length_m: float = _graph.plan_length_of(edge)
		var from_m: float = from_t * length_m if index == 0 else (0.0 if along else length_m)
		var to_m: float = to_t * length_m if index == last else (length_m if along else 0.0)
		var way: float = 1.0 if along else -1.0
		var span_m: float = (to_m - from_m) * way
		var steps: int = floori(span_m / _profile.sample_m) if span_m > 0.0 else -1
		for step: int in steps + 1:
			edges.append(edge)
			along_m.append(from_m + way * float(step) * _profile.sample_m)
			ways.append(1 if along else 0)
	var count: int = edges.size()
	var lanes := PackedFloat32Array()
	lanes.resize(count)
	var layers: Array[Node] = get_tree().get_nodes_in_group(ParkedLayer.GROUP)
	_read_posts()
	for index: int in count:
		var point: Vector3 = _graph.lane_at(edges[index], along_m[index], ways[index] == 1)
		_path.append(point)
		var blocked: bool = _is_waited_out(point) or _is_post_near(point)
		for layer: Node in layers:
			if blocked:
				break
			blocked = not (layer as ParkedLayer).near(point, _profile.parked_clear_m).is_empty()
		lanes[index] = 1.0 if blocked else 0.0
	var ease: float = _profile.sample_m / _profile.pass_lead_m
	for index: int in range(1, count):
		lanes[index] = maxf(lanes[index], lanes[index - 1] - ease)
	for index: int in range(count - 2, -1, -1):
		lanes[index] = maxf(lanes[index], lanes[index + 1] - ease)
	for index: int in count:
		if lanes[index] > 0.0:
			_path[index] = _graph.lane_at(
				edges[index], along_m[index], ways[index] == 1, lanes[index]
			)


## Every post stood, by plan cell: lamp columns, sign poles, signal posts and
## trunks, whichever layer stood them, one knocked down since included.
func _read_posts() -> void:
	var bodies: Array[Node] = get_tree().get_nodes_in_group(PropBatch.POSTS_GROUP)
	if bodies.size() == _post_bodies:
		return
	_post_bodies = bodies.size()
	_posts.clear()
	for body: Node in bodies:
		for child: Node in body.get_children():
			var shape := child as CollisionShape3D
			if shape == null:
				continue
			var at: Vector3 = shape.global_position
			var cell: Vector2i = ParkedRoster.cell_of(at, POST_CELL_M)
			var held: PackedVector3Array = _posts.get(cell, PackedVector3Array())
			held.append(at)
			_posts[cell] = held


## Whether a post stands within `post_clear_m` of a point of the route, in plan.
func _is_post_near(point: Vector3) -> bool:
	var home: Vector2i = ParkedRoster.cell_of(point, POST_CELL_M)
	var reach: int = ceili(_profile.post_clear_m / POST_CELL_M)
	for dx: int in range(-reach, reach + 1):
		for dz: int in range(-reach, reach + 1):
			var held: PackedVector3Array = _posts.get(
				Vector2i(home.x + dx, home.y + dz), PackedVector3Array()
			)
			for at: Vector3 in held:
				if RoadGraph.plan_distance(at, point) <= _profile.post_clear_m:
					return true
	return false


## The speed each point is passed at: what its bend allows sideways, lowered so
## that every slower point ahead can be braked for.
func _set_speeds() -> void:
	var count: int = _path.size()
	var top_mps: float = _profile.top_kph / KPH
	var floor_mps: float = _profile.min_kph / KPH
	_limit_mps.resize(count)
	for index: int in count:
		var before: Vector3 = _path[maxi(index - _profile.curve_span, 0)]
		var after: Vector3 = _path[mini(index + _profile.curve_span, count - 1)]
		var bend: float = _curvature(before, _path[index], after)
		var allowed: float = (
			sqrt(_profile.lateral_g * GRAVITY_MPS2 / bend) if bend > 0.0 else top_mps
		)
		_limit_mps[index] = clampf(allowed, floor_mps, top_mps)
	# A lap's stop is passed; a fare's is stopped at.
	var arrive_kph: float = _profile.min_kph if _on_fares else _profile.arrive_kph
	_limit_mps[count - 1] = minf(_limit_mps[count - 1], arrive_kph / KPH)
	var slowing: float = 2.0 * _profile.brake_g * GRAVITY_MPS2 * _profile.sample_m
	for index: int in range(count - 2, -1, -1):
		var next: float = _limit_mps[index + 1]
		_limit_mps[index] = minf(_limit_mps[index], sqrt(next * next + slowing))


## One over the radius of the circle through three points, in plan.
static func _curvature(a: Vector3, b: Vector3, c: Vector3) -> float:
	var ab := Vector2(b.x - a.x, b.z - a.z)
	var bc := Vector2(c.x - b.x, c.z - b.z)
	var ac := Vector2(c.x - a.x, c.z - a.z)
	var sides: float = ab.length() * bc.length() * ac.length()
	return 2.0 * absf(ab.cross(bc)) / sides if sides > 0.0 else 0.0


static func _flat(vector: Vector3) -> Vector3:
	var flat := Vector3(vector.x, 0.0, vector.z)
	return flat.normalized() if flat.length_squared() > 0.0 else Vector3.FORWARD
