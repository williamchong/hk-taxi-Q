## `verify_fares.gd`'s checks of the score: the combo, the penalties, the tally
## and the turnover. Moved here whole so each file can be read in one piece
## (`Q319`). Not a tool: `verify_fares.gd` extends this and is what runs.
extends "res://tools/verify_fares_skills.gd"

## What the style combo said (`Q205`): its climbs, and its ends.
var _combo_climbs: int = 0
var _combo_ends: Array[StyleCombo] = []
var _combo_broken: Array[bool] = []


## The waiting customers stay near the car (`Q203`, the user's ask): a customer
## stays where placed, and once the farthest is past `retire_m` they leave and
## one is placed near the car — a swap, one a sample, and none where no kerb is
## near. Held from both sides: a car that stays put moves nobody, and one
## that drives off has every customer swapped.
func _check_turnover() -> void:
	var system: FareSystem = _system(_fares, _profile, SEED)
	var live: int = system.pickups().size()
	if live == 0:
		_expect(not system.stranded.is_empty(), "turnover", "SKIP: nobody waits on this region")
		system.free()
		return
	# The waiting customer with the longest drive ahead: a small region has a
	# kerb twice `retire_m` away from some of its kerbs and not from others, and
	# which customer the seed draws first moves with the graph.
	var home: Vector3 = Vector3.ZERO
	var far: Fare.Stop = null
	var drive_m: float = -1.0
	for waiting: Fare.Stop in system.pickups():
		var other: Fare.Stop = _far_with_room(waiting.point)
		var apart_m: float = RoadGraph.plan_distance(other.point, waiting.point)
		if apart_m > drive_m:
			home = waiting.point
			far = other
			drive_m = apart_m
	_tick(system, home, FAST, 1)
	_expect(
		system.retired <= 1,
		"turnover",
		"one sample swaps one customer at most (%d)" % system.retired
	)
	_tick(system, home, FAST, live + 2)
	_expect(
		system.pickups().size() == live and _all_within(system, home, _profile.retire_m),
		"turnover",
		"parked on a kerb, %d wait and every one is within %.0f m" % [live, _profile.retire_m]
	)
	var settled: Array[Fare.Stop] = system.pickups().duplicate()
	var settled_retired: int = system.retired
	_tick(system, home, FAST, 8)
	_expect(
		system.pickups() == settled and system.retired == settled_retired,
		"turnover",
		"a car that stays put moves nobody: they stay where they were placed"
	)
	_expect(
		RoadGraph.plan_distance(far.point, home) > 2.0 * _profile.retire_m,
		"turnover",
		"the region has a kerb twice retire_m from a waiting customer to drive to"
	)
	# One draw a sample, strands included: long enough for every swap and
	# every kerb the clip strands on the way.
	var stranded_before: int = system.stranded.size()
	var swapped_by: Array[int] = []
	var stranded_by: Array[int] = []
	var fewest: int = live
	for tick: int in 40:
		_tick(system, far.point, FAST, 1)
		swapped_by.append(system.retired - settled_retired)
		stranded_by.append(system.stranded.size())
		fewest = mini(fewest, system.pickups().size())
	var swapped: int = system.retired - settled_retired
	var stranded_on_way: int = system.stranded.size() - stranded_before
	_expect(
		swapped >= 1 and fewest == live,
		"turnover",
		(
			"driven %.0f m away, %d of %d swapped for customers near the car, and %d always waited though %d kerbs stranded on the way"
			% [RoadGraph.plan_distance(far.point, home), swapped, live, live, stranded_on_way]
		)
	)
	# Whoever is still far stays only because no kerb near is left: the set
	# has settled, and more samples move nobody.
	var arrived: Array[Fare.Stop] = system.pickups().duplicate()
	var arrived_retired: int = system.retired
	_tick(system, far.point, FAST, 8)
	_expect(
		system.pickups() == arrived and system.retired == arrived_retired,
		"turnover",
		(
			"and then it settles: %d of %d within retire_m, nobody moves on"
			% [_count_within(system, far.point, _profile.retire_m), live]
		)
	)
	var one_a_sample: bool = true
	for tick: int in swapped_by.size():
		var before: int = 0 if tick == 0 else swapped_by[tick - 1]
		one_a_sample = one_a_sample and swapped_by[tick] - before <= 1
		var stranded_then: int = stranded_before if tick == 0 else stranded_by[tick - 1]
		one_a_sample = one_a_sample and stranded_by[tick] - stranded_then <= 1
	_expect(
		one_a_sample,
		"turnover",
		"and never more than one swap or one forward search a sample, strands included"
	)
	settled = system.pickups().duplicate()
	settled_retired = system.retired
	_tick(system, FAR_AWAY, FAST, 4)
	_expect(
		system.pickups() == settled and system.retired == settled_retired,
		"turnover",
		"with no kerb near the car nobody leaves: a swap, never a removal alone"
	)
	# The farthest kerb of all, where a clip strands the kerbs near it one after
	# another: a draw that strands must not cost the set its leaver.
	var corner: Fare.Stop = null
	for stop: Fare.Stop in system.pool():
		if (
			corner == null
			or (
				RoadGraph.plan_distance(stop.point, home)
				> RoadGraph.plan_distance(corner.point, home)
			)
		):
			corner = stop
	stranded_before = system.stranded.size()
	fewest = live
	for tick: int in 40:
		_tick(system, corner.point, FAST, 1)
		fewest = mini(fewest, system.pickups().size())
	_expect(
		fewest == live,
		"turnover",
		(
			"at the farthest kerb %d always waited, %d kerbs stranding on the way"
			% [live, system.stranded.size() - stranded_before]
		)
	)
	system.free()

	# Mutation: retire_m past the city — the old set stays behind the car.
	var stay: FareProfile = _profile.duplicate()
	stay.retire_m = 1.0e9
	var mutated: FareSystem = _system(_fares, stay, SEED)
	_tick(mutated, home, FAST, live + 3)
	_tick(mutated, far.point, FAST, live + 2)
	_expect(
		mutated.retired == 0 and not _all_within(mutated, far.point, _profile.retire_m),
		"turnover",
		(
			"mutation caught: with nobody ever retired the customers stay %.0f m behind"
			% _profile.retire_m
		)
	)
	mutated.free()

	# A placement radius at or over the retirement one is refused, named.
	var inverted: FareProfile = _profile.duplicate()
	inverted.retire_m = inverted.place_m
	var refused: FareSystem = _system(_fares, inverted, SEED)
	_expect(not refused.usable(), "turnover", "retire_m not over place_m is an inert system")
	refused.free()
	var inside: FareProfile = _profile.duplicate()
	inside.place_m = inside.hail_radius_m
	var unplaceable: FareSystem = _system(_fares, inside, SEED)
	_expect(
		not unplaceable.usable(), "turnover", "place_m not over hail_radius_m is an inert system"
	)
	unplaceable.free()


## The farthest kerb from `home` with another within `place_m` of it that pairs
## — somewhere a customer can be placed. The farthest of all can be a clip
## corner where every kerb near strands, and there the right answer is that
## nobody is swapped, which the drive below would read as a failure.
func _far_with_room(home: Vector3) -> Fare.Stop:
	var scout: FareSystem = _system(_fares, _profile, SEED + 1)
	var by_distance: Array[Fare.Stop] = scout.pool().duplicate()
	by_distance.sort_custom(
		func(a: Fare.Stop, b: Fare.Stop) -> bool:
			return RoadGraph.plan_distance(a.point, home) > RoadGraph.plan_distance(b.point, home)
	)
	var found: Fare.Stop = null
	for stop: Fare.Stop in by_distance:
		if found != null:
			break
		for other: Fare.Stop in scout.pool():
			var apart_m: float = RoadGraph.plan_distance(other.point, stop.point)
			if apart_m <= _profile.hail_radius_m or apart_m > _profile.place_m:
				continue
			if scout.wait_at(other.region, other.id):
				found = stop
				break
	scout.free()
	return found if found != null else by_distance.front()


static func _all_within(system: FareSystem, point: Vector3, max_m: float) -> bool:
	return _count_within(system, point, max_m) == system.pickups().size()


static func _count_within(system: FareSystem, point: Vector3, max_m: float) -> int:
	var within: int = 0
	for stop: Fare.Stop in system.pickups():
		if RoadGraph.plan_distance(stop.point, point) <= max_m:
			within += 1
	return within


## The style combo (`P3-2b`, `Q205`, the user's design): each skill's own
## count, a second skill beside the first leaving it as it was, the gap from
## both sides, the clock held while a skill is in progress, a collision and a
## crash ending it and a touch not, practice counting and a boarding carrying
## it, the bests weighed in the tally, and no money moved.
func _check_combo() -> void:
	var zeroed: SkillProfile = _skills.duplicate()
	zeroed.combo_gap_s = 0.0
	var inert: FareSystem = _system_with({"nodes": []}, _profile, zeroed, SEED)
	_expect(not inert.usable(), "combo", "mutation caught: a zero combo_gap_s is an inert system")
	inert.free()

	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "combo", "SKIP: no pickup on this region alone to drive from")
		return

	var system: FareSystem = _system(_fares, _profile, SEED)
	_combo_climbs = 0
	_combo_ends.clear()
	_combo_broken.clear()
	system.combo_changed.connect(_count_combo_climb)
	system.combo_ended.connect(_count_combo_end)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	var drift_repeat: int = int(ceil(_skills.drift_s / TICK_S))
	var gap_ticks: int = int(ceil(_skills.combo_gap_s / TICK_S))
	var speed_ticks: int = int(ceil(_skills.speed_hold_m / (RUN * TICK_S)))

	# Two awards of one slide, practised: drift ×2.
	_slide(system, FAST, threshold, drift_ticks)
	_expect(
		(
			system.combo.counts[Fare.Skill.DRIFT] == 1
			and _combo_climbs == 1
			and not system.combo.shown()
		),
		"combo",
		"a practised drift starts a combo at ×1, too small to call out"
	)
	_slide(system, FAST, threshold, drift_repeat)
	_expect(
		system.combo.counts[Fare.Skill.DRIFT] == 2 and system.combo.shown(),
		"combo",
		"the same skill again within the gap adds its count: drift ×2"
	)
	# The slide ends and a run at speed starts: longer than the gap with
	# nothing paid, yet the combo holds, because a skill is in progress.
	_fly(system, RUN, speed_ticks - 1, false, true)
	_expect(
		system.combo.live() and system.combo.counts[Fare.Skill.SPEED] == 0,
		"combo",
		(
			"mutation caught: %d ticks at speed with nothing paid, past the %d-tick gap, hold the combo"
			% [speed_ticks - 1, gap_ticks]
		)
	)
	_fly(system, RUN, 1, false, true)
	_expect(
		(
			system.combo.counts[Fare.Skill.SPEED] == 1
			and system.combo.counts[Fare.Skill.DRIFT] == 2
			and system.combo.total() == 3
		),
		"combo",
		"a second skill joins beside the first, which keeps its count: drift ×2, speed ×1"
	)
	# Off the speed: the gap from both sides of its last tick.
	_fly(system, FAST, gap_ticks - 1, false, true)
	_expect(
		system.combo.live() and _combo_ends.is_empty(),
		"combo",
		"one tick short of combo_gap_s with nothing in progress keeps it"
	)
	_fly(system, FAST, 1, false, true)
	_expect(
		(
			not system.combo.live()
			and _combo_ends.size() == 1
			and not _combo_broken[0]
			and _combo_ends[0].total() == 3
			and _combo_ends[0].counts[Fare.Skill.DRIFT] == 2
		),
		"combo",
		"the tick that reaches it ends it, unbroken, its final ×3 announced and the live one empty"
	)
	_expect(
		(
			system.tally.combo_best[Fare.Skill.DRIFT] == 2
			and system.tally.combo_best[Fare.Skill.SPEED] == 1
			and system.tally.combo_best_total == 3
		),
		"combo",
		"the tally holds each skill's best and the best total"
	)

	# A touch does not end one; a collision does.
	_slide(system, FAST, threshold, drift_ticks + drift_repeat)
	_hit(system, _skills.bump_min_kph - 1.0)
	_expect(
		system.combo.live() and _combo_ends.size() == 1,
		"combo",
		"a touch under bump_min_kph is no collision: the combo runs on"
	)
	_hit(system, _skills.bump_min_kph)
	_expect(
		(
			not system.combo.live()
			and _combo_ends.size() == 2
			and _combo_broken[1]
			and _combo_ends[1].total() == 2
		),
		"combo",
		"a collision ends it at once, broken"
	)
	_expect(
		system.tally.combo_best_total == 3 and system.tally.combo_best[Fare.Skill.DRIFT] == 2,
		"combo",
		"and a smaller combo moves no best"
	)
	_slide(system, FAST, 0.0, gap_ticks)
	_slide(system, FAST, threshold, drift_ticks)
	_hit(system, _skills.crash_min_kph)
	_expect(
		_combo_ends.size() == 3 and _combo_broken[2] and _combo_ends[2].total() == 1,
		"combo",
		"a crash ends one too, and a ×1 is still announced for the reader to drop"
	)

	# Carried through a boarding: practised before, paid after, one combo.
	_slide(system, FAST, 0.0, gap_ticks)
	var ends_before: int = _combo_ends.size()
	_slide(system, FAST, threshold, drift_ticks)
	for tick: int in 5:
		system.sample(pickup.point, CRAWL, Vector3.FORWARD, TICK_S)
	_expect(
		system.state == FareSystem.State.CARRYING and system.combo.live(),
		"combo",
		"a boarding inside the gap leaves the combo running"
	)
	_slide(system, FAST, threshold, drift_ticks)
	_expect(
		(
			system.combo.counts[Fare.Skill.DRIFT] == 2
			and _combo_ends.size() == ends_before
			and system.fare.awards.size() == 1
			and is_equal_approx(system.fare.skills_hkd, _skills.drift_hkd)
		),
		"combo",
		"the passenger's drift joins the practised one, and pays its own price, no more"
	)

	system.reset()
	_expect(
		not system.combo.live() and system.tally.combo_best_total == 0,
		"combo",
		"a new run starts with no combo and no combo best"
	)
	system.free()


func _count_combo_climb(_combo: StyleCombo) -> void:
	_combo_climbs += 1


func _count_combo_end(combo: StyleCombo, broken: bool) -> void:
	_combo_ends.append(combo)
	_combo_broken.append(broken)


## The penalties (`P3-50`, `Q148`): the tiers on the speed into the wall from
## both sides of each bar, one wall one dock, the touch that ends a slide,
## the tip floored and the meter untouched, and the table's mutations.
func _check_penalties() -> void:
	var zeroed: SkillProfile = _skills.duplicate()
	zeroed.crash_hkd = 0.0
	var inert: FareSystem = _system_with({"nodes": []}, _profile, zeroed, SEED)
	_expect(not inert.usable(), "penalty", "mutation caught: a zero crash_hkd is an inert system")
	inert.free()
	var folded: SkillProfile = _skills.duplicate()
	folded.crash_min_kph = folded.bump_min_kph
	var flat: FareSystem = _system_with({"nodes": []}, _profile, folded, SEED)
	_expect(not flat.usable(), "penalty", "and so is a crash bar that is not over the bump bar")
	flat.free()

	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "penalty", "SKIP: no pickup on this region alone to drive from")
		return

	var system: FareSystem = _system(_fares, _profile, SEED)
	_skilled = 0
	system.skilled.connect(_count_skilled)
	_tick(system, pickup.point, CRAWL, 5)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	var repeat_ticks: int = int(ceil(_skills.drift_s / TICK_S))
	var cool_ticks: int = int(ceil(_skills.crash_cool_s / TICK_S))
	# Three awards of one slide, so the tip holds more than two bumps and the
	# docks below are seen before the floor.
	var slid: int = 3
	_slide(system, FAST, threshold, drift_ticks + (slid - 1) * repeat_ticks)
	_slide(system, FAST, 0.0, 1)
	var live: float = system.fare.tip_hkd
	var drifted: float = slid * _skills.drift_hkd + slid * (slid - 1) / 2.0 * _skills.drift_step_hkd
	_expect(
		(
			system.fare.awards.size() == slid
			and is_equal_approx(live, drifted)
			and live > 2.0 * _skills.bump_hkd
		),
		"penalty",
		"a drift in the tip to dock, over two bumps (HK$%.1f)" % live
	)

	_hit(system, _skills.bump_min_kph - 1.0)
	_expect(
		system.fare.awards.size() == 3 and is_equal_approx(system.fare.tip_hkd, live),
		"penalty",
		"a kph under bump_min_kph is a touch: nothing docked, nothing said"
	)
	_hit(system, _skills.bump_min_kph)
	_expect(
		(
			system.fare.awards.size() == 4
			and system.fare.awards[3].skill == Fare.Skill.BUMP
			and is_equal_approx(system.fare.awards[3].hkd, -_skills.bump_hkd)
			and is_equal_approx(system.fare.tip_hkd, live - _skills.bump_hkd)
			and _skilled == 4
		),
		"penalty",
		"AT bump_min_kph a collision docks bump_hkd from the live tip and is announced"
	)
	_hit(system, _skills.crash_min_kph)
	_expect(
		system.fare.awards.size() == 4,
		"penalty",
		"a crash on the next tick is the same wall: inside crash_cool_s nothing more is docked"
	)
	# The ignored hit was a tick of the window too: one short is cool_ticks
	# minus that tick, minus this probe.
	_tick(system, FAR_AWAY, FAST, cool_ticks - 3)
	_hit(system, _skills.crash_min_kph)
	_expect(system.fare.awards.size() == 4, "penalty", "one tick short of crash_cool_s, still")
	_hit(system, _skills.crash_min_kph - 1.0)
	_expect(
		(
			system.fare.awards.size() == 5
			and system.fare.awards[4].skill == Fare.Skill.BUMP
			and is_equal_approx(system.fare.tip_hkd, live - 2.0 * _skills.bump_hkd)
		),
		"penalty",
		"the tick that reaches crash_cool_s docks again, and a kph under crash_min_kph is a bump"
	)
	_tick(system, FAR_AWAY, FAST, cool_ticks - 1)
	_hit(system, _skills.crash_min_kph)
	var owed: float = drifted - 2.0 * _skills.bump_hkd - _skills.crash_hkd
	_expect(
		(
			system.fare.awards.size() == 6
			and system.fare.awards[5].skill == Fare.Skill.CRASH
			and is_equal_approx(system.fare.awards[5].hkd, -_skills.crash_hkd)
			and is_equal_approx(system.fare.skills_hkd, owed)
			and is_equal_approx(system.fare.tip_hkd, FareSystem.tip_of(0.0, owed))
			and system.fare.count_of(Fare.Skill.CRASH) == 1
		),
		"penalty",
		(
			"AT crash_min_kph a crash docks crash_hkd; the skills owe HK$%.1f and the tip floors at %.1f"
			% [owed, system.fare.tip_hkd]
		)
	)
	var reading: float = system.fare.meter.reading_hkd()
	_tick(system, FAR_AWAY, FAST, 1)
	_expect(
		system.fare.meter.reading_hkd() >= reading, "penalty", "the meter is never docked (`Q141`)"
	)

	# A touch ends a slide: the dwell restarts from the contact.
	_tick(system, FAR_AWAY, FAST, cool_ticks)
	var before: int = system.fare.awards.size()
	_slide(system, FAST, threshold, drift_ticks - 1)
	system.sample(FAR_AWAY, FAST, Vector3.FORWARD, TICK_S, threshold, false, true, 1.0)
	_slide(system, FAST, threshold, drift_ticks - 1)
	_expect(
		system.fare.awards.size() == before,
		"penalty",
		"a touch mid-slide ends the slide: drift_min_s counts again from the contact"
	)
	_slide(system, FAST, threshold, 1)
	_expect(
		(
			system.fare.awards.size() == before + 1
			and system.fare.awards[before].skill == Fare.Skill.DRIFT
		),
		"penalty",
		"and the slide after it pays on its own dwell"
	)

	# Delivered: the time joins the skills at the door, so a debt that
	# emptied the live tip comes off the time rather than the meter.
	var skills_owed: float = system.fare.skills_hkd
	_tick(system, system.fare.destination.point, CRAWL, 1)
	_expect(system.deliveries == 1, "penalty", "delivered")
	_expect(
		(
			is_equal_approx(
				system.fare.tip_hkd, FareSystem.tip_of(system.fare.time_hkd, system.fare.skills_hkd)
			)
			and system.fare.skills_hkd <= skills_owed + _skills.early_hkd + 1e-6
			and is_equal_approx(
				system.fare.banked_hkd, system.fare.meter.reading_hkd() + system.fare.tip_hkd
			)
		),
		"penalty",
		(
			"at the door the tip is the time plus the skills, floored, over the whole meter (HK$%.2f)"
			% system.fare.banked_hkd
		)
	)
	system.free()

	# Half the price docks less on the same drive.
	var cheaper: SkillProfile = _skills.duplicate()
	cheaper.crash_hkd = _skills.crash_hkd * 0.5
	var priced: FareSystem = _system(_fares, _profile, SEED)
	var lenient: FareSystem = _system_with(_fares, _profile, cheaper, SEED)
	for each: FareSystem in [priced, lenient]:
		_tick(each, pickup.point, CRAWL, 5)
		_slide(each, FAST, threshold, drift_ticks)
		_slide(each, FAST, 0.0, 1)
		_hit(each, _skills.crash_min_kph)
	_expect(
		lenient.fare.skills_hkd > priced.fare.skills_hkd,
		"penalty",
		"mutation caught: half the crash price docks less"
	)
	priced.free()
	lenient.free()


## The ledger (`P3-76`): every skill in one table, the page's sum equal to what
## banked through a delivery, a floored tip and a walked fare, practice in the
## counts and out of the money, and bests that outlive the boarding.
func _check_tally() -> void:
	var seen: Array[Fare.Skill] = []
	seen.append_array(SessionTally.BONUSES)
	seen.append_array(SessionTally.PENALTIES)
	for value: int in Fare.Skill.values():
		_expect(
			seen.count(value as Fare.Skill) == 1,
			"tally",
			"%s is in exactly one table" % Fare.Skill.find_key(value)
		)

	var scout: FareSystem = _system(_fares, _profile, SEED)
	var pickup: Fare.Stop = _reachable_pickup(scout)
	var all_stranded: bool = scout.pickups().is_empty() and not scout.stranded.is_empty()
	scout.free()
	if pickup == null:
		_expect(all_stranded, "tally", "SKIP: no pickup on this region alone to drive from")
		return

	var system: FareSystem = _system(_fares, _profile, SEED)
	var threshold: float = _slip_threshold_deg
	var drift_ticks: int = int(ceil(_skills.drift_min_s / TICK_S))
	var cool_ticks: int = int(ceil(_skills.crash_cool_s / TICK_S))

	# Empty: counted, never in the money, and the bests start here.
	_slide(system, FAST, threshold, drift_ticks + 2)
	_slide(system, FAST, 0.0, 1)
	_hit(system, _skills.crash_min_kph)
	var tally: SessionTally = system.tally
	_expect(
		(
			tally.counts[Fare.Skill.DRIFT] > 0
			and tally.counts[Fare.Skill.CRASH] == 1
			and is_zero_approx(tally.total_hkd())
			and is_zero_approx(tally.bonus_hkd())
			and is_zero_approx(tally.penalty_hkd())
		),
		"tally",
		"practice is on the count and in no money"
	)
	var practice_slide: float = tally.longest_slide_s
	_expect(
		is_equal_approx(practice_slide, (drift_ticks + 2) * TICK_S),
		"tally",
		"the longest slide is the paid slide's whole length (%.2f s)" % practice_slide
	)
	# One tick short of a paying slide moves no best.
	var short: FareSystem = _system(_fares, _profile, SEED)
	_slide(short, FAST, threshold, drift_ticks - 1)
	_expect(
		is_zero_approx(short.tally.longest_slide_s) and is_inf(short.tally.closest_pass_m),
		"tally",
		"a slide one tick short of paying is no best"
	)
	short.free()
	_tick(system, FAR_AWAY, FAST, cool_ticks)

	# A slide held through the boarding: the tracker forgets it, the best keeps it.
	_slide(system, FAST, threshold, drift_ticks + 6)
	var held: float = tally.longest_slide_s
	for tick: int in 5:
		system.sample(pickup.point, CRAWL, Vector3.FORWARD, TICK_S, threshold)
	_expect(
		system.state == FareSystem.State.CARRYING and tally.longest_slide_s >= held,
		"tally",
		"mutation caught: the best outlives the boarding's reset"
	)
	_expect(held > practice_slide, "tally", "and a longer slide is a longer best")

	# A delivered fare, with a bonus and a penalty on it.
	_slide(system, FAST, 0.0, 1)
	_slide(system, FAST, threshold, drift_ticks)
	_slide(system, FAST, 0.0, 1)
	_tick(system, FAR_AWAY, FAST, cool_ticks)
	_hit(system, _skills.bump_min_kph)
	var awards: Array[Fare.Award] = system.fare.awards.duplicate()
	_tick(system, system.fare.destination.point, CRAWL, 1)
	_expect(system.deliveries == 1, "tally", "delivered")
	var awarded: float = 0.0
	for award: Fare.Award in system.fare.awards:
		awarded += award.hkd
	_expect(awards.size() >= 2, "tally", "a bonus and a penalty are on the fare")
	_expect(
		(
			is_equal_approx(tally.bonus_hkd() + tally.penalty_hkd(), awarded)
			and is_equal_approx(tally.penalty_hkd(), -_skills.bump_hkd)
		),
		"tally",
		"the two tables hold the delivered fare's awards, HK$%.1f" % awarded
	)
	_expect(
		is_equal_approx(tally.total_hkd(), system.earned_hkd),
		"tally",
		"the page's sum is what banked (HK$%.2f)" % system.earned_hkd
	)

	# The floor: a debt bigger than the time. The page still closes.
	_armed_again(system)
	for crash: int in 3:
		_hit(system, _skills.crash_min_kph)
		_tick(system, FAR_AWAY, FAST, cool_ticks)
	# A second on the clock, so the time cannot cover the debt or earn the early.
	system.fare.remaining_s = 1.0
	_tick(system, system.fare.destination.point, CRAWL, 1)
	_expect(
		system.deliveries == 2 and tally.floored_hkd > 0.0,
		"tally",
		"a debt past the tip is floored (HK$%.2f given back)" % tally.floored_hkd
	)
	_expect(
		is_equal_approx(tally.total_hkd(), system.earned_hkd),
		"tally",
		"mutation caught: the page closes over the floor (HK$%.2f)" % system.earned_hkd
	)

	# A walked fare: on the count, off the money, its loss on its own line.
	var before_bonus: float = tally.bonus_hkd()
	var before_earned: float = system.earned_hkd
	_armed_again(system)
	_slide(system, FAST, threshold, drift_ticks)
	_slide(system, FAST, 0.0, 1)
	var lost: float = system.fare.meter.reading_hkd() + maxf(system.fare.skills_hkd, 0.0)
	system.fare.remaining_s = TICK_S
	_tick(system, FAR_AWAY, FAST, 1)
	_expect(system.bails == 1, "tally", "walked")
	_expect(
		(
			is_equal_approx(tally.bonus_hkd(), before_bonus)
			and is_equal_approx(system.earned_hkd, before_earned)
			and is_equal_approx(tally.total_hkd(), system.earned_hkd)
		),
		"tally",
		"mutation caught: a walked fare's awards never reach the tables"
	)
	_expect(
		tally.forfeited_hkd >= lost, "tally", "its loss is said (HK$%.2f)" % tally.forfeited_hkd
	)

	# Air: only an upright landing counts, and the top speed is the ground's.
	var flyer: FareSystem = _system(_fares, _profile, SEED)
	var air_ticks: int = int(ceil(_skills.air_min_s / TICK_S))
	_fly(flyer, FAST * 5.0, air_ticks, true, true)
	_expect(
		is_zero_approx(flyer.tally.top_speed_kph),
		"tally",
		"mutation caught: speed in the air is no record"
	)
	_fly(flyer, FAST, 1, false, false)
	_expect(is_zero_approx(flyer.tally.longest_flight_s), "tally", "a roof landing is no flight")
	_fly(flyer, FAST, air_ticks, true, true)
	_fly(flyer, FAST, 1, false, true)
	_expect(
		(
			is_equal_approx(flyer.tally.longest_flight_s, air_ticks * TICK_S)
			and is_equal_approx(flyer.tally.top_speed_kph, FAST * 3.6)
		),
		"tally",
		(
			"an upright landing is the flight (%.2f s), and the ground's speed is the top"
			% flyer.tally.longest_flight_s
		)
	)
	flyer.free()

	# The closest pass: read off a paid pass on the system's own near miss.
	var passer: FareSystem = _system(_fares, _profile, SEED)
	var clearance: float = _skills.close_call_m / 2.0
	_pass_on(passer, clearance, PASS_MPS)
	_expect(
		absf(passer.tally.closest_pass_m - clearance) < 1e-3,
		"tally",
		"the closest pass is the paid pass's clearance (%.3f m)" % passer.tally.closest_pass_m
	)
	passer.free()

	system.reset()
	_expect(
		system.tally != tally and system.tally.is_empty() and system.deliveries == 0,
		"tally",
		"a fresh run is a fresh ledger"
	)
	system.free()


## Clear of the last stop and on to a customer waiting now, boarded again: the
## one the last fare took is off the kerb (`Q203`).
static func _armed_again(system: FareSystem) -> void:
	_tick(system, FAR_AWAY, CRAWL, 2)
	_tick(system, system.pickups()[0].point, CRAWL, 5)


## `_pass`'s swerve at `clearance_m`, through `system.sample` so the tally sees it.
func _pass_on(system: FareSystem, clearance_m: float, speed_mps: float) -> void:
	var aside: float = CAR_HALF_M.x + PARKED_EXTENT.size.x / 2.0 + clearance_m
	var obstacle: Dictionary = {
		"transform": Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -30.0)),
		"extent": PARKED_EXTENT,
		"id": 7,
	}
	var at := Transform3D(Basis.IDENTITY, Vector3.ZERO)
	var velocity := Vector3(0.0, 0.0, -speed_mps)
	var swerved: bool = false
	for tick: int in int(ceil(60.0 / speed_mps / TICK_S)) + 4:
		if not swerved and at.origin.z <= -18.0:
			at.origin.x = aside
			swerved = true
		system.sample(
			FAR_AWAY,
			speed_mps,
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
