class_name BreakawayPosts
extends RefCounted
## The lamp columns and sign poles of one layer, as posts the taxi knocks down
## (`Q288`). `city_layer.gd` builds one for a layer marked `breakaway` and hands
## it each post kind's draws and bodies as it stands them; this is the owner
## `Breakaway` names on those bodies.
##
## A railing's panel is a post too (`Q373`): its shape is the placer's box, and
## it falls about its own run (`Post.run`) rather than the way it was hit.
##
## Nothing runs until a post breaks, and nothing new collides. A broken post:
##   - turns its cylinder off, deferred, since the call comes from inside the
##     physics step. Its contacts until then are ignored (`is_down`);
##   - hides its instance in every `MultiMesh` that draws it — the column, the
##     lamp's pool of light, a sign's faces — by writing it a zero basis;
##   - falls as a copy of those meshes, tweened about its foot away from the
##     hit, lies `lie_s`, sinks and is freed. The copy collides with nothing, and
##     a lantern on it is put out (the user's call).
## It stays broken until the layer is built again.
##
## 🔴 **A sign's faces are joined to their pole by plan position**, the one key
## the document has: `signs.py` stands each face on its pole's `pos` in plan. A
## face that finds no pole is counted (`unhung`) and `VerifyLayer` fails on it.

const PropBatch = preload("res://scripts/city/prop_batch.gd")

## A plan position is matched to this, in metres; the ETL writes 0.1 mm.
const PLAN_SNAP_M: float = 0.01
## The shader parameter a lit lantern rides (`signs.gdshader`, `Q160`).
const LANTERN_GLOW: StringName = &"lantern_glow"
## The way a library panel runs in its own frame (`railing_mesh.py`'s `_unit`).
const PANEL_RUN := Vector3.FORWARD


## One instance of a `MultiMesh` that draws part of a post.
class Draw:
	extends RefCounted
	var multi: MultiMesh
	var index: int

	func _init(drawn_by: MultiMesh, at_index: int) -> void:
		multi = drawn_by
		index = at_index


## A face hanging on a post: its mesh where it stands in the world, and where
## the `MultiMesh` draws it.
class Face:
	extends RefCounted
	var mesh: Mesh
	var at: Transform3D
	var draw: Draw


## One post: what collides, what draws it, and what falls.
class Post:
	extends RefCounted
	var shape: CollisionShape3D
	## The shape's index in its body, which `get_contact_collider_shape` reads.
	var shape_index: int
	var mesh: Mesh
	var at: Transform3D
	## The column or pole first, then a lamp's pool, then a sign's faces.
	var draws: Array[Draw] = []
	var faces: Array[Face] = []
	## What the taxi carries off it, kg.
	var kg: float = 0.0
	## A panel's run in plan, which it falls about; zero for a post, which
	## falls the way it was hit.
	var run: Vector3 = Vector3.ZERO
	var down: bool = false


var _parent: Node3D
## The shipped table, for the caller to read a post's or a panel's mass from.
var profile: BreakawayProfile
var _break_mps: float = 0.0
## Every post by its body's instance id, then by its shape's index in it:
## `PropBatch.posts` adds one shape a child in its cell's order, so a post's
## place in its cell is its shape's index. `VerifyLayer` holds that.
var _by_body: Dictionary[int, Array] = {}
## Every post, by its foot's plan key, until `hang_all` has joined the faces.
var _by_plan: Dictionary[Vector2i, Post] = {}
## Faces stood before their poles, by plan key.
var _faces: Dictionary[Vector2i, Array] = {}
var _fallen: Array[Node3D] = []
var _unlit: Dictionary[Material, Material] = {}


## The posts of `layer` under `parent`, or null with the error pushed: a
## profile missing, or a speed of 0 that breaks at a touch. What each post
## weighs is `stand`'s to be told.
static func make(parent: Node3D, layer: String) -> BreakawayPosts:
	var shipped := load(BreakawayProfile.PATH) as BreakawayProfile
	if shipped == null:
		push_error("%s: breakaway is on and %s is missing" % [layer, BreakawayProfile.PATH])
		return null
	if shipped.break_kph <= 0.0:
		push_error("%s: %s gives it no break speed" % [layer, BreakawayProfile.PATH])
		return null
	var made := BreakawayPosts.new()
	made._parent = parent
	made.profile = shipped
	made._break_mps = shipped.break_kph / 3.6
	return made


## The posts of one kind, each of `kg`, stood as `transforms` and drawn by
## `nodes` and `bodies` — `PropBatch.batches`' and `PropBatch.posts`' returns
## for them, or `PropBatch.boxes`' for panels, which fall about `run`, their
## line in their own frame (`PANEL_RUN`).
## The posts in `transforms`' order, for `pools`; none, with the error pushed,
## for a kind of no mass.
func stand(
	mesh: Mesh,
	transforms: Array[Transform3D],
	nodes: Array[MultiMeshInstance3D],
	bodies: Array[StaticBody3D],
	cells: PropCellProfile,
	kg: float,
	run: Vector3 = Vector3.ZERO
) -> Array[Post]:
	var stood: Array[Post] = []
	if kg <= 0.0:
		push_error("%s gives a breakable kind no mass" % BreakawayProfile.PATH)
		return stood
	var slots: Array[Vector2i] = PropBatch.slots(transforms, cells)
	for index: int in transforms.size():
		var slot: Vector2i = slots[index]
		var body: StaticBody3D = bodies[slot.x]
		var post := Post.new()
		post.shape = body.get_child(slot.y) as CollisionShape3D
		post.shape_index = slot.y
		post.mesh = mesh
		post.at = transforms[index]
		post.kg = kg
		post.run = post.at.basis * run
		post.draws.append(Draw.new(nodes[slot.x].multimesh, slot.y))
		var in_body: Array = _by_body.get_or_add(body.get_instance_id(), [])
		in_body.append(post)
		if run == Vector3.ZERO:
			_by_plan[plan_key(post.at.origin)] = post
		stood.append(post)
	for body: StaticBody3D in bodies:
		Breakaway.mark(body, self)
	return stood


## A lamp's pools of light, stood as `transforms` in `columns`' order and drawn
## by `nodes`: hidden with their column. The last `columnless` pools are the
## refused columns' (`LampPools.POOLS_KEY`), which have nothing to fall with.
func pools(
	columns: Array[Post],
	transforms: Array[Transform3D],
	columnless: int,
	nodes: Array[MultiMeshInstance3D],
	cells: PropCellProfile
) -> void:
	if columns.size() != transforms.size() - columnless:
		push_error("%d pools for %d columns" % [transforms.size() - columnless, columns.size()])
		return
	var slots: Array[Vector2i] = PropBatch.slots(transforms, cells)
	for index: int in columns.size():
		columns[index].draws.append(Draw.new(nodes[slots[index].x].multimesh, slots[index].y))


## A kind that hangs on a post rather than standing on one — a sign's face —
## joined to its pole by plan position in `hang_all`.
func hang(
	mesh: Mesh,
	transforms: Array[Transform3D],
	nodes: Array[MultiMeshInstance3D],
	cells: PropCellProfile
) -> void:
	var slots: Array[Vector2i] = PropBatch.slots(transforms, cells)
	for index: int in transforms.size():
		var face := Face.new()
		face.mesh = mesh
		face.at = transforms[index]
		face.draw = Draw.new(nodes[slots[index].x].multimesh, slots[index].y)
		var at_key: Array = _faces.get_or_add(plan_key(face.at.origin), [])
		at_key.append(face)


## Joins every face `hang` took to the post at its plan position, and returns
## how many found none.
func hang_all() -> int:
	var unhung: int = 0
	for key: Vector2i in _faces:
		var post: Post = _by_plan.get(key)
		for face: Face in _faces[key]:
			if post == null:
				unhung += 1
				continue
			post.draws.append(face.draw)
			post.faces.append(face)
	_faces.clear()
	_by_plan.clear()
	return unhung


## Every post, for the verify tools.
func posts() -> Array[Post]:
	var all: Array[Post] = []
	for in_body: Array in _by_body.values():
		all.append_array(in_body)
	return all


## `Breakaway`: whether the post behind `shape` of `body` already broke.
func is_down(body: Object, shape: int) -> bool:
	var post: Post = _post_of(body, shape)
	return post != null and post.down


## `Breakaway`: breaks the post when the hit closes at `break_kph` or more and
## returns its mass, or returns 0 where it holds and is a wall.
func knock(body: Object, shape: int, closing_mps: float, toward: Vector3) -> float:
	var post: Post = _post_of(body, shape)
	if post == null or post.down or closing_mps < _break_mps:
		return 0.0
	post.down = true
	post.shape.set_deferred(&"disabled", true)
	for draw: Draw in post.draws:
		var gone: Transform3D = draw.multi.get_instance_transform(draw.index)
		draw.multi.set_instance_transform(
			draw.index, Transform3D(Basis.from_scale(Vector3.ZERO), gone.origin)
		)
	_fall.call_deferred(post, toward)
	return post.kg


## The post behind `shape` of `body`, or null for one this did not stand.
func _post_of(body: Object, shape: int) -> Post:
	if body == null:
		return null
	var in_body: Array = _by_body.get(body.get_instance_id(), [])
	return in_body[shape] if shape >= 0 and shape < in_body.size() else null


## The post's copy, falling `toward` about its foot, then lying, then sinking.
func _fall(post: Post, toward: Vector3) -> void:
	if not is_instance_valid(_parent) or not _parent.is_inside_tree():
		return
	_fallen.assign(_fallen.filter(func(node: Node3D) -> bool: return is_instance_valid(node)))
	while _fallen.size() >= maxi(profile.max_fallen, 1):
		var oldest: Node3D = _fallen.pop_front()
		oldest.queue_free()
	var root := Node3D.new()
	root.name = "Fallen"
	root.position = post.at.origin
	root.add_child(_copy(post.mesh, Transform3D(post.at.basis, Vector3.ZERO)))
	for face: Face in post.faces:
		root.add_child(
			_copy(face.mesh, Transform3D(face.at.basis, face.at.origin - post.at.origin))
		)
	_parent.add_child(root)
	_fallen.append(root)
	var flat := Vector3(toward.x, 0.0, toward.z)
	# A panel is hinged along its foot: it takes the side the hit sends it to.
	var run := Vector3(post.run.x, 0.0, post.run.z).normalized()
	if run != Vector3.ZERO:
		flat = flat.slide(run)
	if flat.length_squared() < 1e-6:
		flat = -post.at.basis.z if run == Vector3.ZERO else Vector3.UP.cross(run)
	# About `up × toward`, so a positive turn takes the top toward the hit's way.
	var axis: Vector3 = Vector3.UP.cross(flat.normalized())
	var tween: Tween = root.create_tween()
	(
		tween
		. tween_method(
			func(share: float) -> void: root.basis = Basis(axis, share * PI * 0.5),
			0.0,
			1.0,
			profile.fall_s
		)
		. set_trans(Tween.TRANS_QUAD)
		. set_ease(Tween.EASE_IN)
	)
	tween.tween_interval(profile.lie_s)
	tween.tween_property(root, ^"position:y", root.position.y - profile.sink_m, profile.sink_s)
	tween.tween_callback(root.queue_free)


## One mesh of a fallen post, its lantern put out.
func _copy(mesh: Mesh, placed: Transform3D) -> MeshInstance3D:
	var copy := MeshInstance3D.new()
	copy.mesh = mesh
	copy.transform = placed
	for surface: int in mesh.get_surface_count():
		var unlit: Material = _unlit_of(mesh.surface_get_material(surface))
		if unlit != null:
			copy.set_surface_override_material(surface, unlit)
	return copy


## `material` with its lantern at 0, made once; null for one with no lit lantern.
func _unlit_of(material: Material) -> Material:
	var shader := material as ShaderMaterial
	if shader == null:
		return null
	var glow: Variant = shader.get_shader_parameter(LANTERN_GLOW)
	if not glow is float or glow == 0.0:
		return null
	if not _unlit.has(shader):
		var out := shader.duplicate() as ShaderMaterial
		out.set_shader_parameter(LANTERN_GLOW, 0.0)
		_unlit[shader] = out
	return _unlit[shader]


## The key a pole and its faces share: the plan position on `PLAN_SNAP_M`.
static func plan_key(at: Vector3) -> Vector2i:
	return Vector2i(roundi(at.x / PLAN_SNAP_M), roundi(at.z / PLAN_SNAP_M))
