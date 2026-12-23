class_name DriverRecord
extends RefCounted
## What the driver has done (`Q162`, `P3-76`, `Q169`): the best shift's total and
## the lifetime books, kept in the `records` section of `Settings`' file. Moved
## verbatim out of `settings.gd` (`Q345`): the preferences named `SessionTally`,
## `Fare.Skill` and `ExamSheet` to hold it, so `core/` leaned on `fares/`.

## The section of the settings file the record is kept in.
const RECORDS: String = "records"
const KEY_SHIFT_BEST: String = "shift_best_hkd"
const KEY_SHIFTS: String = "shifts_finished"
## A skill's two lines in the lifetime books, under its name (`ExamSheet.key_of`).
const COUNT_SUFFIX: String = "_count"
const HKD_SUFFIX: String = "_hkd"
## The most of a skill one style combo held (`Q205`): `drift_combo_best`.
const COMBO_SUFFIX: String = "_combo_best"


## The best shift's total in HK$ (`Q162`), 0 before the first.
static func best_shift_hkd() -> float:
	return float(Settings.records().get_value(RECORDS, KEY_SHIFT_BEST, 0.0))


## Weigh a shift's total against the best and keep the larger: true, and
## written, when `hkd` beats it. A tie is not a new best.
static func record_shift(hkd: float) -> bool:
	if hkd <= best_shift_hkd():
		return false
	var file: ConfigFile = Settings.records()
	file.set_value(RECORDS, KEY_SHIFT_BEST, hkd)
	Settings.keep(file)
	return true


## The driver's lifetime books (`P3-76`, `Q169`), the 成績表's shape. Empty before
## the first run.
static func lifetime() -> SessionTally:
	var file: ConfigFile = Settings.records()
	var tally := SessionTally.new()
	for skill: int in Fare.Skill.values():
		var key: String = ExamSheet.key_of(skill as Fare.Skill)
		tally.counts[skill] = int(file.get_value(RECORDS, key + COUNT_SUFFIX, 0))
		tally.banked[skill] = float(file.get_value(RECORDS, key + HKD_SUFFIX, 0.0))
		tally.combo_best[skill] = int(file.get_value(RECORDS, key + COMBO_SUFFIX, 0))
	for field: String in SessionTally.SUMS + SessionTally.BESTS:
		tally.set(field, file.get_value(RECORDS, field, tally.get(field)))
	return tally


## Shifts run to 交更 (`END SHIFT` is not one: half a shift is not a total).
static func shifts_finished() -> int:
	return int(Settings.records().get_value(RECORDS, KEY_SHIFTS, 0))


## Add what `tally` has done since it was last banked to the lifetime books, one
## write for the lot. Nothing new and no finished shift writes nothing, so a
## pause on a parked car touches no file.
static func bank_tally(tally: SessionTally, shift_finished: bool) -> void:
	var delta: SessionTally = tally.take_unsaved()
	if delta.is_empty() and not shift_finished:
		return
	var sum: SessionTally = lifetime()
	sum.add(delta)
	var file: ConfigFile = Settings.records()
	for skill: int in Fare.Skill.values():
		var key: String = ExamSheet.key_of(skill as Fare.Skill)
		file.set_value(RECORDS, key + COUNT_SUFFIX, sum.counts[skill])
		file.set_value(RECORDS, key + HKD_SUFFIX, sum.banked[skill])
		file.set_value(RECORDS, key + COMBO_SUFFIX, sum.combo_best[skill])
	for field: String in SessionTally.SUMS + SessionTally.BESTS:
		# An untried best is left off the file: a ConfigFile's INF is not worth
		# trusting across a platform, and absent reads as untried.
		if not is_inf(float(sum.get(field))):
			file.set_value(RECORDS, field, sum.get(field))
	if shift_finished:
		file.set_value(RECORDS, KEY_SHIFTS, shifts_finished() + 1)
	Settings.keep(file)
