## `verify_fares.gd`'s checks of the skills: the drift, the near miss, the
## sparks, the close call and the practice. Moved here whole so each file can
## be read in one piece (`Q319`). Not a tool: `verify_fares.gd` extends this
## and is what runs.
extends "res://tools/verify_tool.gd"

const FareSystemScript = preload("res://scripts/fares/fare_system.gd")
## One tick that is also one graph sample at the shipped 5 Hz, and exact in
## binary so a dwell of 1.0 s is reached on the fourth tick and not the fifth.
const TICK_S: float = 0.25
## Well under the shipped `stop_below_kph` (5 kph is 1.39 m/s), and well over.
const CRAWL: float = 0.5
const FAST: float = 10.0
## A run at speed for the distance skill: 12.5 m a tick, so a 200 m unit is
## 16 ticks and exact in binary.
const RUN: float = 50.0
## The draw every seeded system in this file uses, so two of them agree.
const SEED: int = 7
## Somewhere no fare node is: the pools are inside the region and this is not.
const FAR_AWAY := Vector3(-100000.0, 0.0, -100000.0)

## The car's plan half-extents handed to `setup` — a Crown Comfort's
## (1.695 x 4.7 m), as `FareSystem._ready` reads them off the taxi's meshes.
const CAR_HALF_M := Vector2(0.8475, 2.35)
## A parked car's extent in its own frame, as the roster's `car_a` imports:
## 1.8 m wide, 4.5 m long, nose at -Z, on the ground.
const PARKED_EXTENT := AABB(Vector3(-0.9, 0.0, -2.25), Vector3(1.8, 1.42, 4.5))
## A pass at 54 km/h, over `near_miss_min_kph`.
const PASS_MPS: float = 15.0
## A row of parked cars nose to tail: `PARKED_EXTENT`'s 4.5 m and a 1.5 m gap,
## more of them than `near_miss_look_s` reaches at `PASS_MPS`, and the gap
## between two rows long enough to pull back into line and swerve again.
const ROW_PITCH_M: float = 6.0
const ROW_CARS: int = 6
const ROW_GAP_M: float = 30.0

var _graph: RoadGraph = null
var _region: String = ""
var _fares: Dictionary = {}
var _profile: FareProfile = null
var _tariff: FareTariff = null
var _skills: SkillProfile = null
## `HandlingProfile.drift_slip_threshold_deg`: the one number the skills read
## from the handling table (`Q84`).
var _slip_threshold_deg: float = 0.0
## How many times `skilled` fired on the system under test.
var _skilled: int = 0
## How many times `practised` fired, and the last award it carried.
var _practised: int = 0
var _last_practice: Fare.Award = null
## How many times a system under `_check_close` said `finished`.
var _closes: int = 0
## Every `drift_tier_changed` the system under test emitted, in order.
var _tiers: Array[int] = []


## The skills (`P3-49`): each dwell from both sides, a slide that ends
## forfeits its unpaid part, the early arrival on both sides of its share, a
## bail forfeits every award, and the mutations that prove each check is live.
func _check_skills() -> void:
	# A zeroed skill table is an inert system, named, never a literal.
	var zeroed: SkillProfile = _skills.duplicate()
	zeroed.drift_hkd = 0.0
	var inert: FareSystem = _system_with({"nodes": []}, _profile, zeroed, SEED)
	_expect(not inert.usable(), "skills", "mutation caught: a zero drift_hkd is an inert system")
	inert.free()
	var flat: SkillProfile = _skills.duplicate()
	flat.drift_step_hkd = 0.0
	var unstepped: FareSystem = _system_with({"nodes": []}, _profile, flat, SEED)
	_expect(not unstepped.usable(), "skills", "and so is a zero drift_step_hkd")
	unstepped.free()
	var unhandled: FareSystem = FareSystemScript.new()
	unhandled.setup(
		_graph,
		{_region: {"nodes": []}},
		_profile,
		_tariff,
		_skills,
		0.0,
		RandomNumberGenerator.new(),
		CAR_HALF_M
	)
	_expect(not unhandled.usable(), "skills", "and so is a zero drift threshold")
	unhandled.free()

	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "skills", "SKIP: no pickup on this region alone to drive from")
		return

	# The speed skill can never tick faster than the meter: its unit is at
	# least the tariff's (the user's call).
	_expect(
		_skills.speed_hold_m >= _tariff.step_m,
		"skills",
		(
			"speed_hold_m (%.0f m) is at least the tariff's step_m (%.0f m)"
			% [_skills.speed_hold_m, _tariff.step_m]
		)
	)

	# Aboard, out on the road, nothing earned yet — and the tip says so: the
	# seconds left are priced at the door, never live (the user's call).
	var system: FareSystem = _system(_fares, _profile, SEED)
	_skilled = 0
	system.skilled.connect(_count_skilled)
	_tick(system, pickup.point, CRAWL, 5)
	_expect(system.state == FareSystem.State.CARRYING, "skills", "carrying, to earn on")
	_expect(
		is_zero_approx(system.fare.tip_hkd) and is_zero_approx(system.fare.time_hkd),
		"skills",
		(
			"carrying with nothing earned, the live tip is 0 — the time is not in it (HK$%.2f)"
			% system.fare.tip_hkd
		)
	)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	var repeat_ticks: int = int(ceil(_skills.drift_s / TICK_S))
	_slide(system, FAST, threshold - 1.0, drift_ticks * 3)
	_expect(
		system.fare.awards.is_empty() and _skilled == 0,
		"skills",
		"a degree under the threshold, however long, is not a drift"
	)
	_slide(system, FAST, 180.0, drift_ticks * 3)
	_slide(system, FAST, FareSystem.REVERSED_SLIP_DEG + 1.0, drift_ticks * 3)
	_expect(
		system.fare.awards.is_empty() and _skilled == 0,
		"skills",
		"reversing, straight or turning, reads over 90° of slip and is not a drift"
	)
	# A tracker of its own, so the award it pays shifts none of the counts below.
	var sideways := SkillTracker.new(_skills, threshold)
	var sideways_paid: int = 0
	for _tick_index: int in drift_ticks:
		sideways_paid += sideways.tick(FAST, FareSystem.REVERSED_SLIP_DEG, TICK_S).size()
	_expect(
		sideways_paid == 1,
		"skills",
		"a slide at 90° of slip, the car square to its travel, is still a drift and pays"
	)
	if repeat_ticks < drift_ticks:
		_slide(system, FAST, threshold, repeat_ticks)
		_slide(system, FAST, 0.0, 1)
		_expect(
			system.fare.awards.is_empty(),
			"skills",
			"a slide as long as drift_s but short of drift_min_s is a tap and pays nothing"
		)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_expect(system.fare.awards.is_empty(), "skills", "one tick short of drift_min_s pays nothing")
	_slide(system, FAST, threshold, 1)
	_expect(
		(
			system.fare.awards.size() == 1
			and system.fare.awards[0].skill == Fare.Skill.DRIFT
			and is_equal_approx(system.fare.awards[0].hkd, _skills.drift_hkd)
			and is_equal_approx(system.fare.skills_hkd, _skills.drift_hkd)
			and _skilled == 1
		),
		"skills",
		"the tick that reaches drift_min_s AT the threshold pays drift_hkd into the tip, once, and says so"
	)
	_expect(
		(
			is_equal_approx(system.fare.tip_hkd, _skills.drift_hkd)
			and is_zero_approx(system.fare.time_hkd)
		),
		"skills",
		"and the live tip is the skill alone"
	)
	_expect(
		(
			is_zero_approx(FareSystem.tip_of(3.0, -5.0))
			and is_equal_approx(FareSystem.tip_of(3.0, -2.0), 1.0)
		),
		"skills",
		"a penalty docks the tip and floors it at zero, never below"
	)
	_slide(system, FAST, threshold + 20.0, repeat_ticks - 1)
	_expect(system.fare.awards.size() == 1, "skills", "one tick short of drift_s, still once")
	_slide(system, FAST, threshold + 20.0, 1)
	_expect(
		(
			system.fare.awards.size() == 2
			and _skilled == 2
			and is_equal_approx(
				system.fare.awards[1].hkd, _skills.drift_hkd + _skills.drift_step_hkd
			)
		),
		"skills",
		"held another drift_s, the same slide pays again, drift_step_hkd more than the first"
	)
	_slide(system, FAST, threshold, repeat_ticks)
	_expect(
		(
			system.fare.awards.size() == 3
			and is_equal_approx(
				system.fare.awards[2].hkd, _skills.drift_hkd + 2.0 * _skills.drift_step_hkd
			)
		),
		"skills",
		"and the third pays a step more again: the slide's money grows faster than its length"
	)
	_slide(system, FAST, 0.0, 1)
	_slide(system, FAST, threshold, drift_ticks)
	_expect(
		(
			system.fare.awards.size() == 4
			and is_equal_approx(system.fare.awards[3].hkd, _skills.drift_hkd)
		),
		"skills",
		"a new slide starts again at drift_hkd: the step is one slide's, never carried over"
	)
	_slide(system, FAST, 0.0, 1)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_slide(system, FAST, 0.0, 1)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_expect(
		system.fare.awards.size() == 4,
		"skills",
		"a slide that ends forfeits its unpaid dwell: two short slides are not one long one"
	)
	_slide(system, FAST, 0.0, 1)
	var tip_before: float = system.fare.tip_hkd
	_slide(system, FAST, 0.0, 8)
	_expect(
		is_equal_approx(system.fare.tip_hkd, tip_before) and tip_before > 0.0,
		"skills",
		"two seconds of clock later the live tip has not moved: it never falls with the time"
	)

	# Delivered: the time is priced at the door and the early arrival joins
	# it there, so the tip is the time plus every skill.
	var destination: Fare.Stop = system.fare.destination
	var skills_before: float = system.fare.skills_hkd
	var remaining_before: float = system.fare.remaining_s
	_tick(system, destination.point, CRAWL, 1)
	_expect(system.deliveries == 1, "skills", "delivered")
	_expect(
		(
			system.fare.awards.size() == 5
			and system.fare.awards[4].skill == Fare.Skill.EARLY
			and is_equal_approx(system.fare.skills_hkd, skills_before + _skills.early_hkd)
			and _skilled == 5
		),
		"skills",
		"the early arrival is paid at the door, last, and announced"
	)
	_expect(
		is_equal_approx(system.fare.time_hkd, (remaining_before - TICK_S) * _profile.tip_hkd_per_s),
		"skills",
		"the time is priced at the door, from the seconds left (HK$%.2f)" % system.fare.time_hkd
	)
	_expect(
		(
			is_equal_approx(system.fare.tip_hkd, system.fare.time_hkd + system.fare.skills_hkd)
			and is_equal_approx(
				system.fare.banked_hkd, system.fare.meter.reading_hkd() + system.fare.tip_hkd
			)
		),
		"skills",
		"delivery banks the meter plus the time plus the skills (HK$%.2f)" % system.fare.banked_hkd
	)
	system.free()

	# Sustained speed, on its own fare: the same shape, measured in metres.
	# `RUN` is 50 m/s so a unit is 16 ticks and exact in binary; the floor's
	# inclusiveness is asserted separately, one tick over its own unit.
	var runner: FareSystem = _system(_fares, _profile, SEED)
	_tick(runner, pickup.point, CRAWL, 5)
	var floor_mps: float = _skills.speed_min_kph / 3.6
	_expect(RUN >= floor_mps, "skills", "the test's run speed is at or over speed_min_kph")
	var speed_ticks: int = int(ceil(_skills.speed_hold_m / (RUN * TICK_S)))
	_slide(runner, floor_mps - 0.5, 0.0, speed_ticks)
	_expect(runner.fare.awards.is_empty(), "skills", "under the speed floor pays nothing")
	_slide(runner, RUN, 0.0, speed_ticks - 1)
	_expect(runner.fare.awards.is_empty(), "skills", "one tick short of speed_hold_m pays nothing")
	_slide(runner, RUN, 0.0, 1)
	_expect(
		(
			runner.fare.awards.size() == 1
			and runner.fare.awards[0].skill == Fare.Skill.SPEED
			and is_equal_approx(runner.fare.awards[0].hkd, _skills.speed_hkd)
			and is_equal_approx(runner.fare.tip_hkd, _skills.speed_hkd)
		),
		"skills",
		"the tick that reaches speed_hold_m pays speed_hkd into the live tip"
	)
	_slide(runner, RUN, 0.0, speed_ticks - 1)
	_slide(runner, floor_mps - 0.5, 0.0, 1)
	_slide(runner, RUN, 0.0, speed_ticks - 1)
	_expect(runner.fare.awards.size() == 1, "skills", "dropping under the floor restarts the run")
	_slide(runner, floor_mps - 0.5, 0.0, 1)
	var floor_ticks: int = int(ceil(_skills.speed_hold_m / (floor_mps * TICK_S)))
	_slide(runner, floor_mps, 0.0, floor_ticks + 1)
	_expect(
		runner.fare.awards.size() == 2,
		"skills",
		"AT the floor, a unit driven pays: the bar is inclusive"
	)
	_slide(runner, floor_mps - 0.5, 0.0, 1)
	var double_ticks: int = int(ceil(_skills.speed_hold_m / (2.0 * RUN * TICK_S)))
	_slide(runner, 2.0 * RUN, 0.0, double_ticks - 1)
	_expect(
		runner.fare.awards.size() == 2, "skills", "at twice the speed, one tick short pays nothing"
	)
	_slide(runner, 2.0 * RUN, 0.0, 1)
	_expect(
		runner.fare.awards.size() == 3,
		"skills",
		"and pays in half the ticks: the unit is distance driven, not time held"
	)
	_expect(
		runner.fare.count_of(Fare.Skill.SPEED) == 3 and runner.fare.count_of(Fare.Skill.DRIFT) == 0,
		"skills",
		"the receipt counts them by skill"
	)
	_tick(runner, runner.fare.destination.point, CRAWL, 1)
	_expect(
		(
			runner.deliveries == 1
			and is_equal_approx(runner.fare.tip_hkd, runner.fare.time_hkd + runner.fare.skills_hkd)
		),
		"skills",
		"delivered, the run's tip is the time plus the speed skills (HK$%.2f)" % runner.fare.tip_hkd
	)
	runner.free()

	# The early arrival from the other side: the clock run just under the
	# share pays nothing at the door.
	var late: FareSystem = _system(_fares, _profile, SEED)
	_tick(late, pickup.point, CRAWL, 5)
	var allowance: float = late.fare.allowance_s
	var run_s: float = allowance * (1.0 - _skills.early_share) + TICK_S
	_tick(late, FAR_AWAY, CRAWL, int(ceil(run_s / TICK_S)))
	_expect(late.state == FareSystem.State.CARRYING, "skills", "still carrying, under the share")
	_tick(late, late.fare.destination.point, CRAWL, 1)
	_expect(
		late.deliveries == 1 and late.fare.count_of(Fare.Skill.EARLY) == 0,
		"skills",
		"delivered with less than early_share of the clock left, no early arrival"
	)
	late.free()
	var prompt: FareSystem = _system(_fares, _profile, SEED)
	_tick(prompt, pickup.point, CRAWL, 5)
	var on_share: float = prompt.fare.allowance_s * (1.0 - _skills.early_share) - TICK_S
	_tick(prompt, FAR_AWAY, CRAWL, int(floor(on_share / TICK_S)))
	_tick(prompt, prompt.fare.destination.point, CRAWL, 1)
	_expect(
		prompt.deliveries == 1 and prompt.fare.count_of(Fare.Skill.EARLY) == 1,
		"skills",
		"and with the share still on the clock, paid"
	)
	prompt.free()

	# Air (`P3-51`): seconds with every wheel off the ground, paid at the
	# landing and only upright. Both sides of the bar, the repeat, the roll,
	# the flight that never lands, and a mid-air slip that is not a drift.
	var flier: FareSystem = _system(_fares, _profile, SEED)
	_skilled = 0
	flier.skilled.connect(_count_skilled)
	_tick(flier, pickup.point, CRAWL, 5)
	var air_ticks: int = int(ceil(_skills.air_min_s / TICK_S))
	var air_repeat_ticks: int = int(ceil(_skills.air_s / TICK_S))
	_fly(flier, FAST, air_ticks - 1, true, true)
	_fly(flier, FAST, 1, false, true)
	_expect(
		flier.fare.awards.is_empty(),
		"skills",
		"one tick short of air_min_s pays nothing at the landing"
	)
	_fly(flier, FAST, air_ticks, true, true)
	_expect(flier.fare.awards.is_empty(), "skills", "in the air, nothing has paid yet")
	_fly(flier, FAST, 1, false, true)
	_expect(
		(
			flier.fare.awards.size() == 1
			and flier.fare.awards[0].skill == Fare.Skill.AIR
			and is_equal_approx(flier.fare.awards[0].hkd, _skills.air_hkd)
			and is_equal_approx(flier.fare.tip_hkd, _skills.air_hkd)
			and _skilled == 1
		),
		"skills",
		"the landing after air_min_s in the air pays air_hkd into the live tip, once, and says so"
	)
	_fly(flier, FAST, air_ticks + air_repeat_ticks, true, true)
	_fly(flier, FAST, 1, false, true)
	_expect(
		flier.fare.count_of(Fare.Skill.AIR) == 3 and _skilled == 3,
		"skills",
		"held another air_s, the landing pays twice: the repeat is the flight's length"
	)
	_fly(flier, FAST, air_ticks, true, true)
	_fly(flier, FAST, 1, false, false)
	_expect(
		flier.fare.count_of(Fare.Skill.AIR) == 3,
		"skills",
		"a flight that lands on its roof pays nothing"
	)
	_fly(flier, FAST, 1, false, true)
	_expect(
		flier.fare.count_of(Fare.Skill.AIR) == 3,
		"skills",
		"and righting afterwards does not pay it late: the landing tick decided"
	)
	_fly(flier, FAST, 1, true, true)
	_fly(flier, FAST, air_ticks, true, false)
	_fly(flier, FAST, 1, false, true)
	_expect(
		flier.fare.count_of(Fare.Skill.AIR) == 4,
		"skills",
		"rolling in the air is nothing; upright at the landing is what is asked"
	)
	_slide(flier, FAST, 0.0, 1)
	var drifts_before: int = flier.fare.count_of(Fare.Skill.DRIFT)
	for _tick_index: int in drift_ticks * 2:
		flier.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, threshold + 20.0, true, true)
	_fly(flier, FAST, 1, false, true)
	_expect(
		flier.fare.count_of(Fare.Skill.DRIFT) == drifts_before,
		"skills",
		"a car yawing in the air reads a slip angle and is not drifting"
	)
	flier.free()
	var faller: FareSystem = _system(_fares, _profile, SEED)
	_tick(faller, pickup.point, CRAWL, 5)
	var fall_ticks: int = int(ceil(faller.fare.remaining_s / TICK_S)) + 1
	_fly(faller, FAST, fall_ticks, true, true)
	_expect(
		faller.bails == 1 and faller.fare.count_of(Fare.Skill.AIR) == 0,
		"skills",
		"a flight that never lands pays nothing, however long"
	)
	faller.free()
	var unpaid_air: SkillProfile = _skills.duplicate()
	unpaid_air.air_hkd = 0.0
	var no_air: FareSystem = _system_with({"nodes": []}, _profile, unpaid_air, SEED)
	_expect(not no_air.usable(), "skills", "mutation caught: a zero air_hkd is an inert system")
	no_air.free()
	var jumped: FareSystem = _system(_fares, _profile, SEED)
	_air_drive(jumped, pickup, air_ticks, air_repeat_ticks)
	var stingy_air: SkillProfile = _skills.duplicate()
	stingy_air.air_hkd = _skills.air_hkd * 0.5
	var cheap_jump: FareSystem = _system_with(_fares, _profile, stingy_air, SEED)
	_air_drive(cheap_jump, pickup, air_ticks, air_repeat_ticks)
	_expect(
		(
			jumped.deliveries == 1
			and cheap_jump.deliveries == 1
			and jumped.fare.count_of(Fare.Skill.AIR) == 3
			and cheap_jump.fare.banked_hkd < jumped.fare.banked_hkd
		),
		"skills",
		(
			"mutation caught: half the air price banks HK$%.2f against HK$%.2f"
			% [cheap_jump.fare.banked_hkd, jumped.fare.banked_hkd]
		)
	)
	jumped.free()
	cheap_jump.free()

	# A bail forfeits every skill already paid: the receipt keeps them, the
	# money does not.
	var bailer: FareSystem = _system(_fares, _profile, SEED)
	_tick(bailer, pickup.point, CRAWL, 5)
	_slide(bailer, FAST, threshold, drift_ticks)
	_expect(bailer.fare.awards.size() == 1, "skills", "a drift paid before the bail")
	var ticks: int = int(ceil(bailer.fare.remaining_s / TICK_S)) + 1
	_tick(bailer, FAR_AWAY, CRAWL, ticks)
	_expect(
		(
			bailer.bails == 1
			and bailer.fare.awards.size() == 1
			and is_equal_approx(bailer.fare.skills_hkd, _skills.drift_hkd)
			and is_zero_approx(bailer.fare.tip_hkd)
			and is_zero_approx(bailer.fare.banked_hkd)
		),
		"skills",
		"the bail keeps the award on the receipt and pays none of it"
	)
	bailer.free()

	# Mutation: half the drift price banks strictly less on the same drive —
	# one drive, `_drift_drive`, on the shipped table and on the halved one.
	var priced: FareSystem = _system(_fares, _profile, SEED)
	_drift_drive(priced, pickup, threshold, drift_ticks, repeat_ticks)
	var stingy: SkillProfile = _skills.duplicate()
	stingy.drift_hkd = _skills.drift_hkd * 0.5
	var mutated: FareSystem = _system_with(_fares, _profile, stingy, SEED)
	_drift_drive(mutated, pickup, threshold, drift_ticks, repeat_ticks)
	_expect(
		(
			priced.deliveries == 1
			and mutated.deliveries == 1
			and mutated.fare.banked_hkd < priced.fare.banked_hkd
		),
		"skills",
		(
			"mutation caught: half the drift price banks HK$%.2f against HK$%.2f"
			% [mutated.fare.banked_hkd, priced.fare.banked_hkd]
		)
	)
	# And half the step: the same drive's second award is what it moves.
	var shallow: SkillProfile = _skills.duplicate()
	shallow.drift_step_hkd = _skills.drift_step_hkd * 0.5
	var stepped: FareSystem = _system_with(_fares, _profile, shallow, SEED)
	_drift_drive(stepped, pickup, threshold, drift_ticks, repeat_ticks)
	_expect(
		stepped.deliveries == 1 and stepped.fare.banked_hkd < priced.fare.banked_hkd,
		"skills",
		(
			"mutation caught: half the drift step banks HK$%.2f against HK$%.2f"
			% [stepped.fare.banked_hkd, priced.fare.banked_hkd]
		)
	)
	priced.free()
	mutated.free()
	stepped.free()


## Practice (the user's call, 2026-09-26): the skills run with no passenger
## aboard, shown on `practised` and counted, never paid — no fare, no tip, no
## bank — and a slide held into the boarding is not the passenger's.
func _check_practice() -> void:
	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "practice", "SKIP: no pickup on this region alone to drive from")
		return

	var system: FareSystem = _system(_fares, _profile, SEED)
	_skilled = 0
	_practised = 0
	_last_practice = null
	system.skilled.connect(_count_skilled)
	system.practised.connect(_count_practised)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	_expect(system.state == FareSystem.State.IDLE, "practice", "empty, far from every stop")
	_slide(system, FAST, threshold, drift_ticks - 1)
	_expect(_practised == 0, "practice", "one tick short of drift_min_s shows nothing, empty too")
	_slide(system, FAST, threshold, 1)
	_expect(
		(
			_practised == 1
			and _last_practice != null
			and _last_practice.skill == Fare.Skill.DRIFT
			and system.skill_counts[Fare.Skill.DRIFT] == 1
			and _skilled == 0
		),
		"practice",
		"the tick that reaches it is shown on `practised` and counted, never on `skilled`"
	)
	_expect(
		system.fare == null and is_zero_approx(system.earned_hkd),
		"practice",
		"and nothing is paid: no fare, nothing banked"
	)
	_hit(system, _skills.crash_min_kph)
	_expect(
		(
			_practised == 2
			and _last_practice.skill == Fare.Skill.CRASH
			and is_zero_approx(system.earned_hkd)
		),
		"practice",
		"a crash taken empty is shown as one and docks nothing"
	)

	# A slide held from the kerb through the boarding, one tick short of the
	# bar as the car reaches the stand: what it pays before the passenger is
	# aboard — at the hail, and again while boarding — is practice, and the
	# passenger's own dwell starts at zero, since the tracker is reset at
	# boarding.
	_slide(system, FAST, threshold, drift_ticks - 1)
	var shown_before: int = _practised
	for tick: int in 5:
		system.sample(pickup.point, CRAWL, Vector3.FORWARD, TICK_S, threshold)
	_expect(system.state == FareSystem.State.CARRYING, "practice", "boarded while sliding")
	_expect(
		_practised > shown_before and _skilled == 0 and system.fare.awards.is_empty(),
		"practice",
		"the slide held through the boarding was shown, and put nothing on the fare"
	)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_expect(
		system.fare.awards.is_empty() and _skilled == 0,
		"practice",
		"mutation caught: aboard, the passenger's drift starts from zero — one tick short pays nothing"
	)
	_slide(system, FAST, threshold, 1)
	_expect(
		_skilled == 1 and system.fare.awards.size() == 1,
		"practice",
		"and the tick that reaches drift_min_s from the boarding pays the passenger"
	)
	# Every practice event but the crash was a drift, plus the one paid.
	_expect(
		(
			system.skill_counts[Fare.Skill.DRIFT] == _practised
			and system.skill_counts[Fare.Skill.CRASH] == 1
		),
		"practice",
		"the session's count holds every drift, practised and paid alike, and the empty crash"
	)
	system.free()


## The sparks' tier (`P3-58`): `drift_tier_changed` is the tracker's own drift
## meter, so it lights on the first tick at the threshold, steps on the very
## tick an award is shown and not one before, goes out the tick a slide ends —
## the slip falling, the wheels leaving the ground, a wall touched — and never
## lights in the air. Driven empty, far from every stop: the sparks show a
## practised slide as they show a paid one.
func _check_sparks() -> void:
	var system: FareSystem = _system(_fares, _profile, SEED)
	_practised = 0
	_tiers.clear()
	system.practised.connect(_count_practised)
	system.drift_tier_changed.connect(_count_tier)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	var repeat_ticks: int = int(ceil(_skills.drift_s / TICK_S))
	_slide(system, FAST, threshold - 1.0, drift_ticks * 2)
	_expect(_tiers.is_empty(), "sparks", "a degree under the threshold lights nothing")
	_slide(system, FAST, threshold, 1)
	_expect(_tiers == [0], "sparks", "the first tick on the threshold lights the counting tier")
	_slide(system, FAST, threshold, drift_ticks - 2)
	_expect(
		_tiers == [0] and _practised == 0,
		"sparks",
		"one tick short of drift_min_s the tier has not stepped"
	)
	_slide(system, FAST, threshold, 1)
	_expect(
		_tiers == [0, 1] and _practised == 1,
		"sparks",
		"the tick that shows the first award steps the tier to 1, on that tick"
	)
	_slide(system, FAST, threshold, repeat_ticks)
	_expect(_tiers == [0, 1, 2], "sparks", "the next award steps it to 2")
	_slide(system, FAST, 0.0, 1)
	_expect(_tiers.back() == -1, "sparks", "the slip falling puts the sparks out on that tick")

	_tiers.clear()
	for tick: int in drift_ticks:
		system.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, threshold, true, true)
	_expect(_tiers.is_empty(), "sparks", "a slip in the air lights nothing")
	_slide(system, FAST, threshold, 1)
	system.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, threshold, true, true)
	_expect(_tiers == [0, -1], "sparks", "leaving the ground mid-slide puts them out")
	_slide(system, FAST, threshold, 1)
	var touch_mps: float = _skills.bump_min_kph / 3.6 * 0.5
	system.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, threshold, false, true, touch_mps)
	_expect(_tiers == [0, -1, 0, -1], "sparks", "and so does a touch on a wall (P3-50)")
	system.free()


## The near miss and the close call (`P3-2a`, `Q161`): a parked car passed
## inside the band at speed pays only when the car was HEADING FOR it — a
## lane pass at the same clearance pays nothing (the user's call). Driven on
## the pure detector, then once through the system as practice.
func _check_near_miss() -> void:
	var zeroed: SkillProfile = _skills.duplicate()
	zeroed.near_miss_hkd = 0.0
	var inert: FareSystem = _system_with({"nodes": []}, _profile, zeroed, SEED)
	_expect(
		not inert.usable(), "near miss", "mutation caught: a zero near_miss_hkd is an inert system"
	)
	inert.free()
	var folded: SkillProfile = _skills.duplicate()
	folded.close_call_m = folded.near_miss_m
	var flat: FareSystem = _system_with({"nodes": []}, _profile, folded, SEED)
	_expect(
		not flat.usable(), "near miss", "and so is a close-call band not under the near-miss band"
	)
	flat.free()
	var sizeless := NearMiss.new(_skills, 0.0, CAR_HALF_M.y)
	_expect(not sizeless.usable(), "near miss", "and so is a car of no width")

	var swerve_m: float = _skills.near_miss_m - 0.1
	var brush_m: float = _skills.close_call_m - 0.05
	var paid: Array[Fare.Award] = _pass(swerve_m, PASS_MPS, true)
	_expect(
		(
			paid.size() == 1
			and paid[0].skill == Fare.Skill.NEAR_MISS
			and is_equal_approx(paid[0].hkd, _skills.near_miss_hkd)
		),
		"near miss",
		"a swerve round a parked car, passed inside near_miss_m at speed, pays once"
	)
	paid = _pass(brush_m, PASS_MPS, true)
	_expect(
		(
			paid.size() == 1
			and paid[0].skill == Fare.Skill.CLOSE_CALL
			and is_equal_approx(paid[0].hkd, _skills.close_call_hkd)
		),
		"near miss",
		"inside close_call_m it is a close call at its own price"
	)
	_expect(
		paid.size() == 1 and int(paid[0].passed.get("id", -1)) == 7,
		"near miss",
		"and it names the obstacle it passed, for that car's horn (Q178)"
	)
	paid = _pass(_skills.close_call_m, PASS_MPS, true)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.CLOSE_CALL,
		"near miss",
		"the close-call bar is inclusive"
	)
	paid = _pass(_skills.near_miss_m, PASS_MPS, true)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.NEAR_MISS,
		"near miss",
		"and so is the near-miss bar"
	)
	paid = _pass(_skills.near_miss_m + 0.05, PASS_MPS, true)
	_expect(paid.is_empty(), "near miss", "a hand wider than the band pays nothing")
	paid = _pass(swerve_m, PASS_MPS, false)
	_expect(
		paid.is_empty(),
		"near miss",
		"🔴 the SAME clearance with the car never pointed at it — a lane pass — pays nothing"
	)
	paid = _pass(brush_m, PASS_MPS, false)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.CLOSE_CALL,
		"near miss",
		"🔴 but a lane pass inside close_call_m is a close call, aimed or not (the user's call)"
	)
	paid = _pass(_skills.close_call_m + 0.05, PASS_MPS, false)
	_expect(paid.is_empty(), "near miss", "and a hand outside close_call_m, unaimed, pays nothing")
	paid = _brush_touched(brush_m, false)
	_expect(
		paid.is_empty(),
		"near miss",
		"a touch while alongside spoils the unaimed close call: a brush is not a miss"
	)
	paid = _brush_touched(brush_m, true)
	_expect(paid.is_empty(), "near miss", "and so does a flight while alongside")
	var slow_mps: float = _skills.near_miss_min_kph / 3.6 - 0.5
	paid = _pass(swerve_m, slow_mps, true)
	_expect(paid.is_empty(), "near miss", "under near_miss_min_kph a swerve pays nothing")
	paid = _pass(swerve_m, _skills.near_miss_min_kph / 3.6, true)
	_expect(paid.size() == 1, "near miss", "on the speed bar it pays: inclusive")
	paid = _pass(swerve_m, PASS_MPS, true, true)
	_expect(
		paid.is_empty(),
		"near miss",
		"a touch on the way past forgets the threat: a brush is not a miss"
	)
	paid = _pass(swerve_m, PASS_MPS, true, false, _skills.near_miss_memory_s + 1.0)
	_expect(
		paid.is_empty(),
		"near miss",
		"waiting past near_miss_memory_s after the swerve, the pass is a lane pass again"
	)
	paid = _pass(swerve_m, PASS_MPS, true, false, _skills.near_miss_memory_s - 1.0)
	_expect(paid.size() == 1, "near miss", "inside the memory it still pays")
	paid = _pass(swerve_m, PASS_MPS, true, false, 0.0, true)
	_expect(
		paid.size() == 2,
		"near miss",
		"a second pass of the same car is a second approach, paid again"
	)
	var reached: Array[int] = []
	paid = _pass_rows(1, swerve_m, reached)
	_expect(
		(
			paid.size() == reached.size()
			and reached.size() >= 2
			and reached.size() < ROW_CARS
			and paid.all(
				func(award: Fare.Award) -> bool: return award.skill == Fare.Skill.NEAR_MISS
			)
		),
		"near miss",
		(
			"down a row, the %d of %d cars in reach as the car swerved out pay, the rest are a lane pass (%d paid)"
			% [reached.size(), ROW_CARS, paid.size()]
		)
	)
	reached.clear()
	paid = _pass_rows(2, swerve_m, reached)
	_expect(
		(
			paid.size() == reached.size()
			and reached.any(func(index: int) -> bool: return index >= ROW_CARS)
		),
		"near miss",
		(
			"back in line past a gap, the next row's first cars pay again: a series passed does not blind it (%d of %d paid)"
			% [paid.size(), reached.size()]
		)
	)

	# Through the system, empty: shown as practice, paid to nobody.
	var system: FareSystem = _system(_fares, _profile, SEED)
	_practised = 0
	_last_practice = null
	system.practised.connect(_count_practised)
	var obstacle: Dictionary = {
		"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -30.0)),
		"extent": PARKED_EXTENT,
		"id": 1,
	}
	var at := Transform3D.IDENTITY
	var velocity := Vector3(0.0, 0.0, -PASS_MPS)
	for tick: int in 40:
		if at.origin.z <= -18.0 and at.origin.x == 0.0:
			at.origin.x = CAR_HALF_M.x + 0.9 + swerve_m
		system.sample(
			FAR_AWAY,
			PASS_MPS,
			Vector3.FORWARD,
			TICK_S,
			0.0,
			false,
			true,
			0.0,
			at,
			velocity,
			[obstacle]
		)
		at.origin += velocity * TICK_S
	_expect(
		(
			_practised == 1
			and _last_practice != null
			and _last_practice.skill == Fare.Skill.NEAR_MISS
			and system.skill_counts[Fare.Skill.NEAR_MISS] == 1
			and is_zero_approx(system.earned_hkd)
		),
		"near miss",
		"through the system, empty, the pass is practised once and banks nothing"
	)
	system.free()
	_check_near_miss_moving(swerve_m, brush_m)


## The near miss on a moving car (`Q175`), the look on the closing speed and every
## row its own mutation. Each `_pass_moving` is one drive; see there for the plan.
func _check_near_miss_moving(swerve_m: float, brush_m: float) -> void:
	var slower: Array[Vector2] = [Vector2(INF, 8.0)]
	var paid: Array[Fare.Award] = _pass_moving(swerve_m, PASS_MPS, slower, true)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.NEAR_MISS,
		"near miss moving",
		"a slower car swerved round pays once"
	)
	paid = _pass_moving(brush_m, PASS_MPS, slower, true)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.CLOSE_CALL,
		"near miss moving",
		"and inside close_call_m is the close call"
	)
	paid = _pass_moving(swerve_m, PASS_MPS, slower, false)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"the same pass in the next lane, never aimed, pays nothing"
	)
	paid = _pass_moving(brush_m, PASS_MPS, slower, false)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.CLOSE_CALL,
		"near miss moving",
		"but inside close_call_m in the next lane it is a close call"
	)
	paid = _pass_moving(swerve_m + 0.2, PASS_MPS, slower, true)
	_expect(paid.is_empty(), "near miss moving", "a hand wider than the band pays nothing")
	var coming: Array[Vector2] = [Vector2(INF, -14.0)]
	paid = _pass_moving(swerve_m, PASS_MPS, coming, true)
	_expect(paid.size() == 1, "near miss moving", "a car coming the other way, swerved round, pays")
	paid = _pass_moving(swerve_m, PASS_MPS, coming, false)
	_expect(
		paid.size() == 1 and paid[0].skill == Fare.Skill.NEAR_MISS,
		"near miss moving",
		"and in its own lane, never aimed at, pays too: the closing speed is the danger"
	)
	paid = _pass_moving(swerve_m + 0.2, PASS_MPS, coming, false)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"an oncoming car a hand wider than the band pays nothing"
	)
	var creeping: Array[Vector2] = [Vector2(INF, -NearMiss.SPEED_FLOOR_MPS + 0.25)]
	paid = _pass_moving(swerve_m, PASS_MPS, creeping, false)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"a car facing the other way under SPEED_FLOOR_MPS is parked: unaimed, nothing"
	)
	var crawl_mps: float = _skills.near_miss_min_kph / 3.6 - 1.0
	paid = _pass_moving(swerve_m, crawl_mps, coming, true)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"under near_miss_min_kph on the taxi's own speed a car rushing past pays nothing"
	)

	# The look runs on the closing speed. Closing at 2 m/s, swerved with its near
	# end just past the look's floor: a car told it stands still is a threat, a
	# moving one is not yet.
	var barely: Array[Vector2] = [Vector2(INF, PASS_MPS - 2.0)]
	paid = _pass_moving(swerve_m, PASS_MPS, barely, true, 7.25)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"a car barely slower, swerved at 7 m, was no threat yet"
	)
	paid = _pass_moving(swerve_m, PASS_MPS, barely, true, 7.25, false)
	_expect(
		paid.size() == 1,
		"near miss moving",
		"mutation caught: the same drive with the velocity left out reads as parked and pays"
	)
	# Drawn level, pulled clear, then passed long after: the first approach's
	# threat does not pay for the second.
	var clear: Array[Vector2] = [Vector2(2.0, 10.0), Vector2(5.0, 25.0), Vector2(INF, 5.0)]
	paid = _pass_moving(swerve_m, PASS_MPS, clear, true, 8.0, true, 14.0)
	_expect(
		paid.is_empty(),
		"near miss moving",
		"a car drawn level that pulls clear is a fresh approach, unaimed when next passed"
	)
	# Right behind a car going away, in its path, aside as it brakes: a car
	# pulling away was never a threat.
	var braking: Array[Vector2] = [Vector2(0.5, 20.0), Vector2(INF, 5.0)]
	paid = _pass_moving(swerve_m, PASS_MPS, braking, true, 0.0, true, 5.0, 0.5)
	_expect(paid.is_empty(), "near miss moving", "a car pulling away in the path is no threat")


## One drive past a moving car on the pure detector, along -z: the car starts
## `start_m` ahead at the `plan`'s speeds, each `Vector2(until_s, mps)`, negative
## coming the other way. The taxi is in its line when `aimed` and moves aside to
## `clearance_m` once the car is `ahead_m` off, centre to centre, or at
## `swerve_at_s` (or starts aside, for a lane pass), and drives on for the minute. `carried` hands the detector the car's velocity; false reads it
## as a parked car wherever it stands. Returns every award paid.
func _pass_moving(
	clearance_m: float,
	speed_mps: float,
	plan: Array[Vector2],
	aimed: bool,
	ahead_m: float = 12.0,
	carried: bool = true,
	start_m: float = 30.0,
	swerve_at_s: float = INF
) -> Array[Fare.Award]:
	var detector := NearMiss.new(_skills, CAR_HALF_M.x, CAR_HALF_M.y)
	var aside: float = CAR_HALF_M.x + PARKED_EXTENT.size.x / 2.0 + clearance_m
	var obstacle: Dictionary = {
		"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -start_m)),
		"extent": PARKED_EXTENT,
		"id": 7,
	}
	var at := Transform3D(Basis.IDENTITY, Vector3(0.0 if aimed else aside, 0.0, 0.0))
	var velocity := Vector3(0.0, 0.0, -speed_mps)
	var paid: Array[Fare.Award] = []
	var t: float = 0.0
	# Long enough for the barely slower car to come and go.
	while t < 60.0:
		var car_mps: float = plan[-1].y
		for leg: Vector2 in plan:
			if t < leg.x:
				car_mps = leg.y
				break
		var moving := Vector3(0.0, 0.0, -car_mps)
		if carried:
			obstacle["velocity"] = moving
		var obstacle_at: Transform3D = obstacle["transform"]
		var gap_m: float = at.origin.z - obstacle_at.origin.z
		if at.origin.x == 0.0 and (gap_m <= ahead_m or t >= swerve_at_s):
			at.origin.x = aside
		paid.append_array(detector.tick(at, velocity, [obstacle], TICK_S, false, false))
		at.origin += velocity * TICK_S
		obstacle_at.origin += moving * TICK_S
		obstacle["transform"] = obstacle_at
		t += TICK_S
	return paid


## One drive past a parked car on the pure detector: the car starts 30 m
## short of it, pointed at it when `aimed`, moves aside to `clearance_m`
## once within 12 m (or starts aside, for a lane pass), and drives on until
## the car is well behind. `touch` brushes a wall at the swerve; `pause_s`
## waits, stopped, after the swerve before driving on; `twice` drives the
## whole pass again from behind. Returns every award paid.
func _pass(
	clearance_m: float,
	speed_mps: float,
	aimed: bool,
	touch: bool = false,
	pause_s: float = 0.0,
	twice: bool = false
) -> Array[Fare.Award]:
	var detector := NearMiss.new(_skills, CAR_HALF_M.x, CAR_HALF_M.y)
	var aside: float = CAR_HALF_M.x + PARKED_EXTENT.size.x / 2.0 + clearance_m
	var obstacle: Dictionary = {
		"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -30.0)),
		"extent": PARKED_EXTENT,
		"id": 7,
	}
	var paid: Array[Fare.Award] = []
	var passes: int = 2 if twice else 1
	for run: int in passes:
		var at := Transform3D(Basis.IDENTITY, Vector3(0.0 if aimed else aside, 0.0, 0.0))
		var velocity := Vector3(0.0, 0.0, -speed_mps)
		var swerved: bool = not aimed
		var ticks: int = int(ceil(60.0 / speed_mps / TICK_S)) + 4
		for tick: int in ticks:
			var touched: bool = false
			if not swerved and at.origin.z <= -18.0:
				at.origin.x = aside
				swerved = true
				touched = touch
				var waited: float = 0.0
				while waited < pause_s:
					paid.append_array(
						detector.tick(at, Vector3.ZERO, [obstacle], TICK_S, false, false)
					)
					waited += TICK_S
			paid.append_array(detector.tick(at, velocity, [obstacle], TICK_S, touched, false))
			at.origin += velocity * TICK_S
	return paid


## A lane pass at `clearance_m` past a parked car on the pure detector, never
## aimed, with a wall touched — or every wheel off, when `airborne` — on one
## tick while the car is alongside it.
func _brush_touched(clearance_m: float, airborne: bool) -> Array[Fare.Award]:
	var detector := NearMiss.new(_skills, CAR_HALF_M.x, CAR_HALF_M.y)
	var aside: float = CAR_HALF_M.x + PARKED_EXTENT.size.x / 2.0 + clearance_m
	var obstacle: Dictionary = {
		"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -30.0)),
		"extent": PARKED_EXTENT,
		"id": 7,
	}
	var at := Transform3D(Basis.IDENTITY, Vector3(aside, 0.0, 0.0))
	var velocity := Vector3(0.0, 0.0, -PASS_MPS)
	var paid: Array[Fare.Award] = []
	var touched_once: bool = false
	for tick: int in int(ceil(60.0 / PASS_MPS / TICK_S)) + 4:
		var touch: bool = not touched_once and absf(at.origin.z + 30.0) <= 1.0
		touched_once = touched_once or touch
		paid.append_array(
			detector.tick(
				at, velocity, [obstacle], TICK_S, touch and not airborne, touch and airborne
			)
		)
		at.origin += velocity * TICK_S
	return paid


## A drive down `rows` rows of `ROW_CARS` parked cars on the pure detector,
## each row `ROW_GAP_M` past the last: in the row's line, the car moves aside
## to `clearance_m` 12 m short of a row's first car, as `_pass` does, and back
## into line once its last car is behind the tail. Every car whose near end
## lay within `near_miss_look_s` ahead on an aimed tick — the cars the swerve
## dodged — goes into `reached` by index. Returns every award paid.
func _pass_rows(rows: int, clearance_m: float, reached: Array[int]) -> Array[Fare.Award]:
	var detector := NearMiss.new(_skills, CAR_HALF_M.x, CAR_HALF_M.y)
	var aside: float = CAR_HALF_M.x + PARKED_EXTENT.size.x / 2.0 + clearance_m
	var row_m: float = ROW_CARS * ROW_PITCH_M + ROW_GAP_M
	var obstacles: Array[Dictionary] = []
	var near_ends := PackedFloat32Array()
	for row: int in rows:
		for car: int in ROW_CARS:
			var z: float = -30.0 - row * row_m - car * ROW_PITCH_M
			near_ends.append(z + PARKED_EXTENT.end.z)
			var obstacle: Dictionary = {
				"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, z)),
				"extent": PARKED_EXTENT,
				"id": 100 + obstacles.size(),
			}
			obstacles.append(obstacle)
	var look_m: float = PASS_MPS * _skills.near_miss_look_s
	var at := Transform3D.IDENTITY
	var velocity := Vector3(0.0, 0.0, -PASS_MPS)
	var paid: Array[Fare.Award] = []
	var ticks: int = int(ceil((60.0 + rows * row_m) / PASS_MPS / TICK_S))
	for tick: int in ticks:
		var aimed: bool = true
		for row: int in rows:
			var first_z: float = -30.0 - row * row_m
			var last_z: float = first_z - (ROW_CARS - 1) * ROW_PITCH_M
			var behind_z: float = last_z + PARKED_EXTENT.position.z - CAR_HALF_M.y
			if at.origin.z <= first_z + 12.0 and at.origin.z >= behind_z:
				aimed = false
		at.origin.x = 0.0 if aimed else aside
		if aimed:
			for index: int in near_ends.size():
				var ahead_m: float = at.origin.z - near_ends[index]
				if ahead_m > CAR_HALF_M.y and ahead_m <= look_m and not reached.has(index):
					reached.append(index)
		paid.append_array(detector.tick(at, velocity, obstacles, TICK_S, false, false))
		at.origin += velocity * TICK_S
	return paid


## 特更's end (`Q162`): `close` takes no more fares, turns away a passenger
## walking to the car, lets the one aboard ride to the end of their fare, and
## says `finished` exactly once when nobody is aboard; `reset` is a fresh run.
func _check_close() -> void:
	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "close", "SKIP: no pickup on this region alone to close a shift on")
		return

	# Nobody aboard: the shift is over at once, and stays shut.
	var idle: FareSystem = _closing_system()
	idle.close()
	_expect(
		_closes == 1 and idle.closed(), "close", "closed with nobody aboard, it is over at once"
	)
	_tick(idle, pickup.point, CRAWL, 8)
	_expect(
		idle.state == FareSystem.State.IDLE and idle.fare == null and idle.pending == null,
		"close",
		"closed, stopping at a stand hails nobody and no customer is pointed at"
	)
	idle.close()
	_expect(_closes == 1, "close", "closing twice finishes once")
	idle.free()

	# Walking to the car: turned away.
	var boarding: FareSystem = _closing_system()
	_tick(boarding, pickup.point, CRAWL, 1)
	boarding.close()
	_expect(
		_closes == 1 and boarding.state == FareSystem.State.IDLE and boarding.cancellations == 1,
		"close",
		"closed while a customer boards, they are turned away and it is over"
	)
	boarding.free()

	# Aboard: the last fare rides to the door, banks, then it is over.
	var last: FareSystem = _closing_system()
	_tick(last, pickup.point, CRAWL, 5)
	_expect(last.state == FareSystem.State.CARRYING, "close", "the last fare is aboard")
	last.close()
	_expect(
		_closes == 0 and last.state == FareSystem.State.CARRYING,
		"close",
		"closed with a passenger aboard, the fare rides on"
	)
	_tick(last, last.fare.destination.point, CRAWL, 1)
	_expect(
		_closes == 1 and last.deliveries == 1 and last.earned_hkd > 0.0,
		"close",
		"the last fare delivered banks HK$%.1f, then it is over" % last.earned_hkd
	)

	# A fresh run on the same system: nothing banked, open, and hailing.
	last.reset()
	_expect(
		(
			last.earned_hkd == 0.0
			and last.deliveries == 0
			and not last.closed()
			and last.state == FareSystem.State.IDLE
			and last.fare == null
		),
		"close",
		"reset empties the run and opens it"
	)
	_tick(last, last.pickups()[0].point, CRAWL, 1)
	_expect(last.state == FareSystem.State.BOARDING, "close", "and the next run hails again")
	last.free()

	# Aboard, and walked: nothing banks, then it is over.
	var walked: FareSystem = _closing_system()
	_tick(walked, pickup.point, CRAWL, 5)
	walked.close()
	_tick(walked, FAR_AWAY, CRAWL, ceili(walked.fare.remaining_s / TICK_S) + 1)
	_expect(
		_closes == 1 and walked.bails == 1 and walked.earned_hkd == 0.0,
		"close",
		"the last fare walked banks nothing, then it is over"
	)
	walked.free()


## A fresh system on the shipped tables whose `finished` counts into
## `_closes`, zeroed.
func _closing_system() -> FareSystem:
	var system: FareSystem = _system(_fares, _profile, SEED)
	_closes = 0
	system.finished.connect(_count_close)
	return system


func _count_close() -> void:
	_closes += 1


func _count_tier(tier: int) -> void:
	_tiers.append(tier)


func _count_skilled(_fare: Fare, _award: Fare.Award) -> void:
	_skilled += 1


func _count_practised(award: Fare.Award) -> void:
	_practised += 1
	_last_practice = award


## One sample far from every stop with a wall hit of `impact_kph` into it.
static func _hit(system: FareSystem, impact_kph: float) -> void:
	system.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, 0.0, false, true, impact_kph / 3.6)


## `ticks` samples of a car at `point` doing `speed_mps`, `TICK_S` apart.
static func _tick(system: FareSystem, point: Vector3, speed_mps: float, ticks: int) -> void:
	for tick: int in ticks:
		system.sample(point, speed_mps, Vector3.FORWARD, TICK_S)


## `ticks` samples of a car far from every stop doing `speed_mps` with
## `slip_deg` between its nose and its travel, `TICK_S` apart.
static func _slide(system: FareSystem, speed_mps: float, slip_deg: float, ticks: int) -> void:
	for tick: int in ticks:
		system.sample(FAR_AWAY, speed_mps, Vector3.FORWARD, TICK_S, slip_deg)


## `ticks` samples with every wheel off the ground (`airborne`) or back on
## it, `upright` or on the roof, going nowhere that hails.
static func _fly(
	system: FareSystem, speed_mps: float, ticks: int, airborne: bool, upright: bool
) -> void:
	for tick: int in ticks:
		system.sample(FAR_AWAY, speed_mps, Vector3.FORWARD, TICK_S, 0.0, airborne, upright)


## One fare from `pickup`, driven the same way every time: a jump that pays
## once, one that pays twice, a hop that pays nothing, then straight to the
## door. Two systems given this drive differ only by their tables.
static func _air_drive(
	system: FareSystem, pickup: Fare.Stop, air_ticks: int, air_repeat_ticks: int
) -> void:
	_tick(system, pickup.point, CRAWL, 5)
	_fly(system, FAST, air_ticks, true, true)
	_fly(system, FAST, 1, false, true)
	_fly(system, FAST, air_ticks + air_repeat_ticks, true, true)
	_fly(system, FAST, 1, false, true)
	_fly(system, FAST, air_ticks - 1, true, true)
	_fly(system, FAST, 1, false, true)
	_tick(system, system.fare.destination.point, CRAWL, 1)


## One fare from `pickup`, driven the same way every time: a slide that pays
## twice, a tap that pays nothing, then straight to the door. Two systems
## given this drive differ only by their tables.
static func _drift_drive(
	system: FareSystem, pickup: Fare.Stop, threshold: float, drift_ticks: int, repeat_ticks: int
) -> void:
	_tick(system, pickup.point, CRAWL, 5)
	_slide(system, FAST, threshold, drift_ticks)
	_slide(system, FAST, threshold + 20.0, repeat_ticks)
	_slide(system, FAST, 0.0, 1)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_slide(system, FAST, 0.0, 1)
	_tick(system, system.fare.destination.point, CRAWL, 1)


## A system over `fares` with `profile`, the shipped tariff and skills, and a
## fixed draw. Not added to the tree: `_ready` never runs, and `setup` is the
## whole load.
func _system(fares: Dictionary, profile: FareProfile, seed_value: int) -> FareSystem:
	return _system_with(fares, profile, _skills, seed_value)


func _system_with(
	fares: Dictionary, profile: FareProfile, skills: SkillProfile, seed_value: int
) -> FareSystem:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var by_region: Dictionary[String, Dictionary] = {_region: fares}
	var system: FareSystem = FareSystemScript.new()
	system.setup(_graph, by_region, profile, _tariff, skills, _slip_threshold_deg, rng, CAR_HALF_M)
	return system


## The first pickup a seeded draw finds a destination for.
func _reachable_pickup(system: FareSystem) -> Fare.Stop:
	for pickup: Fare.Stop in system.pickups():
		if system.pick_destination(pickup) != null:
			return pickup
	return null
