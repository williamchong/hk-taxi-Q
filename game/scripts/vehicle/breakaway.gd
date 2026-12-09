class_name Breakaway
extends RefCounted
## A post the taxi knocks down (`Q288`): a lamp column or a sign pole. Its owner
## marks the post's body, and `VehicleController._integrate_forces` asks the owner
## about the one shape it touched. Hit hard enough, the post breaks: the taxi
## carries on, less the momentum it gave the post. Hit softer, it holds and is a
## wall, as an unmarked body is.
##
## The owner answers two calls, both naming the body and the shape's index in it:
##   `is_down(body, shape) -> bool` — the post already broke. Its contact is
##       ignored until the deferred disable lands.
##   `knock(body, shape, closing_mps, toward) -> float` — the post's mass in kg
##       if a hit closing at `closing_mps` breaks it (it falls `toward`, in
##       plan), or 0 where it holds.
##
## `--breakaway=off` marks nothing: every post is a wall again.

const ARG: String = "--breakaway="
const OWNER_META: StringName = &"knocked_by"


## Mark `body` as `owner`'s to knock down, unless the run turned breaking off.
static func mark(body: CollisionObject3D, owner: Object) -> void:
	if Cmdline.off(ARG):
		return
	body.set_meta(OWNER_META, owner)


## Who knocks `collider`'s posts down, or null for a wall.
static func owner_of(collider: Object) -> Object:
	if collider == null or not collider.has_meta(OWNER_META):
		return null
	return collider.get_meta(OWNER_META)


## What carrying a post of `post_kg` off its foot takes off the taxi, as a
## velocity to add to the taxi's: a plastic hit, the closing speed shared over
## both masses. `normal` points out of the post, so it slows the taxi.
static func carried(closing_mps: float, taxi_kg: float, post_kg: float, normal: Vector3) -> Vector3:
	return normal * (closing_mps * post_kg / (taxi_kg + post_kg))
