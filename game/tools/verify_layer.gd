## The one `_init` every per-layer verify tool runs (`P3-49`'s refactor pass):
## skip when the layer is not shipped for this region, fail when it is shipped
## but will not load, instantiate it outside the tree, hand the root to the
## tool's own `_check`, free it, print the verdict and quit.
##
## Nine tools carried this body by hand and two of them had already lost its
## comments, which is the drift this file exists to stop. The tool keeps every
## rule about its layer; this keeps only the plumbing.
##
## Extends `RefCounted` with no `class_name`, like `router_diff.gd`: a
## `--script` tool preloads it by path, and a global here would be one more
## name a tool cannot resolve when run headless.
extends RefCounted

const GeneratedLayer = preload("res://scripts/city/generated_layer.gd")
const GeneratedPlacements = preload("res://scripts/city/generated_placements.gd")
const CityLayer = preload("res://scripts/city/city_layer.gd")
const PropBatch = preload("res://scripts/city/prop_batch.gd")

## The name every posts body carries: `PropBatch.posts` is handed `<mesh>_posts`
## and adds `_<x>_<y>`.
const POSTS: String = "*_posts_*"


## Run `check` over the instantiated `layer` and quit `tree` with the verdict.
## `check` takes the scene root and returns the problems, one string each.
static func run(tree: SceneTree, layer: String, check: Callable) -> void:
	if not GeneratedLayer.is_present(layer):
		print("  skip  no %s shipped for this region" % GeneratedLayer.noun(layer))
		tree.quit(0)
		return

	var packed: PackedScene = GeneratedLayer.load_layer(layer)
	if packed == null:
		# Present but unloadable, which is not the same as absent — the hint
		# about rebuilding would be the wrong advice here.
		printerr("  FAIL  %s exists but did not load as a scene" % GeneratedLayer.path(layer))
		tree.quit(1)
		return

	var scene_root: Node3D = packed.instantiate()
	var problems: PackedStringArray = check.call(scene_root)
	problems.append_array(shadow_meshes_follow_casting(scene_root, layer))
	# Instantiated outside the tree, so nothing else will free it — and a
	# headless run that leaks buries its own result under exit warnings.
	scene_root.free()
	for problem: String in problems:
		printerr("  FAIL  ", problem)
	if problems.is_empty():
		print("  ok    ", GeneratedLayer.path(layer))
	tree.quit(1 if not problems.is_empty() else 0)


## A mesh kept out of the shadow passes ships no shadow mesh, and a casting
## one keeps the importer's (`generated_scene_import._drop_unused_shadow`).
## Both directions: a missing one on a caster would fall back to the full
## mesh in every cascade, a kept one on paint is bytes nothing reads.
static func shadow_meshes_follow_casting(root: Node, layer: String) -> PackedStringArray:
	var problems := PackedStringArray()
	for node: Node in root.find_children("*", "MeshInstance3D", true, false):
		var mesh := (node as MeshInstance3D).mesh as ArrayMesh
		if mesh == null:
			continue
		var casts: bool = GeneratedLayer.casts_shadow(layer, String(node.name))
		if casts != (mesh.shadow_mesh != null):
			problems.append(
				(
					"%s mesh %s casts %s but %s a shadow mesh"
					% [layer, node.name, casts, "ships" if mesh.shadow_mesh != null else "lacks"]
				)
			)
	return problems


## The bodies under `node` whose name matches `pattern`, counted, with every
## cylinder they hold appended to `shapes` — the posts', the trunks'.
static func cylinders_under(node: Node, pattern: String, shapes: Array[CollisionShape3D]) -> int:
	var bodies: Array[Node] = node.find_children(pattern, "StaticBody3D", true, false)
	for body: Node in bodies:
		for child: Node in body.get_children():
			var collision := child as CollisionShape3D
			if collision != null and collision.shape is CylinderShape3D:
				shapes.append(collision)
	return bodies.size()


## The layer node with `posts` on stands one upright cylinder under every
## placement whose library mesh stands on a post (`PropBatch.post_of`), in a body
## per kind and plan cell — the count that keeps the posts under Jolt's body cap
## — and none under a mesh that hangs. `library` is the tool's own read of the
## layer's meshes. Empty when it holds.
static func check_posts(layer: String, library: Dictionary[String, Mesh]) -> PackedStringArray:
	var problems: PackedStringArray = []
	var posts: Dictionary[String, AABB] = {}
	for mesh_name: String in library:
		var post: AABB = PropBatch.post_of(library[mesh_name])
		if post.has_volume():
			posts[mesh_name] = post
	if posts.is_empty():
		return ["%s: no library mesh stands on a post, so nothing collides" % layer]
	var cells := load(PropCellProfile.PATH) as PropCellProfile
	if cells != null and (layer not in cells.layers or cells.cell_m <= 0.0):
		cells = null
	var document: Dictionary = GeneratedPlacements.load_placements(
		GeneratedLayer.placements_path(layer), GeneratedLayer.noun(layer)
	)
	var expected_shapes: int = 0
	var expected_bodies: Dictionary = {}
	var first: Transform3D
	var first_post := AABB()
	for entry: Dictionary in document.get("placements", []) as Array:
		var mesh_name: String = String(entry.get("mesh", ""))
		if not posts.has(mesh_name):
			continue
		var at: Transform3D = GeneratedPlacements.placement_of(entry) as Transform3D
		if expected_shapes == 0:
			first = at
			first_post = posts[mesh_name]
		expected_shapes += 1
		var cell: Vector2i = Vector2i.ZERO if cells == null else cells.cell_of(at.origin)
		expected_bodies[[mesh_name, cell]] = true

	# Built out of the tree and `_ready` called by hand, as `verify_trees.gd`
	# does: a node added to a root that has not started is never readied.
	var node: Node3D = CityLayer.new()
	node.layer = layer
	node.posts = true
	node._ready()
	var shapes: Array[CollisionShape3D] = []
	var bodies: int = cylinders_under(node, POSTS, shapes)
	if shapes.size() != expected_shapes:
		problems.append(
			(
				"%s: %d post shapes stand under %d placements on a post"
				% [layer, shapes.size(), expected_shapes]
			)
		)
	if bodies != expected_bodies.size():
		problems.append(
			(
				"%s: %d post bodies for %d kind-and-cell pairs"
				% [layer, bodies, expected_bodies.size()]
			)
		)
	if problems.is_empty() and not shapes.is_empty():
		# The first placement's post, sized and stood off its own transform: a
		# cylinder at the origin, or one never scaled, still counts right.
		var shape := shapes[0].shape as CylinderShape3D
		var grown: Vector3 = first.basis.get_scale()
		var radius_m: float = 0.5 * first_post.size.x * grown.x
		var centre: Vector3 = first * first_post.get_center()
		if (
			not is_equal_approx(shape.radius, radius_m)
			or not is_equal_approx(shape.height, first_post.size.y * grown.y)
			or shapes[0].position.distance_to(centre) > 1e-3
		):
			problems.append(
				(
					"%s: the first post is r %.3f x %.2f m at %s, its placement wants r %.3f at %s"
					% [layer, shape.radius, shape.height, shapes[0].position, radius_m, centre]
				)
			)
	node.free()
	if problems.is_empty():
		print("  ok    %d %s posts in %d bodies" % [shapes.size(), layer, bodies])
	return problems


## The posts `layer`'s `breakaway` stands (`Q288`), against what draws them: a
## post a shape; every instance claimed by one post alone, inside its
## `MultiMesh`, and every post of one `MultiMesh` in one plan cell (so
## `PropBatch.slots` names the instance `batches` drew it as); every hanging face
## on a post at its own plan position; and one post knocked — held under
## `break_kph`, broken over it, and broken once.
##
## ⚠️ **Headless, a `MultiMesh` keeps no instance buffer**: every instance reads
## back as nothing, so a check that reads one fails on every post. With a display
## (`_buffers_read`) this also reads each post's first instance back at its own
## placement and the broken post's instances hidden; run the tool windowed for it.
## `hangs` is how many draws other than its own each post must carry: the lamp's
## pool of light, 0 for a sign, whose faces are counted against the document.
##
## `panels` is a layer that collides as boxes (`Q373`): its posts are the
## panels of the kinds `panels_kg` names and of no other, each one's shape the
## box over its own placement, and nothing hangs on one.
static func check_breakaway(layer: String, hangs: int, panels: bool = false) -> PackedStringArray:
	var problems: PackedStringArray = []
	var profile := load(BreakawayProfile.PATH) as BreakawayProfile
	var node: Node3D = CityLayer.new()
	node.layer = layer
	node.posts = not panels
	node.collides = panels
	node.breakaway = true
	node._ready()
	var owner: BreakawayPosts = node.breakaway_posts
	if owner == null or profile == null:
		node.free()
		return ["%s: breakaway is on and stood no posts" % layer]
	var document: Dictionary = GeneratedPlacements.load_placements(
		GeneratedLayer.placements_path(layer), GeneratedLayer.noun(layer)
	)
	var placed: Array = document.get("placements", []) as Array
	var shapes: Array[CollisionShape3D] = []
	cylinders_under(node, POSTS, shapes)
	var breakable: int = shapes.size()
	if panels:
		breakable = 0
		for entry: Dictionary in placed:
			if profile.panel_mass_of(String(entry.get("mesh", ""))) > 0.0:
				breakable += 1
	var posts: Array[BreakawayPosts.Post] = owner.posts()
	if posts.size() != breakable or (panels and breakable == 0):
		problems.append(
			(
				"%s: %d breakable posts for %d %s"
				% [layer, posts.size(), breakable, "panels that break" if panels else "post shapes"]
			)
		)
	var cells := load(PropCellProfile.PATH) as PropCellProfile
	if cells != null and (layer not in cells.layers or cells.cell_m <= 0.0):
		cells = null
	var claimed: Dictionary[Array, bool] = {}
	var cell_of_multi: Dictionary[MultiMesh, Vector2i] = {}
	var misplaced: int = 0
	var unhung: int = 0
	var faces: int = 0
	for post: BreakawayPosts.Post in posts:
		# The runtime looks a post up by this index; the engine must agree.
		var body := post.shape.get_parent() as CollisionObject3D
		if body.shape_owner_get_owner(body.shape_find_owner(post.shape_index)) != post.shape:
			misplaced += 1
		# `boxes` and `batches` cut the same cells in the same order, or a hit
		# on one panel would fell another.
		if panels and not _is_own_box(post, profile):
			misplaced += 1
		var column: BreakawayPosts.Draw = post.draws[0]
		var cell: Vector2i = Vector2i.ZERO if cells == null else cells.cell_of(post.at.origin)
		if cell_of_multi.get(column.multi, cell) != cell:
			misplaced += 1
		cell_of_multi[column.multi] = cell
		if (
			_buffers_read()
			and not column.multi.get_instance_transform(column.index).is_equal_approx(post.at)
		):
			misplaced += 1
		for draw: BreakawayPosts.Draw in post.draws:
			var slot: Array = [draw.multi, draw.index]
			if claimed.has(slot) or draw.index >= draw.multi.instance_count:
				misplaced += 1
			claimed[slot] = true
		if post.draws.size() != 1 + hangs + post.faces.size():
			unhung += 1
		for face: BreakawayPosts.Face in post.faces:
			if BreakawayPosts.plan_key(face.at.origin) != BreakawayPosts.plan_key(post.at.origin):
				misplaced += 1
		faces += post.faces.size()
	if misplaced > 0:
		problems.append(
			"%s: %d breakable posts or faces drawn off their own placement" % [layer, misplaced]
		)
	if unhung > 0:
		problems.append(
			"%s: %d breakable posts without their %d hanging draws" % [layer, unhung, hangs]
		)
	var hanging: int = 0 if panels else placed.size() - posts.size()
	if faces != hanging:
		problems.append("%s: %d faces fall with a post, %d hang on one" % [layer, faces, hanging])
	if not posts.is_empty():
		problems.append_array(_check_knock(layer, owner, posts[0], profile.break_kph / 3.6))
	node.free()
	if problems.is_empty():
		print("  ok    %d %s posts break, %d faces fall with them" % [posts.size(), layer, faces])
	return problems


## Whether a panel's shape is the box `PropBatch.boxes` stood over its own
## placement, in the body of a kind that breaks.
static func _is_own_box(post: BreakawayPosts.Post, profile: BreakawayProfile) -> bool:
	var kind: String = String(post.shape.get_parent().name).get_slice("_col", 0)
	var centre: Vector3 = post.at * post.mesh.get_aabb().get_center()
	return (
		post.shape.shape is BoxShape3D
		and profile.panel_mass_of(kind) > 0.0
		and post.shape.position.distance_to(centre) <= 1e-3
	)


## One post knocked three times: held just under the bar, broken just over it,
## then knocked again and not broken twice.
static func _check_knock(
	layer: String, owner: BreakawayPosts, post: BreakawayPosts.Post, break_mps: float
) -> PackedStringArray:
	var problems: PackedStringArray = []
	var body: Node = post.shape.get_parent()
	var shape: int = post.shape_index
	if (
		owner.knock(body, shape, break_mps - 0.1, Vector3.FORWARD) != 0.0
		or owner.is_down(body, shape)
	):
		problems.append("%s: a post broke under break_kph" % layer)
	if (
		owner.knock(body, shape, break_mps + 0.1, Vector3.FORWARD) <= 0.0
		or not owner.is_down(body, shape)
	):
		problems.append("%s: a post held over break_kph" % layer)
	if owner.knock(body, shape, break_mps + 0.1, Vector3.FORWARD) != 0.0:
		problems.append("%s: a broken post broke again" % layer)
	if not _buffers_read():
		return problems
	for draw: BreakawayPosts.Draw in post.draws:
		if draw.multi.get_instance_transform(draw.index).basis != Basis.from_scale(Vector3.ZERO):
			problems.append("%s: a broken post still draws an instance" % layer)
			break
	return problems


## Whether a `MultiMesh` reads its instances back: not headless, whose
## rendering server keeps no buffer.
static func _buffers_read() -> bool:
	return DisplayServer.get_name() != "headless"
