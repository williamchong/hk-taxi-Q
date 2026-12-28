class_name TrafficTurns
extends RefCounted
## The plan geometry of a turn (`P3-3c`): the curve a car drives from one road's
## mouth to the next, and whether two such curves meet. Pure and static, so
## `TrafficSystem` and `verify_traffic.gd` ask the same arithmetic.

## Samples a turn curve's length is measured over.
const CURVE_SAMPLES: int = 8


## Whether two turn paths meet in plan: a stretch of each within `reach_m` of
## the other at more than the angle whose sine is `min_sin`, or within `touch_m`
## at any angle. Under the angle the two run side by side or head to head, and
## meet only where their bodies would (seeds 4 and 7: a car joining a road ran
## alongside one crossing its mouth, nearer than its width).
static func paths_cross(
	a: PackedVector3Array, b: PackedVector3Array, reach_m: float, touch_m: float, min_sin: float
) -> bool:
	var a_plan: PackedVector2Array = plan_points(a)
	var b_plan: PackedVector2Array = plan_points(b)
	return plans_cross(
		a_plan,
		plan_dirs(a_plan),
		plan_bounds(a_plan),
		b_plan,
		plan_dirs(b_plan),
		plan_bounds(b_plan),
		reach_m,
		touch_m,
		min_sin
	)


## `paths_cross` on two paths already read into plan (`plan_points`, `plan_dirs`,
## `plan_bounds`): the traffic keeps a car's with its path, read once a tick,
## where the test is asked of it against every car near its junction.
static func plans_cross(
	a_plan: PackedVector2Array,
	a_dirs: PackedVector2Array,
	a_bounds: Rect2,
	b_plan: PackedVector2Array,
	b_dirs: PackedVector2Array,
	b_bounds: Rect2,
	reach_m: float,
	touch_m: float,
	min_sin: float
) -> bool:
	if not a_bounds.grow(maxf(reach_m, touch_m)).intersects(b_bounds):
		return false
	for i: int in a_plan.size() - 1:
		var a0: Vector2 = a_plan[i]
		var a1: Vector2 = a_plan[i + 1]
		if a0.is_equal_approx(a1):
			continue
		var a_dir: Vector2 = a_dirs[i]
		for j: int in b_dirs.size():
			if b_dirs[j] == Vector2.ZERO:
				continue
			var crossing: bool = absf(a_dir.cross(b_dirs[j])) >= min_sin
			if segment_gap(a0, a1, b_plan[j], b_plan[j + 1]) < (reach_m if crossing else touch_m):
				return true
	return false


## `path` read into `plan` and `dirs` in place, as `plan_points` and `plan_dirs`
## make them, and the box round it as `plan_bounds` does: one pass, for a path
## read afresh every tick. An empty path leaves both empty, which crosses nothing.
static func write_plan(
	path: PackedVector3Array, plan: PackedVector2Array, dirs: PackedVector2Array
) -> Rect2:
	plan.resize(path.size())
	dirs.resize(maxi(path.size() - 1, 0))
	if path.is_empty():
		return Rect2()
	plan[0] = Vector2(path[0].x, path[0].z)
	var bounds := Rect2(plan[0], Vector2.ZERO)
	for index: int in range(1, path.size()):
		plan[index] = Vector2(path[index].x, path[index].z)
		dirs[index - 1] = (plan[index] - plan[index - 1]).normalized()
		bounds = bounds.expand(plan[index])
	return bounds


static func plan_points(path: PackedVector3Array) -> PackedVector2Array:
	var plan: PackedVector2Array = []
	plan.resize(path.size())
	for index: int in path.size():
		plan[index] = Vector2(path[index].x, path[index].z)
	return plan


## Each stretch's direction, zero for one of no length.
static func plan_dirs(plan: PackedVector2Array) -> PackedVector2Array:
	var dirs: PackedVector2Array = []
	dirs.resize(plan.size() - 1)
	for j: int in dirs.size():
		dirs[j] = (plan[j + 1] - plan[j]).normalized()
	return dirs


static func plan_bounds(plan: PackedVector2Array) -> Rect2:
	var bounds := Rect2(plan[0], Vector2.ZERO)
	for point: Vector2 in plan:
		bounds = bounds.expand(point)
	return bounds


## The least plan distance between two segments: 0 where they cross.
static func segment_gap(a0: Vector2, a1: Vector2, b0: Vector2, b1: Vector2) -> float:
	if Geometry2D.segment_intersects_segment(a0, a1, b0, b1) != null:
		return 0.0
	return minf(
		minf(
			a0.distance_to(Geometry2D.get_closest_point_to_segment(a0, b0, b1)),
			a1.distance_to(Geometry2D.get_closest_point_to_segment(a1, b0, b1))
		),
		minf(
			b0.distance_to(Geometry2D.get_closest_point_to_segment(b0, a0, a1)),
			b1.distance_to(Geometry2D.get_closest_point_to_segment(b1, a0, a1))
		)
	)


## Where the line in along `into` meets the line out along `out`, in plan, at the
## chord's middle height; or `Vector3.INF` where they do not meet ahead of both
## (straight on, or a kink the wrong way).
static func turn_meet(p0: Vector3, into: Vector3, p2: Vector3, out: Vector3) -> Vector3:
	var chord: Vector3 = p2 - p0
	var denom: float = into.x * out.z - into.z * out.x
	if absf(denom) < 0.05:
		return Vector3.INF
	var a: float = (chord.x * out.z - chord.z * out.x) / denom
	var b: float = (into.x * chord.z - chord.x * into.z) / denom
	var reach: float = Vector2(chord.x, chord.z).length()
	if a <= 0.0 or b <= 0.0 or a > reach * 2.0 or b > reach * 2.0:
		return Vector3.INF
	var meet: Vector3 = p0 + into * a
	meet.y = (p0.y + p2.y) * 0.5
	return meet


## The four points of the cubic a turn drives from `p0`, leaving along `into`, to
## `p2`, arriving along `out` (`Q289`). Where the two lines meet ahead of both it
## is the quadratic bent at their corner, raised to a cubic; where they do not,
## each end leaves along its own road a third of the chord. That fallback was the
## chord's middle, a straight line whose heading snapped at the mouth: 758 of
## 1,659 lane-moves on the two regions joined, 125 by 15° or more, and on Hysan
## Avenue a straight-on car's tail swung into the right turner beside it.
## Mirrored by `etl/pipeline/signals.py`'s `turn_curve`, which holds a stop
## clear of the curves this draws (`Q287`): change both together.
static func turn_curve(p0: Vector3, into: Vector3, p2: Vector3, out: Vector3) -> PackedVector3Array:
	var meet: Vector3 = turn_meet(p0, into, p2, out)
	if meet.is_finite():
		return [p0, p0.lerp(meet, 2.0 / 3.0), p2.lerp(meet, 2.0 / 3.0), p2]
	var chord: Vector3 = p2 - p0
	var handle: float = Vector2(chord.x, chord.z).length() / 3.0
	var middle_y: float = (p0.y + p2.y) * 0.5
	var leave: Vector3 = p0 + Vector3(into.x, 0.0, into.z) * handle
	leave.y = lerpf(p0.y, middle_y, 2.0 / 3.0)
	var arrive: Vector3 = p2 - Vector3(out.x, 0.0, out.z) * handle
	arrive.y = lerpf(p2.y, middle_y, 2.0 / 3.0)
	return [p0, leave, arrive, p2]


## The point `u` of the way along a `turn_curve`.
static func curve_point(curve: PackedVector3Array, u: float) -> Vector3:
	var v: float = 1.0 - u
	return (
		curve[0] * (v * v * v)
		+ curve[1] * (3.0 * v * v * u)
		+ curve[2] * (3.0 * v * u * u)
		+ curve[3] * (u * u * u)
	)


static func curve_length(curve: PackedVector3Array) -> float:
	var total: float = 0.0
	var last: Vector3 = curve[0]
	for index: int in range(1, CURVE_SAMPLES + 1):
		var point: Vector3 = curve_point(curve, float(index) / CURVE_SAMPLES)
		total += last.distance_to(point)
		last = point
	return total


## Whether two boxes overlap in plan, each an `extent` standing at a transform:
## no axis of either separates them.
static func boxes_overlap(a_at: Transform3D, a: AABB, b_at: Transform3D, b: AABB) -> bool:
	var a_centre: Vector3 = a_at * a.get_center()
	var b_centre: Vector3 = b_at * b.get_center()
	var apart := Vector2(b_centre.x - a_centre.x, b_centre.z - a_centre.z)
	var halves: Array[Vector2] = []
	for half: Vector3 in [
		a_at.basis.x * a.size.x * 0.5,
		a_at.basis.z * a.size.z * 0.5,
		b_at.basis.x * b.size.x * 0.5,
		b_at.basis.z * b.size.z * 0.5,
	]:
		halves.append(Vector2(half.x, half.z))
	for axis: Vector2 in halves:
		var unit: Vector2 = axis.normalized()
		var reach: float = 0.0
		for half: Vector2 in halves:
			reach += absf(half.dot(unit))
		if absf(apart.dot(unit)) >= reach:
			return false
	return true
