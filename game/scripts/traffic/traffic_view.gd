class_name TrafficView
extends RefCounted
## What the camera sees of the fleet each tick (`Q214`, `Q219`): whether a car or
## a spawn is in view, the fade it is placed and retired by, and which cars keep
## their last answer where nobody is looking.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.


## The camera this tick, or none (`Q214`).
static func _read_view(system: TrafficSystem) -> void:
	var camera: Camera3D = (
		system.get_viewport().get_camera_3d() if system.is_inside_tree() else null
	)
	system._viewing = camera != null
	if system._viewing:
		system._planes = camera.get_frustum()
		system._eye = camera.global_position
		system._far_m = camera.far


## Whether a body `radius_m` round `foot` can be seen (`Q214`): in the camera's
## frustum, its roof in sight past everything the ETL ships — a building, the
## road over a crest or a deck. A car or a parked vehicle between hides nothing:
## either may be gone a moment later, the car driving on, the parked one at its
## hour. Never with no camera.
static func seen(system: TrafficSystem, foot: Vector3, radius_m: float) -> bool:
	var roof: Vector3 = foot + Vector3.UP * system.profile.sight_height_m
	return _in_frustum(system, roof, radius_m) and not _behind_city(system, roof)


## Whether a sphere `radius_m` round `point` reaches into the camera's frustum.
## False with no camera.
static func _in_frustum(system: TrafficSystem, point: Vector3, radius_m: float) -> bool:
	if not system._viewing:
		return false
	# Godot's frustum planes face out: over any one by more than the radius is out.
	for plane: Plane in system._planes:
		if plane.distance_to(point) > radius_m:
			return false
	return true


## Whether the sight line from the camera to `target` meets the city first.
static func _behind_city(system: TrafficSystem, target: Vector3) -> bool:
	if not system.is_inside_tree():
		return false
	var space: PhysicsDirectSpaceState3D = system.get_world_3d().direct_space_state
	var passed: Array[RID] = []
	system._sight.from = system._eye
	system._sight.to = target
	for _hit: int in TrafficSystem.SIGHT_HITS:
		system._sight.exclude = passed
		var hit: Dictionary = space.intersect_ray(system._sight)
		if hit.is_empty():
			return false
		var body := hit["collider"] as Node
		if body != null and String(body.name).ends_with(TrafficSystem.CITY_COLLIDER_SUFFIX):
			return true
		passed.append(hit["rid"])
	return false


## How whole a car placed at `at` starts (`Q214`): 1 out of view, 0 in view
## past `spawn_seen_min_m` from the camera, where it fades in; -1 in view nearer,
## where it is not placed. Past the bar no ray is cast: a car fading in behind a
## building fades in unseen.
static func placed_fade(system: TrafficSystem, at: Vector3) -> float:
	var roof: Vector3 = at + Vector3.UP * system.profile.sight_height_m
	if not _in_frustum(system, roof, system._reach_m):
		return 1.0
	if at.distance_to(system._eye) >= system.profile.spawn_seen_min_m:
		return 0.0
	return 1.0 if _behind_city(system, roof) else -1.0


## Step `car`'s fade, and say whether it is to be retired this tick (`Q214`).
## Inside `retire_m` it stays. Past it, out of view, it goes after
## `retire_unseen_s`; in view it stays — a car the taxi chases is not taken from
## in front of it — until it is within `retire_far_margin_m` of the camera's
## `far`, where it fades out and then goes. With no camera it goes at
## `retire_m` at once, as the seeded drives were measured.
static func _step_view(
	system: TrafficSystem, car: TrafficSystem.Car, here: Vector3, delta: float
) -> bool:
	var profile: TrafficProfile = system.profile
	if car.leaving:
		car.fade -= delta / profile.fade_out_s
		return car.fade <= 0.0
	if car.fade < 1.0:
		car.fade = minf(car.fade + delta / profile.fade_in_s, 1.0)
	if RoadGraph.plan_distance_sq(car.pose.origin, here) <= profile.retire_m * profile.retire_m:
		car.unseen_s = 0.0
		return false
	if not system._viewing:
		return true
	# Near the far plane in the frustum it fades out, hidden or not: no ray.
	var near_far: bool = (
		car.pose.origin.distance_to(system._eye) > system._far_m - profile.retire_far_margin_m
	)
	if (
		near_far
		and _in_frustum(
			system, car.pose.origin + Vector3.UP * system.profile.sight_height_m, car.half_length
		)
	):
		car.leaving = true
		return false
	if not seen(system, car.pose.origin, car.half_length):
		car.unseen_s += delta
		return car.unseen_s >= profile.retire_unseen_s
	car.unseen_s = 0.0
	return false


## The fade's bits for a car `fade` whole (`Q214`): 0 whole.
static func fade_bits(fade: float) -> int:
	return (
		TrafficSystem.FADE_BIT * roundi((1.0 - clampf(fade, 0.0, 1.0)) * TrafficSystem.FADE_STEPS)
	)


## Whether `car` drives this tick on the speed its rules last gave it (`Q219`):
## past `thin_beyond_m` from the camera and out of its frustum, on every tick
## but each `thin_every`th — its own, by its id, so the fleet's readings are
## spread. Never with no camera, as nothing is in view then (`Q214`): the seeded
## drives read every rule every tick. Never a car just placed or knocked, whose
## rules have not been read.
static func _keeps_answer(system: TrafficSystem, car: TrafficSystem.Car) -> bool:
	var profile: TrafficProfile = system.profile
	if not system._viewing or not car.answered or (system._tick + car.id) % profile.thin_every == 0:
		return false
	var bar_sq: float = profile.thin_beyond_m * profile.thin_beyond_m
	if RoadGraph.plan_distance_sq(car.pose.origin, system._eye) <= bar_sq:
		return false
	return not _in_frustum(
		system, car.pose.origin + Vector3.UP * system.profile.sight_height_m, car.half_length
	)
