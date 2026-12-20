class_name Autopilot
extends Node
## The taxi driven round a named route by itself (`Q328`), so a frame log on a
## handset or a lap in `check.sh` is the same drive every time and needs no
## thumbs.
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
## No legal route joins the Convention Centre's line and Times Square either
## way (1,501 m on the player's), so a lap on the legal profile alone has no
## second stop.
##
## ⚠️ **It reads no signal and gives way to nothing.** It sees the parked
## vehicles, which stand in the nearside lane it drives — the route moves a
## lane out past each — and the car, bus or tram straight ahead, which it slows
## for and waits behind (`FareSystem.obstacles_near`, what the near miss reads).
## A car that stops making ground backs up once, and is then put back on the
## road as RESET CAR puts it, and counted. This is a test driver, never the
## traffic's.

const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const ParkedLayer = preload("res://scripts/city/parked_layer.gd")

const ARG: String = "--autopilot="
## The one route: `AutopilotProfile.lap`, round and round.
const LAP: String = "lap"
const INPUT: NodePath = ^"/root/InputRouter"
const GRAVITY_MPS2: float = 9.81
const KPH: float = 3.6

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
	if route_name != LAP:
		_give_up("%s%s is not a route; '%s' is the one there is" % [ARG, route_name, LAP])
		return
	_graph = RoadGraph.shared()
	_router = RoadRouter.new(_graph, RoadRouter.Profile.legal())
	_player_router = RoadRouter.new(_graph, RoadRouter.Profile.player())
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
	if _path.is_empty() and not _plan(here, forward):
		_input.call(&"drive_by_script", 0.0, 0.0, 0.0)
		return
	_track(here)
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
	while _unrouted < _stop_edges.size():
		var route: RoadRouter.Route = _router.route(
			hit.edge_id, hit.t, _stop_edges[_next_stop], _stop_ts[_next_stop], facing
		)
		if not route.found:
			route = _player_router.route(
				hit.edge_id, hit.t, _stop_edges[_next_stop], _stop_ts[_next_stop], facing
			)
			unlawful_plans += 1 if route.found else 0
		if route.found and not route.edges.is_empty():
			_path.clear()
			_lay(route, hit.t, _stop_ts[_next_stop])
			if _path.size() >= 2:
				_unrouted = 0
				_set_speeds()
				return true
		# No way there from here, or already on it: on to the stop after.
		_unrouted += 1
		_next_stop = (_next_stop + 1) % _stop_edges.size()
	_give_up("no stop of the lap can be reached from edge %d" % hit.edge_id)
	return false


## The route as points in the nearside lane, `sample_m` apart, a lane further
## out past each parked vehicle and easing over `pass_lead_m` either side.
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
	for index: int in count:
		var point: Vector3 = _graph.lane_at(edges[index], along_m[index], ways[index] == 1)
		_path.append(point)
		var blocked: bool = _is_waited_out(point)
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
	_limit_mps[count - 1] = minf(_limit_mps[count - 1], _profile.arrive_kph / KPH)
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
