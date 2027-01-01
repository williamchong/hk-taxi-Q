class_name BreakawayProfile
extends Resource
## How the lamp columns and sign poles break (`Q288`), and the pedestrian
## railing's panels (`Q373`). The rationale for each value is in
## `tuning/breakaway.md`; what each *is* is here.
##
## 🔴 **No `@export` here declares a default**, on `StreamingProfile`'s
## convention: a missing key reads as zero, and a zero `break_kph` would break
## every post at a touch, which `BreakawayPosts` refuses rather than ship.

## Path to the shipped table, so `city_layer.gd`, the skidpad and the verify
## tools cannot load two different files.
const PATH: String = "res://tuning/breakaway.tres"

## Closing speed into the post at and over which it breaks. Under it the post
## is a wall, as it was before `Q288`.
@export_range(0.0, 200.0, 1.0, "suffix:kph") var break_kph: float
## The mass the taxi carries off a post as it breaks, by `GeneratedLayer` id:
## the share of the hit the taxi loses.
@export var masses_kg: Dictionary[String, float]
## The mass the taxi carries off a panel of a layer that collides as boxes, by
## the library mesh's name: a kind of fence breaks by having a row here, and one
## with none is a wall (`Q373`).
@export var panels_kg: Dictionary[String, float]
## Seconds a broken post takes to fall flat.
@export_range(0.0, 5.0, 0.05, "suffix:s") var fall_s: float
## Seconds it then lies on the ground.
@export_range(0.0, 60.0, 0.5, "suffix:s") var lie_s: float
## Seconds it then takes to sink out of sight, and how far it sinks.
@export_range(0.0, 10.0, 0.05, "suffix:s") var sink_s: float
@export_range(0.0, 5.0, 0.05, "suffix:m") var sink_m: float
## Fallen posts on screen at once; the oldest goes first.
@export_range(1, 64, 1) var max_fallen: int


## The mass of a post of `layer`, or 0 for a layer that does not break.
func mass_of(layer: String) -> float:
	return masses_kg.get(layer, 0.0)


## The mass of a panel drawn by the library mesh `kind`, or 0 for a wall.
func panel_mass_of(kind: String) -> float:
	return panels_kg.get(kind, 0.0)
