"""What the taxi is made to: `make_vehicle.py`'s names, colours and proportions.

The file names, the palette, the surface markers and lamp circuits the shader
reads, and `Chassis` and `Proportions`. Nothing here builds a mesh.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import NamedTuple

import numpy as np
from pipeline.hongkong import DRIVES_ON_LEFT
from primitives import Colour

# Body and tyre ship as separate files rather than as meshes in one.
# Godot imports a `.glb` as a PackedScene, so a single file would have to be
# instanced whole — and the wheel inside it would arrive at the body's origin,
# once, when the scene needs four of them at hardpoints it already owns.
# Referencing the sub-resource instead (`taxi.glb::ArrayMesh_xxxx`) means
# hand-writing IDs the importer generates, which no longer resolve the first
# time anything upstream changes. Two files keeps the scene the authority on
# *where* a wheel is and the mesh the authority on what it looks like.
BODY_FILE = "taxi_body.glb"
# ⚠️ NOT "taxi_wheel". Godot's glTF importer converts any node whose name ends
# in `_wheel` into a VehicleWheel3D by naming convention, silently — and P0-5a
# measured VehicleWheel3D and rejected it, because its friction is isotropic and
# cannot express a drift. The importer reintroduced it through a filename, wrapped
# the mesh in a physics node with no VehicleBody3D above it, and the wheels
# stopped drawing. Nothing reported an error. Suffixes to avoid: _wheel, _col,
# _convcol, _navmesh, _occ, _rigid, _vehicle.
WHEEL_FILE = "taxi_tyre.glb"
# The passenger door, hinged in `taxi.tscn` and swung by `taxi_door.gd`
# (`P3-48`). A file of its own for the reason the tyre is: the scene owns where
# the hinge is, and a part merged into the body could not be moved at all.
DOOR_FILE = "taxi_door.glb"

# The side the passenger door is on: the kerb's. A fare boards from the
# pavement, and Hong Kong drives on the left, so that is the car's left — -x,
# with the car facing -z. Only the REAR door opens, which is the Hong Kong
# taxi's own habit: the driver swings it from the seat with a lever, and the
# passenger never touches the front one.
KERB_SIDE = -1.0 if DRIVES_ON_LEFT else 1.0

# How far a lamp or a plate stands out of the bodywork it is seated in. Small
# enough to read as part of the panel, large enough that no view resolves the
# join as z-fighting. See `_flush_fixture`.
FIXTURE_PROUD_M = 0.015

# RGB, 0-255. `ART_DESIGN.md` asks for 3-5 flat colours per vehicle; these are
# the five. Red body with a silver roof is called non-negotiable there — it is
# the HK Island urban taxi, and a green or blue one is a different territory.
RED = (198, 32, 40)
# ⚠️ A grey, not a near-white. This was (226, 228, 230), and under the scene's
# directional light plus tonemap it came back off the roof at ~250 — the car had
# a white lid, not a silver one. The albedo has to leave headroom for the
# exposure the city is lit at, so it is chosen against a *screenshot* of the
# roof rather than against the swatch. It is also the cant rail, the wheel hubs
# and the door handles, all of which want the same correction.
#
# ⚠️ **Warmed on the hue axis only, and `L*` is the axis that must not move.**
# `ART_DESIGN.md` records this roof rendering ice-blue and diagnoses it as a
# near-neutral taking its hue from ambient. It does — but measured, the value
# above was itself authored blue at `b* -3.56`, so half the fault was in the
# swatch and no lighting change would have reached it. Now `L* 70.21 -> 70.17`,
# `b* -3.56 -> +3.07`: the headroom the paragraph above was written to protect
# is untouched, and the trim carries a hue of its own to resist the sky's.
SILVER = (175, 171, 166)
DARK = (30, 32, 36)
GLASS = (18, 19, 22)
# The sky caught in a window: one pale streak across a pane (the user's pick of
# five glass treatments, 2026-11-11; the bus and tram wear it too,
# `make_parked`). Where along a pane its foot stands and how wide, how far it
# leans back as it rises as a share of the pane's width, and how far it stands
# off the glass.
GLINT = (120, 142, 160)
GLINT_FOOT = (0.55, 0.72)
GLINT_LEAN = 0.3
GLINT_PROUD_M = 0.006
LAMP = (242, 236, 205)
# ⚠️ A tenth, and the head lamps' alone: clear glass over a reflector, where
# `LAMP`'s cream read as a painted block beside the chrome (`Q245`). The lit
# lens takes its hue from here, so the lamp burns white and not warm.
CLEAR = (222, 228, 230)
# ⚠️ A sixth colour, where `ART_DESIGN.md` says 3-5 per vehicle. It buys the
# indicator in the tail-lamp cluster, which is three lenses stacked — amber
# over white over red — and that stack is a specific identifying feature of the
# car's rear. Two colours cannot express three lenses. Flagged rather than
# quietly taken: see docs/DECISIONS.md, P3-11.
AMBER = (226, 138, 32)
# ⚠️ A seventh, on the same terms. It is the 4 SEATS badge and nothing else —
# the one green thing on a red car, which is exactly why the badge is legible
# as a shape now that its lettering is gone. Nothing may borrow it for anything
# that is not that badge, or the count stops being defensible.
BADGE_GREEN = (12, 116, 82)
# ⚠️ An eighth, and the one whose *darkness* is the whole feature. It is the lens
# of the high-level brake lamp in the backlight and nothing else. That lamp is
# asked to be invisible until it lights, and it sits on near-black glazing —
# `RED` at the authored value is a bright bar across a black window every time
# the car coasts, which is the opposite of what a third brake lamp is for. Dark
# enough to disappear against `GLASS`; saturated enough that the shader's
# hue-normalised emission burns it red rather than pink. See `_high_brake_lamp`.
DEEP_RED = (58, 10, 12)

# The glTF material name `generated_scene_import.gd` matches to hand the body a
# `ShaderMaterial`. A name is the only channel glTF offers — the same contract
# the tiles use for `city_facade`, and it fails the same way: silently, in the
# engine, where nothing but a render can see it.
BODY_MATERIAL = "vehicle_body"

# Surface markers, shipped in `UV.y` and read by `vehicle_body.gdshader`. Same
# shape as the tiles' payload, where `floor(UV.y)` is the surface marker — the
# body is one merged primitive, so nothing else tells a windscreen from the
# bodywork it is set into.
#
# ⚠️ **Not `COLOR_0.a`**, which is the cheaper-looking place for a mask and is
# the one `ARCHITECTURE.md` rules out: `vertex_color_use_as_albedo` is set
# project-wide, and an opaque `BaseMaterial3D` ignores albedo alpha only until
# somebody enables transparency, after which the car renders see-through with
# no error.
MARKER_PAINT = 0.0
MARKER_GLASS = 1.0
MARKER_LAMP = 2.0
MARKER_TRIM = 3.0
# Paint a `MultiMesh` instance may repaint (`Q167`): the parked roster's panels
# in a kind's livery colour, shaded as paint. The player's taxi carries none.
MARKER_LIVERY = 4.0
# Glass with a saloon lit behind it, which burns at night: public transport's,
# whose lights stay on where a private car's are off. The player's taxi carries
# none.
MARKER_CABIN = 5.0
# The same at a lower level: a minibus's saloon is dimmer than a bus's.
MARKER_CABIN_DIM = 6.0
# The rear registration plate (`Q327`): paint by day, and lit by its lamp while
# the car's lamps are on — at night on a running car, dark on a parked one.
MARKER_PLATE = 7.0

# Which marker each authored colour earns — per *vertex*, because the greenhouse
# is one lofted part carrying both `GLASS` and `SILVER` and no per-part rule
# could split it.
#
# ⚠️ **Only the two unambiguous swatches are here, and the omissions are the
# point.** `LAMP` and `AMBER` are *also* the front and rear registration plates,
# so a colour rule marks a matte plate as a lamp lens — colour is not
# materiality, the same collision `Q43` records on the facades under two
# predicates wearing one name. Those parts are marked by name below.
#
# ⚠️ The roof sign wears `LAMP` too and *is* a lens, which is the same collision
# read from the other end: no colour rule can separate it from the plate it
# shares a swatch with, in either direction. `LAMP_PARTS` decides both.
COLOUR_MARKERS: dict[Colour, float] = {
    GLASS: MARKER_GLASS,
    SILVER: MARKER_TRIM,
    # The sky's streak in a window is its glass: it reflects with the pane it
    # lies on, and lights with a lit saloon. Nothing matte wears the swatch.
    GLINT: MARKER_GLASS,
}

# Parts whose every vertex is a lamp lens, whatever colour it is wearing. Name
# is the authority here: the tail cluster's bottom lens is `RED` on `RED`
# bodywork, and the plates share their swatches with the lenses.
#
# ⚠️ **`sign` is the roof sign, and it is here for exactly the reason the tail
# cluster is.** It wears `LAMP`, which the registration plates also wear, so no
# colour rule can tell an illuminated box from a matte plate — the collision
# `COLOUR_MARKERS` above is written around. It is the only entry that is a whole
# part name rather than a side prefix, and that is safe only while nothing else
# the body builds starts with `sign`.
LAMP_PARTS = ("headlamp_", "indicator_", "foglamp_", "taillamp_", "sign")
# Parts that are a lit plate, by whole name: the rear plate alone. The front
# plate carries no lamp, and the frame and the characters stay as they are, so
# the lettering reads dark on the lit plate.
PLATE_PARTS = ("plate_rear",)

# Which switched circuit a lens is wired to, shipped in `UV.x` and read by
# `vehicle_body.gdshader`. `MARKER_LAMP` says a surface is a lens; this says
# whether anything ever turns it *on*, and which switch does it.
#
# ⚠️ **A second channel rather than four more markers**, because the two
# questions are independent: a lit lens still wants the lens roughness and the
# lens reflection, and folding "which circuit" into `UV.y` would make the
# shading branch enumerate the wiring. `UV.x` was reserved and zero — a tile
# spends it on metres above base, which nothing on a 4 m car needs.
#
# ⚠️ **Ordering, not a set, and 4 is a seam rather than a limit.** The shader
# indexes `int(UV.x) - 1` into `lamp_lit`, which is a `vec4`, so circuits 5 and
# up land in the second vector `lamp_front`. Renumbering these moves lenses
# between the two and is not a rename.
CIRCUIT_NONE = 0.0
CIRCUIT_BRAKE = 1.0
CIRCUIT_REVERSE = 2.0
CIRCUIT_INDICATOR_L = 3.0
CIRCUIT_INDICATOR_R = 4.0
CIRCUIT_SIDELAMP = 5.0
CIRCUIT_HEADLAMP = 6.0
# The roof sign. Seventh rather than folded in with the front lamps because it
# answers to a different question: the two above are a read-out of the *light*,
# and this one is a read-out of whether the car is in service: lit for hire,
# dark with a fare aboard — see `for_hire` in `vehicle_lamps.gd`.
CIRCUIT_ROOFSIGN = 7.0
# A rolling wheel (`Q279`): not a circuit, but the circuit slot is the one the
# payload has free on a part that is no lens, and the shader reads `UV.x` only in
# its `MARKER_LAMP` branch. It never reaches `UV.x`: it names the wheel's own
# material slots (`vehicle_wheel`, `vehicle_wheel_trim`), and the import door
# stamps those as plain paint and trim and finds each wheel's axle for
# `vehicle_wheel.gdshaderinc` to turn it about. Negative, so no ordering of the
# circuits above can reach it.
WHEEL = -1.0
# Parts that roll, by name prefix: `make_parked`'s `wheel_{axle}_{side}`.
WHEEL_PARTS = ("wheel_",)

# ⚠️ **Left and right are separate circuits, and that is the whole point of
# indicators** — one amber circuit would flash both flanks, which is a hazard
# warning and not a turn. The side tags come from `taxi_body`'s own
# `(("l", -1.0), ("r", 1.0))`, where `-Z` is forward, so `r` is the car's right.
#
# Keyed on the full part name rather than a prefix: the tail cluster is three
# lenses on one lamp and they are three different circuits. `taxi_body` raises if
# any key here names no part, so a rename cannot quietly unwire a lamp.
#
# ⚠️ **The two front circuits are deliberately *not* split left from right**,
# which is the opposite call to the indicators directly above and for the same
# reason. Sides are separate there because a one-sided amber is the whole
# meaning of the lamp; a one-sided white lamp has no meaning at all except a
# blown bulb, so a second circuit could only ever express a fault nothing
# simulates. One switch, both flanks.
#
# ⚠️ **`foglamp_*` is switched as the position lamp, and the name is about where
# it sits rather than what it does.** `taxi_body` builds it as "a small white
# lamp low in the bumper", which is where a fog lamp lives and also what the
# small lamp *reads* as from a chase camera — a second, smaller pair of points
# clear of the main beam. Dimming `headlamp_*` instead was the alternative and
# is worse twice over: `lamp_emission` is 1.6 against `clean_daylight.tres`'s
# 1.0 glow threshold, so a lens at a fraction of that carries no bloom and is
# "merely a brighter swatch" by the shader's own note, and a dim main beam reads
# as a weak headlamp rather than as a different lamp.
LAMP_CIRCUITS: dict[str, float] = {
    "headlamp_l": CIRCUIT_HEADLAMP,
    "headlamp_r": CIRCUIT_HEADLAMP,
    "foglamp_l": CIRCUIT_SIDELAMP,
    "foglamp_r": CIRCUIT_SIDELAMP,
    "indicator_l": CIRCUIT_INDICATOR_L,
    "indicator_r": CIRCUIT_INDICATOR_R,
    "taillamp_l_indicator": CIRCUIT_INDICATOR_L,
    "taillamp_r_indicator": CIRCUIT_INDICATOR_R,
    "taillamp_l_reverse": CIRCUIT_REVERSE,
    "taillamp_r_reverse": CIRCUIT_REVERSE,
    "taillamp_l_brake": CIRCUIT_BRAKE,
    "taillamp_r_brake": CIRCUIT_BRAKE,
    "taillamp_high_brake": CIRCUIT_BRAKE,
    "taillamp_l_brake_low": CIRCUIT_BRAKE,
    "taillamp_r_brake_low": CIRCUIT_BRAKE,
    "sign": CIRCUIT_ROOFSIGN,
    # The die-cast pass: each corner lens wraps onto the flank, and a repeater
    # sits on each front wing. They flash and burn with the lens they extend.
    "indicator_l_side": CIRCUIT_INDICATOR_L,
    "indicator_r_side": CIRCUIT_INDICATOR_R,
    "indicator_l_repeater": CIRCUIT_INDICATOR_L,
    "indicator_r_repeater": CIRCUIT_INDICATOR_R,
    "taillamp_l_side": CIRCUIT_BRAKE,
    "taillamp_r_side": CIRCUIT_BRAKE,
}


class CabinRing(NamedTuple):
    """One horizontal section of the greenhouse, in absolute coordinates.

    Named rather than a bare 5-tuple because `greenhouse_profile`'s own guard
    reads three of these fields, and a guard that indexes positionally is the
    thing it exists to prevent: reorder the tuple and the ordering check starts
    comparing half-widths to z, silently and in the direction of "passes".
    """

    y_m: float
    half_width_m: float
    z_front: float
    z_rear: float
    cut_m: float


def _rake_run_m(rake_deg: float, rise_m: float) -> float:
    """How far a face raked `rake_deg` off vertical travels over `rise_m`."""
    return rise_m * float(np.tan(np.radians(rake_deg)))


def opening_radius_m(chassis: Chassis, shape: Proportions) -> float:
    """Half-width of a wheel opening — the tyre, plus the clearance round it.

    A function rather than a hand-copied sum, because it had reached five copies
    across the generator and its tests and one of them was a test re-deriving
    what it was meant to be checking. Takes both because the tyre is the
    chassis' and the clearance is the caricature's.
    """
    return chassis.wheel_radius_m + shape.well_clearance_m


@dataclass(frozen=True)
class Chassis:
    """The hardpoints, mirrored from `taxi.tscn` and `cars/crown_comfort.tres`.

    Nothing here may be changed to suit the model. If the car should sit
    differently, the scene and the handling profile move first and this follows
    — in that order, with the drive re-reviewed.
    """

    # A Toyota Crown Comfort's (`Q153`): wheelbase 2,785 mm, track 1,455 / 1,400 mm
    # front / rear, taken as their mean so the wheels stay a rectangle.
    wheelbase_m: float = 2.785  # wheel nodes at z = +/-1.3925
    track_m: float = 1.43  # wheel nodes at x = +/-0.715
    wheel_radius_m: float = 0.31  # cars/crown_comfort.tres, wheel_radius_m
    suspension_rest_m: float = 0.39  # cars/crown_comfort.tres, hub sits this far below the node

    @property
    def hub_y_m(self) -> float:
        """Wheel centre at rest. Markers are the top of the spring, not the hub."""
        return -self.suspension_rest_m

    @property
    def ground_y_m(self) -> float:
        return self.hub_y_m - self.wheel_radius_m

    @property
    def axle_z_m(self) -> tuple[float, float]:
        """Front and rear axle centrelines. The wheelbase straddles the origin."""
        return (-self.wheelbase_m / 2.0, self.wheelbase_m / 2.0)


@dataclass(frozen=True)
class Proportions:
    """The toy caricature, in metres. These are the numbers worth tuning.

    Defaults follow a 1:64 die-cast Crown Comfort — the Hong Kong urban taxi —
    rather than the real car: the die-cast's ends are shorter than the real
    car's, and the user chose its proportions over full scale (`Q190`). See
    `length_m` for the figures.
    """

    # Lengthened from 4.00 to 4.30 with the cabin pulled back, which is what
    # bought the long bonnet and boot of a three-box saloon, then to 4.54 by
    # measurement (`Q190`): the die-cast's side view, scaled by its wheelbase,
    # puts the nose 0.65 m ahead of the front axle and the tail 1.10 m behind
    # the rear one. The real car is 4.695 m on a 2.785 m wheelbase; the toy has
    # the real wheelbase since 2026-10-05 and the die-cast's shorter ends.
    length_m: float = 4.54
    # ⚠️ Flush with the tyres, which reach x 0.815 exactly on the Crown Comfort's
    # track (0.90 on the toy's 1.60 m track before 2026-10-05). Three values were
    # tried and the two failures are worth keeping: at 0.86 the wheels were
    # sealed inside the bodywork and the car rendered with none at all; at 0.76
    # they were visible but stood *outside* the flank on a perched lip, which
    # reads as separate standing fenders — a pre-war car, not a 1990s saloon.
    # Flush bodywork with the wheel in a hole cut through it is the only
    # arrangement that is neither, and it is why `_flank` exists.
    half_width_m: float = 0.815
    # The wheel well: how far the rim turns inward, and how much bigger the
    # opening is than the tyre. The clearance has to be generous — a tight
    # opening on a flush tyre shows nothing from any angle but dead abeam.
    well_depth_m: float = 0.14
    well_clearance_m: float = 0.11
    # ⚠️ Corner chamfer. Zero gives square corners and the cheapest possible
    # car, which is what `B3`'s traffic wants; the player's is rounded because
    # the reference art is, and because a 90° vertical edge is what reads as
    # blocky rather than as a Crown Comfort.
    corner_cut_m: float = 0.16
    sill_y_m: float = -0.38
    belt_y_m: float = 0.29
    roof_y_m: float = 0.86
    # Greenhouse, as fractions of the body: where the cabin starts and ends
    # along z, and how far the roof pulls in from the belt line.
    cabin_front_z_m: float = -0.83
    # ⚠️ The C-pillar base, and it was 1.00 — 0.30 m *ahead* of the rear axle,
    # where every reference photograph puts it at or behind. A short cabin is
    # what made the backlight unaffordable, because rake is paid for out of roof
    # length: at 1.00 a 30° screen left a 1.01 m roof, shorter than the upright
    # version started with. At 1.25 the same rake leaves 1.26 m. The two numbers
    # are one decision, not two, which is why they moved together. Both moved
    # again to the die-cast's (`Q190`): the windscreen base at -0.83 and the
    # backlight base at 1.74, a cabin set back over the long boot.
    cabin_rear_z_m: float = 1.74
    roof_inset_m: float = 0.13
    # ⚠️ Screen rake, in degrees from vertical, and these are the **authored**
    # numbers — the roof taper is derived from them rather than the reverse.
    # It used to be the other way: two taper distances placed the roof edge, and
    # the top of the glass was a bare `* 0.8` of them. That literal is very
    # nearly the fraction of the greenhouse the glass occupies (0.38 of 0.48 =
    # 0.792), so the old code was already treating the screen and the cant rail
    # above it as one continuous raked plane — it simply had no word for the
    # angle of that plane, and no way to set one without moving the roof.
    # Measured off the reference: the front came out at 32.3°, near enough, and
    # the rear at 18.6°, which reads as a vertical wall from the chase camera —
    # the one angle `ART_DESIGN.md` says most players ever see.
    windscreen_rake_deg: float = 35.0
    backlight_rake_deg: float = 30.0
    # The roof sign is most of what says "taxi" at a distance — as a shape now
    # rather than as a word. Wider across the car than along it, which is the
    # proportion the real fitting has and the one the chase camera sees.
    sign_half_length_m: float = 0.11
    sign_half_width_m: float = 0.26
    sign_height_m: float = 0.13
    wheel_width_m: float = 0.20
    # Detail dials. `ART_DESIGN.md` budgets 800-2,000 triangles per vehicle and
    # the first pass came in at 384, so these are what spend the rest: rounder
    # wheels, a curved arch over each one, and the panel lines and pillars a
    # single extruded box cannot suggest. They are dials rather than constants
    # because `B3`'s traffic wants the same shapes an order of magnitude cheaper
    # — a roster car is 20 m away and never looked at.
    wheel_segments: int = 18
    arch_segments: int = 7
    # How far a chamfer ring pulls in from the face it softens. At this scale a
    # bevel is one more ring, not a curve — see `loft`.
    bevel_m: float = 0.06
    # The silver band between the glass and the roof. The reference art shows
    # roof paint coming down over the pillars; without this the roof reads as a
    # pale lid laid on a red box, which is the note the first review returned.
    cant_rail_m: float = 0.12
    # The high-level brake lamp, sitting in the bottom centre of the backlight.
    # `rise_m` is measured from the belt line, so it follows the glass rather
    # than the body — rake the backlight and the lamp rakes with it.
    #
    # ⚠️ Sized against the glass it sits in, not against the tail cluster. At
    # 0.36 m across it is a little under half the cabin's width, which is the
    # proportion a real high-level strip has; matching the outer lenses' 0.17 m
    # would read as a third small lamp floating in the window rather than as the
    # bar that it is.
    high_brake_half_width_m: float = 0.18
    high_brake_half_height_m: float = 0.022
    high_brake_rise_m: float = 0.055
    # Registration plates. Blank rectangles in `taxi_parts`: the characters were
    # a texture, and a pixel font is the one thing on the car that does not
    # belong in a flat-shaded city. Colour still carries the information a plate
    # carries here — Hong Kong follows the UK, white at the front and yellow at
    # the rear — so the two ends stay told apart without a glyph.
    plate_half_width_m: float = 0.17
    plate_half_height_m: float = 0.055
    # ⚠️ The player's car carries characters again since `Q202`, as flat strokes
    # (`_text`) and still no texture: at the chase camera's 6 m the blank plate
    # and the blank roof sign were the two largest unfinished faces on screen.
    # The roster's taxis stay blank — they would all wear this one mark.
    # A made-up mark in the Hong Kong form, two letters and up to four digits.
    plate_text: str = "TX 852"
    plate_glyph_height_m: float = 0.066
    # The roof sign reads the same fore and aft.
    sign_text: str = "的 TAXI 士"
    sign_glyph_height_m: float = 0.075
    # Width of a stroke, the gap between two glyphs and the width of a space
    # (the last two as shares of the glyph height), and how far the strokes
    # stand off the face they are on — paint, as the shut lines are.
    glyph_stroke_m: float = 0.012
    glyph_gap: float = 0.22
    glyph_space: float = 0.45
    glyph_proud_m: float = 0.003
    # The boot lid's seam on the deck: across behind the backlight, and back
    # down each side to the tail, `boot_seam_x_m` out from the centre line. As
    # wide and as proud as a door shut line.
    boot_seam_setback_m: float = 0.06
    boot_seam_x_m: float = 0.46
    # ⚠️ Both plate heights, and the badge below, are chosen to sit *above* the
    # sill tuck at `sill_y_m + bevel_m`. That is where the body stops sloping
    # gently and folds in hard, and `_seated_depth` answers a fixture spanning
    # the fold by making it deep enough to bridge it — so it stands 4 cm off
    # the paint at its bottom edge and hangs below the car's own outline.
    plate_front_y_m: float = -0.16
    plate_rear_y_m: float = 0.0
    # ⚠️ Top of the bumper. Until `Q190` the bumper was *paint*: everything
    # below this line on the lower body was DARK, and nothing left the
    # silhouette. It is a part now — `_bumpers` stands a bar proud of the nose
    # and tail from `bar_bottom_y_m` up to this line, wrapping round to the
    # arches — and the lower body is DARK only across the bar's own band, with
    # the red valance under it. The front plate and both badges sit on the bar;
    # the fog lamps sit in the valance below it. The rear plate does not — it is
    # on the boot, as the real car's is.
    bumper_top_y_m: float = -0.08
    # ⚠️ Top of the dark rocker, and the **third** attempt at a strip down the
    # flank. The first was a box standing 2-3 cm proud, which read as a stick;
    # the second continued the bumper band at `bumper_top_y_m`, which is 38% of
    # a 0.58 m flank and read as a stripe painted on a toy. Both are written up
    # in `_flank_detail`. This one is paint, at the *sill* rather than at bumper
    # height — 10% of the flank, which is what the reference photographs show.
    #
    # ⚠️ A hand-copied literal of `bumper_bottom_y_m`, on purpose, and
    # `test_one_line_runs_all_the_way_round` holds the two together. Sharing the
    # line is the whole idea: one break runs unbroken around the car and only
    # what sits *below* it changes — red across the nose and tail, dark along
    # the flank, which is a bumper with a valance under it meeting a sill panel.
    # Set it to `sill_y_m` to switch the rocker off; `_flank` then emits no dark
    # faces at all, which is the setting `B3`'s traffic wants.
    rocker_top_y_m: float = -0.32
    # How far forward of a door's trailing edge its handle sits. The handles
    # used to be placed from `cabin_mid_z_m` +/- a fixed 0.42, which is not
    # where a handle is on a car and does not survive the cabin changing length:
    # at `cabin_rear_z_m = 1.25` that put the rear one 130 mm out over the wheel
    # opening. Anchored to the door edges it follows the cabin instead.
    handle_inset_m: float = 0.10
    # Half the handle's length along the car. Promoted out of `_flank_detail`'s
    # box literals because `_rear_door_z_m` needs it: "is there room for a second
    # handle behind the first" is a question about the handle's own size.
    handle_half_length_m: float = 0.075
    # The passenger door leaf (`P3-48`): how thick the swung panel is. Thin, and
    # inside the doorway's depth, which is the greenhouse's own wall — see
    # `_doorway` for why the recess stops there and nowhere deeper.
    door_thickness_m: float = 0.03
    # The 4 SEATS badge, as a shape. It was a green dome with lettering on it,
    # drawn as pixels; the words are gone and the dome is geometry now, faceted
    # at the segment count the wheel arch uses because nothing else in this city
    # is smooth either.
    badge_x_m: float = 0.50
    badge_y_m: float = -0.235
    badge_radius_m: float = 0.085
    badge_segments: int = 7

    # ---- The die-cast pass (`Q190`): what a 1:64 Crown Comfort (Tiny City
    # TINY01, VM6172) carries, read off its nine product photographs. Every
    # number that moves when the proportions move is a dial; the defaults are
    # the die-cast's, and `body_offset_z_m = 0` with `bumper_bar_bottom_y_m =
    # None` is most of the way back to the symmetric toy that shipped before.
    #
    # How far the body sits behind the wheelbase's centre. The real car's boot
    # overhang is longer than its nose's (about 1.10 m to 0.65 m on the
    # die-cast); zero is the symmetric body this generator drew before.
    #
    # ⚠️ 0.2175, not the 0.23 the photograph reads: at 0.23 the nose is too
    # short to hold the front wheel opening and the corner chamfer both — the
    # opening started 12.5 mm *ahead* of where the flank may, and a sliver of
    # panel stood down through the front of it to the sill. `_flank` now
    # refuses that. 0.2175 is the offset at which the opening starts exactly
    # where the chamfer ends (axle 1.3925 + opening 0.42 + chamfer 0.24 =
    # 2.0525 = 2.27 - 0.2175), so no stretch of flank is drawn between them;
    # 12.5 mm is inside what a photograph of a 1:64 model measures.
    body_offset_z_m: float = 0.2175
    # The bumper as a bar standing proud of the nose and tail and wrapping
    # round both corners to the wheel arches, from `bumper_bar_bottom_y_m` (or
    # the sill tuck when unset) up to `bumper_top_y_m`.
    bumper_proud_m: float = 0.035
    bumper_side_proud_m: float = 0.012
    bumper_bar_bottom_y_m: float | None = -0.24
    # A dark moulding standing proud along the doors, arch to arch, its top on
    # the bumper line so it reads as the bumper carried down the flank.
    rub_strip_half_height_m: float = 0.014
    rub_strip_proud_m: float = 0.012
    # Door shut lines: dark, a few millimetres proud — paint, not ribs.
    shut_line_half_width_m: float = 0.006
    shut_line_proud_m: float = 0.003
    # The greenhouse's sides: a dark sash between the doors' windows, a dark
    # sash at the rear door's trailing edge, a quarter light behind it, and the
    # silver C-pillar. The chamfers either side of each screen are the A- and
    # C-pillars, painted silver.
    b_pillar_half_m: float = 0.035
    sash_half_m: float = 0.018
    quarter_glass_m: float = 0.22
    c_pillar_lean_m: float = 0.14
    belt_moulding_m: float = 0.025
    # Front: headlamps in chrome bezels either side of a chrome grille with
    # horizontal bars; the fog lamps sit in the red valance under the bumper.
    # ⚠️ Also authored in `game/scenes/vehicle/taxi.tscn`, which seats
    # `HeadlampL`/`HeadlampR` — the cones the lamps throw (`P3-11e`) — at the
    # same x. Nothing carries a part coordinate across the Python/Godot seam,
    # so moving the lens leaves the light where it was.
    headlamp_x_m: float = 0.58
    headlamp_y_m: float = 0.03
    headlamp_half_height_m: float = 0.075
    # The main lens runs most of the way to the corner and the amber is the
    # slim lens outboard of it, as both die-casts and the photographs have it.
    headlamp_half_width_m: float = 0.17
    front_indicator_x_m: float = 0.82
    front_indicator_half_width_m: float = 0.045
    grille_y_m: float = 0.03
    grille_half_height_m: float = 0.085
    grille_half_width_m: float = 0.385
    # Enough bars that the chrome outweighs the dark field between them.
    grille_bars: int = 6
    foglamp_y_m: float = -0.28
    foglamp_half_height_m: float = 0.02
    # Rear: clusters from the corners across the boot lid nearly to the plate,
    # red over amber over white, with a chrome garnish between them and the
    # plate in a chrome frame (`Q245`).
    tail_lamp_half_width_m: float = 0.22
    tail_lamp_x_m: float = 0.44
    # The white reversing lens is the inboard end of the cluster's foot; the
    # rest of that band is brake lens. Across the whole cluster it lit as a bar.
    reverse_lamp_width_m: float = 0.16
    garnish_m: float = 0.05
    # Door mirrors on a stalk at the front of the front door's window.
    mirror_reach_m: float = 0.09
    # The sky's streak in each door window (`GLINT`).
    glint: bool = True
    # The roof sign stands on a dark plinth.
    sign_plinth_m: float = 0.025
    # Hubcap slots — six round the cap, as the die-cast's turbine cap has.
    hub_slots: int = 6

    @property
    def front_z_m(self) -> float:
        return -self.length_m / 2.0 + self.body_offset_z_m

    @property
    def rear_z_m(self) -> float:
        return self.length_m / 2.0 + self.body_offset_z_m

    @property
    def bar_bottom_y_m(self) -> float:
        """Bottom of the bumper bar: the dial, or the sill tuck when unset."""
        if self.bumper_bar_bottom_y_m is None:
            return self.bumper_bottom_y_m
        return self.bumper_bar_bottom_y_m

    @property
    def rub_strip_y_m(self) -> tuple[float, float]:
        """(bottom, top) of the rub strip: its top on the bumper line."""
        return self.bumper_top_y_m - 2.0 * self.rub_strip_half_height_m, self.bumper_top_y_m

    @property
    def tail_lamp_y_m(self) -> tuple[float, float]:
        """(bottom, top) of the tail cluster: just over the bumper bar, and just
        under the shoulder, where the tail panel turns over into the boot lid."""
        return self.bumper_top_y_m + 0.01, self.belt_y_m - self.bevel_m * 1.4 - 0.005

    @property
    def cabin_mid_z_m(self) -> float:
        return (self.cabin_front_z_m + self.cabin_rear_z_m) / 2.0

    @property
    def cabin_half_width_m(self) -> float:
        """The greenhouse stands one bevel inboard of the flank at the belt line."""
        return self.half_width_m - self.bevel_m

    @property
    def glass_band_m(self) -> float:
        """Height of the glazed band — belt line to the bottom of the cant rail."""
        return self.roof_y_m - self.cant_rail_m - self.belt_y_m

    @property
    def glass_top_y_m(self) -> float:
        """Top of the glazed band, where the cant rail starts.

        Named for the same reason `bumper_bottom_y_m` is: `belt_y_m +
        glass_band_m` had reached three call sites and a test, and a fixture
        seated in the window is exactly the caller that must not carry its own
        copy of where the window ends.
        """
        return self.belt_y_m + self.glass_band_m

    @property
    def bumper_bottom_y_m(self) -> float:
        """Where the dark bumper band stops and the red valance below it starts.

        Not a ring of its own: this *is* the sill tuck, the body's own fold, and
        `lower_profile` has always emitted a ring there. Naming it is what turns
        an accident into a statement — the fixtures that sit on the bumper all
        clear this line already, and `test_none_of_them_reaches_below_the_valance`
        now says so against this property rather than recomputing the sum.
        """
        return self.sill_y_m + self.bevel_m

    def cabin_ends_m(self, rise_m: float) -> tuple[float, float]:
        """(front z, rear z) of the cabin `rise_m` above the belt line.

        The one place the sign flip lives. Rake carries the front of the cabin
        *backwards* and the rear of it *forwards*, and writing that out per ring
        is two chances to get a minus sign right — which the glass ring and the
        roof ring above it each needed.
        """
        return (
            self.cabin_front_z_m + _rake_run_m(self.windscreen_rake_deg, rise_m),
            self.cabin_rear_z_m - _rake_run_m(self.backlight_rake_deg, rise_m),
        )

    @property
    def roof_front_taper_m(self) -> float:
        """How far the roof's leading edge sits behind the windscreen's base.

        Derived, where it used to be authored. The windscreen and the cant rail
        that caps it are one plane, so one angle places both — and the roof edge
        is wherever that plane has got to by the time it reaches `roof_y_m`.
        """
        return _rake_run_m(self.windscreen_rake_deg, self.glass_band_m + self.cant_rail_m)

    @property
    def roof_rear_taper_m(self) -> float:
        """The backlight's counterpart. See `roof_front_taper_m`."""
        return _rake_run_m(self.backlight_rake_deg, self.glass_band_m + self.cant_rail_m)

    @property
    def greenhouse_profile(self) -> tuple[CabinRing, ...]:
        """The cabin's rings: the belt line, the top of the glass, and the roof.

        The two ends of each come from the rake angles through `cabin_ends_m`,
        so raking a screen moves the glass and the roof edge above it together
        and by construction.

        ⚠️ **The stack has to stay ordered, and nothing downstream would say so.**
        `loft` joins ring *i* to ring *i+1* whatever their coordinates are: give
        it a front edge that moves backwards, or two rings that cross, and it
        builds an inverted greenhouse out of quads that are individually valid —
        no error, no degenerate triangle, and a normal check that still passes
        because `polygon_facing` faithfully turns each face outward from a
        profile that is itself inside out. Rake past about 55° at this cabin
        length and that is what comes out, so the guard lives here rather than in
        a test — a `Proportions` this wrong refuses to yield a profile at all.

        ⚠️ **The ordering test is `<=`, not `<`.** Zero rake is a *square*
        greenhouse, which lofts perfectly well and is the cheap car `B3`'s
        traffic wants — the same offer `corner_cut_m = 0` and
        `rocker_top_y_m = sill_y_m` already make. Only genuine inversion is
        refused; collapse is the roof-length guard below, which is independent.
        """
        cut, hw = self.corner_cut_m, self.cabin_half_width_m
        glass_front, glass_rear = self.cabin_ends_m(self.glass_band_m)
        roof_front, roof_rear = self.cabin_ends_m(self.glass_band_m + self.cant_rail_m)
        rings = (
            CabinRing(self.belt_y_m, hw, self.cabin_front_z_m, self.cabin_rear_z_m, cut * 0.8),
            CabinRing(
                self.glass_top_y_m,
                hw - self.roof_inset_m * 0.7,
                glass_front,
                glass_rear,
                cut * 0.7,
            ),
            CabinRing(self.roof_y_m, hw - self.roof_inset_m, roof_front, roof_rear, cut * 0.55),
        )
        for lower, upper in pairwise(rings):
            if upper.z_front < lower.z_front or lower.z_rear < upper.z_rear:
                raise ValueError(
                    f"greenhouse rings are out of order between y {lower.y_m:+.3f} and "
                    f"{upper.y_m:+.3f}: front {lower.z_front:+.3f} -> {upper.z_front:+.3f}, "
                    f"rear {lower.z_rear:+.3f} -> {upper.z_rear:+.3f}"
                )
        roof = rings[-1]
        if roof.z_rear - roof.z_front <= 2.0 * roof.cut_m:
            raise ValueError(
                f"windscreen_rake_deg={self.windscreen_rake_deg} and "
                f"backlight_rake_deg={self.backlight_rake_deg} leave no roof between "
                f"{roof.z_front:+.3f} and {roof.z_rear:+.3f} on a "
                f"{self.cabin_rear_z_m - self.cabin_front_z_m:.2f} m cabin"
            )
        return rings

    @property
    def sign_z_m(self) -> float:
        """Centre of the roof sign, set back slightly from the cabin's middle."""
        return self.cabin_mid_z_m - 0.06

    @property
    def lower_profile(self) -> tuple[tuple[float, float, float], ...]:
        """(z inset from each end, y, corner cut) for the rings of the lower body.

        Five rings, not the four the shape needs: the extra one is the top of
        the bumper band, and it exists only so `loft` has an edge to change
        colour at. Its inset and cut are *interpolated* from its neighbours
        rather than chosen, which is what makes it a colour change and nothing
        else — the silhouette is identical with the ring and without it, and
        `face_inset_m` returns the same answer either way.
        """
        tuck = self.bevel_m
        cut = self.corner_cut_m
        base = (
            (tuck * 2.4, self.sill_y_m, cut * 0.6),
            (tuck, self.sill_y_m + tuck, cut * 0.85),
            (0.0, self.belt_y_m - tuck * 1.4, cut),
            (tuck * 0.8, self.belt_y_m, cut * 0.85),
        )
        # ⚠️ Spliced at a fixed index, so the band top has to fall between the
        # two rings it is spliced between. `bumper_top_y_m`'s own comment invites
        # raising it, and past the shoulder the ring stack comes out unsorted —
        # at which point `np.interp` returns nonsense without raising and `loft`
        # builds an inverted band, both silently.
        if not base[1][1] < self.bumper_top_y_m < base[2][1]:
            raise ValueError(
                f"bumper_top_y_m must sit between {base[1][1]:+.3f} and {base[2][1]:+.3f}, "
                f"got {self.bumper_top_y_m:+.3f}"
            )
        ys = [entry[1] for entry in base]

        def spliced(y: float) -> tuple[float, float, float]:
            return (
                float(np.interp(y, ys, [entry[0] for entry in base])),
                y,
                float(np.interp(y, ys, [entry[2] for entry in base])),
            )

        bumper = spliced(self.bumper_top_y_m)
        bar = self.bumper_bar_bottom_y_m
        if bar is None:
            return (*base[:2], bumper, *base[2:])
        if not base[1][1] < bar < self.bumper_top_y_m:
            raise ValueError(
                f"bumper_bar_bottom_y_m must sit between {base[1][1]:+.3f} and "
                f"bumper_top_y_m {self.bumper_top_y_m:+.3f}, got {bar:+.3f}"
            )
        return (*base[:2], spliced(bar), bumper, *base[2:])

    def face_inset_m(self, y: float) -> float:
        """How far the nose and tail draw in at height `y`.

        The lower body is lofted through rings that step inward towards the
        sill, so "flush with the nose" is a different z at every height. That
        did not matter while the plate and the fog lamps were bolted to a
        bumper bar, which was flat; with the bar folded back into the bodywork
        it is the only thing that decides whether a fixture floats or sinks.
        """
        profile = self.lower_profile
        return float(np.interp(y, [entry[1] for entry in profile], [entry[0] for entry in profile]))
