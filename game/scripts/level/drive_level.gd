class_name DriveLevel
## Puts the car on the start line and keeps it on the map (`P0-5`, `P2-3`).
##
## The kerbs are 0.15 m and mountable by design, so leaving the road is easy.
## Until `P3-10` that meant falling out of the world, because everything that was
## not carriageway was void — the terrain was measured at 267 MB of texture
## against a 128 MB budget and left out (`P1-2`). The ground ships now, untextured
## and solid, so mounting a kerb lands on the pavement instead.
##
## This still earns its place: the region has edges, the elevated network is
## closed (`Q13`), and level -1 runs under the terrain (`Q21`). Without it,
## judging the driving means restarting the scene every time you reach one.
##
## The level root `Main` drives: `play`, `park`, `resume`, `shift_over`. It
## began as a dev harness and was `DriveHarness` until 2026-11-14. `P3-*` still
## owns real respawn rules — where the player returns to, what it costs them,
## and what the fare does meanwhile. This only decides *when* to recover;
## `VehicleController.place_at` does the work, because the state that has to be
## reset belongs to the car.
##
## `P2-3` gave it a second job: **resolving where the drive starts**, which used
## to be twelve floats on the Taxi node in `city_drive.tscn`. `RoadSpawn` does
## the work and this applies it, before reading the pose back for the fall floor.
## The order matters and is why the resolution lives here rather than in a node
## of its own — this script is on the scene root, so its `_ready` runs *after*
## every child's, and there is no arrangement of siblings that can beat it to the
## car.
extends Node3D

## The shift is over (`Q162`): the clock reached 交更 and nobody is aboard —
## the last fare delivered or walked. The total is `fares.earned_hkd`.
signal shift_over

const GeneratedBasemap = preload("res://scripts/city/generated_basemap.gd")
const GeneratedFares = preload("res://scripts/city/generated_fares.gd")
const GeneratedRegions = preload("res://scripts/city/generated_regions.gd")
const MeshMeasure = preload("res://scripts/city/mesh_measure.gd")

## How far the resolved start line may sit from the Taxi's authored transform
## before it is worth saying so, in metres.
##
## The authored transform is a fallback now, not the definition, and a fallback
## nobody looks at drifts. Reported rather than corrected: the query is right by
## construction and the literal is only there for a clone with no generated
## assets, so a gap is news about the scene file, not a fault in the spawn.
const AUTHORED_DRIFT_M: float = 1.0

## The car to catch. Assign in the scene.
## A typed node export since `P5-21`, which measured `Q119`'s null as a missing
## `node_paths=` attribute on the node line, not as the hand-authored scene.
@export var vehicle: VehicleController

## How far below its own spawn the car has to get before it counts as gone.
##
## Measured from the spawn rather than stated as a height, so this stays free of
## any particular city (CLAUDE.md hard rule 3). The margin has to clear the
## deepest road below the start line: in Wan Chai that is the Central–Wan Chai
## Bypass Tunnel, bottoming out at −9.08 m against the 6.58 m HKCEC start line,
## so 25 m leaves about **9.3 m** of headroom. ⚠️ That figure moves whenever the
## start line does — and since `P2-3` it is *resolved*, not authored, so it moves
## when the ETL republishes the fare node or the road graph, not only when
## someone edits a scene. Re-check it rather than trusting this line. It also sets how long you spend watching nothing: at this
## profile's 1.6 gravity scale, 25 m is 1.8 seconds.
@export var fall_margin_m: float = 25.0

## How far under the harbour's surface the car's origin has to be before it is
## pulled out (2026-09-25, the user's call: "reset car if fall into water").
##
## The water is a plane with no collider (`region.md`, `Water`): a car that
## leaves the quay lands on the ground the tile stage sank under it, 4 m down,
## and would sit there for ever — the fall margin above never fires, because
## the seabed is 9 m below the start line and the Bypass tunnel 16 m. Judged
## against the plane's own published level (`basemap.json`'s `water_level_m`)
## AND the sea's plan extent, never the level alone: the Cross-Harbour Tunnel
## approach runs 8 m below datum, under sea level and on dry road. One metre is
## the car's roof: the origin is at the hubs, so at 1 m under the surface the
## car is submerged, and a wheel clipping the water's edge at the quay is not.
@export var drown_depth_m: float = 1.0

## The room a reset's landing keeps from every vehicle, on each side of the
## taxi's own box; how far along the road each try moves it, and how many tries
## each way; and how soon a second reset counts as "the first did not free me".
@export var reset_clear_m: float = 0.5
@export var reset_step_m: float = 6.0
@export var reset_tries: int = 10
@export var reset_again_s: float = 15.0

## Fare node the drive starts at. See `RoadSpawn.DEFAULT_FARE_ID`.
@export var spawn_fare_id: String = RoadSpawn.DEFAULT_FARE_ID

## How far short of that stand the car starts. See `RoadSpawn.DEFAULT_SETBACK_M`.
@export var spawn_setback_m: float = RoadSpawn.DEFAULT_SETBACK_M

## The region `spawn_fare_id` belongs to — `f_001` exists in more than one
## (`P5-9d`). "" is the frame.
@export var spawn_region: String = ""

## The regions asked to hold the road under the start line before the first
## tick (`P5-6`) — every resident region's streamer, since `P5-9c`. Assign in the
## scene; a scene without one — the preview has no harness — simply skips the
## request.
@export var regions: CityRegions

## The fare loop this level runs, for `Main` to hand the HUD beside the car
## (`P3-5a`). Assign in the scene; a level without one has no fare panels.
@export var fares: FareSystem

## The rig that follows the car, snapped wherever this moves it — see
## `ChaseCamera.snap_to_target` for why the rig's own `_ready` cannot cover it.
## Assign in the scene; a scene without one skips the snap.
@export var camera_rig: ChaseCamera

## The rig round the parked car for the start menu (`P6-1`), placed by the
## page it shows (`Q164`).
## Assign in the scene; a scene without one parks the car under the chase view.
@export var attract: MenuOrbit

## Where the car stands for the start menu (`P6-1`): a fare node, resolved
## like the start line, in `spawn_region`. "" parks it on the start line
## itself. The start line is under HKCEC's podium — the menu's orbit there
## looks at a soffit — so the showroom is its own spot and `resume` brings the
## car back to the line the drive begins on.
@export var showroom_fare_id: String = ""

## The hour the boot menu is lit at, on the rig's `time_of_day`; negative
## leaves the hour the clock opens on. The showroom is the game's first frame
## and stands in HKCEC's shadow all morning (`city_drive.md`). The run's own
## hour comes back at `play`, through the clock's `restart`.
@export_range(-1.0, 1.0, 0.01) var showroom_time_of_day: float = -1.0

## The world-space fare guide (`fare_guide.gd`), hidden while the menu is up:
## it draws the pending customers' rings and the arrow, which under the menu
## are a game telling you where to go before you have pressed start. Assign
## in the scene; its own next sample shows it again on resume.
@export var guide: Node3D

## The game clock (`Q160`, `Q162`): the hour, and in a shift its end. Assign in
## the scene; a level without one has no shift to play.
@export var clock: DayClock

var _spawn: Transform3D
## The stand the run starts short of, where its first customer waits: the
## scene's until a run has been played, a drawn one after (`Q227`).
var _start_region: String = ""
var _start_fare_id: String = ""
## Whether a run has started through `play`. The first starts on the scene's line.
var _played: bool = false
var _start_rng := RandomNumberGenerator.new()
var _floor_m: float = 0.0
var _falls: int = 0
var _drownings: int = 0
## The harbour's surface, or NAN where no resident region ships a water plane
## — then nothing here can drown.
var _water_level_m: float = NAN
## Every resident region's sea, as plan triangles in the frame — three
## `Vector2` a triangle, moved by the region's offset like the minimap's are.
var _sea: PackedVector2Array = PackedVector2Array()
var _checked_for_road: bool = false
## The player's network a reset reads (`_drives_away`), built at the first one.
var _reset_router: RoadRouter = null
# Where the last reset set the car down, and when (`_clear_of_vehicles`).
var _landed: Transform3D = Transform3D.IDENTITY
var _landed_ms: int = -1


func _ready() -> void:
	var began: int = PerfClock.begin()
	_boot()
	PerfClock.boot("level", began)


func _boot() -> void:
	if vehicle == null:
		push_warning("Drive harness has no VehicleController assigned; nothing will be caught.")
		set_physics_process(false)
		return

	_start_region = spawn_region if not spawn_region.is_empty() else GeneratedRegions.selected()
	_start_fare_id = spawn_fare_id
	_start_rng.randomize()
	_spawn = _place_on_start_line()
	_floor_m = _spawn.origin.y - fall_margin_m
	_load_sea()
	_snap_camera()
	_hold_ground()
	if clock != null:
		clock.closed.connect(_on_clock_closed)
		# A run with no menu plays what the flag says; a menu's pick comes
		# through `play`.
		clock.mode = DayClock.mode_from_flag()
		clock.restart()
	if is_instance_valid(fares) and fares.usable():
		fares.finished.connect(shift_over.emit)
		_seat_start_customer()
	# A scripted driver, only where the command line asks for one (`Q328`).
	if not Autopilot.asked().is_empty():
		var pilot := Autopilot.new()
		pilot.name = "Autopilot"
		pilot.level = self
		pilot.route_name = Autopilot.asked()
		add_child(pilot)


## Start a run in `mode` from its first second (`Q162`), from the menu: the
## clock back to the opening hour, the fare loop emptied, and the car out of
## the showroom onto the start line. The first run and every one after it go
## through here, so AGAIN is the same start as START — but not the same place
## (`Q227`, the user's ask): the first run starts on the scene's line, and
## every run after it short of a stand drawn afresh.
func play(mode: DayClock.Mode) -> void:
	if clock != null:
		clock.mode = mode
		clock.restart()
	if is_instance_valid(fares) and fares.usable():
		fares.reset()
		# A draw that finds no stand leaves the line and its stand as they were.
		if not _played or not _draw_start_line():
			_seat_start_customer()
	_played = true
	if showroom_fare_id.is_empty():
		# `resume` moves the car only out of a showroom; a run after a shift
		# starts on the line all the same.
		if regions != null:
			regions.hold_ground_at(_spawn.origin)
		vehicle.place_at(_spawn)
		_snap_camera()
	resume()


## The run in play as a save (`Q253`, `Main`'s call), or null where there is
## none to save: a parked car is a menu, not a run, and a level with no fare
## loop has no books to keep.
func capture_run() -> RunSave:
	if vehicle == null or vehicle.parked or not is_instance_valid(fares) or not fares.usable():
		return null
	var run := RunSave.new()
	if clock != null:
		run.mode = clock.mode
		run.elapsed_s = clock.elapsed_s
		run.day_from_s = clock.day_from_s
		run.hour_h = clock.hour_now()
	run.pose = vehicle.global_transform
	run.books = fares.snapshot()
	run.regions = GeneratedRegions.resident()
	return run


## Go on with a saved run (`Q253`, `Main`'s call from CONTINUE): `play`'s
## counterpart. The clock is put the run's seconds into its mode, the car where
## it stood — a hand's breadth up, as a reset drops it — and the fare loop its
## books and the passenger aboard. The start line stays the boot's: the fall
## floor and a reset with no road in reach go back there, as after a `play`.
func continue_run(run: RunSave) -> void:
	if clock != null:
		clock.mode = run.mode
		clock.resume_at(run.elapsed_s, run.day_from_s)
	_played = true
	var lifted := Transform3D(
		run.pose.basis.orthonormalized(), run.pose.origin + Vector3.UP * RoadSpawn.DROP_CLEARANCE_M
	)
	if is_instance_valid(fares) and fares.usable():
		fares.restore(run.books, lifted.origin, -lifted.basis.z)
	_release(true, lifted)


## 交更: the fare loop takes no more fares and says when the last one is out.
## Under `--fares=off` there is no fare to wait for.
func _on_clock_closed() -> void:
	if is_instance_valid(fares) and fares.usable():
		fares.close()
	else:
		shift_over.emit()


## Hold the level for the start menu (`P6-1`, `Main`'s call): the pedals read
## nothing, the fare loop holds — the car boots at a stand and would be hailed
## within a second — and the rig circles the car instead of chasing it. The
## physics runs on, so the car settles onto its wheels under the menu, and the
## fall floor and the harbour still catch it.
func park() -> void:
	if vehicle == null:
		return
	vehicle.parked = true
	if guide != null:
		# Hidden AND stopped: its pulse rewrites every pending ring's
		# transform a frame, behind a menu nobody sees it through.
		guide.visible = false
		guide.set_process(false)
	_stand_in_showroom()
	# `is_instance_valid` because the loop frees itself under `--fares=off`
	# (`fare_system.gd`), and only a usable one ever had its tick turned on.
	if is_instance_valid(fares) and fares.usable():
		fares.set_physics_process(false)
	if camera_rig != null:
		camera_rig.set_physics_process(false)
		# A first-person view left the car out of the frame; the menu shows it.
		camera_rig.show_target()
	if attract != null:
		attract.begin()


## Light the parked level at `showroom_time_of_day` (`Main`'s call, at boot
## only: a menu over a finished run keeps the hour the run reached). A rig
## pinned for a frame, or with no cycle to move through, stays as it is.
func light_showroom() -> void:
	if showroom_time_of_day >= 0.0 and clock != null:
		clock.show_hour(showroom_time_of_day)


## Put the parked car's camera where the menu's page wants it (`Main`'s call),
## easing there unless `snap`.
func frame_menu(shot: MenuShot, snap: bool = false) -> void:
	if attract != null:
		attract.frame(shot, snap)


## Move the car to `showroom_fare_id`, ON the node (no setback: nobody drives
## off from here), with the road held under it first. Where it does not
## resolve the car stays on the start line, and the warning says why — the
## menu still works, over a soffit.
func _stand_in_showroom() -> void:
	if showroom_fare_id.is_empty():
		return
	var pose: RoadSpawn.Pose = RoadSpawn.at_fare_node(
		RoadGraph.shared(),
		GeneratedFares.load_fares(GeneratedFares.path(spawn_region)),
		showroom_fare_id,
		vehicle.car.ray_length_m(),
		spawn_region,
		0.0
	)
	if not pose.resolved():
		push_warning(
			"Showroom fare node did not resolve; the menu shows the start line: %s" % pose.problem
		)
		return
	if regions != null:
		regions.hold_ground_at(pose.transform.origin)
	vehicle.place_at(pose.transform)
	print("showroom: %s on edge %d (%s)" % [pose.fare_id, pose.edge_id, pose.road_name_en])


## Undo `park`: the drive as it boots without a menu. The rig is snapped, for
## `snap_to_target`'s reason — it has been circling the car, not following it.
func resume() -> void:
	_release(not showroom_fare_id.is_empty(), _spawn)


## The car off the menu: placed at `pose` first where `place`, else where it
## stands.
func _release(place: bool, pose: Transform3D) -> void:
	if vehicle == null:
		return
	vehicle.parked = false
	if guide != null:
		guide.set_process(true)
	if attract != null:
		attract.end()
	if place:
		if regions != null:
			regions.hold_ground_at(pose.origin)
		vehicle.place_at(pose)
	if camera_rig != null:
		camera_rig.set_physics_process(true)
		camera_rig.snap_to_target()
	if is_instance_valid(fares) and fares.usable():
		fares.set_physics_process(true)


## Before the first `_process`, which is when the streamer first asks where the
## camera is.
func _snap_camera() -> void:
	if camera_rig == null:
		return
	camera_rig.snap_to_target()


## Ask the streamer for the road under the start line before the first physics
## tick (`P5-6`). The road streams by tile now, and a threaded load lands a few
## frames in — frames in which the car would fall through the place the road is
## about to be, `_warn_if_there_is_no_road` would fire on an empty space, and
## every `drive.sh` timeline would shift by however long the disk took, which is
## the determinism `Q27`'s A/B frames rest on. A few small synchronous reads on
## the boot frame keep tick 1 what it was when the road was one mesh.
func _hold_ground() -> void:
	if regions == null:
		return
	regions.hold_ground_at(_spawn.origin)


## Move the car onto the resolved start line, and report where that turned out
## to be.
##
## Where it does not resolve the car is left on its authored transform, which is
## returned instead. Falling back rather than refusing, because
## `assets/generated/` is gitignored and a fresh clone has neither graph nor fare
## nodes. There is nothing to drive on either — `_warn_if_there_is_no_road`
## catches that a tick later — so the fallback is about leaving the camera
## somewhere sensible while the real message gets read, not about pretending the
## spawn worked.
func _place_on_start_line() -> Transform3D:
	var authored: Transform3D = vehicle.global_transform

	# A local: the graph is wanted for this one query and nothing here reads it
	# again. `road_graph_overlay.gd` in this same scene holds its own reference,
	# and `RoadGraph.shared()` is what makes that one parse rather than two.
	var graph: RoadGraph = RoadGraph.shared()
	var pose: RoadSpawn.Pose = RoadSpawn.at_fare_node(
		graph,
		GeneratedFares.load_fares(GeneratedFares.path(spawn_region)),
		spawn_fare_id,
		vehicle.car.ray_length_m(),
		spawn_region,
		spawn_setback_m
	)
	if not pose.resolved():
		push_warning(
			(
				"Spawn falling back to the Taxi's authored transform: %s. %s"
				% [pose.problem, GeneratedFares.missing_hint()]
			)
		)
		return authored

	# The acceptance criterion, asserted where the car is actually placed rather
	# than only in the verify tool. `is_equal_approx` and not `==`: the basis is
	# built from a normalised direction and comes back through float32 rounding.
	assert(
		(-pose.transform.basis.z).is_equal_approx(pose.forward),
		"Spawn basis does not face the edge it was built from — see RoadSpawn.basis_facing."
	)
	if not pose.agrees_with_published():
		push_warning(
			(
				"Fare node '%s' publishes edge %d but the graph query returned %d; the two documents may be from different runs."
				% [pose.fare_id, pose.published_edge_id, pose.stand_edge_id]
			)
		)

	vehicle.place_at(pose.transform)
	_report_spawn(pose, authored)
	return pose.transform


## A customer waits at the stand the car starts behind (`Q203`): the game
## starts when the player pulls forward into a fare, as `Q142` set it.
func _seat_start_customer() -> void:
	if not fares.wait_at(_start_region, _start_fare_id):
		push_warning(
			(
				"No customer waits at the start stand %s/%s: not a pickup, or it reaches nowhere."
				% [_start_region, _start_fare_id]
			)
		)


## Move the start line short of another stand, drawn uniformly from the fare
## loop's published pickups in every resident region, and seat its customer
## (`Q227`). A stand is passed over where `RoadSpawn.starts_a_run` refuses the
## line or nobody can be seated there, and the one the last run started at is
## never drawn twice running. False, with the line where it was and nobody
## seated, where no stand will do. The car is not moved: `resume` does that.
##
## The fall floor stays the boot line's. It is a height nothing drivable is
## under, and one measured from a start on a flyover would rise into the tunnel.
func _draw_start_line() -> bool:
	var graph: RoadGraph = RoadGraph.shared()
	var ride: float = vehicle.car.ray_length_m()
	var reach: float = fares.hail_radius_m()
	var stands: Array[Fare.Stop] = fares.published_pickups()
	while not stands.is_empty():
		var stand: Fare.Stop = stands.pop_at(_start_rng.randi_range(0, stands.size() - 1))
		if stand.region == _start_region and stand.id == _start_fare_id:
			continue
		var pose: RoadSpawn.Pose = RoadSpawn.at_node(
			graph, stand.node, stand.id, ride, stand.region, spawn_setback_m
		)
		if not RoadSpawn.starts_a_run(graph, pose, reach):
			continue
		if not fares.wait_at(stand.region, stand.id):
			continue
		_start_region = stand.region
		_start_fare_id = stand.id
		_spawn = pose.transform
		_say_start_line(stand.key(), pose)
		return true
	return false


func _say_start_line(stand: String, pose: RoadSpawn.Pose) -> void:
	print(
		(
			"start line: %s on edge %d (%s), facing %.1f° — %s"
			% [
				stand,
				pose.edge_id,
				pose.road_name_en,
				CityManifest.bearing_deg(pose.forward),
				pose.transform.origin
			]
		)
	)


func _report_spawn(pose: RoadSpawn.Pose, authored: Transform3D) -> void:
	_say_start_line(pose.fare_id, pose)
	# Both halves of the clearance answer, in one place: the car is placed either
	# way — `RoadSpawn` says why it does not move it — and this is where a player
	# would otherwise find out by driving into it. After the line above rather
	# than before, so the complaint follows the line that says where. The second
	# branch is not a fault: the car fits where it stands, and an edge a car
	# cannot get down the whole of is news about the drive ahead.
	if pose.blocked():
		push_warning(
			(
				"The start line stands where only %.2f m is clear of the %.2f m lane a car needs (edge %d, %s). Rebuild the region, or start somewhere else with spawn_fare_id."
				% [pose.clear_width_m, pose.lane_width_m, pose.edge_id, pose.road_name_en]
			)
		)
	elif not pose.edge_passable:
		print(
			(
				"  %.2f m clear here, but edge %d is blocked somewhere along it — the way ahead may not be drivable"
				% [pose.clear_width_m, pose.edge_id]
			)
		)
	var drift: float = authored.origin.distance_to(pose.transform.origin)
	if drift > AUTHORED_DRIFT_M:
		print(
			(
				"  the Taxi's authored transform is %.2f m from it — it is only a fallback, but it has drifted"
				% drift
			)
		)


func _physics_process(_delta: float) -> void:
	if not _checked_for_road:
		_checked_for_road = true
		_warn_if_there_is_no_road()
	if vehicle.global_position.y <= _floor_m:
		_falls += 1
		print("fell out of the world (%d); back to the start line" % _falls)
		vehicle.place_at(_spawn)
		_snap_camera()
		return
	if _in_the_harbour(vehicle.global_position):
		_drownings += 1
		_pull_out()


## Every resident region's water (`basemap.json`) and the level it is drawn at,
## read once: the plane never moves. A region with no plane contributes no
## triangles, and a bundle with none leaves `_water_level_m` NAN.
func _load_sea() -> void:
	var graph: RoadGraph = RoadGraph.shared()
	for region: String in GeneratedRegions.resident():
		var manifest: CityManifest = CityManifest.shared(region)
		if manifest == null or manifest.water_path.is_empty():
			continue
		var document: Dictionary = GeneratedBasemap.load_basemap(manifest.basemap_path)
		if document.is_empty() or document.get("water_level_m") == null:
			continue
		# One city, one sea: every region publishes the same level, and the first
		# read is the one held.
		if is_nan(_water_level_m):
			_water_level_m = float(document["water_level_m"])
		var offset: Vector3 = graph.region_offset(region)
		for triangle: Variant in document.get("water", []):
			if not triangle is Array or (triangle as Array).size() != 6:
				continue
			var flat: Array = triangle
			for corner: int in 3:
				_sea.append(
					Vector2(
						offset.x + float(flat[corner * 2]), offset.z + float(flat[corner * 2 + 1])
					)
				)


## Under the surface by `drown_depth_m` AND over the sea in plan. The depth
## gate first: it is one compare a tick, and the triangle walk runs only for a
## car that is already below sea level — the tunnel approach, or the harbour.
func _in_the_harbour(at: Vector3) -> bool:
	if is_nan(_water_level_m) or at.y > _water_level_m - drown_depth_m:
		return false
	var plan := Vector2(at.x, at.z)
	for first: int in range(0, _sea.size(), 3):
		if Geometry2D.point_is_inside_triangle(plan, _sea[first], _sea[first + 1], _sea[first + 2]):
			return true
	return false


## The player's own way out of a place the car cannot drive out of (`Q229`,
## the pause's RESET CAR): back onto the nearest road as from the harbour. The
## fare aboard, its clock and the meter are untouched — the time lost is the
## cost.
func recover() -> void:
	if vehicle == null:
		return
	var edge_id: int = _back_onto_road()
	print("reset by the player; back onto %s" % _named(edge_id))


func _pull_out() -> void:
	var edge_id: int = _back_onto_road()
	print("in the harbour (%d); back onto %s" % [_drownings, _named(edge_id)])


func _named(edge_id: int) -> String:
	return "the start line" if edge_id < 0 else "edge %d" % edge_id


## Back onto the nearest road the car can drive away down, in its lane and
## facing the way the car was going, dropped from the spawn's own height; the
## start line where no such road is within reach — a car 300 m out in the
## harbour has no nearest street worth the name. Returns the edge taken, -1 for
## the start line.
##
## 🔴 **Not the nearest road** (the user's ask, 2026-11-17: "always place me
## into some center of a road that i can always drive and not stuck").
## `nearest_edge` answers on a blocked edge by design, and the nearest road to
## a wedged car is often the one it is wedged beside: an alley a wall stands
## across, or a stretch nothing leads out of. `_drives_away` is the bar.
func _back_onto_road() -> int:
	var graph: RoadGraph = RoadGraph.shared()
	var heading: Vector3 = -vehicle.global_transform.basis.z
	var accept: Callable = _drives_away()
	var hit: RoadGraph.Hit = graph.nearest_edge(
		vehicle.global_position, heading, RoadGraph.NEAREST_REACH_M, accept
	)
	# Turned round where the way the car faced ends at nothing — a street the
	# region clips, its barrier a car's length ahead — and the other way leads
	# on. Never on a one-way: its direction is the edge's, not the asker's.
	if (
		hit.edge_id >= 0
		and not hit.one_way
		and not _leads_on(hit.edge_id, hit.along)
		and _leads_on(hit.edge_id, not hit.along)
	):
		hit = graph.nearest_edge(
			vehicle.global_position, -hit.forward, RoadGraph.NEAREST_REACH_M, accept
		)
	hit = _clear_of_vehicles(graph, hit, accept)
	var pose: Transform3D = _spawn
	if hit.edge_id >= 0:
		var lift: float = vehicle.car.ray_length_m() + RoadSpawn.DROP_CLEARANCE_M
		pose = Transform3D(RoadSpawn.basis_facing(hit.forward), hit.lane_centre + Vector3.UP * lift)
	if regions != null:
		regions.hold_ground_at(pose.origin)
	vehicle.place_at(pose)
	_snap_camera()
	_landed = pose
	_landed_ms = Time.get_ticks_msec()
	return hit.edge_id


## `hit` moved along its road until the taxi's box stands clear of the traffic,
## the trams and the parked vehicles (`RoadSpawn.clear_landing`). A reset asked
## again within `reset_again_s`, the car still within a step of where the last
## one set it down, reads that landing as taken too: it did not free the car.
func _clear_of_vehicles(graph: RoadGraph, hit: RoadGraph.Hit, accept: Callable) -> RoadGraph.Hit:
	if hit.edge_id < 0:
		return hit
	var box: AABB = MeshMeasure.local_bounds(vehicle).grow(reset_clear_m)
	var standing: Array[Dictionary] = FareSystem.obstacles_near(
		get_tree(),
		hit.lane_centre,
		reset_step_m * float(reset_tries) + RoadGraph.NEAREST_REACH_M,
		0.0
	)
	var since_s: float = float(Time.get_ticks_msec() - _landed_ms) / 1000.0
	if (
		_landed_ms >= 0
		and since_s < reset_again_s
		and RoadGraph.plan_distance(vehicle.global_position, _landed.origin) < reset_step_m
	):
		standing.append({"transform": _landed, "extent": box})
	return RoadSpawn.clear_landing(graph, hit, accept, box, standing, reset_step_m, reset_tries)


## Whether driving `edge_id` its `along` way arrives at another road, in the
## player's network: a U-turn at the far end is not somewhere to go.
func _leads_on(edge_id: int, along: bool) -> bool:
	for move: Vector2i in _reset_router.moves_from(edge_id, along):
		if move.x != edge_id:
			return true
	return false


## Whether a reset may set the car down on an edge, as `nearest_edge`'s
## `accept`. Two bars, each read by its own predicate (`Q19`):
##
## - **a whole lane clear along all of it** (`RoadGraph.is_routable`, the lane
##   bar): the car lands in its lane centre and must fit there with room to
##   turn, so the wider bar, not the car's own;
## - **joined to the run's start line in the player's network**
##   (`RoadRouter.Profile.player()`: the car bar, no rule kept), which is what
##   refuses a clear street nothing leads out of. ⚠️ Not the legal network:
##   one-ways and turn bans leave 8 edges that lead to the HKCEC line, and a
##   car that may break every rule is not stuck on the other 944. Skipped
##   where the line's own road is not in the network, so it never empties the
##   answer.
##
## One search a reset (`RoadRouter.distances_to`, 2.5 ms measured), on a button
## and a drowning, never a tick. The router is kept: its build is the cost.
func _drives_away() -> Callable:
	var graph: RoadGraph = RoadGraph.shared()
	if _reset_router == null:
		_reset_router = RoadRouter.new(graph, RoadRouter.Profile.player())
	var home: int = graph.nearest_edge(_spawn.origin).edge_id
	var joined: Dictionary = _reset_router.distances_to(home)
	return func(edge_id: int) -> bool:
		if not graph.is_routable(edge_id):
			return false
		return joined.is_empty() or edge_id == home or joined.has(edge_id)


## Stop before the car falls for ever on a clone where the ETL has not been run.
##
## `assets/generated/` is gitignored, so a fresh checkout has no road chunks and
## therefore no collider at all — the car would drop through the start line,
## respawn, and drop again every two seconds with nothing on screen to explain
## why. Checked once, on the first tick, because the physics space has nothing
## to query during `_ready`.
func _warn_if_there_is_no_road() -> void:
	var query := PhysicsRayQueryParameters3D.new()
	query.from = _spawn.origin
	query.to = _spawn.origin + Vector3.DOWN * fall_margin_m
	query.exclude = [vehicle.get_rid()]
	if not get_world_3d().direct_space_state.intersect_ray(query).is_empty():
		return

	push_warning("Nothing under the start line. " + CityManifest.road_missing_hint())
	set_physics_process(false)
