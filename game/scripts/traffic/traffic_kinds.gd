class_name TrafficKinds
extends RefCounted
## The fleet's kinds (`Q183`, `Q186`): whether a table can carry traffic, the
## library each kind's mesh and batch are read from, and the kind, licence and
## livery a car wears for a spawn.
##
## Moved whole out of `traffic_system.gd` (`Q319`), statement for statement: static,
## handed the system whose members it reads and writes, so nothing here keeps
## state. 🔴 A roll stays on `system._rng` in the order it was drawn in — one more
## moves every later car — and `verify_traffic.gd` still calls these through
## `TrafficSystem`'s forwarders. `profile`, `graph`, `router` and `cars` are read
## into a local where a function names one twice: none is assigned after `setup`.

const ParkedRoster = preload("res://scripts/city/parked_roster.gd")


## False, with a pushed reason, where a value is zero or negative.
static func usable(table: TrafficProfile) -> bool:
	var required: Dictionary[String, float] = {
		"cars": float(table.cars),
		"spawn_min_m": table.spawn_min_m,
		"spawn_max_m": table.spawn_max_m - table.spawn_min_m,
		"retire_m": table.retire_m - table.spawn_max_m,
		"spawn_clear_m": table.spawn_clear_m,
		"spawn_seen_min_m": table.spawn_seen_min_m - table.spawn_min_m,
		"retire_unseen_s": table.retire_unseen_s,
		"retire_far_margin_m": table.retire_far_margin_m,
		"fade_in_s": table.fade_in_s,
		"fade_out_s": table.fade_out_s,
		"cruise_of_limit": table.cruise_of_limit,
		"turn_mps": table.turn_mps,
		"accel_mps2": table.accel_mps2,
		"brake_mps2": table.brake_mps2,
		"brake_max_mps2": table.brake_max_mps2 - table.brake_mps2,
		"gap_m": table.gap_m,
		"look_m": table.look_m,
		"follow_heading_deg": table.follow_heading_deg,
		"turn_span_m": table.turn_span_m,
		"lane_change_m": table.lane_change_m,
		"lane_steer_m": table.lane_steer_m,
		"straight_deg": table.straight_deg,
		"pass_look_m": table.pass_look_m,
		"side_clear_m": table.side_clear_m,
		"give_way_look_m": table.give_way_look_m,
		"horn_voices": float(table.horn_voices),
		"horn_range_m": table.horn_range_m,
		"horn_repeat_s": table.horn_repeat_s,
		"horn_after_s": table.horn_after_s,
		"horn_cut_mps": table.horn_cut_mps,
		"horn_pitch_spread": table.horn_pitch_spread,
		"horn_temper_step": table.horn_temper_step,
		"horn_temper_max": table.horn_temper_max,
		"horn_temper_s": table.horn_temper_s,
		"kinds": float(table.kinds.size()),
		"fleet_by_hour": float(table.fleet_by_hour.size()),
		"taxi_for_hire": table.taxi_for_hire,
		"react_s": table.react_s,
		"recover_after_s": table.recover_after_s,
		"recover_radius_m": table.recover_radius_m,
		"recover_heading_deg": table.recover_heading_deg,
		"recover_ahead_m": table.recover_ahead_m,
		"recover_clear_m": table.recover_clear_m,
		"buses": float(table.buses),
		"dwell_s": table.dwell_s,
		"dwell_reach_m": table.dwell_reach_m,
		"pull_out_m": table.pull_out_m,
		"kerb_stop_every_m": table.kerb_stop_every_m,
		"kerb_dwell_s": table.kerb_dwell_s,
		"kerb_unlawful_share": table.kerb_unlawful_share,
		"spawn_main_weight": table.spawn_main_weight,
		"thin_every": float(table.thin_every),
		"thin_beyond_m": table.thin_beyond_m,
		"cull_margin_m": table.cull_margin_m,
	}
	var hourly: Array[PackedFloat32Array] = [table.fleet_by_hour]
	hourly.append_array(table.kinds.values())
	for table_row: PackedFloat32Array in hourly:
		if table_row.size() != TrafficProfile.HOURS:
			push_error(
				(
					"TrafficSystem: %s has an hourly table of %d entries, not %d"
					% [table.resource_path, table_row.size(), TrafficProfile.HOURS]
				)
			)
			return false
	for hour: int in TrafficProfile.HOURS:
		var drawn: float = 0.0
		for by_hour: PackedFloat32Array in table.kinds.values():
			drawn += by_hour[hour]
		if drawn <= 0.0:
			push_error("TrafficSystem: %s draws no kind at %02d:00" % [table.resource_path, hour])
			return false
	for reason: String in TrafficHorns.HORN_REASONS:
		if not (
			table.horn_count.has(reason)
			and table.horn_press_s.has(reason)
			and table.horn_gap_s.has(reason)
		):
			push_error(
				"TrafficSystem: %s has no horn pattern for %s" % [table.resource_path, reason]
			)
			return false
	return not TuningTable.any_zero(table, required, "TrafficSystem", "no traffic will run")


static func _load_library(system: TrafficSystem) -> bool:
	var profile: TrafficProfile = system.profile
	var packed := load(TrafficSystem.LIBRARY_PATH) as PackedScene
	if packed == null:
		push_error("TrafficSystem: %s did not load as a scene" % TrafficSystem.LIBRARY_PATH)
		return false
	var library: Node3D = packed.instantiate()
	var found: Dictionary[String, Mesh] = {}
	for node: Node in library.find_children("*", "MeshInstance3D", true, false):
		var mesh_node := node as MeshInstance3D
		if mesh_node.mesh != null:
			found[String(mesh_node.name)] = mesh_node.mesh
	library.free()
	for kind: String in profile.kinds:
		var by_hour: PackedFloat32Array = profile.kinds[kind]
		if not found.has(kind) or Array(by_hour).max() <= 0.0:
			push_warning(
				"TrafficSystem: no mesh %s in %s; skipped" % [kind, TrafficSystem.LIBRARY_PATH]
			)
			continue
		_add_kind(system, kind, found[kind], by_hour)
	if system._kinds.is_empty():
		push_error(
			(
				"TrafficSystem: none of %s is in %s"
				% [profile.kinds.keys(), TrafficSystem.LIBRARY_PATH]
			)
		)
		return false
	var taxi: int = system._kinds.find(profile.taxi_kind)
	if taxi >= 0:
		system._licence_kinds[profile.taxi_kind] = taxi
		for region: String in system.fleet_mix.licence_mixes:
			for mesh: String in system.fleet_mix.licence_mixes[region]:
				if system._licence_kinds.has(mesh):
					continue
				if not found.has(mesh):
					push_warning(
						(
							"TrafficSystem: no licence mesh %s in %s"
							% [mesh, TrafficSystem.LIBRARY_PATH]
						)
					)
					continue
				# Never drawn by `_pick_kind`: only a taxi's spawn region wears it.
				system._licence_kinds[mesh] = _add_kind(
					system, mesh, found[mesh], PackedFloat32Array()
				)
	if system.bus_routes != null:
		for route: BusRoutes.Route in system.bus_routes.routes:
			if system._routed_kinds.has(route.kind):
				continue
			if not found.has(route.kind):
				push_warning(
					(
						"TrafficSystem: no route mesh %s in %s"
						% [route.kind, TrafficSystem.LIBRARY_PATH]
					)
				)
				continue
			var known: int = system._kinds.find(route.kind)
			# Weight 0: `_pick_kind` never draws a kind only a route runs.
			system._routed_kinds[route.kind] = (
				known
				if known >= 0
				else _add_kind(system, route.kind, found[route.kind], PackedFloat32Array())
			)
	VehicleLampsProfile.wire_blink(system._meshes)
	for extent: AABB in system._extents:
		system._reach_m = maxf(system._reach_m, extent.size.z * 0.5)
	# `instance_count` allocates the buffer and clears it, so it is grown car by
	# car in `setup` before any transform or livery is written.
	return true


## One drawn kind and its batch, at its weight by clock hour — none for a kind
## only a licence or a route wears; its index.
static func _add_kind(
	system: TrafficSystem, kind: String, mesh: Mesh, by_hour: PackedFloat32Array
) -> int:
	system._kinds.append(kind)
	system._meshes.append(mesh)
	system._extents.append(mesh.get_aabb())
	system._wheel_radii.append(VehicleBodyBatch.wheel_radius_m(mesh))
	system.fleet_mix.add_kind(by_hour)
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.use_custom_data = true
	# White, written in `setup` once the batch is sized (`PropBatch.batch`):
	# the web build's renderer draws an unwritten instance colour as black.
	multi.use_colors = true
	# Lamps from `INSTANCE_CUSTOM.a`, not the instance uniforms (`VehicleBodyBatch`).
	multi.mesh = VehicleBodyBatch.batched(mesh)
	system._batches.append(multi)
	system._shown.append([])
	return system._kinds.size() - 1


## Light the roof sign or not for this spawn, show the licence `car`'s spawn
## region draws, and hide the one it wore.
static func _wear_licence(system: TrafficSystem, car: TrafficSystem.Car) -> void:
	if not car.taxi:
		return
	car.for_hire = system.fleet_mix.for_hire_of(car.id, car.lives)
	# The sign may have changed with the lamps not: write the datum afresh.
	car.written = -1
	if system._licence_kinds.size() < 2:
		return
	var mesh: String = system.fleet_mix.licence_of(
		system.graph.region_of(car.edge), car.id, car.lives
	)
	var kind: int = system._licence_kinds.get(mesh, system._licence_kinds[system.profile.taxi_kind])
	if kind == car.kind:
		return
	TrafficDraw._change_kind(system, car, kind)


## Which licence `car` wears, by mesh name.
static func kind_name(system: TrafficSystem, car: TrafficSystem.Car) -> String:
	return system._kinds[car.kind]


## The kind a rule reads `car` as: every taxi is `taxi_kind` whatever licence's
## mesh it wears (`_wear_licence` swaps `car.kind` to `taxi_nt` or
## `taxi_lantau`), so a green taxi stops at the kerb and honks as a red one does.
static func rules_kind(system: TrafficSystem, car: TrafficSystem.Car) -> String:
	return system.profile.taxi_kind if car.taxi else system._kinds[car.kind]


## Show `car` as `kind`, from that kind's slot, at that kind's size and mass, in
## `livery`.
static func _wear_kind(
	system: TrafficSystem, car: TrafficSystem.Car, kind: int, livery: Color
) -> void:
	if kind != car.kind:
		TrafficDraw._change_kind(system, car, kind)
	var extent: AABB = system._extents[kind]
	car.half_length = extent.size.z * 0.5
	car.half_width = extent.size.x * 0.5
	(car.shape.shape as BoxShape3D).size = extent.size
	car.shape.position = extent.get_center()
	car.obstacle["extent"] = extent
	if system._parked_profile != null:
		car.mass_kg = system._parked_profile.masses_kg.get(system._kinds[kind], car.mass_kg)
	car.taxi = not car.routed and system._kinds[kind] == system.profile.taxi_kind
	car.livery = livery
	car.written = -1


## The colours `kind` wears: `table`'s own (a wandering or a route livery), else the
## parked roster's palette for it, else none.
static func _palette(
	system: TrafficSystem, table: Dictionary[String, PackedColorArray], kind: String
) -> PackedColorArray:
	if table.has(kind):
		return table[kind]
	if system._parked_profile != null:
		return system._parked_profile.liveries.get(kind, PackedColorArray())
	return PackedColorArray()


## Draw idle `car` afresh for its `lives`th spawn (`Q186`; `car.lives` is not yet
## counted up) and wear it, before the spawn's checks read its size. Its first
## life keeps the kind `setup` drew; a draw of the kind it wears changes nothing,
## so a spawn that fails its checks and is tried again keeps what it was drawn.
static func _redraw(system: TrafficSystem, car: TrafficSystem.Car, lives: int) -> void:
	var kind: int = system.fleet_mix.kind_for(car.id, lives)
	if kind == car.kind:
		return
	# Off its id and lives, as the kind is: never `_rng`.
	var livery_seed: int = hash(Vector2i(car.id, lives)) & 0xFFFF
	var palette: PackedColorArray = _palette(
		system, system.profile.wander_liveries, system._kinds[kind]
	)
	_wear_kind(system, car, kind, ParkedRoster.livery(livery_seed, palette))
