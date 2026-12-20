class_name RecentreButton
extends PauseButton
## The handset's recentre (`Q329`, the user's ask): four arrows in to a dot,
## on the glass under the pause, drawn in its ink and at its weight (the
## user's picks from three drawings and three places). A tap makes however
## the handset is held now the centre, for the view and the wheel
## (`InputRouter.recentre_handset`).
##
## Lit only while a finger is down on it, never while hovered as the pause is:
## a tap's pointer stays where it lifted, so a hover's light never goes out.
## The pause does not show that only because its tap opens a menu over it.
##
## Shown only while the handset's motion steers or looks, which the pause menu
## can change under a drive: asked of the router each frame, never told.

## Along each arrow from the middle, as shares of the side: its tip, the back
## of its head and the end of its shaft. The whole is as tall as the pause's bars.
const TIP_SHARE: float = 0.1
const HEAD_SHARE: float = 0.2
const TAIL_SHARE: float = 0.27
## The head's half width, the shaft's width and the dot's radius, likewise.
const HEAD_HALF_SHARE: float = 0.1
const SHAFT_SHARE: float = 0.085
const DOT_SHARE: float = 0.055

var _router: Node = null


func _ready() -> void:
	super()
	_router = get_node_or_null(^"/root/InputRouter")
	pressed.connect(_recentre)
	follow()


func _process(_delta: float) -> void:
	follow()


## Up where there is something to recentre.
func follow() -> void:
	visible = _router != null and _router.reads_handset()


func _recentre() -> void:
	if _router != null:
		_router.recentre_handset()


func _draw() -> void:
	if style == null:
		return
	var side: float = minf(size.x, size.y)
	var drop := Vector2.ONE * style.float_shadow_drop_px
	var ink: Color = style.accent if is_pressed() else style.plate_ink
	for pass_drawn: Array in [[drop, style.float_shadow], [Vector2.ZERO, ink]]:
		_mark(size * 0.5 + (pass_drawn[0] as Vector2), side, pass_drawn[1] as Color)


## The dot and its four arrows, pointing in at it, about `centre`.
func _mark(centre: Vector2, side: float, ink: Color) -> void:
	draw_circle(centre, side * DOT_SHARE, ink)
	for along: Vector2 in [Vector2.RIGHT, Vector2.DOWN, Vector2.LEFT, Vector2.UP]:
		var across: Vector2 = Vector2(-along.y, along.x) * side * HEAD_HALF_SHARE
		var back: Vector2 = centre + along * side * HEAD_SHARE
		draw_colored_polygon(
			PackedVector2Array([centre + along * side * TIP_SHARE, back + across, back - across]),
			ink
		)
		draw_line(back, centre + along * side * TAIL_SHARE, ink, side * SHAFT_SHARE)
