## Which parked vehicles stand at an hour (`P3-73`, `Q161`) — the arithmetic
## `parked_layer.gd` places by and `verify_parked.gd` grades, with no node in
## it so the tool can drive it without a city.
##
## A placement carries `hours`, `[from_h, to_h]` on a 24 h clock wrapping past
## midnight or null for always, and a `chance`, the share of visits it is
## found. The hour is the lighting rig's `time_of_day` (`Q160`) read against
## `ParkedProfile`'s clock — never a second clock — and a chance is drawn on a
## hash of the placement and the roll, so two reads of one roll agree and the
## next roll is a different street.
##
## ⚠️ `in_window` restates `pipeline/parked.py::in_window`; the ETL writes the
## windows and this reads them, and the two are held to each other by
## `verify_parked.gd`'s table of hours.
extends RefCounted


## The clock reading for the rig's `time_of_day`, on a 24 h clock.
static func hour_of(time_of_day: float, start_h: float, end_h: float) -> float:
	# Not capped at 1: a free drive's day runs on past the shift's end (`Q225`).
	var hour: float = start_h + maxf(time_of_day, 0.0) * (end_h - start_h)
	return fposmod(hour, 24.0)


## Whether `hour` falls in `[from_h, to_h)`, wrapping past midnight. An empty
## window is always.
static func in_window(hour: float, hours: Array) -> bool:
	if hours.size() != 2:
		return true
	var low: float = float(hours[0])
	var high: float = float(hours[1])
	if low < high:
		return low <= hour and hour < high
	return hour >= low or hour < high


## What a placement is drawn on: where it stands in its region, to 0.1 m.
## 🔴 Never its index in the list (`Q375`): one placement fewer re-rolled every
## vehicle listed after it, so a change to two vehicles on one road changed
## which stood on every other.
static func key_of(at: Vector3) -> int:
	return hash(Vector3i((at * 10.0).round()))


## The draw for one placement on one roll, in [0, 1): a hash, so it is the
## same every time it is asked and different on the next roll.
static func draw(index: int, roll: int) -> float:
	var mixed: int = hash(Vector2i(index, roll))
	return float(absi(mixed) % 100000) / 100000.0


## The roll a livery is drawn on (`Q167`): never a visit's, which count up
## from 0, so a vehicle keeps its colour whichever visit stands it.
const LIVERY_ROLL: int = -1
## The livery that keeps the authored colour: `vehicle_body.gdshader` paints
## only where the alpha is set.
const NO_LIVERY := Color(0.0, 0.0, 0.0, 0.0)


## What placement `index` wears out of `palette`: a colour with alpha 1, which
## `vehicle_body.gdshader` paints its livery panels in, or clear (alpha 0) for
## an empty palette — the authored colour.
static func livery(index: int, palette: PackedColorArray) -> Color:
	if palette.is_empty():
		return NO_LIVERY
	var pick: int = mini(floori(draw(index, LIVERY_ROLL) * palette.size()), palette.size() - 1)
	var worn: Color = palette[pick]
	worn.a = 1.0
	return worn


## Whether placement `index`, with `hours` and `chance`, stands at `hour` on
## this `roll`.
static func present(index: int, hours: Array, chance: float, hour: float, roll: int) -> bool:
	if not in_window(hour, hours):
		return false
	if chance >= 1.0:
		return true
	return draw(index, roll) < chance


## The plan cell a point falls in.
static func cell_of(at: Vector3, cell_m: float) -> Vector2i:
	return Vector2i(floori(at.x / cell_m), floori(at.z / cell_m))


## How far `eye` stands in plan from the nearest point of a cell's box — 0
## inside it. ⚠️ **Never the centre**: a 300 m cell's corner is 212 m from it,
## so a cell whose centre stood just past 415 m held vehicles about 200 m off,
## and the engine cut it whole there (`Q214`).
static func cell_distance(eye: Vector3, cell: Vector2i, cell_m: float) -> float:
	var box := AABB(Vector3(cell.x * cell_m, 0.0, cell.y * cell_m), Vector3(cell_m, 0.0, cell_m))
	return TileStreaming.plan_distance_to(box, eye)
