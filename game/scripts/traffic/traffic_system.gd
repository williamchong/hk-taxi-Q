class_name TrafficSystem
extends Node3D
## Moving traffic (`P3-3c`, `Q173`): cars on the legal network round the
## player, keeping to the nearside lane, following the car ahead and stopping
## at the signals `SignalController` runs.
##
## 🔴 **A car drives the router's legal arcs and nothing else.** Every move is
## one of `RoadRouter.moves_from` under `Profile.legal()` — one-way, the turn bans,
## the lane bar — so traffic is never on an edge or a way the player's own
## wrong-way monitor would flag. `verify_traffic.gd` holds it.
##
## **The horn** (`Q178`) is for the taxi alone: cut up, or stood behind it with no
## red to wait for (`wants_horn`); and on the loop's awards, the car the taxi
## close-called, and on a docked hit every car that had the taxi ahead or was the
## one struck (`react_to`). A parked taxi hears nothing. Each kind has its own
## horn, and each honk is a pattern of presses drawn by why it honks, growing
## with the car's temper (`P3-79`), off its own RNG so no car moves for it.
##
## 🔴 **Kinematic, not simulated — until the taxi hits it.** A car is a position
## along its edge and a speed; its body is an `AnimatableBody3D` moved to where it
## is each tick. Nothing else pushes it off its lane: not another car, not a tram.
##
## **The taxi knocks a car by its mass** (`Q180`, reversing the line above on the
## user's ask, 2026-11-04). The body is `Pushable`: the taxi's contact hands the
## impulse its mass gives to `take_push`, and the car leaves its lane — sliding on
## its tyres (`_slide`: across them at the road tyre's grip, along them coasting
## for `react_s` and then braking), turning if it was hit off its centre, stopped
## by what it meets, on its hazards. The others stop for it as for a car whatever
## its heading, and pass it once it has settled as a parked vehicle. Then it tries
## to drive on (`_try_recover`): back into its nearside lane on the road it stands
## by, in one curve, if it faces a way it may drive and the way is clear; where it
## cannot it stands until the ring takes it. `--push=off` leaves every car a wall.
##
## **A car gives way at its line** (`_give_way_gap`) to a car in the junction whose
## turn crosses its own, and to one still coming that goes first — straight on
## before left before right, then the earlier in the fleet — with or without a
## light: a right turn on green filters through the oncoming flow.
##
## **A turn is a curve, not a jump, mouth to mouth.** A car leaves its edge where
## the drawn ribbon meets the junction (`trim_m`, the stop line's own point;
## `turn_span_m` where a bundle publishes none) and joins the road it leaves by at
## that road's mouth, along `TrafficTurns.turn_curve`: a cubic leaving along one
## road and arriving along the next (`Q289`).
## A road INSIDE the junction (`RoadGraph.is_stub`) is crossed in the same curve
## and never driven along — the user watched cars run into a crossroad's middle
## on the stub before turning (2026-10-29) — and is the car's `via`.
##
## **The lane is the turn's.** A car turns left from the nearside lane and right
## from the offside, into the same side of the road it joins, and straight on
## keeps its lane; it moves between lanes over `lane_change_m` before the mouth.
##
## **The stop.** Red and red-and-amber stop a car at its approach's stop point;
## amber stops a car that can stop even braking hard (`brake_max_mps2`), and
## lets one that cannot go through — the Highway Code's "so close to the line
## that pulling up might cause an accident". A car stopping for a car ahead or a
## light plans at `brake_mps2` and may brake up to `brake_max_mps2` on a tick.
## ⚠️ The amber judgement is at the HARD rate, never the planned one: a car
## braking at the planned rate rides exactly on that judgement's line, and a
## float's wobble tipped one over it into the red (`verify_traffic`, 2026-10-29).
##
## **Parked vehicles are cars ahead that never move** (`P3-3f`, the user's drive
## 2026-10-29: cars drove through them). Each region's `ParkedLayer` is read once
## into `Parked` footprints by the road they were published on, and whether one
## stands is asked each tick. A car brakes for one in its lane as for a car, moves
## out a lane to pass it within `pass_look_m`, and where no whole lane is clear
## edges out just past it — across the centre line of a two-way back street only
## while nothing comes the other way, and a car coming stops for one already out.
## Where even that does not fit, it waits: the roster's pinches are its own.
##
## **Buses and green minibuses keep to their published routes** (`P3-78`, `Q182`).
## `buses` more slots than `cars` spawn only on a `BusRoutes` route, at one of its
## stops, picked by the route's departures in the game hour, and drive from stop to
## stop by `RoadRouter.goal_tree` — a search over the same legal arcs a wandering
## car picks from, toward the way of the edge the stop's kerb flows — standing
## `dwell_s` at each in the nearside lane. Past its run's last stop a vehicle
## wanders; knocked by the taxi it leaves its route and drives on as any car. A
## minibus without a route wears `wander_liveries` (red), one on a route
## `route_liveries` (green): the colour is the licence (`Q167`).
##
## 🚫 **Not here yet**: priority off TD's give-way lines and plates — the order is
## the turn's, not the road's — and giving way to the taxi or a tram crossing.
## `--traffic=off` takes it away.
##
## **The rules are in parts beside this file** (`Q319`), each static and handed
## this system, which keeps the fleet, its state, the tick (`step`) and a car's
## speed for it (`_drive`). A private member only a part reads is marked
## `unused_private_class_variable`: the class that declares it no longer names it.
## The two indexes (`_cars_on`, `_ids_near`) stay here: every rule asks one for
## each car it reads, and asked from a part they cost the tick 7 %.
##
## - `TrafficKnocks`: a car the taxi knocks — the push, the slide, the wreck, the way back.
## - `TrafficDraw`: a car's batch slot, instance, wheels and lamp bits, and the frame's cull.
## - `TrafficView`: what the camera sees each tick, the fade, and the thinned cars.
## - `TrafficKinds`: the table's check, the library, and the kind, licence and livery worn.
## - `TrafficSpawn`: the ring: the road one roll picks, the room behind, the placing.
## - `TrafficParkedIndex`: the parked vehicles by road, and the nearest one ahead in a lane.
## - `TrafficPlan`: the next move, its mouths, and the lanes the turn leaves and joins.
## - `TrafficLaneChange`: the lane made for, the edge out past a parked row, what blocks it.
## - `TrafficFollow`: the gap to the car, tram or taxi ahead, and the speed to stop from.
## - `TrafficGiveWay`: the give-way at a junction and the turn paths it crosses.
## - `TrafficPose`: carrying a car along its edge and turn, its pose, pitch and steer.
## - `TrafficShared`: the arithmetic two or more parts need, so no part calls through another.

const RoadRouterScript = preload("res://scripts/city/road_router.gd")
const ParkedRoster = preload("res://scripts/city/parked_roster.gd")
const PropBatch = preload("res://scripts/city/prop_batch.gd")
const PlanScript = preload("res://scripts/traffic/signal_plan.gd")
const ParkedLayer = preload("res://scripts/city/parked_layer.gd")
const FarCull = preload("res://scripts/city/far_cull.gd")

const ARG: String = "--traffic="
## The authored vehicle library the parked layer draws from too.
const LIBRARY_PATH: String = "res://assets/authored/vehicles/parked.glb"
## Spawn attempts a tick; a ring with no room waits for the next.
const SPAWN_TRIES: int = 16
## Under this a car is stopped, for the counters.
const STOPPED_MPS: float = TrafficShared.STOPPED_MPS
## A stop point is aimed this far short of, so float slack never carries a car
## a hair over it.
const STOP_SHORT_M: float = TrafficShared.STOP_SHORT_M
## A car this far above or below is on another level, not ahead.
const LEVEL_APART_M: float = TrafficShared.LEVEL_APART_M
## Added to a reach before a car is refused on one plan axis alone, so that
## refusal never differs from the distance test it stands in front of: the
## distance is rounded to single precision, an axis is not.
const FAR_SLACK_M: float = 0.01
## The side of a cell of the cars-by-place index (`_ids_near`), metres: about
## the reach `_gap_ahead` asks, so it reads the nine cells round a car.
const NEAR_CELL_M: float = 64.0
## Edges and turns one tick may carry a car through; a ring of zero-length
## edges would otherwise never end the walk.
const ADVANCE_STEPS: int = 16
## Lanes apart under which two cars share one, in lane widths.
const SAME_LANE: float = 0.75
## The stretches of `Car.path` that are its tail's way out of the last junction:
## one fewer than the `CURVE_SAMPLES + 2` points `_write_curve` gives a curve. The
## next turn's, where it has one, follow.
const TAIL_STRETCHES: int = TrafficTurns.CURVE_SAMPLES + 1
## Within this of the angle it is easing to, a car's drawn steer snaps there: an
## ease that never arrives would rewrite a straight car's pose every tick.
const STEER_SETTLED_RAD: float = 1e-4
## Moves a car blocked out of its turn's lane tries before it turns from where
## it is.
const REPLAN_TRIES: int = 6
## Parked placements read into the index a tick until the roster is in: about
## 0.6 ms, the roster over about a second.
const PARKED_READS_PER_TICK: int = 16
## What an edge with nothing parked on it answers: one shared empty list, not a
## fresh one a call.
const NO_PARKED: Array = []
## `lamp_bits`' `wink`: the left indicator, the right, and both at once.
const WINK_LEFT: int = 1
const WINK_RIGHT: int = -1
const HAZARDS: int = 2
## The batched body's lamp and fade bits (`VehicleBodyBatch`, where the shader's
## spelling lives), under the names this system and its verify tools use.
const LAMP_BRAKE: int = VehicleBodyBatch.LAMP_BRAKE
const LAMP_LEFT: int = VehicleBodyBatch.LAMP_LEFT
const LAMP_RIGHT: int = VehicleBodyBatch.LAMP_RIGHT
const ROOF_SIGN: int = VehicleBodyBatch.ROOF_SIGN
const FADE_BIT: int = VehicleBodyBatch.FADE_BIT
const FADE_STEPS: int = VehicleBodyBatch.FADE_STEPS
## What the ETL's colliders import as — a building tile's `<tile>_collision`, a
## road chunk's `road_surface_collision` — so the view's ray tells the city from
## a car or a parked vehicle in the way (`Q214`).
const CITY_COLLIDER_SUFFIX: String = "_collision"
## Bodies a sight line may pass through looking for the city: the taxi, cars,
## parked vehicles, trees.
const SIGHT_HITS: int = 6

## What `FareSystem` finds the moving cars by, for the near miss.
const GROUP: StringName = &"traffic_system"
## A knocked car's sweep is tested this far above the road, so the road it
## slides on is not what stops it.
const SWEEP_LIFT_M: float = 0.3
## How far apart a turn's heights are read off the roads it crosses.
const TURN_HEIGHT_STEP_M: float = 2.0
## A drawn step longer than this, in metres, is a car put down somewhere new,
## not one that rolled there: no car covers a metre in a tick.
const ROLL_JUMP_M: float = 5.0
## Pieces a knocked car's way back to its lane is tested in.
const RECOVER_SAMPLES: int = 6

## The trams (`P3-4`): a car follows one as it follows a car, and waits behind one
## at its stop. A car does not pass a tram: on Hennessy Road nothing lawfully does.
var trams: TramSystem

## The routes the routed fleet keeps to (`P3-78`): read at `setup` unless a caller
## set them first.
var bus_routes: BusRoutes = null
## The hour the routed fleet spawns by; NAN reads the lighting rig's.
var hour_override: float = NAN
## For the verify tool: stops a routed vehicle stood at, drove past, could not
## route to, and routed vehicles placed.
var stops_served: int = 0
var stops_missed: int = 0
var stops_unreachable: int = 0
var routed_spawned: int = 0
## For the verify tool: kerbside stops picked, stood at, and driven past.
var kerb_picked: int = 0
var kerb_served: int = 0
var kerb_missed: int = 0
var kerb_unlawful: int = 0
## For the verify tool: car-ticks driven on the speed a car's rules last gave
## it (`Q219`, `_keeps_answer`), the rules not read.
var thinned: int = 0

## The player's car: the ring is round it, and the car ahead may be it.
@export var vehicle: Node3D
## The scene's signals, which the cars stop at; where none is set the system
## runs its own (a verify tool's).
@export var signals: SignalController

## What stopped a car on its last tick, for the verify tool and the overlay.
enum Held { NONE, LIGHT, CAR, PARKED, TAXI, GIVE_WAY, DWELL }

const Car = preload("res://scripts/traffic/traffic_car.gd")

const Parked = preload("res://scripts/traffic/traffic_parked.gd")

var profile: TrafficProfile
var graph: RoadGraph
var router: RoadRouter
var cars: Array[Car] = []
## Spawns and retirements since the start, for the verify tool.
var spawned: int = 0
var retired: int = 0
## Cars the taxi knocked, and knocked cars that drove on again (`Q180`).
var knocks: int = 0
var recovered: int = 0
## Knocked cars retired where they stood, out of sight, with no way on (`Q364`).
var stranded: int = 0
## The fare loop whose awards the horns answer, found by its group: none under
## `--fares=off`.
var fares: FareSystem = null

## The car the last `_give_way_gap` or `_gap_ahead` answered with a distance for,
## by id (`Car.waits_on`).
var _blocker: int = -1
## Ticks run, so a car's turn path is read once a tick.
var _tick: int = 0
## The horns (`Q178`, `P3-79`): their voices, patterns and counters.
var horn := TrafficHorns.new(self)
## Where a kerb-stopping car pulls up for a passenger (`P3-78`).
var kerbside := TrafficKerbside.new(self)
## The routed fleet's placement and stops (`P3-78`).
var route_fleet := TrafficRouted.new(self)
## Seconds run, for a car's temper.
var _clock_s: float = 0.0
var _rng := RandomNumberGenerator.new()
## The cars by their body's instance id, for `take_push`.
var _by_body: Dictionary[int, Car] = {}
## What a knocked car's tyres hold across them, in m/s²: the road tyre's `mu`
## times the world's gravity, the pace's (`Q156`) — the taxi's own grip.
var _grip_mps2: float = 0.0
## What a knocked car's sweep met, reused: `test_move` fills it every slide tick.
@warning_ignore("unused_private_class_variable")
var _met := KinematicCollision3D.new()
var _kinds: PackedStringArray = []
@warning_ignore("unused_private_class_variable")
var _meshes: Array[Mesh] = []
var _extents: Array[AABB] = []
## Each kind's wheel radius, 0 where it has none that roll (`Q279`).
@warning_ignore("unused_private_class_variable")
var _wheel_radii: PackedFloat32Array = []
var _batches: Array[MultiMesh] = []
## Every live car's headlamp beam at night (`TrafficBeams`); null where its
## material did not load, and the cars then run with their lenses alone.
var beams: TrafficBeams = null
## The cars each batch draws, by kind index: a batch's first
## `visible_instance_count` instances are these, in this order (`P3-85`). A
## batch has room for every car that may wear its kind — a routed car's in each
## route kind, a wandering car's in every kind the hours draw and every taxi
## licence (`Q183`, `Q186`) — because `instance_count` clears a buffer and
## cannot grow after `setup`; only the cars shown are drawn, where a hidden one
## was an instance of no size that still cost its triangles.
var _shown: Array[Array] = []
## The fleet's kinds by the hour and its taxis' licences (`Q183`, `Q186`).
var fleet_mix := TrafficFleetMix.new()
var _admitted: PackedInt32Array = []
## The one-way roads driven in fewer lanes than they publish, and how many
## (`TrafficLanes`, `Q310`): the offside lane beside a road coming the other way.
var _lanes_driven: Dictionary[int, int] = {}
## Where a signalled approach stops short of its line at a merge, in travel
## metres by `SignalPlan.key` (`TrafficPriority.merge_holds`).
var _holds: Dictionary[int, float] = {}
## Each road's box in plan by edge id, read as asked (`road_box`).
var _road_boxes: Dictionary[int, Rect2] = {}
## How far each road's drawn width reaches from its centreline (`road_reach`).
var _road_reaches: Dictionary[int, float] = {}
## Each admitted edge's `_spawn_weight` summed up to and with it: the spawn
## picks by where one roll falls among them.
var _admitted_reach: PackedFloat64Array = []
## The kind index of each licence mesh a taxi may wear, the profile's own first.
var _licence_kinds: Dictionary[String, int] = {}
## Where the ring is centred when there is no vehicle: the verify tool's.
var centre: Vector3 = Vector3.ZERO
## The parked vehicles by the merged edge they stand on (`P3-3f`), and whether
## the scene's layers have been read yet.
@warning_ignore("unused_private_class_variable")
var _parked: Dictionary[int, Array] = {}
var _parked_read: bool = false
@warning_ignore("unused_private_class_variable")
var _parked_layers: Array[Node] = []
## The library's longest half-length: how far a car's box can reach past where
## it is placed, for the view.
@warning_ignore("unused_private_class_variable")
var _reach_m: float = 0.0
## The next placement to read: `x` the layer, `y` its entry.
@warning_ignore("unused_private_class_variable")
var _parked_next: Vector2i = Vector2i.ZERO
## What `read_parked` found, by source: in lane 0 of a way traffic drives, in a
## lane past it only, clear of every lane, and of those in a lane, how many
## stand on a road with one lane its way — where a car can only wait.
var parked_report: Dictionary[String, Vector4i] = {}
## Each route kind's index in `_kinds`.
var _routed_kinds: Dictionary[String, int] = {}
var _parked_profile: ParkedProfile = null
## The lighting rig the hour is read off, found once it is in the tree.
var _rig: LightingRig = null
## What `cull_to` reads once a frame and every car is held to: the camera's
## planes and eye — the frame's camera, not `_read_view`'s tick's, which
## `look_back` turns between two ticks — where a roof's shadow falls per metre
## of height (zero with none), the longest it is followed, how far from the eye
## one is drawn, and the system's own placing.
@warning_ignore("unused_private_class_variable")
var _cull_planes: Array[Plane] = []
@warning_ignore("unused_private_class_variable")
var _cull_eye := Vector3.ZERO
@warning_ignore("unused_private_class_variable")
var _cull_shadow := Vector3.ZERO
@warning_ignore("unused_private_class_variable")
var _cull_reach_m: float = 0.0
@warning_ignore("unused_private_class_variable")
var _cull_shadow_m: float = 0.0
@warning_ignore("unused_private_class_variable")
var _cull_frame := Transform3D.IDENTITY
## What the camera sees this tick (`Q214`): its frustum, eye and `far`. With no
## camera — a verify tool's run — nothing is in view, so a car is placed and
## retired by the ring alone, as the seeded drives were measured.
@warning_ignore("unused_private_class_variable")
var _viewing: bool = false
@warning_ignore("unused_private_class_variable")
var _planes: Array[Plane] = []
@warning_ignore("unused_private_class_variable")
var _eye: Vector3 = Vector3.ZERO
## The fleet by road: every car whose `edge` or `next_edge` is the key, in
## fleet order, and the count of road changes and the fleet size it was built
## at. The lane rules ask about one road; they walked the whole fleet for it.
var _by_road: Dictionary[int, Array] = {}
var _indexed_changes: int = -1
var _indexed_size: int = -1
## What `_cars_on` answers for a road with no car; never appended to.
var _no_cars: Array[Car] = []
## The live cars' ids by the plan cell each stands in (`NEAR_CELL_M`), each
## cell's in fleet order — kept only while `step` drives the fleet (`_driving`),
## when one car moves at a time and is put in its new cell as it does. Any other
## caller is handed the whole fleet: a verify tool moves a car and asks at once.
var _near: Dictionary[Vector2i, Array] = {}
## What `_ids_near` fills where more than one cell holds a car: its two readers
## ask one after the other, never one inside the other.
var _near_found: Array[int] = []
var _driving: bool = false
var _no_ids: Array[int] = []
## Every car's id in fleet order, what `_ids_near` hands back with no index.
var _fleet_ids: Array[int] = []
## The longest half-length any kind has: how far past a reach a car's middle
## can stand and still be in it.
var _longest_half_m: float = 0.0
@warning_ignore("unused_private_class_variable")
var _far_m: float = 0.0
@warning_ignore("unused_private_class_variable")
var _sight := PhysicsRayQueryParameters3D.new()


func _ready() -> void:
	var began: int = PerfClock.begin()
	_boot()
	PerfClock.boot("traffic", began)


func _enter_tree() -> void:
	RenderingServer.frame_pre_draw.connect(_cull_for_frame)


func _exit_tree() -> void:
	if RenderingServer.frame_pre_draw.is_connected(_cull_for_frame):
		RenderingServer.frame_pre_draw.disconnect(_cull_for_frame)


func _boot() -> void:
	# Set up before it entered the tree: the verify tool's own run.
	if profile != null:
		return
	if Cmdline.off(ARG):
		_stand_down()
		return
	if not setup(RoadGraph.shared(), load(TrafficProfile.PATH) as TrafficProfile, 1):
		_stand_down()


## Leave the tree without one more tick. `queue_free` waits for the frame's end,
## and a long first frame — a phone's — runs physics before it: a tick on a
## system never set up read a null graph and crashed the iOS build under
## `--traffic=off` (`P2-6`). The desktop's first frame ticked none, so it hid.
func _stand_down() -> void:
	set_physics_process(false)
	queue_free()


## Everything a run needs, without the scene: false, with a pushed reason,
## where the city or the table cannot carry traffic. `seed` fixes every roll.
func setup(with_graph: RoadGraph, table: TrafficProfile, seed: int) -> bool:
	if (
		with_graph == null
		or with_graph.is_empty()
		or table == null
		or not TrafficKinds.usable(table)
	):
		return false
	graph = with_graph
	profile = table
	fleet_mix.profile = table
	_rng.seed = seed
	route_fleet.seed_from(seed)
	horn.seed_from(seed)
	kerbside.seed_from(seed)
	router = RoadRouterScript.new(graph, RoadRouterScript.Profile.legal())
	_admitted = PackedInt32Array()
	_admitted_reach = PackedFloat64Array()
	var reach: float = 0.0
	for edge: int in router.admitted_edge_ids():
		if not graph.is_stub(edge):
			_admitted.append(edge)
			reach += TrafficSpawn._spawn_weight(self, edge)
			_admitted_reach.append(reach)
	if reach <= 0.0:
		push_warning("TrafficSystem: no edge admits traffic; none will run")
		return false
	if fleet_mix.licence_mixes.is_empty():
		for region: String in graph.resident_regions():
			var manifest: CityManifest = CityManifest.shared(region)
			if manifest != null and not manifest.taxi_licences.is_empty():
				fleet_mix.licence_mixes[region] = manifest.taxi_licences
	if bus_routes == null:
		bus_routes = BusRoutes.resident(graph)
	if not TrafficKinds._load_library(self):
		return false
	if signals != null and signals.plan == null:
		# The scene's controller refused its table and runs nothing.
		signals = null
	elif signals == null:
		var plan_table := load(SignalPlanProfile.PATH) as SignalPlanProfile
		signals = SignalController.create(PlanScript.resident(graph), plan_table)
		if signals != null:
			add_child(signals)
	_parked_profile = load(ParkedProfile.PATH) as ParkedProfile
	fleet_mix.read_hour(_hour_now())
	var licences: Array[int] = _licence_kinds.values()
	for index: int in profile.cars:
		var car := Car.new()
		car.kind = _pick_kind()
		car.taxi = _kinds[car.kind] == profile.taxi_kind
		for kind: int in _kinds.size():
			if fleet_mix.wanders(kind) or licences.has(kind):
				_batches[kind].instance_count += 1
		cars.append(car)
	if not _routed_kinds.is_empty():
		for _index: int in profile.buses:
			var car := Car.new()
			car.routed = true
			for kind: int in _routed_kinds.values():
				_batches[kind].instance_count += 1
			car.kind = _routed_kinds.values()[0]
			cars.append(car)
	for kind: int in _kinds.size():
		var drawn := MultiMeshInstance3D.new()
		drawn.name = _kinds[kind]
		drawn.multimesh = _batches[kind]
		_batches[kind].visible_instance_count = 0
		for slot: int in _batches[kind].instance_count:
			_batches[kind].set_instance_color(slot, Color.WHITE)
		add_child(drawn)
	var widest_half_m: float = 0.0
	for extent: AABB in _extents:
		widest_half_m = maxf(widest_half_m, extent.size.x * 0.5)
		_longest_half_m = maxf(_longest_half_m, extent.size.z * 0.5)
	# Two of the commonest kind abreast, for its length: the same roads from
	# 1.8 to 2.4 m apart and 4.6 to 12 m on end, so the fleet's widest does not
	# move them. The spawn's weight stays on the published count: one roll more
	# or less moves every car.
	_lanes_driven = TrafficLanes.driven(
		graph, router, _admitted, _extents[0].size.x + profile.side_clear_m, _extents[0].size.z
	)
	_holds = TrafficPriority.merge_holds(
		self, _extents[0].size.x + profile.side_clear_m, _extents[0].size.z
	)
	beams = TrafficBeams.create(cars.size(), widest_half_m)
	if beams != null:
		add_child(beams)
	var parked: ParkedProfile = _parked_profile
	for car: Car in cars:
		var extent: AABB = _extents[car.kind]
		car.half_length = extent.size.z * 0.5
		car.half_width = extent.size.x * 0.5
		car.body = AnimatableBody3D.new()
		car.id = cars.find(car)
		car.body.name = "car_%d" % car.id
		car.shape = CollisionShape3D.new()
		var box := BoxShape3D.new()
		box.size = extent.size
		car.shape.shape = box
		car.shape.position = extent.get_center()
		car.shape.disabled = true
		car.body.add_child(car.shape)
		add_child(car.body)
		if not car.routed:
			car.livery = ParkedRoster.livery(
				_rng.randi() & 0xFFFF,
				TrafficKinds._palette(self, profile.wander_liveries, _kinds[car.kind])
			)
		car.obstacle = {
			"transform": Transform3D.IDENTITY,
			"extent": extent,
			"id": hash(Vector2i(int(get_instance_id() & 0x7FFFFFFF), car.id)),
			"velocity": Vector3.ZERO,
		}
		car.mass_kg = parked.masses_kg.get(_kinds[car.kind], 0.0) if parked != null else 0.0
		if car.mass_kg > 0.0:
			Pushable.mark(car.body, self)
			_by_body[car.body.get_instance_id()] = car
		TrafficDraw._hide(self, car)
	_grip_mps2 = TrafficKnocks.grip_mps2()
	var horn_kinds: Array[String] = []
	horn_kinds.assign(profile.kinds.keys())
	horn_kinds.append_array(_routed_kinds.keys())
	horn.load_voices(horn_kinds)
	add_to_group(GROUP)
	return true


## The game hour: `hour_override`, else the rig's on the parked roster's clock.
func _hour_now() -> int:
	if not is_nan(hour_override):
		return posmod(int(hour_override), BusRoutes.HOURS)
	var time_of_day: float = 0.0
	var rig: LightingRig = _lighting_rig()
	if is_instance_valid(rig):
		time_of_day = rig.time_of_day
	if _parked_profile == null:
		return 0
	var hour: float = ParkedRoster.hour_of(
		time_of_day, _parked_profile.clock_start_h, _parked_profile.clock_end_h
	)
	return posmod(int(hour), BusRoutes.HOURS)


## The scene's lighting rig, found once, or null outside one.
func _lighting_rig() -> LightingRig:
	if not is_instance_valid(_rig) and is_inside_tree():
		_rig = get_tree().get_first_node_in_group(LightingRig.GROUP) as LightingRig
	return _rig


## Standing at a stop or the kerb for a passenger: brake lamps and the left indicator.
static func standing(car: Car) -> bool:
	return car.dwell_left > 0.0 or car.kerb_left > 0.0


## Pulling away from a stop: the offside indicator until it is `pull_out_m` on.
func _pull_out(car: Car) -> void:
	car.held_side = -1
	car.held_until_m = car.s + profile.pull_out_m


func _pick_kind() -> int:
	return _rng.rand_weighted(fleet_mix.weights)


func _physics_process(delta: float) -> void:
	var began: int = PerfClock.begin()
	step(delta)
	PerfClock.end(PerfClock.Slot.TRAFFIC, began)


## One tick: retire what left the ring out of view (`Q214`), drive every car,
## spawn into the ring.
func step(delta: float) -> void:
	_tick += 1
	_clock_s += delta
	horn.step(delta)
	if trams == null and is_inside_tree():
		trams = get_tree().get_first_node_in_group(TramSystem.GROUP) as TramSystem
	if not is_instance_valid(fares) and is_inside_tree():
		_listen(get_tree().get_first_node_in_group(FareSystem.GROUP) as FareSystem)
	if not _parked_read and is_inside_tree():
		TrafficParkedIndex._queue_parked(self, get_tree().get_nodes_in_group(ParkedLayer.GROUP))
	TrafficParkedIndex._read_parked_some(self, PARKED_READS_PER_TICK)
	var here: Vector3 = vehicle.global_position if is_instance_valid(vehicle) else centre
	TrafficView._read_view(self)
	var began: int = PerfClock.begin()
	_index_near()
	for car: Car in cars:
		if not car.live:
			continue
		if TrafficView._step_view(self, car, here, delta):
			_retire(car)
			continue
		var cell: Vector2i = _near_cell_of(car.pose.origin)
		if car.knocked:
			car.answered = false
			car.answer_age_s = 0.0
			if TrafficKnocks._slide(self, car, delta):
				stranded += 1
				_retire(car)
				continue
		elif TrafficView._keeps_answer(self, car):
			thinned += 1
			car.answer_age_s += delta
			_move(car, car.target_mps, delta)
		else:
			_drive(car, delta)
		_reindex_near(car, cell)
	_driving = false
	PerfClock.part("traffic drive", began)
	began = PerfClock.begin()
	# Once a tick for both readers: the rig is a tree search away.
	var hour: int = _hour_now()
	fleet_mix.read_hour(hour)
	var wandering: int = TrafficSpawn.live_wandering(self)
	for _try: int in SPAWN_TRIES:
		if wandering >= fleet_mix.fleet_now():
			break
		var idle: Car = TrafficSpawn._idle_car(self, false)
		if idle == null:
			break
		TrafficSpawn._try_spawn(self, idle, here)
		if idle.live:
			wandering += 1
	route_fleet.refresh_spawn_pool(hour)
	for _try: int in SPAWN_TRIES:
		var idle: Car = TrafficSpawn._idle_car(self, true)
		if idle == null:
			break
		route_fleet.try_spawn(idle, here)
	PerfClock.part("traffic spawn", began)
	began = PerfClock.begin()
	if beams != null:
		beams.begin()
	for car: Car in cars:
		if car.live:
			var fresh: bool = car.slot < 0
			if fresh:
				TrafficDraw._take_slot(self, car)
			var drawn: Transform3D = TrafficDraw.drawn_pose(car)
			if fresh or drawn != car.posed_at:
				if not fresh:
					TrafficDraw._roll(self, car, drawn)
				car.posed_at = drawn
				car.body.global_transform = drawn
				_batches[car.kind].set_instance_transform(car.slot, drawn)
			# Standing for a passenger, it shows its brake lamps from the first tick:
			# one placed mid-dwell has not braked yet.
			TrafficDraw._write_lamps(
				self,
				car,
				(
					TrafficDraw.lamp_bits(
						true, car.braking or standing(car), TrafficDraw._winking(self, car)
					)
					| TrafficView.fade_bits(car.fade)
				)
			)
			if beams != null:
				beams.add(
					drawn.translated_local(TrafficBeams.nose_of(_extents[car.kind])), car.half_width
				)
	if beams != null:
		beams.end()
	PerfClock.part("traffic write", began)


## The cars on `edge` or turning into it, in fleet order — live or not, as the
## fleet itself holds them. Rebuilt when any car has changed road since.
func _cars_on(edge: int) -> Array[Car]:
	if _indexed_changes != Car.road_changes or _indexed_size != cars.size():
		_indexed_changes = Car.road_changes
		_indexed_size = cars.size()
		_by_road.clear()
		for car: Car in cars:
			_index_on(car.edge, car)
			if car.next_edge != car.edge:
				_index_on(car.next_edge, car)
	if not _by_road.has(edge):
		return _no_cars
	var found: Array[Car] = _by_road[edge]
	return found


func _index_on(edge: int, car: Car) -> void:
	if edge < 0:
		return
	if not _by_road.has(edge):
		var fresh: Array[Car] = []
		_by_road[edge] = fresh
	_by_road[edge].append(car)


static func _near_cell_of(at: Vector3) -> Vector2i:
	return Vector2i(floori(at.x / NEAR_CELL_M), floori(at.z / NEAR_CELL_M))


## Put every live car in its cell, for the tick's drive.
func _index_near() -> void:
	_near.clear()
	for car: Car in cars:
		if car.live:
			_enter_near(_near_cell_of(car.pose.origin), car.id)
	_driving = true


## `id` into `cell`, kept in fleet order.
func _enter_near(cell: Vector2i, id: int) -> void:
	if not _near.has(cell):
		var fresh: Array[int] = []
		_near[cell] = fresh
	var ids: Array[int] = _near[cell]
	ids.insert(ids.bsearch(id), id)


## Move `car`, just driven from the cell `was`, to the one it now stands in. A
## car retired in its drive stays where it was: every reader skips it for not
## being live.
func _reindex_near(car: Car, was: Vector2i) -> void:
	var cell: Vector2i = _near_cell_of(car.pose.origin)
	if cell == was:
		return
	if _near.has(was):
		_near[was].erase(car.id)
	_enter_near(cell, car.id)


## The ids of every car that may stand within `reach_m` of `at` on both plan
## axes, in fleet order — live or not, and some beyond it: the caller's own
## test decides. The whole fleet while no index is kept. 🔴 Fleet order, or the
## seeded drives move: `_turn_path` keeps a car's path from its first reading
## in a tick, and `_give_way_gap` stops at its first find, so the order it
## looks in decides which paths are read before their cars have moved.
func _ids_near(at: Vector3, reach_m: float) -> Array[int]:
	if not _driving:
		if _fleet_ids.size() != cars.size():
			_fleet_ids.assign(range(cars.size()))
		return _fleet_ids
	var cells: int = 0
	var only: Array[int] = _no_ids
	_near_found.clear()
	for x: int in range(
		floori((at.x - reach_m) / NEAR_CELL_M), floori((at.x + reach_m) / NEAR_CELL_M) + 1
	):
		for z: int in range(
			floori((at.z - reach_m) / NEAR_CELL_M), floori((at.z + reach_m) / NEAR_CELL_M) + 1
		):
			var cell := Vector2i(x, z)
			if _near.has(cell):
				only = _near[cell]
				cells += 1
				_near_found.append_array(only)
	# One cell's ids are in order as they stand.
	if cells <= 1:
		return only
	_near_found.sort()
	return _near_found


## The lanes `edge` is driven in each way: the graph's, less an offside lane
## that is a road's coming the other way (`TrafficLanes`).
func lanes_on(edge: int) -> int:
	return _lanes_driven[edge] if _lanes_driven.has(edge) else graph.lanes_each_way(edge)


## The roads `lanes_on` takes a lane from, by edge id, and the lanes left.
func lanes_shut() -> Dictionary[int, int]:
	return _lanes_driven


## Travel metres from the entry to this edge's stop point, or -1 where no
## junction controls the way.
func stop_travel_m(car: Car) -> float:
	return _stop_along_m(car.edge, car.along, car.length_m)


## The box round `edge`'s centreline in plan, kept once read.
func road_box(edge: int) -> Rect2:
	if not _road_boxes.has(edge):
		_road_boxes[edge] = TrafficTurns.plan_bounds(
			TrafficTurns.plan_points(graph.polyline_of(edge))
		)
	return _road_boxes[edge]


## How far `edge`'s drawn road reaches from its centreline, kept once read.
func road_reach(edge: int) -> float:
	if not _road_reaches.has(edge):
		_road_reaches[edge] = TrafficLanes._reach(graph, edge)
	return _road_reaches[edge]


func _stop_along_m(edge: int, along: bool, length_m: float) -> float:
	if signals == null:
		return -1.0
	var approach: SignalPlan.Approach = signals.plan.approach_on(edge, along)
	if approach == null:
		return -1.0
	var hold: float = _holds.get(SignalPlan.key(edge, along), -1.0)
	if hold >= 0.0:
		return hold
	return approach.stop_m if along else length_m - approach.stop_m


func _drive(car: Car, delta: float) -> void:
	# What its timers count: the tick, and the ticks it drove on its last answer.
	var since: float = car.answer_age_s + delta
	car.answer_age_s = 0.0
	car.answered = true
	var target: float = minf(car.cruise_mps, profile.turn_mps) if car.turning else car.cruise_mps
	if not car.turning and car.next_edge >= 0:
		# A slower road next: down to its cruise by where the car leaves this one.
		# A short slip off a 70 kph road joined its 50 kph one over the cruise
		# (`central`'s e715 to e446, a van at 12.0 m/s for 11.1, `Q346`).
		var next_cruise: float = TrafficPlan._cruise_of(self, car.next_edge)
		if next_cruise < car.cruise_mps:
			var slowing: float = TrafficShared.stopping_speed(
				car.leave_m - car.s, profile.brake_mps2
			)
			target = minf(target, sqrt(next_cruise * next_cruise + slowing * slowing))
	car.held = Held.NONE
	car.waits_on = -1
	var to_stop: float = INF
	var light: SignalController.Light = SignalController.Light.GREEN
	var for_light: bool = false
	if not car.turning:
		var stop: float = stop_travel_m(car)
		if stop >= 0.0:
			to_stop = stop - car.s - car.half_length - STOP_SHORT_M
			light = signals.state_of(car.edge, car.along)
	elif car.next_edge >= 0:
		# Through the curve to the next road's line: a short approach's stands a
		# few metres past the join, too near to stop for once the turn has ended
		# (edge 203, a minibus over it at 3.7 m/s, 2026-10-30).
		var next_length: float = graph.plan_length_of(car.next_edge)
		var next_stop: float = _stop_along_m(car.next_edge, car.next_along, next_length)
		if next_stop >= 0.0:
			to_stop = (
				car.turn_len - car.turn_u + next_stop - car.join_m - car.half_length - STOP_SHORT_M
			)
			light = signals.state_of(car.next_edge, car.next_along)
	# Only a car whose front is not yet over the line: past it, it goes.
	if (
		to_stop < INF
		and to_stop >= -STOP_SHORT_M
		# Judged to the LINE, not the aim short of it: a car crawling at its aim
		# behind a slow leader would read "cannot stop" there, creep on through
		# the amber and meet the red a hair short (seed 4).
		and TrafficShared.must_stop(
			light, to_stop + STOP_SHORT_M, car.speed, profile.brake_max_mps2
		)
	):
		for_light = true
		var limit: float = TrafficShared.stopping_speed(to_stop, profile.brake_mps2)
		if limit < target:
			target = limit
			car.held = Held.LIGHT
	if car.route != null:
		var at_stop: float = route_fleet.stop_limit(car, since)
		if at_stop < target:
			target = at_stop
			car.held = Held.DWELL
	if car.kerb_m < INF or car.kerb_left > 0.0:
		var at_kerb: float = kerbside.limit(car, since)
		if at_kerb < target:
			target = at_kerb
			car.held = Held.DWELL
	var give_way: float = TrafficGiveWay._give_way_gap(self, car)
	if give_way < INF:
		var limit: float = TrafficShared.stopping_speed(give_way - STOP_SHORT_M, profile.brake_mps2)
		if limit < STOPPED_MPS:
			car.waits_on = _blocker
		if limit < target:
			target = limit
			car.held = Held.GIVE_WAY
	var gap: float = TrafficFollow._gap_ahead(self, car)
	if gap < INF:
		var limit: float = TrafficShared.stopping_speed(gap - profile.gap_m, profile.brake_mps2)
		if limit < STOPPED_MPS and car.waits_on < 0:
			car.waits_on = _blocker
		if limit < target:
			target = limit
			car.held = Held.CAR
	var taxi_gap: float = TrafficFollow._taxi_gap(self, car)
	if taxi_gap < INF:
		var limit: float = TrafficShared.stopping_speed(
			taxi_gap - profile.gap_m, profile.brake_mps2
		)
		if limit < target:
			target = limit
			car.held = Held.TAXI
	var parked_gap: float = TrafficParkedIndex._parked_gap(self, car)
	if parked_gap < INF:
		var limit: float = TrafficShared.stopping_speed(
			parked_gap - profile.gap_m, profile.brake_mps2
		)
		if limit < target:
			target = limit
			car.held = Held.PARKED
	if car.held == Held.PARKED:
		# Pulling out from behind it at the turning pace, standing or not: a car
		# that changed lane only with the metres it drove would never leave.
		# Topped up to the turning pace: `_advance` moves it by what it drove.
		TrafficLaneChange._change_lane(self, car, maxf(profile.turn_mps - car.speed, 0.0) * since)
	horn.mind(car, target, for_light, since)
	car.target_mps = target
	_move(car, target, delta)


## Take `car`'s speed toward `target` for a tick and move it on.
func _move(car: Car, target: float, delta: float) -> void:
	car.braking = target < car.speed or car.speed < STOPPED_MPS
	if car.speed < target:
		car.speed = minf(target, car.speed + profile.accel_mps2 * delta)
	else:
		car.speed = maxf(target, car.speed - profile.brake_max_mps2 * delta)
	TrafficPose._advance(self, car, car.speed * delta)


## Hear `loop`'s awards, paid and practised alike: an empty cab is cut up as rudely.
func _listen(loop: FareSystem) -> void:
	if loop == null:
		return
	fares = loop
	fares.skilled.connect(_on_skilled)
	fares.practised.connect(react_to)


func _on_skilled(_fare: Fare, award: Fare.Award) -> void:
	react_to(award)


## The horns an award draws (`Q178`), whatever the car's own wait: each is one
## event, and the loop already spaces them (`crash_cool_s`, one award a pass).
## A close call: the car passed. A docked hit: every car with the taxi in its
## path, and the car struck. A near miss passes at a distance nobody honks at.
func react_to(award: Fare.Award) -> void:
	match award.skill:
		Fare.Skill.CLOSE_CALL:
			for car: Car in cars:
				if car.live and is_same(car.obstacle, award.passed):
					horn.sound(car, "close_call")
		Fare.Skill.BUMP, Fare.Skill.CRASH:
			for car: Car in cars:
				if car.live and (_struck(car) or TrafficFollow._taxi_gap(self, car) < INF):
					horn.sound(car, "hit")


## Whether `car` is near enough the taxi to be what it hit.
func _struck(car: Car) -> bool:
	if not is_instance_valid(vehicle):
		return false
	var reach: float = car.half_length + _extents[0].size.z * 0.5 + profile.struck_slack_m
	return RoadGraph.plan_distance_sq(car.pose.origin, vehicle.global_position) <= reach * reach


func _retire(car: Car) -> void:
	car.live = false
	TrafficRouted.leave_route(car)
	TrafficKnocks._unwreck(self, car)
	car.knocked = false
	retired += 1
	TrafficDraw._hide(self, car)


func _cull_for_frame() -> void:
	if profile == null or not is_inside_tree():
		return
	var camera: Camera3D = get_viewport().get_camera_3d()
	if camera == null:
		for kind: int in _shown.size():
			_batches[kind].visible_instance_count = _shown[kind].size()
		return
	var began: int = PerfClock.begin()
	TrafficDraw.cull_to(self, camera)
	PerfClock.part("traffic cull", began)


## The moving cars the near miss should look at, as `ParkedLayer.near` hands out
## its own with each one's `velocity` added (`Q175`): within `radius_m` of a
## global point, or as much further as the car covers in `look_s`, since the
## disc is sized for a parked car and one may be coming the other way.
func near_cars(point: Vector3, radius_m: float, look_s: float) -> Array[Dictionary]:
	var found: Array[Dictionary] = []
	for car: Car in cars:
		if not car.live:
			continue
		var pose: Transform3D = car.pose
		var far_x: float = pose.origin.x - point.x
		var far_z: float = pose.origin.z - point.z
		var reach_m: float = radius_m + car.speed * look_s
		if far_x * far_x + far_z * far_z > reach_m * reach_m:
			continue
		car.obstacle["transform"] = pose
		car.obstacle["velocity"] = car.slide if car.knocked else -pose.basis.z * car.speed
		found.append(car.obstacle)
	return found


## Seconds run, for a car's temper.
func clock_s() -> float:
	return _clock_s


## The mesh box `car` is drawn and collides as, in its own frame.
func extent_of(car: Car) -> AABB:
	return _extents[car.kind]


# The parts' functions under the names `verify_traffic*.gd`, the tram and the
# system's own helpers (`TrafficRouted`, `TrafficKerbside`, `TrafficHorns`) call
# them by (`Q319`): each is its part's, handed this system. A part calls
# another part itself, never through here, and a name nobody calls is not kept
# (`Q345`).


func kind_name(car: Car) -> String:
	return TrafficKinds.kind_name(self, car)


func rules_kind(car: Car) -> String:
	return TrafficKinds.rules_kind(self, car)


func read_parked(layers: Array[Node]) -> void:
	TrafficParkedIndex.read_parked(self, layers)


func parked_on(edge: int) -> Array:
	return TrafficParkedIndex.parked_on(self, edge)


func _nearest_parked(
	edge: int, along: bool, length_m: float, lane: float, car: Car, from_m: float, to_m: float
) -> float:
	return TrafficParkedIndex._nearest_parked(self, edge, along, length_m, lane, car, from_m, to_m)


func _wear_kind(car: Car, kind: int, livery: Color) -> void:
	TrafficKinds._wear_kind(self, car, kind, livery)


func _palette(table: Dictionary[String, PackedColorArray], kind: String) -> PackedColorArray:
	return TrafficKinds._palette(self, table, kind)


func live_wandering() -> int:
	return TrafficSpawn.live_wandering(self)


func _read_view() -> void:
	TrafficView._read_view(self)


func seen(foot: Vector3, radius_m: float) -> bool:
	return TrafficView.seen(self, foot, radius_m)


func placed_fade(at: Vector3) -> float:
	return TrafficView.placed_fade(self, at)


func _step_view(car: Car, here: Vector3, delta: float) -> bool:
	return TrafficView._step_view(self, car, here, delta)


static func fade_bits(fade: float) -> int:
	return TrafficView.fade_bits(fade)


func _in_ring_and_clear(at: Vector3, here: Vector3) -> bool:
	return TrafficSpawn._in_ring_and_clear(self, at, here)


func _room_behind(edge: int, along: bool, s: float, half_length: float, lane: float) -> bool:
	return TrafficSpawn._room_behind(self, edge, along, s, half_length, lane)


func _place(car: Car, edge: int, along: bool, s: float, lane: float, cruise_share: float) -> void:
	TrafficSpawn._place(self, car, edge, along, s, lane, cruise_share)


func _pick_spawn_edge() -> int:
	return TrafficSpawn._pick_spawn_edge(self)


func _redraw(car: Car, lives: int) -> void:
	TrafficKinds._redraw(self, car, lives)


func _enter(car: Car) -> void:
	TrafficPlan._enter(self, car)


func _plan_move(car: Car) -> void:
	TrafficPlan._plan_move(self, car)


static func _clear_position(
	blocks: Array[Vector2], lane_m: float, low: float, high: float, wanted: float
) -> float:
	return TrafficPlan._clear_position(blocks, lane_m, low, high, wanted)


static func turn_side(
	into: Vector3, out: Vector3, straight_deg: float, toward: Vector3 = Vector3.ZERO
) -> int:
	return TrafficPlan.turn_side(into, out, straight_deg, toward)


func _lane_goal(car: Car) -> float:
	return TrafficLaneChange._lane_goal(self, car)


func _parked_ahead(car: Car, lane: float) -> bool:
	return TrafficLaneChange._parked_ahead(self, car, lane)


func _lane_blocked(car: Car, toward: float) -> bool:
	return TrafficLaneChange._lane_blocked(self, car, toward)


static func grip_mps2() -> float:
	return TrafficKnocks.grip_mps2()


func push_inverse_mass(body: Object, normal: Vector3, at: Vector3) -> float:
	return TrafficKnocks.push_inverse_mass(self, body, normal, at)


func take_push(body: Object, impulse: Vector3, at: Vector3) -> void:
	TrafficKnocks.take_push(self, body, impulse, at)


func _centre_of(car: Car) -> Vector3:
	return TrafficKnocks._centre_of(self, car)


func _unwreck(car: Car) -> void:
	TrafficKnocks._unwreck(self, car)


static func stopping_speed(distance_m: float, brake_mps2: float) -> float:
	return TrafficShared.stopping_speed(distance_m, brake_mps2)


static func must_stop(
	light: SignalController.Light, distance_m: float, speed: float, brake_mps2: float
) -> bool:
	return TrafficShared.must_stop(light, distance_m, speed, brake_mps2)


func _gap_ahead(car: Car) -> float:
	return TrafficFollow._gap_ahead(self, car)


static func _on_path(car: Car, other: Car) -> bool:
	return TrafficFollow._on_path(car, other)


static func _merging(car: Car, other: Car) -> bool:
	return TrafficFollow._merging(car, other)


static func goes_first(side: int, id: int, other_side: int, other_id: int) -> bool:
	return TrafficGiveWay.goes_first(side, id, other_side, other_id)


func _give_way_gap(car: Car) -> float:
	return TrafficGiveWay._give_way_gap(self, car)


static func _joins_behind(car: Car, other: Car) -> bool:
	return TrafficGiveWay._joins_behind(car, other)


func _queued_past_join(car: Car) -> Car:
	return TrafficGiveWay._queued_past_join(self, car)


func _met_past_join(car: Car) -> Car:
	return TrafficGiveWay._met_past_join(self, car)


static func same_lane(one: float, two: float) -> bool:
	return TrafficShared.same_lane(one, two)


func _advance(car: Car, metres: float) -> void:
	TrafficPose._advance(self, car, metres)


static func drawn_pose(car: Car) -> Transform3D:
	return TrafficDraw.drawn_pose(car)


static func _edge_m(travel_m: float, length_m: float, along: bool) -> float:
	return TrafficShared._edge_m(travel_m, length_m, along)


func _pose_on_edge(car: Car) -> Transform3D:
	return TrafficPose._pose_on_edge(self, car)


func _pitch_on_edge(car: Car) -> float:
	return TrafficPose._pitch_on_edge(self, car)


static func lamp_bits(running: bool, braking: bool, wink: int = 0) -> int:
	return TrafficDraw.lamp_bits(running, braking, wink)


func _winking(car: Car) -> int:
	return TrafficDraw._winking(self, car)


func pulling_in(car: Car) -> bool:
	return TrafficDraw.pulling_in(self, car)


func approaching_turn(car: Car) -> bool:
	return TrafficDraw.approaching_turn(self, car)


func _take_slot(car: Car) -> void:
	TrafficDraw._take_slot(self, car)


func _drop_slot(car: Car) -> void:
	TrafficDraw._drop_slot(self, car)


func _write_instance(car: Car) -> void:
	TrafficDraw._write_instance(self, car)


static func wheel_turned(turn: float, was: Transform3D, now: Transform3D, radius: float) -> float:
	return TrafficDraw.wheel_turned(turn, was, now, radius)


func draws(car: Car) -> bool:
	return TrafficDraw.draws(self, car)


func drawn_now(car: Car) -> bool:
	return TrafficDraw.drawn_now(self, car)


func cull_to(camera: Camera3D) -> void:
	TrafficDraw.cull_to(self, camera)


func _cull_keeps(car: Car) -> bool:
	return TrafficDraw._cull_keeps(self, car)


func _meets_view(box: AABB) -> bool:
	return TrafficDraw._meets_view(self, box)
