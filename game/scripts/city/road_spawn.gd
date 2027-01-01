class_name RoadSpawn
extends RefCounted
## Where a car starts on the real city, resolved from published data (`P2-3`).
##
## One definition, used twice: `drive_level.gd` places the car with it and
## `tools/verify_spawn.gd` asserts the result headless. That is the whole reason
## it is a static resolver rather than logic inside the harness — a check that
## reimplemented the placement would be checking itself.
##
## ⚠️ **This exists to stop trusting a hand-written `Transform3D` literal, and
## that demotion is the feature.** `city_drive.tscn` still carries one, now only
## as a fallback for a clone with no generated assets. It came with a warning in
## `docs/ARCHITECTURE.md` about how to not transpose it: `Transform3D`'s 12-float
## constructor fills `Basis` *rows*, while "forward" is `-basis.z`, which is a
## *column*. Writing the literal as columns transposes the basis, and a transpose
## is not a 180° flip — it mirrors the heading about world −Z, which is 172°
## wrong on Expo Drive, 180° on a due east-west street and **0°, a silent no-op,
## on a north-south one**. So the error is invisible on exactly the streets an
## eyeball check would trust. `basis_facing` takes a direction, so there is
## nothing left to transpose. This docstring is the home of that argument;
## `verify_spawn.gd` and `city_drive.tscn` point here rather than restating it.
##
## ⚠️ **It says what the start line is standing in; it does not move the car.**
## Some drivable level-0 edges keep less than one lane clear (`Q19`), and the
## bundle publishes the gap, so `Pose.blocked` can answer whether a car fits
## where this is about to set one down (`Q52`). It answers and places anyway: relocating
## would put the player somewhere no document published, and refusing would drop
## `drive_level.gd` onto the authored literal above — on the same street, in
## the same wall, with the road name and the lane centre now blank. That is the
## outcome `Q51` argued against when it kept passability out of `nearest_edge`.
## What refuses is `tools/verify_spawn.gd`, so a bundle whose start line stands
## in a wall fails a check rather than reaching a driver.
##
## Nothing here knows anything about Hong Kong. The fare node id is an argument,
## the geometry comes from `RoadGraph`, and the height comes from the vehicle's
## own profile (CLAUDE.md hard rule 3).

const GeneratedFares = preload("res://scripts/city/generated_fares.gd")

## The fare node the slice starts at, unless a scene says otherwise.
##
## `f_004` is "Expo Drive eastbound underneath HKCEC Phase II" — a real taxi
## stand in the Transport Department's data, so the car begins where a Hong Kong
## taxi would actually be waiting. A published fact rather than taste, which is
## why the spawn is derived at all.
const DEFAULT_FARE_ID: String = "f_004"

## How far short of the stand the car starts, back along the road it faces.
##
## ⚠️ **Outside the hail reach, and not by much** (the user's call): set down on
## the stand, the first fare boarded before the player touched anything; the
## game starts when the player pulls forward into it. 20 m against `fares.tres`'s
## 12 m `hail_radius_m` is eight metres of driving, and `verify_spawn` holds the
## start behind the stand and out of its reach.
const DEFAULT_SETBACK_M: float = 20.0

## Air under the tyres at the moment of placement.
##
## The car is dropped, not set down: it starts this far clear of the road and
## settles onto its suspension over the next few ticks. Added to the vehicle's
## own wheel-ray length rather than baked into a single number, so a change to
## `wheel_radius_m` or `suspension_rest_length_m` moves the spawn with it instead
## of burying the car or hanging it in the air.
const DROP_CLEARANCE_M: float = 0.30

## How closely the road behind the stand must run the stand's way for the
## setback to be taken: within about 45°.
const SETBACK_MIN_DOT: float = 0.7

## How far the start must stand from every centreline, its own edge's included:
## that is where opposed carriageway ribbons overlap and a suspension ray hunts
## between two coplanar triangles.
const MIN_LANE_OFFSET_M: float = 0.5


## A resolved start line, or an unresolved one carrying why.
class Pose:
	extends RefCounted

	## Where the car goes. Identity unless the query resolved.
	var transform: Transform3D = Transform3D.IDENTITY
	## Edge the query landed on, or -1 for a miss.
	var edge_id: int = -1
	## Closest point on that edge's centreline, at road height. Carried so a
	## consumer measuring the lane offset does not have to re-query for it, and
	## so it is guaranteed to belong to `edge_id` when it does.
	var point: Vector3 = Vector3.ZERO
	## Where the stand itself resolved, and on which edge — the start line is
	## `setback_m` behind it. The same as `point` / `edge_id` with no setback.
	var stand: Vector3 = Vector3.ZERO
	var stand_edge_id: int = -1
	## The edge id the fare node itself published, for cross-checking. `fares.py`
	## already did this projection; disagreeing with it means one of the two
	## documents is stale.
	var published_edge_id: int = -1
	## Unit travel direction the car faces. Plan-flat, so the car starts level.
	var forward: Vector3 = Vector3.FORWARD
	## Centre of the nearside lane, at road height — the transform's origin is
	## this lifted by the drop height.
	var lane_centre: Vector3 = Vector3.ZERO
	var fare_id: String = ""
	## Street the car starts on, for the report. May be empty — 74 of Wan Chai's
	## 797 edges publish no English name.
	var road_name_en: String = ""
	## Widest gap a car could get through at the start line, from the query
	## (`Q52`). `CityManifest.NOT_MEASURED` where no cross-section was judged
	## there. The number `blocked` is read against.
	var clear_width_m: float = CityManifest.NOT_MEASURED
	## One lane, as the bundle published it — the bar, carried so the pose can
	## be judged and the message written without re-reading the graph.
	var lane_width_m: float = 0.0
	## Whether a car fits down the **whole** of the edge, from
	## `RoadGraph.is_passable`. Reported, never the bar: it is what says "clear
	## here, blocked further along", which is a fact about the drive rather than
	## about the start line.
	var edge_passable: bool = true
	## Empty when resolved; otherwise what stopped it, ready to push.
	var problem: String = ""

	func resolved() -> bool:
		return edge_id >= 0

	## True where the car would be set down somewhere it does not fit (`Q52`).
	##
	## ⚠️ **Read where the car stands, not over the whole edge.** `is_passable`
	## takes the minimum of every station because `P3-3` traverses a whole edge;
	## a car being placed occupies one stretch of it, and reusing the router's
	## bar would condemn a start line standing in clear road because a wall
	## stands somewhere else on the same street — 21 of Wan Chai's edges are
	## blocked *somewhere*. `edge_passable` carries that other answer rather than
	## replacing this one. `RoadGraph.Hit.clear_width_m` is the home of how
	## coarse "where the car stands" actually is.
	##
	## A missing bar is not a bar of zero, exactly as in `is_passable`: with no
	## manifest there is no lane width to judge against and the honest reading is
	## that the spawn is unjudged, which `RoadGraph._build` has already warned
	## about. An unmeasured station reads the same way, and so does a pose that
	## never resolved — its fields are defaults, not measurements.
	func blocked() -> bool:
		if not resolved() or lane_width_m <= 0.0:
			return false
		if clear_width_m == CityManifest.NOT_MEASURED:
			return false
		return clear_width_m < lane_width_m

	## True where the car starts behind its stand and out of `reach_m` of it —
	## the hail's — so the fare begins when the player pulls forward
	## (`DEFAULT_SETBACK_M`). False where the setback was not taken.
	func short_of_stand(reach_m: float) -> bool:
		return (
			(stand - point).dot(forward) > 0.0
			and RoadGraph.plan_distance(lane_centre, stand) > reach_m
		)

	## True when the query and the published projection name the same edge.
	##
	## Not an error on its own — a fare node on a junction can legitimately be
	## nearest to either arm — but a caller that finds them disagreeing is
	## looking at two documents built from different runs.
	func agrees_with_published() -> bool:
		return published_edge_id < 0 or published_edge_id == stand_edge_id


## Rotation that faces `forward`, level, with no way to transpose it.
##
## `Basis.looking_at` takes the direction as an argument and puts `-Z` on it,
## which is the definition of forward in Godot. Flattened first because the car
## must start level whatever the road's gradient: `RoadGraph.Hit.forward` is
## already plan-flat, so this only matters for a caller passing something else.
static func basis_facing(forward: Vector3) -> Basis:
	var flat := Vector3(forward.x, 0.0, forward.z)
	if flat.length_squared() <= 0.0:
		return Basis.IDENTITY
	return Basis.looking_at(flat.normalized())


## The start line at a fare node, via `P2-2`'s nearest-edge query.
##
## `ride_height_m` is the vehicle's wheel-ray length — `HandlingProfile.ray_length_m`
## — so the drop height is the car's own geometry plus `DROP_CLEARANCE_M` rather
## than a number that has to be re-derived whenever the taxi changes.
##
## The clearance is not a parameter. It is a property of dropping a car onto a
## road rather than of any particular car or start line, and a caller that could
## vary it would put `verify_spawn.gd`'s drop-height check out of step with the
## spawn it is checking.
##
## **The heading is deliberately not supplied.** A zero heading makes
## `nearest_edge` take the edge's own vertex order, and `P1-3` reversed the
## polyline of every backward edge precisely so that order *is* the legal
## direction of travel — the directions `Q12` confirmed against the real street.
## Passing a heading here would let the car's authored rotation decide which way
## a two-way street runs, which is backwards: the street decides.
##
## `region` is the region whose `fares.json` `fares` is (`P5-9d`): a fare's
## identity is `(region, id)` — `f_001` exists in both of the shipped pair — and
## its position and `nearest_edge` are that region's, so both go through the
## graph's place for the region and its id map. "" is the frame, where both are
## identity.
##
## `setback_m` starts the car that far back along the road it faces
## (`DEFAULT_SETBACK_M`), asked of the graph again from there with the stand's
## heading. A setback that lands on a road running another way — backed round a
## corner or across onto the opposing carriageway — is not taken, and the car
## starts on the stand as it did before there was one.
static func at_fare_node(
	graph: RoadGraph,
	fares: Dictionary,
	fare_id: String,
	ride_height_m: float,
	region: String = "",
	setback_m: float = 0.0
) -> Pose:
	var pose := Pose.new()
	pose.fare_id = fare_id

	if graph == null or graph.is_empty():
		pose.problem = "the road graph is empty"
		return pose

	var node: Dictionary = GeneratedFares.node_by_id(fares, fare_id)
	if node.is_empty():
		pose.problem = "no fare node '%s' in %s" % [fare_id, GeneratedFares.path(region)]
		return pose
	return at_node(graph, node, fare_id, ride_height_m, region, setback_m)


## The start line at a fare node already in hand — `at_fare_node`'s work once
## the document has given up the node, for a caller that holds many (`Q227`).
static func at_node(
	graph: RoadGraph,
	node: Dictionary,
	fare_id: String,
	ride_height_m: float,
	region: String = "",
	setback_m: float = 0.0
) -> Pose:
	var pose := Pose.new()
	pose.fare_id = fare_id
	if graph == null or graph.is_empty():
		pose.problem = "the road graph is empty"
		return pose
	pose.published_edge_id = graph.edge_id_in(region, int(node.get("nearest_edge", -1)))

	var at: Variant = GeneratedFares.position_of(node)
	if at == null:
		pose.problem = "fare node '%s' publishes no usable position" % fare_id
		return pose

	var hit: RoadGraph.Hit = graph.nearest_edge((at as Vector3) + graph.region_offset(region))
	if not hit.hit():
		pose.problem = "fare node '%s' resolved to no drivable edge" % fare_id
		return pose
	pose.stand = hit.point
	pose.stand_edge_id = hit.edge_id
	if setback_m > 0.0:
		var back: RoadGraph.Hit = graph.nearest_edge(
			hit.point - hit.forward * setback_m, hit.forward
		)
		if back.hit() and back.forward.dot(hit.forward) > SETBACK_MIN_DOT:
			hit = back

	pose.edge_id = hit.edge_id
	pose.point = hit.point
	pose.forward = hit.forward
	pose.lane_centre = hit.lane_centre
	pose.road_name_en = hit.road_name_en
	pose.clear_width_m = hit.clear_width_m
	pose.lane_width_m = graph.lane_width_m()
	pose.edge_passable = graph.is_passable(hit.edge_id)
	pose.transform = Transform3D(
		basis_facing(hit.forward),
		hit.lane_centre + Vector3.UP * (maxf(ride_height_m, 0.0) + DROP_CLEARANCE_M)
	)
	return pose


## How far above or below a landing a vehicle is on another level: under the
## 5 m a flyover clears its street by, over any road's rise in a car's length.
const LEVEL_APART_M: float = 3.0


## The landing nearest `first` that stands clear of every vehicle in `standing`
## (the user's report, 2027-01-01: a reset set the taxi down inside a queued bus,
## and every reset after it in the same place).
##
## `first` itself where nothing overlaps it; otherwise points `step_m` apart
## along the landing's own heading, ahead and behind by turns, each re-asked of
## `nearest_edge` under the same `accept`: a straight line and not the road's
## own, so past a bend or the edge's end it lands on whichever road the reset
## may use lies nearest. A vehicle more than `LEVEL_APART_M` above or below is
## on another deck and is not in the way. `box` is the car's own, in its own
## frame, already grown by the room it is owed. `first` again where all
## `tries` steps each way are taken: a car in a queue can still push clear,
## and the start line is no better an answer to a jam.
static func clear_landing(
	graph: RoadGraph,
	first: RoadGraph.Hit,
	accept: Callable,
	box: AABB,
	standing: Array[Dictionary],
	step_m: float,
	tries: int
) -> RoadGraph.Hit:
	if not first.hit() or lands_clear(first, box, standing):
		return first
	for step: int in range(1, tries + 1):
		for way: float in [1.0, -1.0]:
			var hit: RoadGraph.Hit = graph.nearest_edge(
				first.lane_centre + first.forward * (way * step_m * float(step)),
				first.forward,
				RoadGraph.NEAREST_REACH_M,
				accept
			)
			if hit.hit() and lands_clear(hit, box, standing):
				return hit
	return first


static func lands_clear(hit: RoadGraph.Hit, box: AABB, standing: Array[Dictionary]) -> bool:
	var at := Transform3D(basis_facing(hit.forward), hit.lane_centre)
	for obstacle: Dictionary in standing:
		var stood: Transform3D = obstacle["transform"]
		if absf(stood.origin.y - at.origin.y) > LEVEL_APART_M:
			continue
		if TrafficTurns.boxes_overlap(at, box, stood, obstacle["extent"]):
			return false
	return true


## Whether a run may start on `pose` unseen (`Q227`): a start drawn at play
## time has no `verify_spawn` run behind it, so everything that tool refuses on
## the shipped line is refused here — unresolved, on a road no car is allowed
## on, standing where a car does not fit (`Q52`), on the stand instead of short
## of it, or on a seam. `reach_m` is the hail's.
static func starts_a_run(graph: RoadGraph, pose: Pose, reach_m: float) -> bool:
	if not pose.resolved() or pose.blocked() or not graph.is_drivable(pose.edge_id):
		return false
	if not pose.short_of_stand(reach_m):
		return false
	var nearest: RoadGraph.Hit = graph.nearest_edge(pose.lane_centre)
	return nearest.hit() and nearest.distance >= MIN_LANE_OFFSET_M
