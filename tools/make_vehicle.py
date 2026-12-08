"""Generate the roster's low-poly toy vehicles (`P3-11`).

    python tools/make_vehicle.py
    python tools/make_vehicle.py --out-dir /tmp/vehicles --report

`ART_DESIGN.md` specifies the vehicles as *proportions* — "shortened wheelbase,
tall greenhouse, exaggerated wheel arches" — rather than as detail. Proportions
are three numbers, so they are worth tuning in a diff instead of guessing in a
mesh, and the roster is six vehicles that differ mostly by those numbers. Hence
a generator rather than a modelled asset.

⚠️ **The chassis is an input, not an output.** `P0-5` tuned handling against the
wheel hardpoints in `game/scenes/vehicle/taxi.tscn` — `WheelMount` markers then,
`VehicleWheel3D` nodes since `Q50`, at the same positions. Either way those
points are authored rather than inferred from a mesh, and the physics never reads
this file's output, so a model built to a different wheelbase would look correct
and silently drive to the old tuning. `Chassis` below therefore mirrors the scene, and
`etl/tests/test_make_vehicle.py` fails if the two ever disagree.

Output goes to `game/assets/authored/vehicles/`, which is **committed** — these
are hand-authored assets under CC BY-SA 4.0, not build output. See LICENSING.md.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.gltf import MeshData, MeshGroup, write_glb  # noqa: E402
from pipeline.hongkong import DRIVES_ON_LEFT  # noqa: E402
from pipeline.mesh import merge, select_triangles  # noqa: E402
from primitives import (  # noqa: E402
    Colour,
    box,
    box_at,
    flank_edges,
    loft,
    polygon,
    polygon_facing,
    ring,
)
from vehicle_ink import inked  # noqa: E402

LOG = logging.getLogger("make_vehicle")

DEFAULT_OUT_DIR = ROOT / "game" / "assets" / "authored" / "vehicles"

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


# --------------------------------------------------------------------------
# Primitives
# --------------------------------------------------------------------------


def _seated_depth(
    shape: Proportions, y_low: float, y_high: float, *, rear: bool
) -> tuple[float, float]:
    """(inner z, outer z) for a fixture covering this band of the nose or tail.

    The panel a lamp or a plate sits on is not vertical — `face_inset_m` draws
    the body in by up to 14 cm between the belt line and the sill — so seating
    one takes two numbers, not a thickness. The back goes to where the panel is
    furthest *in*, so nothing hangs off the paint at one edge; the face stands
    `FIXTURE_PROUD_M` clear of where the panel is furthest *out*, so it is
    visible along its whole height rather than only in the middle.

    That distinction did not exist while the bumper was a bar: it was flat, and
    everything low on the car was bolted to it with one hand-copied z.

    ⚠️ **Every profile knot inside the band is sampled, not just its edges.**
    `face_inset_m` is not monotonic — the body is furthest out at
    `belt_y_m - bevel_m * 1.4`, in the *middle* of the range — so two endpoints
    do not bracket it. Measured on the top tail-lamp lens, which straddles that
    knot, the two-sample version delivered 8.5 mm of the 15 mm it promises.
    Nothing showed, because the shortfall was smaller than the margin; shrink
    `FIXTURE_PROUD_M` and the lens sinks into the paint at mid-height only.

    ⚠️ **It compensates in y alone, and the corner chamfer is a function of x.**
    A fixture placed outboard of `half_width_m - corner_cut_m` overhangs the
    chamfer, and its back cap then floats clear of the paint: 10 cm on the tail
    lamps, 9 cm on the indicators, measured. Invisible at the angles the car is
    drawn at and pre-existing — the bezel this replaced overhung further — so it
    is recorded rather than fixed. Do not read the promise above as covering x.
    """
    outermost, innermost = _inset_span(shape, y_low, y_high)
    end = shape.rear_z_m if rear else shape.front_z_m
    inward = -1.0 if rear else 1.0
    return (
        end + inward * innermost,
        end + inward * (outermost - FIXTURE_PROUD_M),
    )


def _inset_span(shape: Proportions, y_low: float, y_high: float) -> tuple[float, float]:
    """(least, greatest) `face_inset_m` across a band of the nose or tail —
    sampled at every profile knot inside it, for the reason `_seated_depth`
    gives: the profile is not monotonic, so the band's edges do not bracket it."""
    knots = [y for _, y, _ in shape.lower_profile if y_low < y < y_high]
    insets = [shape.face_inset_m(y) for y in (y_low, y_high, *knots)]
    return min(insets), max(insets)


def _flush_fixture(
    shape: Proportions,
    *,
    centre: tuple[float, float],
    half: tuple[float, float],
    colour: Colour,
    rear: bool,
    name: str,
    extra_m: float = 0.0,
) -> MeshData:
    """A rectangular lamp or plate seated in the nose or the tail. See `_seated_depth`.

    `extra_m` stands it that much further out, so a lens can sit proud of the
    bezel it is set in and a plate proud of its frame.
    """
    half_x, half_y = half
    x, y = centre
    inner, outer = _seated_depth(shape, y - half_y, y + half_y, rear=rear)
    outer += extra_m if rear else -extra_m
    z0, z1 = sorted((inner, outer))
    return box((x - half_x, y - half_y, z0), (x + half_x, y + half_y, z1), colour, name=name)


def _high_brake_lamp(shape: Proportions) -> MeshData:
    """The high-level brake lamp, in the bottom centre of the backlight.

    The third brake lamp every car built since the nineties carries, and the one
    the driver behind actually reads — it is at eye height and in the middle of
    the car, where the outer cluster is neither. On the chase camera, which
    `ART_DESIGN.md` calls the only angle most players ever see, it is the most
    visible lamp on the vehicle.

    ⚠️ **"Inside the window" is a look, not a coordinate.** The glazing is an
    opaque flat colour — there is no transparency on this car and
    `ART_DESIGN.md`'s anti-goals keep it that way — so a lamp *behind* the
    backlight is a lamp that is never drawn. It is seated on the glass the same
    way the tail lamps are seated on the paint: `FIXTURE_PROUD_M` clear of the
    surface, which at 15 mm on a 4 m car reads as sitting in the window rather
    than as bolted to the outside of it.

    ⚠️ **Seated against the backlight's rake, which is why this is not a
    `box_at`.** The screen leans 30° off vertical, so its z moves 12 mm across
    the lamp's own 44 mm of height. Ignoring that sinks the top edge into the
    glass and floats the bottom one off it — the same arithmetic `_seated_depth`
    does for the nose and the tail, against a different surface, which is why it
    is done here rather than by calling that.
    """
    y_low = shape.belt_y_m + shape.high_brake_rise_m - shape.high_brake_half_height_m
    y_high = shape.belt_y_m + shape.high_brake_rise_m + shape.high_brake_half_height_m
    if y_low <= shape.belt_y_m or y_high >= shape.glass_top_y_m:
        raise ValueError(
            f"the high-level brake lamp spans y {y_low:+.3f}..{y_high:+.3f}, which leaves the "
            f"glazed band {shape.belt_y_m:+.3f}..{shape.glass_top_y_m:+.3f} — "
            "it would be seated on the boot lid or the cant rail, not in the window"
        )

    # Rake carries the backlight forward as it rises, so the low edge is the one
    # furthest back. The box runs from the high edge's plane — the innermost
    # point, so nothing hangs off the glass — to the low edge's, plus the stand-off.
    z_high = shape.cabin_ends_m(y_high - shape.belt_y_m)[1]
    z_low = shape.cabin_ends_m(y_low - shape.belt_y_m)[1]
    return box(
        (-shape.high_brake_half_width_m, y_low, z_high),
        (shape.high_brake_half_width_m, y_high, z_low + FIXTURE_PROUD_M),
        DEEP_RED,
        name="taillamp_high_brake",
    )


# --------------------------------------------------------------------------
# The die-cast pass: the parts a 1:64 Crown Comfort carries
# --------------------------------------------------------------------------


def _corner_fill(
    shape: Proportions,
    profile: Sequence[tuple[float, float, float]],
    ends: tuple[float, float],
) -> list[MeshData]:
    """Close the slit between each corner chamfer and the flank.

    🔴 **The slit shipped.** `_flank` starts at the chamfer of the most inset
    ring, the sill's, because a flank running further would stand proud of that
    ring as a fin. Every ring above it chamfers out less far, so between its
    chamfer and the flank there was nothing, up to 8 cm at the shoulder, and
    the road showed through each corner of the car at close range. This draws
    that stretch band by band in the flank's own plane: each quad runs from the
    ring's own chamfer to the flank, so nothing can stand proud, and it is
    painted as the flank is — dark below the rocker line, red above.
    """
    front_z, rear_z = shape.front_z_m, shape.rear_z_m
    flank_z0, flank_z1 = ends
    parts: list[MeshData] = []
    for side_tag, side in (("l", -1.0), ("r", 1.0)):
        x = side * shape.half_width_m
        for i in range(len(profile) - 1):
            (inset_a, y_a, cut_a), (inset_b, y_b, cut_b) = profile[i], profile[i + 1]
            colour = DARK if y_b <= shape.rocker_top_y_m + 1e-9 else RED
            for end, (start_a, start_b, stop) in (
                ("front", (front_z + inset_a + cut_a, front_z + inset_b + cut_b, flank_z0)),
                ("rear", (rear_z - inset_a - cut_a, rear_z - inset_b - cut_b, flank_z1)),
            ):
                quad = [(x, y_a, start_a), (x, y_a, stop), (x, y_b, stop), (x, y_b, start_b)]
                made = _facing_or_none(
                    quad, colour, (side, 0.0, 0.0), name=f"corner_{side_tag}_{end}_{i}"
                )
                if made is not None:
                    parts.append(made)
    return parts


def _facing_or_none(
    points: Sequence[tuple[float, ...]], colour: Colour, outward: Sequence[float], name: str
) -> MeshData | None:
    """`polygon_facing`, after dropping repeated corners; None if under three
    remain, where a band or a strip has pinched to an edge."""
    kept = [p for k, p in enumerate(points) if p != points[k - 1]]
    if len(kept) < 3:
        return None
    return polygon_facing(kept, colour, outward, name=name)


def _flank_span_m(shape: Proportions) -> tuple[float, float]:
    """(front z, rear z) where the flat flank starts and stops — the chamfers'
    inner edges, as `taxi_body` clamps `_flank` to."""
    profile = shape.lower_profile
    return (
        max(shape.front_z_m + inset_z + ring_cut for inset_z, _, ring_cut in profile),
        min(shape.rear_z_m - inset_z - ring_cut for inset_z, _, ring_cut in profile),
    )


def _greenhouse(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The cabin: a glazed band with its pillars painted in, under the cant rail.

    The glazed band is drawn face by face rather than lofted, because each face
    takes its own colour: the screens glass, the chamfers either side of them
    silver — those are the A- and C-pillars — and each flank split along z into
    the front door's window, a dark B-pillar sash, the rear door's window, a
    dark sash at its trailing edge, a quarter light and the silver C-pillar.

    ⚠️ **Painted, never boxed.** Pillars were boxes once and stood 0.14 m proud
    of a greenhouse that tapers as it rises (`_flank_detail`). A split along z
    keeps every piece in the flank's own plane, because the plane holds every
    line parallel to z between the two rings.
    """
    sections = shape.greenhouse_profile
    lower, upper = ring(*sections[0]), ring(*sections[1])
    corners = len(lower)
    flanks = flank_edges(corners)
    centre = np.mean(np.asarray(lower, dtype=np.float64), axis=0)
    centre[1] = 0.0
    rear_door_z = _rear_door_z_m(chassis, shape)
    band = shape.glass_band_m
    moulding = min(0.45, shape.belt_moulding_m / band) if band > 0.0 else 0.0

    parts: list[MeshData] = []
    # Of a flank's six pieces (`colours` below), the two door windows.
    GLINT_PANES = (0, 2)
    for edge in range(corners):
        nxt = (edge + 1) % corners
        a0, b0 = np.asarray(lower[edge]), np.asarray(lower[nxt])
        a1, b1 = np.asarray(upper[edge]), np.asarray(upper[nxt])
        outward = np.mean([a0, b0, a1, b1], axis=0) - centre
        outward[1] = 0.0
        if edge not in flanks:
            colour = GLASS if edge in (0, corners // 2) else SILVER
            made = _facing_or_none(
                [tuple(b0), tuple(a0), tuple(a1), tuple(b1)], colour, outward, f"glass_{edge}"
            )
            if made is not None:
                parts.append(made)
            continue
        # Front-to-rear along this flank, at the belt and at the top of the glass.
        (zl0, zl1), (zu0, zu1) = sorted((a0[2], b0[2])), sorted((a1[2], b1[2]))
        xl, xu = float(a0[0]), float(a1[0])
        yl, yu = float(a0[1]), float(a1[1])
        mid = shape.cabin_mid_z_m
        c_belt = rear_door_z + shape.sash_half_m + shape.quarter_glass_m
        cuts = [
            (zl0, zu0),
            (mid - shape.b_pillar_half_m,) * 2,
            (mid + shape.b_pillar_half_m,) * 2,
            (rear_door_z - shape.sash_half_m,) * 2,
            (rear_door_z + shape.sash_half_m,) * 2,
            (c_belt, c_belt - shape.c_pillar_lean_m),
            (zl1, zu1),
        ]
        colours = (GLASS, DARK, GLASS, DARK, GLASS, SILVER)
        bounds = [(float(np.clip(zb, zl0, zl1)), float(np.clip(zt, zu0, zu1))) for zb, zt in cuts]
        for k, colour in enumerate(colours):
            (zb0, zt0), (zb1, zt1) = bounds[k], bounds[k + 1]
            if zb1 <= zb0 and zt1 <= zt0:
                continue
            zb1, zt1 = max(zb1, zb0), max(zt1, zt0)
            strips = [(0.0, 1.0, colour)]
            if colour is GLASS and moulding > 0.0:
                strips = [(0.0, moulding, SILVER), (moulding, 1.0, GLASS)]
            for s, (t0, t1, paint) in enumerate(strips):
                # Each corner is `t` of the way from the belt up to the top of
                # the glass, on the line joining `zb` at the belt to `zt` there.
                points = [
                    (xl + t * (xu - xl), yl + t * (yu - yl), zb + t * (zt - zb))
                    for zb, zt, t in (
                        (zb0, zt0, t0),
                        (zb1, zt1, t0),
                        (zb1, zt1, t1),
                        (zb0, zt0, t1),
                    )
                ]
                made = _facing_or_none(
                    points,
                    paint,
                    outward,
                    f"glass_{edge}_{k}_{s}",
                )
                if made is not None:
                    parts.append(made)
                # The two door windows take the streak; the quarter light is
                # too small to carry one.
                if shape.glint and paint is GLASS and k in GLINT_PANES and made is not None:
                    reach = outward / np.linalg.norm(outward) * GLINT_PROUD_M
                    foot0, foot1 = GLINT_FOOT
                    # (along the pane, up it): the foot, then the head leant back.
                    streak = (
                        (foot0, t0),
                        (foot1, t0),
                        (foot1 - GLINT_LEAN, t1),
                        (foot0 - GLINT_LEAN, t1),
                    )
                    parts.append(
                        polygon_facing(
                            [
                                (
                                    xl + t * (xu - xl) + float(reach[0]),
                                    yl + t * (yu - yl),
                                    (zb0 + t * (zt0 - zb0)) * (1.0 - u)
                                    + (zb1 + t * (zt1 - zb1)) * u
                                    + float(reach[2]),
                                )
                                for u, t in streak
                            ],
                            GLINT,
                            outward,
                            name=f"glint_{edge}_{k}",
                        )
                    )
    parts.append(polygon_facing(lower, GLASS, (0.0, -1.0, 0.0), name="glass_bottom"))
    parts.append(
        loft(
            [ring(*sections[1]), ring(*sections[2])],
            [SILVER],
            bottom=None,
            top=SILVER,
            name="greenhouse",
        )
    )
    return parts


def _bar_depth_m(shape: Proportions, *, rear: bool) -> tuple[float, float]:
    """(inner z, outer z) of the bumper bar across the nose or the tail.

    Its back goes behind the deepest point of the panel across its band, so
    nothing shows between bar and body; its face stands `bumper_proud_m` clear
    of the outermost. Sampled at every profile knot inside the band, for the
    reason `_seated_depth` gives.
    """
    outermost, innermost = _inset_span(shape, shape.bar_bottom_y_m, shape.bumper_top_y_m)
    end = shape.rear_z_m if rear else shape.front_z_m
    inward = -1.0 if rear else 1.0
    return (
        end + inward * (innermost + 0.02),
        end + inward * (outermost - shape.bumper_proud_m),
    )


def _bar_seat_z(shape: Proportions, *, rear: bool) -> tuple[float, float]:
    """(low z, high z) of a fixture on the bumper bar: 5 mm into the bar's face
    and `FIXTURE_PROUD_M` out of it."""
    _, outer = _bar_depth_m(shape, rear=rear)
    inward = -1.0 if rear else 1.0
    low, high = sorted((outer + inward * 0.005, outer - inward * FIXTURE_PROUD_M))
    return low, high


def _on_bar(
    shape: Proportions,
    *,
    centre: tuple[float, float],
    half: tuple[float, float],
    colour: Colour,
    rear: bool,
    name: str,
) -> MeshData:
    """A plate standing on the bumper bar's face, `FIXTURE_PROUD_M` clear of it."""
    z0, z1 = _bar_seat_z(shape, rear=rear)
    (x, y), (hx, hy) = centre, half
    return box((x - hx, y - hy, z0), (x + hx, y + hy, z1), colour, name=name)


def _bumpers(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Front and rear bumper bars, wrapping each corner back to the wheel arch.

    Five convex pieces an end — the bar across, a corner prism following the
    chamfer, and a side piece on each flank — because a bar that wraps is
    concave in plan and `loft` turns faces outward from a centroid. Each piece
    is convex, so each one faces the right way by construction.
    """
    y0, y1 = shape.bar_bottom_y_m, shape.bumper_top_y_m
    profile = shape.lower_profile
    ys = [entry[1] for entry in profile]
    cut = float(np.interp((y0 + y1) / 2.0, ys, [entry[2] for entry in profile]))
    outermost, _ = _inset_span(shape, y0, y1)
    hw = shape.half_width_m
    parts: list[MeshData] = []
    for rear in (False, True):
        end_tag = "rear" if rear else "front"
        inward = -1.0 if rear else 1.0
        end = shape.rear_z_m if rear else shape.front_z_m
        inner, outer = _bar_depth_m(shape, rear=rear)
        face_z = end + inward * outermost
        side_z = face_z + inward * cut
        z0, z1 = sorted((inner, outer))
        parts.append(box((-(hw - cut), y0, z0), (hw - cut, y1, z1), DARK, name=f"bumper_{end_tag}"))
        axle = chassis.axle_z_m[1 if rear else 0]
        arch_z = axle - inward * (opening_radius_m(chassis, shape) + 0.005)
        for tag, side in (("l", -1.0), ("r", 1.0)):
            plan = [
                (side * (hw - cut), outer),
                (side * (hw + shape.bumper_side_proud_m), side_z),
                (side * (hw - 0.03), side_z),
                (side * (hw - cut), inner),
            ]
            parts.append(
                loft(
                    [[(x, y, z) for x, z in plan] for y in (y0, y1)],
                    [DARK],
                    bottom=DARK,
                    top=DARK,
                    name=f"bumper_{end_tag}_corner_{tag}",
                )
            )
            if (arch_z - side_z) * inward > 0.0:
                za, zb = sorted((side_z, arch_z))
                xa, xb = sorted((side * (hw - 0.03), side * (hw + shape.bumper_side_proud_m)))
                parts.append(box((xa, y0, za), (xb, y1, zb), DARK, name=f"bumper_{end_tag}_{tag}"))
    return parts


def _front_end(shape: Proportions) -> list[MeshData]:
    """Grille, headlamps in their bezels, indicators, fog lamps, plate, badge
    and the wipers lying at the foot of the windscreen."""
    parts: list[MeshData] = []
    gy, gh, gw = shape.grille_y_m, shape.grille_half_height_m, shape.grille_half_width_m
    # ⚠️ Bars across the whole width, never blocks. Three silver blocks in the
    # middle of the grille read as three white squares floating on the nose;
    # a frame and full-width bars read as the chrome grille the die-cast has.
    rim = 0.022
    # The dark field fills the frame's opening and no more: drawn to the
    # frame's outline, its top and bottom lay in the frame's own planes,
    # facing the same way, and the two colours z-fought along the edges.
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, gy),
            half=(gw - rim, gh - rim),
            colour=DARK,
            rear=False,
            name="grille",
        )
    )
    pieces = [
        ((0.0, gy + gh - rim / 2.0), (gw, rim / 2.0)),
        ((0.0, gy - gh + rim / 2.0), (gw, rim / 2.0)),
        ((-gw + rim / 2.0, gy), (rim / 2.0, gh)),
        ((gw - rim / 2.0, gy), (rim / 2.0, gh)),
    ]
    for k in range(shape.grille_bars):
        y = gy - gh + rim + (k + 1) * (2.0 * (gh - rim)) / (shape.grille_bars + 1)
        pieces.append(((0.0, y), (gw - rim, 0.006)))
    for k, (centre, half) in enumerate(pieces):
        parts.append(
            _flush_fixture(
                shape,
                centre=centre,
                half=half,
                colour=SILVER,
                rear=False,
                name=f"grille_bar_{k}",
                extra_m=0.006,
            )
        )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, gy + 0.01),
            half=(0.045, 0.032),
            colour=SILVER,
            rear=False,
            name="grille_emblem",
            extra_m=0.012,
        )
    )
    hy, hh = shape.headlamp_y_m, shape.headlamp_half_height_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        # The front cluster is three lamps, not one pale block: the main beam
        # inboard, an amber indicator outboard of it, and a small white lamp low
        # on the car. The amber is what stops the nose reading as two blank
        # rectangles, and it pairs with the amber in the tail cluster.
        # ⚠️ `headlamp_x_m` is also authored in `taxi.tscn` — see the dial.
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.headlamp_x_m, hy),
                half=(shape.headlamp_half_width_m + 0.018, hh + 0.018),
                colour=SILVER,
                rear=False,
                name=f"bezel_{tag}",
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.headlamp_x_m, hy),
                half=(shape.headlamp_half_width_m, hh),
                colour=CLEAR,
                rear=False,
                name=f"headlamp_{tag}",
                extra_m=0.006,
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.front_indicator_x_m, hy),
                half=(shape.front_indicator_half_width_m, hh),
                colour=AMBER,
                rear=False,
                name=f"indicator_{tag}",
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * 0.62, shape.foglamp_y_m),
                half=(0.08, shape.foglamp_half_height_m),
                colour=LAMP,
                rear=False,
                name=f"foglamp_{tag}",
            )
        )
    parts.append(
        _on_bar(
            shape,
            centre=(0.0, shape.plate_front_y_m),
            half=(shape.plate_half_width_m, shape.plate_half_height_m),
            colour=LAMP,
            rear=False,
            name="plate_front",
        )
    )
    parts.append(_badge(shape, rear=False))
    # Wipers parked along the foot of the screen, each a dark bar half in the glass.
    rake = shape.windscreen_rake_deg
    y_low, y_high = shape.belt_y_m + 0.02, shape.belt_y_m + 0.036
    z_front = shape.cabin_front_z_m + _rake_run_m(rake, y_low - shape.belt_y_m) - 0.015
    z_back = shape.cabin_front_z_m + _rake_run_m(rake, y_high - shape.belt_y_m) + 0.006
    for k, (xa, xb) in enumerate(((-0.62, -0.08), (-0.02, 0.50))):
        parts.append(box((xa, y_low, z_front), (xb, y_high, z_back), DARK, name=f"wiper_{k}"))
    return parts


def _tail_lenses(shape: Proportions) -> tuple[tuple[float, float, Colour, str], ...]:
    """Each tail lens as (bottom y, top y, colour, circuit), top to bottom.

    ⚠️ **Red over amber over white**, from the die-cast's rear: red above, the
    white reverse lens at the foot, level with the garnish. It was amber over
    white over red, read off earlier photographs — the order is a reference
    call and this is the one the die-cast shows. Named for the circuit, so the
    order and the wiring stay one list; `_die_cast_flank` wraps the red one
    round the corner.
    """
    bottom, top = shape.tail_lamp_y_m
    tall = top - bottom
    split_white, split_amber = bottom + 0.24 * tall, bottom + 0.44 * tall
    return (
        (split_amber, top, RED, "brake"),
        (split_white, split_amber, AMBER, "indicator"),
        (bottom, split_white, LAMP, "reverse"),
    )


def _rear_end(shape: Proportions) -> list[MeshData]:
    """Tail clusters, the chrome garnish between them, the plate in its chrome
    frame, the maker's emblem and the rear badge."""
    parts: list[MeshData] = []
    bottom, top = shape.tail_lamp_y_m
    lenses = _tail_lenses(shape)
    lx, lw = shape.tail_lamp_x_m, shape.tail_lamp_half_width_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        for y0, y1, colour, circuit in lenses:
            spans = [(lx - lw, lx + lw, colour, circuit)]
            if circuit == "reverse":
                split = lx - lw + shape.reverse_lamp_width_m
                spans = [(lx - lw, split, colour, circuit), (split, lx + lw, RED, "brake_low")]
            for xa, xb, lens, wired in spans:
                parts.append(
                    _flush_fixture(
                        shape,
                        centre=(side * (xa + xb) / 2.0, (y0 + y1) / 2.0),
                        half=((xb - xa) / 2.0, (y1 - y0) / 2.0),
                        colour=lens,
                        rear=True,
                        name=f"taillamp_{tag}_{wired}",
                    )
                )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, bottom + shape.garnish_m / 2.0),
            half=(lx - lw - 0.005, shape.garnish_m / 2.0),
            colour=SILVER,
            rear=True,
            name="garnish",
        )
    )
    pw, ph, py = shape.plate_half_width_m, shape.plate_half_height_m, shape.plate_rear_y_m
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, py),
            half=(pw + 0.025, ph + 0.02),
            colour=SILVER,
            rear=True,
            name="plate_rear_frame",
            extra_m=0.004,
        )
    )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, py),
            half=(pw, ph),
            colour=AMBER,
            rear=True,
            name="plate_rear",
            extra_m=0.010,
        )
    )
    emblem_y = min(py + ph + 0.06, top - 0.03)
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, emblem_y),
            half=(0.04, 0.025),
            colour=SILVER,
            rear=True,
            name="emblem_rear",
        )
    )
    parts.append(_badge(shape, rear=True))
    return parts


def _mirrors(shape: Proportions) -> list[MeshData]:
    """Door mirrors on a stalk at the front of the front door's window.

    Dark housings with their glass facing back, as the die-cast's: wider than
    deep, standing `mirror_reach_m` off the door.
    """
    parts: list[MeshData] = []
    z = shape.cabin_front_z_m + shape.corner_cut_m * 0.8 + 0.06
    y = shape.belt_y_m + 0.075
    hw = shape.half_width_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        xa, xb = sorted((side * (shape.cabin_half_width_m - 0.01), side * (hw + 0.04)))
        parts.append(
            box(
                (xa, shape.belt_y_m + 0.02, z - 0.03),
                (xb, y, z + 0.03),
                DARK,
                name=f"mirror_stalk_{tag}",
            )
        )
        centre = (side * (hw + shape.mirror_reach_m), y, z)
        parts.append(box_at(centre, (0.075, 0.05, 0.035), DARK, name=f"mirror_{tag}"))
        # The glass is one quad 4 mm off the housing's back, the only way it faces.
        gx, gz = centre[0], z + 0.039
        parts.append(
            polygon_facing(
                [
                    (gx - 0.062, y - 0.04, gz),
                    (gx + 0.062, y - 0.04, gz),
                    (gx + 0.062, y + 0.04, gz),
                    (gx - 0.062, y + 0.04, gz),
                ],
                GLASS,
                (0.0, 0.0, 1.0),
                name=f"mirror_glass_{tag}",
            )
        )
    return parts


def _die_cast_flank(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The rub strip, the door shut lines, the wrap-round lenses, the wing
    repeaters and the filler lid.

    ⚠️ **Each of these was tried once and refused, and none is in the form it
    was refused in.** The rub strip was a bar 2-3 cm proud at the belt that read
    as a stick; this one is 2.8 cm tall at the bumper line, where the die-cast
    has it, and continues the bumper bar down the doors. The shut lines were
    ribs a centimetre proud; these are paint, `shut_line_proud_m` off the panel
    only so they cannot z-fight it.
    """
    parts: list[MeshData] = []
    hw = shape.half_width_m
    opening = opening_radius_m(chassis, shape)
    front_axle, rear_axle = chassis.axle_z_m
    rear_door_z = _rear_door_z_m(chassis, shape)
    door = door_span_m(chassis, shape)
    flank_z0, flank_z1 = _flank_span_m(shape)
    strip_bottom, strip_top = shape.rub_strip_y_m
    red_bottom, tail_top, _, _ = _tail_lenses(shape)[0]
    for tag, side in (("l", -1.0), ("r", 1.0)):
        xa, xb = sorted((side * (hw - 0.005), side * (hw + shape.rub_strip_proud_m)))
        runs = [(front_axle + opening + 0.01, rear_axle - opening - 0.01)]
        if side == KERB_SIDE:
            runs = [(runs[0][0], door[0] - 0.004), (door[1] + 0.004, runs[0][1])]
        for k, (za, zb) in enumerate(runs):
            if zb > za:
                parts.append(
                    box((xa, strip_bottom, za), (xb, strip_top, zb), DARK, name=f"rub_{tag}_{k}")
                )
        # Shut lines: the front door's leading edge on both sides; the split
        # between the doors and the rear door's trailing edge on the offside,
        # where no real doorway is cut.
        lines = [shape.cabin_front_z_m]
        if side != KERB_SIDE:
            lines += [shape.cabin_mid_z_m, rear_door_z]
        # One quad each, not a box: a box this thin is all sliver walls.
        x = side * (hw + shape.shut_line_proud_m)
        y0, y1 = shape.sill_y_m + 0.01, shape.belt_y_m - 0.005
        for k, z in enumerate(lines):
            za, zb = z - shape.shut_line_half_width_m, z + shape.shut_line_half_width_m
            parts.append(
                polygon_facing(
                    [(x, y0, za), (x, y0, zb), (x, y1, zb), (x, y1, za)],
                    DARK,
                    (side, 0.0, 0.0),
                    name=f"shut_{tag}_{k}",
                )
            )
        lens_x = sorted((side * (hw - 0.004), side * (hw + 0.010)))
        hy, hh = shape.headlamp_y_m, shape.headlamp_half_height_m
        parts.append(
            box(
                (lens_x[0], hy - hh, flank_z0),
                (lens_x[1], hy + hh, flank_z0 + 0.08),
                AMBER,
                name=f"indicator_{tag}_side",
            )
        )
        parts.append(
            box(
                (lens_x[0], red_bottom, flank_z1 - 0.10),
                (lens_x[1], tail_top, flank_z1),
                RED,
                name=f"taillamp_{tag}_side",
            )
        )
        repeater_y = (shape.bumper_top_y_m + shape.belt_y_m) / 2.0
        repeater_z = front_axle + 0.28
        parts.append(
            box(
                (lens_x[0], repeater_y - 0.018, repeater_z - 0.035),
                (lens_x[1], repeater_y + 0.018, repeater_z + 0.035),
                AMBER,
                name=f"indicator_{tag}_repeater",
            )
        )
    side = -KERB_SIDE
    xa, xb = sorted((side * (hw - 0.003), side * (hw + 0.005)))
    lid_y, lid_z = shape.belt_y_m - 0.13, rear_axle + 0.24
    parts.append(
        box(
            (xa, lid_y - 0.06, lid_z - 0.065),
            (xb, lid_y + 0.06, lid_z + 0.065),
            RED,
            name="filler_lid",
        )
    )
    return parts


def _wheel(
    radius: float,
    width: float,
    segments: int,
    *,
    rim_fraction: float = 0.58,
    faces: Sequence[float] = (1.0, -1.0),
    hub_slots: int = 0,
    name: str,
) -> MeshData:
    """One wheel, centred on the origin and rolling about X.

    Emitted once and instanced four times in the scene rather than baked in
    four places: the scene already owns where the wheels are, and a wheel that
    has to follow suspension travel has to be its own node anyway.
    """
    if segments < 3:
        raise ValueError(f"'{name}': a wheel needs at least three segments, got {segments}")
    if hub_slots and segments % hub_slots:
        raise ValueError(
            f"'{name}': {hub_slots} hub slots do not divide {segments} segments evenly"
        )

    half = width / 2.0
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    rim = [(float(radius * np.cos(a)), float(radius * np.sin(a))) for a in angles]

    parts: list[MeshData] = []
    for i, (y0, z0) in enumerate(rim):
        y1, z1 = rim[(i + 1) % segments]
        # Wound from +x to -x, not the other way. The mirrored order sends every
        # tread normal into the axle instead of out of it, which backface
        # culling renders as a wheel-shaped hole — and the whole-mesh normal
        # check reads 0% outward rather than something ambiguous.
        parts.append(
            polygon(
                [(half, y0, z0), (-half, y0, z0), (-half, y1, z1), (half, y1, z1)],
                DARK,
                name=f"{name}_tread_{i}",
            )
        )
        # Each face is a dark sidewall ring around a silver rim rather than one
        # silver disc. A disc reads as a flat grey blob at any distance; the
        # ring is what makes the wheel look like a wheel, and the review asked
        # for exactly that.
        wy0, wz0 = y0 * rim_fraction, z0 * rim_fraction
        wy1, wz1 = y1 * rim_fraction, z1 * rim_fraction
        # `faces` picks which sides get a face, by sign of x: a wheel in a
        # walled well (`make_parked`) never shows its inner one.
        for face_x in (half * sign for sign in faces):
            wall = [
                (face_x, y0, z0),
                (face_x, y1, z1),
                (face_x, wy1, wz1),
                (face_x, wy0, wz0),
            ]
            parts.append(polygon_facing(wall, DARK, (face_x, 0.0, 0.0), name=f"{name}_wall_{i}"))
            outward = (face_x, 0.0, 0.0)
            # A slot is a dark band across one segment of the cap, between an
            # inner boss and an outer lip — `hub_slots` of them evenly round it,
            # which is the turbine cap the die-cast wears. 0 is the plain disc.
            slotted = hub_slots > 0 and i % (segments // hub_slots) == 0
            if not slotted:
                hub = [(face_x, 0.0, 0.0), (face_x, wy0, wz0), (face_x, wy1, wz1)]
                parts.append(polygon_facing(hub, SILVER, outward, name=f"{name}_hub_{i}"))
                continue
            inner, outer = 0.38, 0.80
            boss = [(face_x, wy0 * inner, wz0 * inner), (face_x, wy1 * inner, wz1 * inner)]
            lip = [(face_x, wy0 * outer, wz0 * outer), (face_x, wy1 * outer, wz1 * outer)]
            rim_edge = [(face_x, wy0, wz0), (face_x, wy1, wz1)]
            parts.append(
                polygon_facing(
                    [(face_x, 0.0, 0.0), *boss], SILVER, outward, name=f"{name}_boss_{i}"
                )
            )
            parts.append(
                polygon_facing(
                    [boss[0], lip[0], lip[1], boss[1]], DARK, outward, name=f"{name}_slot_{i}"
                )
            )
            parts.append(
                polygon_facing(
                    [lip[0], rim_edge[0], rim_edge[1], lip[1]],
                    SILVER,
                    outward,
                    name=f"{name}_lip_{i}",
                )
            )
    return merge(parts, name=name)


# --------------------------------------------------------------------------
# The taxi
# --------------------------------------------------------------------------


def taxi_parts(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The body's parts, named and unmarked — what `taxi_body` merges, and what
    the roster's taxis repaint by part before they do (`make_parked`, `P3-85`)."""
    front_z, rear_z = shape.front_z_m, shape.rear_z_m
    hw = shape.half_width_m
    parts: list[MeshData] = []

    # Lower body, lofted rather than boxed. The extra rings are the bevel: a
    # tucked sill at the bottom and a drawn-in shoulder at the belt, which is
    # what stops the flank reading as a slab without curving a single face.
    profile = shape.lower_profile
    lower_rings = [
        ring(y, hw, front_z + inset_z, rear_z - inset_z, ring_cut)
        for inset_z, y, ring_cut in profile
    ]
    parts.append(
        loft(
            lower_rings,
            # Red, dark, then two red: the bumper, painted on, with the body's
            # own valance below it. It used to be a box standing 6 cm proud of
            # each end, and at the size the car is actually played at that bar
            # was the widest thing on it. Bodywork keeps the bumper visible and
            # takes it out of the silhouette.
            #
            # ⚠️ The first band is RED, and it was DARK — so the bumper ran to
            # the bottom of the car and there was nothing under it. Every
            # reference photograph shows the opposite: the dark band stops, and
            # red bodywork carries on below it to the bottom edge. That valance
            # is the lowest 27% of what used to be solid black. The ring it
            # starts at is `bumper_bottom_y_m`, which the flank shares.
            # With a bar bottom set, one more ring: the valance runs up to the
            # bar, so the red under the bumper is as tall as the die-cast's.
            [RED, DARK, RED, RED]
            if shape.bumper_bar_bottom_y_m is None
            else [RED, RED, DARK, RED, RED],
            bottom=DARK,
            top=RED,
            # The two long flanks are `_flank`'s, because a loft band cannot
            # carry the wheel opening cut through it.
            skip_edges=flank_edges(len(lower_rings[0])),
            name="lower",
        )
    )

    # Greenhouse: belt to roof through a glass band and a silver cant rail, so
    # the roof colour comes down over the pillars the way the real paint does
    # rather than sitting on top like a lid.
    #
    # The three rings and their ordering guard are `greenhouse_profile`'s. They
    # used to be written out here, with the top of the glass placed at a bare
    # `* 0.8` of the roof taper — which is how the car ended up with a backlight
    # raked 18.6° that nobody had chosen and nobody could change on its own.
    parts.extend(_greenhouse(chassis, shape))

    # Roof sign, raked rather than a plain cuboid: narrower and shorter at the
    # top, which is the profile the real fitting has and what stops it reading
    # as a white brick. Blank — see `plate_half_width_m` for why no lettering survives.
    #
    # ⚠️ **The whole box is one switched lens, cap included, and the `SILVER` top
    # is not an oversight.** `LAMP_PARTS` marks by part, so the cap comes with it
    # — which is right twice over: a lit sign is a translucent box rather than a
    # panel with a lid, and the shader normalises a lens's hue before it burns
    # it, so a near-neutral cap and the cream flanks land within a shade of each
    # other lit. Unlit, the cap trades `MARKER_TRIM` for `MARKER_LAMP`, which is
    # a roughness and a reflection strength and no colour at all.
    sign_z = shape.sign_z_m
    sign_base_y = shape.roof_y_m + shape.sign_plinth_m
    if shape.sign_plinth_m > 0.0:
        parts.append(
            box(
                (-shape.sign_half_width_m + 0.03, shape.roof_y_m - 0.01, sign_z - 0.06),
                (shape.sign_half_width_m - 0.03, sign_base_y, sign_z + 0.06),
                DARK,
                # ⚠️ Not `sign_…`: `LAMP_PARTS` marks every part starting `sign`
                # as a lens, and this plinth is not one.
                name="roof_plinth",
            )
        )
    parts.append(
        loft(
            [
                ring(
                    sign_base_y,
                    shape.sign_half_width_m,
                    sign_z - shape.sign_half_length_m,
                    sign_z + shape.sign_half_length_m,
                ),
                # Raked across its width only, never its depth, so the fore and
                # aft faces stay vertical planes at constant z. Nothing is stuck
                # to them any more, but the silhouette a raked box gives from
                # the side is the whole reason the rake is here.
                ring(
                    sign_base_y + shape.sign_height_m,
                    shape.sign_half_width_m * 0.86,
                    sign_z - shape.sign_half_length_m,
                    sign_z + shape.sign_half_length_m,
                ),
            ],
            [LAMP],
            bottom=DARK,
            top=SILVER,
            name="sign",
        )
    )

    parts.extend(_front_end(shape))
    parts.extend(_rear_end(shape))
    parts.extend(_bumpers(chassis, shape))
    # Centred, so it is outside the per-side loop below — the only lamp on the
    # car that is not one of a pair.
    parts.append(_high_brake_lamp(shape))
    parts.extend(_mirrors(shape))

    # The two flanks, each with its wheel openings cut through.
    # The flank may not run past the point where the chamfer takes over, or it
    # stands proud of it as a flat fin and cancels the rounding — 0.24 m of it
    # at each lower corner, before this was clamped.
    flank_z0, flank_z1 = _flank_span_m(shape)
    for side_tag, side in (("l", -1.0), ("r", 1.0)):
        parts.extend(
            _flank(
                chassis,
                shape,
                side=side,
                ends=(flank_z0, flank_z1),
                name=f"flank_{side_tag}",
                door=door_span_m(chassis, shape) if side == KERB_SIDE else None,
            )
        )

    parts.extend(_corner_fill(shape, profile, (flank_z0, flank_z1)))
    parts.extend(_flank_detail(chassis, shape))
    parts.extend(_die_cast_flank(chassis, shape))
    parts.extend(_doorway(chassis, shape))
    _check_wiring(parts)
    return parts


# The lettering's glyphs, as stroke centrelines `(x0, y0, x1, y1)` in a cell one
# unit tall, beside the cell's width. A stroke is one quad, so a glyph costs two
# triangles a stroke and no texture; the Latin ones are drawn on a 0.6 cell.
_W = 0.6
GLYPHS: dict[str, tuple[float, tuple[tuple[float, float, float, float], ...]]] = {
    "T": (_W, ((0.0, 1.0, _W, 1.0), (_W / 2, 0.0, _W / 2, 1.0))),
    "A": (_W, ((0.0, 0.0, _W / 2, 1.0), (_W / 2, 1.0, _W, 0.0), (0.12, 0.35, 0.48, 0.35))),
    "X": (_W, ((0.0, 0.0, _W, 1.0), (0.0, 1.0, _W, 0.0))),
    "I": (0.0, ((0.0, 0.0, 0.0, 1.0),)),
    "2": (
        _W,
        (
            (0.0, 1.0, _W, 1.0),
            (_W, 0.5, _W, 1.0),
            (0.0, 0.5, _W, 0.5),
            (0.0, 0.0, 0.0, 0.5),
            (0.0, 0.0, _W, 0.0),
        ),
    ),
    "5": (
        _W,
        (
            (0.0, 1.0, _W, 1.0),
            (0.0, 0.5, 0.0, 1.0),
            (0.0, 0.5, _W, 0.5),
            (_W, 0.0, _W, 0.5),
            (0.0, 0.0, _W, 0.0),
        ),
    ),
    "8": (
        _W,
        (
            (0.0, 0.0, 0.0, 1.0),
            (_W, 0.0, _W, 1.0),
            (0.0, 1.0, _W, 1.0),
            (0.0, 0.5, _W, 0.5),
            (0.0, 0.0, _W, 0.0),
        ),
    ),
    # 白 with its tick, then 勺: the sweep, the hooked frame and the dot.
    "的": (
        1.0,
        (
            (0.0, 0.0, 0.0, 0.78),
            (0.42, 0.0, 0.42, 0.78),
            (0.0, 0.78, 0.42, 0.78),
            (0.0, 0.39, 0.42, 0.39),
            (0.0, 0.0, 0.42, 0.0),
            (0.26, 1.0, 0.16, 0.78),
            (0.7, 1.0, 0.58, 0.72),
            (0.58, 0.72, 1.0, 0.72),
            (1.0, 0.0, 1.0, 0.72),
            (0.82, 0.0, 1.0, 0.0),
            (0.68, 0.48, 0.8, 0.28),
        ),
    ),
    # The long bar over the short one; the other way up it is 土.
    "士": (1.0, ((0.5, 0.0, 0.5, 1.0), (0.0, 0.6, 1.0, 0.6), (0.18, 0.0, 0.82, 0.0))),
}


def _stroke(a: np.ndarray, b: np.ndarray, width: float) -> list[np.ndarray]:
    """The four corners of one stroke from `a` to `b` in the text's plane.

    An upright or level stroke is squared off half a width past each end, so
    two meeting at a corner fill it. A slanted one is cut level instead, on the
    lines the upright ones stop at, so an `A` stands on a flat foot.
    """
    along = (b - a) / np.linalg.norm(b - a)
    half = width / 2.0
    if abs(along[0]) < 1e-9 or abs(along[1]) < 1e-9:
        across = np.array([-along[1], along[0]]) * half
        a, b = a - along * half, b + along * half
        return [a - across, b - across, b + across, a + across]
    reach = half / abs(along[1])
    a, b = a - along * reach, b + along * reach
    level = np.array([reach, 0.0])
    return [a - level, b - level, b + level, a + level]


def _text(
    shape: Proportions,
    text: str,
    *,
    centre: Sequence[float],
    right: Sequence[float],
    height_m: float,
    colour: Colour,
    name: str,
) -> list[MeshData]:
    """`text` as flat strokes on an upright face, centred on `centre` and read
    along `right`; it faces the way a reader of it would stand."""
    stroke = shape.glyph_stroke_m
    scale = height_m - stroke
    gap = shape.glyph_gap * height_m
    pen = 0.0
    placed: list[tuple[np.ndarray, np.ndarray]] = []
    for char in text:
        if char == " ":
            pen += shape.glyph_space * height_m - gap
            continue
        if char not in GLYPHS:
            raise ValueError(f"'{name}': no glyph for {char!r} in {text!r} — add it to GLYPHS")
        width, strokes = GLYPHS[char]
        origin = np.array([pen + stroke / 2.0, stroke / 2.0])
        for x0, y0, x1, y1 in strokes:
            placed.append(
                (origin + np.array([x0, y0]) * scale, origin + np.array([x1, y1]) * scale)
            )
        pen += width * scale + stroke + gap
    span = np.array([pen - gap, height_m])
    across = np.asarray(right, dtype=np.float64)
    up = np.array([0.0, 1.0, 0.0])
    outward = np.cross(across, up)
    middle = np.asarray(centre, dtype=np.float64) + outward * shape.glyph_proud_m
    return [
        polygon_facing(
            [
                middle + across * (x - span[0] / 2.0) + up * (y - span[1] / 2.0)
                for x, y in _stroke(a, b, stroke)
            ],
            colour,
            outward,
            name=f"{name}_{k}",
        )
        for k, (a, b) in enumerate(placed)
    ]


def _boot_seam(shape: Proportions) -> list[MeshData]:
    """The boot lid's seam: across the deck behind the backlight, back down
    each side to the tail, and over the shoulder to the top of the lamps."""
    half, proud = shape.shut_line_half_width_m, shape.shut_line_proud_m
    x = shape.boot_seam_x_m
    deck_y = shape.belt_y_m
    shoulder_y = shape.tail_lamp_y_m[1] + 0.005
    z0 = shape.cabin_rear_z_m + shape.boot_seam_setback_m
    z1 = shape.rear_z_m - shape.face_inset_m(deck_y)
    z2 = shape.rear_z_m - shape.face_inset_m(shoulder_y)
    y = deck_y + proud
    up = (0.0, 1.0, 0.0)
    parts = [
        polygon_facing(
            [
                (-x - half, y, z0 - half),
                (x + half, y, z0 - half),
                (x + half, y, z0 + half),
                (-x - half, y, z0 + half),
            ],
            DARK,
            up,
            name="boot_seam_across",
        )
    ]
    # The shoulder is one plane from the deck's edge down to the lamps' tops.
    slope = np.array([0.0, shoulder_y - deck_y, z2 - z1])
    out = np.array([0.0, slope[2], -slope[1]])
    out *= proud / np.linalg.norm(out)
    for tag, side in (("l", -1.0), ("r", 1.0)):
        xa, xb = side * x - half, side * x + half
        parts.append(
            polygon_facing(
                [(xa, y, z0 + half), (xb, y, z0 + half), (xb, y, z1), (xa, y, z1)],
                DARK,
                up,
                name=f"boot_seam_{tag}",
            )
        )
        parts.append(
            polygon_facing(
                [
                    (xa, deck_y + out[1], z1 + out[2]),
                    (xb, deck_y + out[1], z1 + out[2]),
                    (xb, shoulder_y + out[1], z2 + out[2]),
                    (xa, shoulder_y + out[1], z2 + out[2]),
                ],
                DARK,
                out,
                name=f"boot_seam_{tag}_shoulder",
            )
        )
    return parts


def player_detail(parts: Sequence[MeshData], shape: Proportions) -> list[MeshData]:
    """What only the player's car wears (`Q202`): the plates' characters, the
    roof sign's lettering and the boot lid's seam, each placed off the part it
    is drawn on.

    ⚠️ Not in `taxi_parts`, which the roster's taxis are built from
    (`make_parked`): every one of them would carry this car's mark.
    """
    named = {part.name: part for part in parts}
    detail: list[MeshData] = _boot_seam(shape)
    for end, toward in (("front", -1.0), ("rear", 1.0)):
        # ⚠️ `roof_text`, not `sign_…`: `LAMP_PARTS` would mark the strokes as
        # the lit lens.
        for text, host, height_m, colour, name in (
            (
                shape.plate_text,
                f"plate_{end}",
                shape.plate_glyph_height_m,
                DARK,
                f"plate_{end}_text",
            ),
            (shape.sign_text, "sign", shape.sign_glyph_height_m, RED, f"roof_text_{end}"),
        ):
            low, high = named[host].aabb()
            detail += _text(
                shape,
                text,
                centre=(
                    (low[0] + high[0]) / 2.0,
                    (low[1] + high[1]) / 2.0,
                    high[2] if toward > 0.0 else low[2],
                ),
                right=(toward, 0.0, 0.0),
                height_m=height_m,
                colour=colour,
                name=name,
            )
    return detail


def taxi_body(chassis: Chassis, shape: Proportions) -> MeshData:
    """The body as one mesh, and so one draw call and one material."""
    parts = taxi_parts(chassis, shape)
    parts = [*parts, *player_detail(parts, shape)]
    body = merge([_marked(part) for part in parts], name="taxi_body")
    # `merge` deliberately does not carry `material` — many meshes in, one out,
    # and inheriting whichever was first would be a coin toss. The caller names
    # the result, exactly as `buildings._write_tile` does for a tile.
    return replace(body, material=BODY_MATERIAL)


def _check_wiring(parts: Sequence[MeshData]) -> None:
    """Fail if `LAMP_CIRCUITS` names a part that will not carry its circuit.

    ⚠️ **The failure this catches is silent everywhere else.** A lens whose name
    no longer matches its key ships `CIRCUIT_NONE`, which is a perfectly valid
    value meaning "never lights" — the glTF is well-formed, the import is clean,
    the car renders, and the only symptom is a brake lamp that stays dark in a
    frame nobody is grading. Names are the wiring here, so a rename is a
    rewiring, and it has to be loud.

    Both directions, because there are two ways to lose a lamp and they look
    identical from the outside: a key naming no part at all, and a key naming a
    part that is not a lens. The shader reads `UV.x` only inside its
    `MARKER_LAMP` branch, so a circuit stamped on bodywork is never switched.

    Run over the parts rather than asserted in a test because the person who
    renames a part is the person running this, and `pytest` is a separate step
    that a regenerate does not require.
    """
    named = {part.name for part in parts}
    unwired = sorted(LAMP_CIRCUITS.keys() - named)
    if unwired:
        raise ValueError(
            f"LAMP_CIRCUITS names parts the body does not build: {unwired}. "
            "A lamp was renamed and is now wired to nothing."
        )
    unlit = sorted(name for name in LAMP_CIRCUITS if not name.startswith(LAMP_PARTS))
    if unlit:
        raise ValueError(
            f"LAMP_CIRCUITS wires parts that are not lenses: {unlit}. "
            f"The shader only switches {MARKER_LAMP} surfaces, so these would ship dark."
        )


def _marked(part: MeshData) -> MeshData:
    """Stamp a part's vertices with the shader payload its shading needs.

    `UV.y` carries the surface marker and `UV.x` the switched circuit — which of
    the car's lamps, if any, turns this surface on. A tile spends `UV.x` on
    height above base; nothing on a 4 m car needs that.

    Two rules for the marker, and which one applies is decided by whether the
    swatch is ambiguous. `GLASS` and `SILVER` name exactly one material each, so
    a colour lookup is exact and splits the greenhouse's lofted band correctly.
    Every other lens shares its colour with something matte, so `LAMP_PARTS`
    marks by name and overrides.

    The name rule is not tidiness. **The tail cluster's bottom lens is `RED` on
    `RED` bodywork**, which is exactly why `ART_DESIGN.md` records the cluster
    reading as "amber-over-white with a bump where the red should be" — no
    colour rule can see it. Marking it by name lets the shader separate it by
    *shading*, which leaves the authored colours alone: the bezel behind the
    cluster was removed on request with the trade understood, and making the
    lens cream is the earlier bug and a white tail lamp besides.

    ⚠️ **The circuit is looked up on the whole name, where the marker matches a
    prefix, and the difference is load-bearing.** `taillamp_` is one prefix and
    three circuits — indicator, reverse, brake — stacked on one lamp.
    """
    if part.colours is None:
        raise ValueError(f"part '{part.name}': cannot mark a part with no vertex colours")

    markers = np.full(len(part.colours), MARKER_PAINT, dtype=np.float32)
    rgb = part.colours[:, :3]
    for colour, marker in COLOUR_MARKERS.items():
        markers[np.all(rgb == np.array(colour, dtype=np.uint8), axis=1)] = marker
    if part.name.startswith(LAMP_PARTS):
        markers[:] = MARKER_LAMP

    uvs = np.zeros((len(part.colours), 2), dtype=np.float32)
    uvs[:, 0] = LAMP_CIRCUITS.get(part.name, CIRCUIT_NONE)
    if part.name.startswith(WHEEL_PARTS):
        uvs[:, 0] = WHEEL
    uvs[:, 1] = markers
    return replace(part, uvs=uvs)


# The pressed-panel relief (`vehicle_body.gdshader`'s `relief` group): a pitch
# per face, in `COLOR_0.a` as `255 - code`, so 255 — the byte every vertex has
# always carried, and any DCC export's — is a flat panel. Codes 1 to
# `RELIEF_COURSES` are a joint at every multiple of `code * RELIEF_UNIT_M`
# metres ALONG the body (z); the codes above it are a crease at every multiple
# UP it (y). ⚠️ A code, not opacity, as a tile's is (`Q195`) — and the engine
# never reads it from there: the import door moves it into `UV.y`'s fraction,
# because the web renderer hands a `MultiMesh` with custom data and no colours
# a vertex alpha of 0.
RELIEF_UNIT_M = 0.025
RELIEF_COURSES = 127
# How square to the axis a face must lie to carry a relief along it.
_RELIEF_ACROSS = 0.5


def embossed(
    part: MeshData,
    *,
    joints_m: float | None = None,
    crease_y_m: float | None = None,
    colours: Sequence[Colour] | None = None,
) -> MeshData:
    """`part` with a relief stamped on its panels: joints along the body on
    every face that runs along it (a flank, a roof), or a crease up each flank.

    Only vertices wearing one of `colours`, where given: a loft's glass band
    and a dark fixture stay flat. The body is flat-shaded, so a face's vertices
    are its own and its normal says which way it lies.
    """
    if (joints_m is None) == (crease_y_m is None):
        raise ValueError(f"'{part.name}': a relief is joints or a crease, one of them")
    if part.colours is None:
        raise ValueError(f"part '{part.name}': a relief is stamped in the vertex colours")
    normals = np.abs(part.normals)
    if joints_m is not None:
        pitch, base = joints_m, 0
        hit = normals[:, 2] < _RELIEF_ACROSS
    else:
        assert crease_y_m is not None
        pitch, base = crease_y_m, RELIEF_COURSES
        hit = (normals[:, 1] < _RELIEF_ACROSS) & (normals[:, 0] > _RELIEF_ACROSS)
    code = round(pitch / RELIEF_UNIT_M)
    if not 1 <= code <= RELIEF_COURSES:
        raise ValueError(
            f"'{part.name}': a relief's pitch is {RELIEF_UNIT_M} to "
            f"{RELIEF_COURSES * RELIEF_UNIT_M} m, not {pitch}"
        )
    if colours is not None:
        wearing = np.zeros(len(part.colours), dtype=bool)
        for colour in colours:
            wearing |= np.all(part.colours[:, :3] == np.array(colour, dtype=np.uint8), axis=1)
        hit &= wearing
    if not hit.any():
        raise ValueError(f"'{part.name}': the relief lands on no face")
    stamped = part.colours.copy()
    stamped[hit, 3] = 255 - (base + code)
    return replace(part, colours=stamped)


# The payload as a MATERIAL NAME — the vehicle door (`P5-23`, `Q124`). The
# written `.glb` carries one primitive per entry here and no UVs at all;
# `game/tools/generated_scene_import.gd` stamps `(circuit, marker)` back into
# `UV` from the name and merges the primitives into the one `vehicle_body`
# surface the shader reads. An artist names material slots in Blender from
# this same table, so the shipped taxi and a hand-made car go through one rule.
# ⚠️ Mirrors `VEHICLE` in that script, and `test_make_vehicle.py` binds the two.
MATERIAL_OF_PAYLOAD: dict[tuple[float, float], str] = {
    (CIRCUIT_NONE, MARKER_PAINT): "vehicle_paint",
    (CIRCUIT_NONE, MARKER_GLASS): "vehicle_glass",
    (CIRCUIT_NONE, MARKER_TRIM): "vehicle_trim",
    (CIRCUIT_NONE, MARKER_LAMP): "vehicle_lamp",
    (CIRCUIT_NONE, MARKER_LIVERY): "vehicle_livery",
    (CIRCUIT_NONE, MARKER_CABIN): "vehicle_cabin",
    (CIRCUIT_NONE, MARKER_CABIN_DIM): "vehicle_cabin_dim",
    (CIRCUIT_BRAKE, MARKER_LAMP): "vehicle_lamp_brake",
    (CIRCUIT_REVERSE, MARKER_LAMP): "vehicle_lamp_reverse",
    (CIRCUIT_INDICATOR_L, MARKER_LAMP): "vehicle_lamp_indicator_left",
    (CIRCUIT_INDICATOR_R, MARKER_LAMP): "vehicle_lamp_indicator_right",
    (CIRCUIT_SIDELAMP, MARKER_LAMP): "vehicle_lamp_sidelamp",
    (CIRCUIT_HEADLAMP, MARKER_LAMP): "vehicle_lamp_headlamp",
    (CIRCUIT_ROOFSIGN, MARKER_LAMP): "vehicle_lamp_roofsign",
    (WHEEL, MARKER_PAINT): "vehicle_wheel",
    (WHEEL, MARKER_TRIM): "vehicle_wheel_trim",
}


def material_parts(body: MeshData) -> MeshGroup:
    """Split a stamped body into one primitive per material name.

    The payload leaves the vertices and becomes the primitive's material, which
    is the form a DCC export takes and the form the import hook reads. Exact by
    construction on this body: it is flat-shaded, so no vertex is shared between
    faces and every triangle's three vertices carry one payload — a triangle
    that does not is refused rather than assigned.
    """
    if body.uvs is None:
        raise ValueError(f"'{body.name}' carries no payload to split by")
    payloads = body.uvs[body.triangles]
    mixed = np.any(payloads != payloads[:, :1, :], axis=(1, 2))
    if np.any(mixed):
        raise ValueError(
            f"'{body.name}': {int(mixed.sum())} triangle(s) carry more than one payload"
        )
    # One pass for the distinct payloads and each triangle's label; the parts
    # are then written in order of first appearance, so the file's primitive
    # order follows the build order rather than the sort.
    keys, first, labels = np.unique(
        payloads[:, 0, :], axis=0, return_index=True, return_inverse=True
    )
    parts: list[MeshData] = []
    for index in np.argsort(first):
        key = (float(keys[index, 0]), float(keys[index, 1]))
        material = MATERIAL_OF_PAYLOAD.get(key)
        if material is None:
            raise ValueError(f"'{body.name}': payload {key} has no material name")
        part = select_triangles(body, labels.reshape(-1) == index)
        assert part is not None  # every distinct key has at least one triangle
        parts.append(replace(part, uvs=None, material=material))
    return MeshGroup(body.name, tuple(parts))


def _badge(shape: Proportions, *, rear: bool) -> MeshData:
    """The 4 SEATS badge — a green half-disc standing on its flat edge.

    Geometry, where it used to be a drawing. The badge was a dome with 「TAXI /
    4 / SEATS」 lettered across it on the decal sheet; the words are gone, and
    what is left is a shape no texture is needed to say. Faceted at
    `badge_segments`, because a smooth-shaded curve on a flat-shaded car is the
    one thing that would look imported from a different game.

    A prism rather than a flat cut-out for the same reason the plate is a box:
    the bumper band it sits on slopes, and only a solid with depth can be proud
    of that panel at the top of the badge and buried at the bottom. `loft`
    builds it, extruding along Z — see `axis` there for why that is not a
    second implementation.
    """
    # On the bumper bar's face, at the car's right at the front and its left at
    # the rear — where the die-cast carries the two.
    x = -shape.badge_x_m if rear else shape.badge_x_m
    y0, radius = shape.badge_y_m, shape.badge_radius_m
    angles = np.linspace(np.pi, 0.0, shape.badge_segments + 1)
    outline = [(x + radius * float(np.cos(a)), y0 + radius * float(np.sin(a))) for a in angles]
    # Sorted, so `rings[0]` is always the end `loft` caps facing -Z. The nose
    # seats its face at the *lower* z and the tail at the higher one, and
    # passing them in call order would turn one of the two badges inside out.
    return loft(
        [[(px, py, z) for px, py in outline] for z in _bar_seat_z(shape, rear=rear)],
        [BADGE_GREEN],
        bottom=BADGE_GREEN,
        top=BADGE_GREEN,
        axis=2,
        name="badge_rear" if rear else "badge_front",
    )


def _flank(
    chassis: Chassis,
    shape: Proportions,
    *,
    side: float,
    ends: tuple[float, float],
    name: str,
    door: tuple[float, float] | None = None,
) -> list[MeshData]:
    """One side of the lower body, with an arch cut out over each wheel.

    `door`, where given, is the (front, rear) z of a doorway cut through the
    stretch between the arches — the passenger door's, which is a part of its
    own (`taxi_door`) and fills the hole when shut. See `_doorway`.

    ⚠️ This replaced a body narrower than its own track with a lip perched on
    top. That arrangement put the tyres and their arches *outside* the flank,
    which reads as separate standing fenders — a pre-war car, not the 1990s
    saloon this is meant to be. A Crown Comfort's flank is flush and the wheel
    sits in a hole in it, so the flank has to be built around the hole.

    Everything above the arc is bodywork; everything below is the opening. The
    rim then turns inward to an inner wall, so an eye at the kerb sees a dark
    wheel well rather than straight through the car.

    The flank is red from the rocker to the belt line and dark below it — see
    `panels` for what that band is and, just as importantly, what it is not.
    `_flank_detail` keeps the running list of what else does *not* go here.
    """
    x_out = side * shape.half_width_m
    x_in = side * (shape.half_width_m - shape.well_depth_m)
    opening_r = opening_radius_m(chassis, shape)
    hub_y = chassis.hub_y_m
    wheels_z = chassis.axle_z_m
    front_z, rear_z = ends

    def arc_y(z: float, wheel_z: float) -> float:
        """Top of the opening at this z — the circle over the wheel."""
        offset = abs(z - wheel_z)
        if offset >= opening_r:
            return shape.sill_y_m
        # Clamped, not just guarded: the circle dips below the sill for the
        # last 2.5 cm of the opening, which no column samples at seven
        # segments but would hang bodywork under the floor from 37 up.
        return max(shape.sill_y_m, hub_y + float(np.sqrt(opening_r**2 - offset**2)))

    def panels(z0: float, z1: float, y0: float, y1: float, *, tag: str) -> list[MeshData]:
        """One stretch of flank, from the arc (or the sill) up to the belt line.

        The two z and the two y are positional and interchangeable by mistake —
        transposing the pairs compiles and builds a silently wrong quad — so
        `tag` is keyword-only to keep the four coordinates adjacent and ordered.

        Two bands, split at `rocker_top_y_m`: dark below, red above. ⚠️ **This
        is the third dark strip tried down this flank and the first two were
        both rejected**, so the form matters more than the fact of it. It is
        *paint*, so it adds nothing to the silhouette — the first attempt was a
        box standing 2-3 cm proud, and it read as a stick. And it is at the
        **sill**, 10% of a 0.58 m flank — the second attempt continued the
        bumper band down from `bumper_top_y_m`, which is 38% of it, and read as
        a stripe painted on a toy. The line it starts at is the one the nose and
        tail already break at, so the two meet at the corner chamfers with no
        jog; what differs is only which side of it is dark.

        ⚠️ **The stretch is cut where the arc crosses the rocker line, and
        clamping to the line instead is wrong in a way that preserves area.**
        Clamped, the dark band's outer corner is dragged up to the line while
        its inner corner stays on the arc, which fills a sliver of the wheel
        opening and leaves an identical sliver of bodywork uncovered — two
        triangles on the same base, so the flank measures the same size and the
        silhouette is quietly a different shape. Cutting at the crossing makes
        the dark band sit exactly between the arc and the line, everywhere.
        """
        rocker = shape.rocker_top_y_m
        # ⚠️ Snapped to the line before the sign test below, because that test
        # has no tolerance and `rocker_top_y_m` is a dial. Land it within a
        # rounding error of an arch sample and the straddle reads as genuine,
        # the cut lands at `across ~ 0`, and the stretch either side is a sliver
        # — measured down to **1.4e-30 m²**, and nothing catches it: `polygon`
        # refuses only an *exactly* zero cross product, so a 1e-30 normal
        # normalises to unit length and passes every winding and degeneracy
        # check the suite has.
        y0 = rocker if abs(y0 - rocker) < 1e-9 else y0
        y1 = rocker if abs(y1 - rocker) < 1e-9 else y1

        def band(
            za: float, zb: float, ya: float, yb: float, *, top: float, colour: Colour, suffix: str
        ) -> MeshData | None:
            """One quad of flank, floor `ya`->`yb` to a flat ceiling at `top`.

            Keyword-only past the coordinates for the reason `panels` is: four
            interchangeable floats in a row transpose silently into a valid,
            wrong quad, and a bare fifth one immediately after them is the same
            hazard again.
            """
            ring = [
                (x_out, ya, za),
                (x_out, top, za),
                (x_out, top, zb),
                (x_out, yb, zb),
            ]
            # Where the arc meets the band's own ceiling an edge collapses, and a
            # quad with two coincident corners has no normal — `polygon` says so
            # rather than emitting one, so the duplicates go before it sees them.
            # Below three corners there is no face left to draw at all.
            ring = [corner for i, corner in enumerate(ring) if corner != ring[i - 1]]
            if len(ring) < 3:
                return None
            return polygon_facing(ring, colour, (side, 0.0, 0.0), name=f"{name}_{tag}{suffix}")

        stretches = [(z0, z1, y0, y1)]
        if (y0 - rocker) * (y1 - rocker) < 0.0:
            across = (rocker - y0) / (y1 - y0)
            stretches = [
                (z0, z0 + across * (z1 - z0), y0, rocker),
                (z0 + across * (z1 - z0), z1, rocker, y1),
            ]

        faces: list[MeshData] = []
        for i, (za, zb, ya, yb) in enumerate(stretches):
            suffix = f"_{i}" if len(stretches) > 1 else ""
            # Each stretch now lies wholly on one side of the line, so the dark
            # band is present or absent rather than clipped.
            wanted = [(max(ya, rocker), max(yb, rocker), shape.belt_y_m, RED, suffix)]
            if min(ya, yb) < rocker:
                wanted.insert(0, (ya, yb, rocker, DARK, f"_rocker{suffix}"))
            for floor_a, floor_b, ceiling, colour, label in wanted:
                face = band(za, zb, floor_a, floor_b, top=ceiling, colour=colour, suffix=label)
                if face is not None:
                    faces.append(face)
        return faces

    parts: list[MeshData] = []
    # Solid stretches: nose to front arch, between the arches, rear arch to tail.
    spans: tuple[tuple[float, float], ...] = (
        (front_z, wheels_z[0] - opening_r),
        (wheels_z[0] + opening_r, wheels_z[1] - opening_r),
        (wheels_z[1] + opening_r, rear_z),
    )
    # ⚠️ Refused rather than clamped: a nose or tail too short for its wheel
    # opening puts the opening's edge inside the corner chamfer, and the first
    # stretch runs backwards — a sliver of panel standing down through the
    # opening to the sill. Clamping it away leaves the arch's first column
    # standing proud of the chamfer as a fin instead.
    for end, (z0, z1) in (("nose", spans[0]), ("tail", spans[-1])):
        if z1 < z0 - 1e-9:
            raise ValueError(
                f"the {end} is {abs(z1 - z0) * 1000:.1f} mm too short for its wheel "
                "opening and corner chamfer"
            )
    if door is not None:
        # Split round the doorway rather than drawn under it: a panel left
        # behind the leaf would be coplanar with the shut door and fight it,
        # and would stand in the opening once the door swings.
        between = spans[1]
        if not between[0] < door[0] < door[1] <= between[1]:
            raise ValueError(
                f"the door {door[0]:+.3f}..{door[1]:+.3f} does not fit between the wheel "
                f"openings at {between[0]:+.3f}..{between[1]:+.3f}"
            )
        spans = (spans[0], (between[0], door[0]), (door[1], between[1]), spans[2])
    # A stretch of no length is not drawn — the nose's, where the opening
    # starts exactly at the chamfer, is one by design (`body_offset_z_m`).
    spans = tuple((z0, z1) for z0, z1 in spans if z1 - z0 > 1e-9)
    for i, (z0, z1) in enumerate(spans):
        parts.extend(panels(z0, z1, shape.sill_y_m, shape.sill_y_m, tag=f"span_{i}"))

    for w, wheel_z in enumerate(wheels_z):
        columns = np.linspace(wheel_z - opening_r, wheel_z + opening_r, shape.arch_segments + 1)
        for c in range(shape.arch_segments):
            z0, z1 = float(columns[c]), float(columns[c + 1])
            y0, y1 = arc_y(z0, wheel_z), arc_y(z1, wheel_z)
            # Bodywork above the arc.
            parts.extend(panels(z0, z1, y0, y1, tag=f"arch_{w}_{c}"))
            # The rim, turning inward into the well.
            parts.append(
                polygon_facing(
                    [(x_out, y0, z0), (x_out, y1, z1), (x_in, y1, z1), (x_in, y0, z0)],
                    DARK,
                    (0.0, float(np.sin((c + 0.5) / shape.arch_segments * np.pi)), 0.0),
                    name=f"{name}_rim_{w}_{c}",
                )
            )
        # Inner wall, so the well has a back to it.
        parts.append(
            polygon_facing(
                [
                    (x_in, shape.sill_y_m, wheel_z - opening_r),
                    (x_in, hub_y + opening_r, wheel_z - opening_r),
                    (x_in, hub_y + opening_r, wheel_z + opening_r),
                    (x_in, shape.sill_y_m, wheel_z + opening_r),
                ],
                DARK,
                (side, 0.0, 0.0),
                name=f"{name}_well_{w}",
            )
        )
    return parts


def _rear_door_z_m(chassis: Chassis, shape: Proportions) -> float:
    """Trailing edge of the rear door — the cabin's back, or the arch before it.

    ⚠️ **Refused rather than clamped when it lands ahead of the front door.** A
    wide enough opening, or a cabin pushed far enough back, drags the arch ahead
    of `cabin_mid_z_m` and puts the "rear" handle on the *front* door — measured
    at `well_clearance_m = 0.65`, the two boxes overlap by 135 mm and z-fight.
    Reachable rather than theoretical: `cabin_rear_z_m` moved 1.00 -> 1.25 to buy
    the backlight its rake, and rake is paid for out of cabin length, so it will
    move again. Clamping was tried and is worse — pushing the edge back far
    enough to separate the boxes carries the rear handle *onto the arch*, which
    trades a defect for a different one and reports neither. This is the same
    answer `greenhouse_profile` gives: a `Proportions` that cannot be built
    refuses, rather than building something quietly wrong.

    A function rather than a line inside `_flank_detail` because the test that
    checks handle placement was re-deriving this expression verbatim, which made
    it assert the formula against itself.
    """
    behind_the_arch = chassis.axle_z_m[1] - opening_radius_m(chassis, shape)
    rear_door_z = min(shape.cabin_rear_z_m, behind_the_arch)
    if rear_door_z - shape.cabin_mid_z_m <= 2.0 * shape.handle_half_length_m:
        raise ValueError(
            f"the rear door ends at {rear_door_z:+.3f}, which leaves no room for a handle "
            f"behind the front door's at {shape.cabin_mid_z_m:+.3f} — the wheel opening "
            f"({opening_radius_m(chassis, shape):.3f} m) has reached the middle of the cabin"
        )
    return rear_door_z


def _flank_detail(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Door handles, and the running list of what the flank does *not* carry.

    They are proud of the surface rather than cut into it. Flat shading reads a
    raised edge and a recessed one identically, and a raised handle costs one box
    where a recess costs a re-tiled flank.

    ⚠️ Placed from the doors' **trailing edges**, which is why this needs the
    chassis. It used to be `cabin_mid_z_m` +/- a flat 0.42, and that survived
    only as long as the cabin did not change length: lengthening it to reach the
    rear axle carried the rear handle 130 mm out over the wheel opening, where a
    handle floating above a tyre is not a handle. The front door's trailing edge
    is the cabin's middle; the rear door's is its back — or the arch, whichever
    comes first, because the arch is where a real rear door stops.
    """
    parts: list[MeshData] = []
    rear_door_z = _rear_door_z_m(chassis, shape)

    for tag, side in (("l", -1.0), ("r", 1.0)):
        # ⚠️ No modelled A/B/C pillars. They were straight boxes against a
        # greenhouse that tapers inward as it rises, so each one stood 0.14 m
        # proud of the glass at the roofline and read as a black stick growing
        # out of the roof. A box cannot sit flush on a tapering face at more
        # than one height, so this is structural rather than a number to tune:
        # the silver-over-glass reading comes from `loft`'s cant rail instead,
        # and painting the pillars is not something this model does at all.
        #
        # ⚠️ No rub strip. It was a dark bar running most of the flank's length
        # and standing 2-3 cm proud of it, put there because a review called the
        # flank flat — and at any distance the car is actually played at it read
        # as a black stripe painted down the side of a toy, not as trim.
        #
        # ⚠️ The sill skirt came back, on the user's call, and it is **not** that
        # bar. It is paint at the sill rather than a box at the belt, and it is
        # `panels`' business, not this function's — see the ⚠️ there for the two
        # forms that failed and why this one is neither. It is still on trial:
        # 60 mm at review distance is inside the band this file keeps calling
        # sub-pixel, and the argument for it — that a long high-contrast line
        # survives where an isolated small shape does not — is an argument and
        # not a measurement. `rocker_top_y_m = sill_y_m` switches it off.
        #
        # ⚠️ No modelled door shut lines. They were 1 cm wide, 52 cm tall and
        # stood 1 cm PROUD of the flank — so instead of the recessed shadow a
        # real door gap is, they were four raised black ribs on a red body, and
        # the review read them as sticks. Flat shading cannot express a groove:
        # a recess and a rib light identically, and only the silhouette differs.
        # A panel line is a texture, and that is where this one goes.
        for door, trailing_z in (("front", shape.cabin_mid_z_m), ("rear", rear_door_z)):
            # The passenger door carries its own handle, so it swings with it.
            if door == "rear" and side == KERB_SIDE:
                continue
            parts.append(
                _handle(shape, side=side, trailing_z=trailing_z, name=f"handle_{door}_{tag}")
            )

    # ⚠️ No grille slats. Three silver blocks sat in the middle of the dark
    # grille, and at the size the nose is ever drawn they read as three white
    # squares floating on the front of the car rather than as chrome. The grille
    # is one flat dark rectangle now, which is what every other flat-shaded
    # surface in the city is.
    return parts


def _handle(shape: Proportions, *, side: float, trailing_z: float, name: str) -> MeshData:
    """A door handle, `handle_inset_m` ahead of the door's trailing edge."""
    return box_at(
        (side * (shape.half_width_m + 0.02), 0.30, trailing_z - shape.handle_inset_m),
        (0.02, 0.025, shape.handle_half_length_m),
        SILVER,
        name=name,
    )


def door_span_m(chassis: Chassis, shape: Proportions) -> tuple[float, float]:
    """(front z, rear z) of the passenger door: the rear door, hinged at the front.

    The same two edges `_flank_detail` places the handles from — the cabin's
    middle, and `_rear_door_z_m` — so the door that opens is the door the
    handle was always on.
    """
    return shape.cabin_mid_z_m, _rear_door_z_m(chassis, shape)


def _doorway(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The recess behind the passenger door: what the open door shows.

    Five dark faces, open to the kerb — a back wall, a sill, a head and the two
    jambs. Without them the hole `_flank` cuts would look straight through the
    shell, because every face of it is culled from inside.

    ⚠️ **As deep as the bevel, and no deeper.** The back wall stands at the
    greenhouse's own half-width, `cabin_half_width_m`, because the greenhouse's
    down-facing bottom cap spans exactly that far out at the belt line: a head
    reaching further in would lie in the same plane, facing the same way, and
    z-fight it in the one place an open door invites the eye. The leaf is
    `door_thickness_m` deep and must fit inside, which `taxi_door` refuses
    rather than clamps.
    """
    side = KERB_SIDE
    z0, z1 = door_span_m(chassis, shape)
    x_out = side * shape.half_width_m
    x_back = side * shape.cabin_half_width_m
    y0, y1 = shape.sill_y_m, shape.belt_y_m
    return [
        polygon_facing(
            [(x_back, y0, z0), (x_back, y1, z0), (x_back, y1, z1), (x_back, y0, z1)],
            DARK,
            (side, 0.0, 0.0),
            name="doorway_back",
        ),
        polygon_facing(
            [(x_out, y0, z0), (x_back, y0, z0), (x_back, y0, z1), (x_out, y0, z1)],
            DARK,
            (0.0, 1.0, 0.0),
            name="doorway_sill",
        ),
        polygon_facing(
            [(x_out, y1, z0), (x_back, y1, z0), (x_back, y1, z1), (x_out, y1, z1)],
            DARK,
            (0.0, -1.0, 0.0),
            name="doorway_head",
        ),
        polygon_facing(
            [(x_out, y0, z0), (x_back, y0, z0), (x_back, y1, z0), (x_out, y1, z0)],
            DARK,
            (0.0, 0.0, 1.0),
            name="doorway_front",
        ),
        polygon_facing(
            [(x_out, y0, z1), (x_back, y0, z1), (x_back, y1, z1), (x_out, y1, z1)],
            DARK,
            (0.0, 0.0, -1.0),
            name="doorway_rear",
        ),
    ]


def door_hinge(chassis: Chassis, shape: Proportions) -> tuple[float, float, float]:
    """Where `taxi.tscn` hangs the door: the doorway's front edge, on the flank.

    ⚠️ **Mirrored by hand in the scene**, like every hardpoint in `Chassis`, and
    `test_make_vehicle.py` binds the two — nothing carries a coordinate across
    the Python/Godot seam, so a moved door would otherwise swing about a hinge
    standing in mid-air.
    """
    return (KERB_SIDE * shape.half_width_m, 0.0, door_span_m(chassis, shape)[0])


def taxi_door(chassis: Chassis, shape: Proportions) -> MeshData:
    """The passenger door leaf, in its hinge's frame (`P3-48`).

    Built where it sits on the car and then moved so `door_hinge` is the
    origin: the scene places the node at the hinge, and a rotation about the
    node's own `y` is then the swing. Shut, its outer face is the flank's plane
    and fills the hole `_flank` cut, painted as the flank is — dark below
    `rocker_top_y_m`, red above — and it carries the rear handle.

    Only the lower door, sill to belt line. The window above stays the
    greenhouse's, because the glass is one lofted band round the whole cabin
    and cutting a pane out of it would re-tile every ring above the belt. On a
    toy, a door that swings below a window that stays reads as a door.
    """
    side = KERB_SIDE
    z0, z1 = door_span_m(chassis, shape)
    # Within a micrometre: the depth is a difference of two floats, and a leaf
    # exactly as deep as the doorway must still be refused.
    if shape.door_thickness_m >= shape.half_width_m - shape.cabin_half_width_m - 1e-6:
        raise ValueError(
            f"door_thickness_m={shape.door_thickness_m} does not fit the doorway's "
            f"{shape.half_width_m - shape.cabin_half_width_m:.3f} m depth"
        )
    x_out = side * shape.half_width_m
    x_in = side * (shape.half_width_m - shape.door_thickness_m)
    y0, y1 = shape.sill_y_m, shape.belt_y_m
    rocker = shape.rocker_top_y_m
    parts: list[MeshData] = []
    # The outer skin, in the flank's two bands. `rocker_top_y_m = sill_y_m`
    # switches the dark band off on the flank, and so here.
    if rocker > y0:
        parts.append(
            polygon_facing(
                [(x_out, y0, z0), (x_out, rocker, z0), (x_out, rocker, z1), (x_out, y0, z1)],
                DARK,
                (side, 0.0, 0.0),
                name="door_rocker",
            )
        )
    parts.append(
        polygon_facing(
            [
                (x_out, max(y0, rocker), z0),
                (x_out, y1, z0),
                (x_out, y1, z1),
                (x_out, max(y0, rocker), z1),
            ],
            RED,
            (side, 0.0, 0.0),
            name="door_skin",
        )
    )
    # The door card, and the four edges. Dark, as the doorway is, except the
    # top: shut, it lies in the plane of the lower body's red top cap and faces
    # the same way, and two coplanar faces with one colour, one normal and one
    # material shade to the same pixel whichever wins the depth test.
    parts.append(
        polygon_facing(
            [(x_in, y0, z0), (x_in, y1, z0), (x_in, y1, z1), (x_in, y0, z1)],
            DARK,
            (-side, 0.0, 0.0),
            name="door_card",
        )
    )
    parts.append(
        polygon_facing(
            [(x_out, y1, z0), (x_in, y1, z0), (x_in, y1, z1), (x_out, y1, z1)],
            RED,
            (0.0, 1.0, 0.0),
            name="door_top",
        )
    )
    parts.append(
        polygon_facing(
            [(x_out, y0, z0), (x_in, y0, z0), (x_in, y0, z1), (x_out, y0, z1)],
            DARK,
            (0.0, -1.0, 0.0),
            name="door_bottom",
        )
    )
    for z, facing, edge in ((z0, -1.0, "front"), (z1, 1.0, "rear")):
        parts.append(
            polygon_facing(
                [(x_out, y0, z), (x_in, y0, z), (x_in, y1, z), (x_out, y1, z)],
                DARK,
                (0.0, 0.0, facing),
                name=f"door_{edge}",
            )
        )
    tag = "l" if side < 0.0 else "r"
    parts.append(_handle(shape, side=side, trailing_z=z1, name=f"handle_rear_{tag}"))
    # The rub strip's run across this door, so it swings with the leaf.
    strip_bottom, strip_top = shape.rub_strip_y_m
    xa, xb = sorted((x_out - side * 0.005, x_out + side * shape.rub_strip_proud_m))
    parts.append(
        box(
            (xa, strip_bottom, z0 + 0.004),
            (xb, strip_top, z1 - 0.004),
            DARK,
            name="door_rub",
        )
    )

    door = merge([_marked(part) for part in parts], name="taxi_door")
    hinge = np.asarray(door_hinge(chassis, shape), dtype=np.float64)
    return replace(door.translated(-hinge), material=BODY_MATERIAL)


def build_taxi(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Body and tyre, in that order — one material each.

    Two meshes, where there were three. The third was a textured decal sheet
    carrying the roof lettering, the plate characters and the 4 SEATS badge,
    and its own docstring called it "the exception, taken deliberately" against
    `ART_DESIGN.md`'s 1-2 materials per vehicle. With the characters gone there
    is nothing on it a flat-coloured quad cannot say, so the exception is
    closed and the car is untextured all the way through — like the city.
    """
    wheel = _wheel(
        chassis.wheel_radius_m,
        shape.wheel_width_m,
        shape.wheel_segments,
        hub_slots=shape.hub_slots,
        name="taxi_tyre",
    )
    return [taxi_body(chassis, shape), wheel]


def write_taxi(
    out_dir: Path, chassis: Chassis, shape: Proportions
) -> list[tuple[Path, int, MeshData]]:
    """Write one `.glb` per mesh and return what went where."""
    body, wheel = build_taxi(chassis, shape)
    door = taxi_door(chassis, shape)
    body_path = out_dir / BODY_FILE
    wheel_path = out_dir / WHEEL_FILE
    door_path = out_dir / DOOR_FILE
    return [
        (body_path, write_glb(body_path, [material_parts(inked(body))]), body),
        (wheel_path, write_glb(wheel_path, [wheel]), wheel),
        # Through the same material-name door as the body, so the import hook
        # hands it `vehicle_body.tres` and it shades as the flank it fills.
        (door_path, write_glb(door_path, [material_parts(inked(door))]), door),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="output directory")
    parser.add_argument("--report", action="store_true", help="print the geometry it produced")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    chassis = Chassis()
    shape = Proportions()

    written = write_taxi(args.out_dir, chassis, shape)
    for path, size, mesh in written:
        LOG.info("%s — %d bytes, %d triangles", path, size, mesh.triangle_count)
    if args.report:
        for _, _, mesh in written:
            (low, high) = mesh.aabb()
            LOG.info(
                "  %-12s x %+.2f..%+.2f  y %+.2f..%+.2f  z %+.2f..%+.2f",
                mesh.name,
                low[0],
                high[0],
                low[1],
                high[1],
                low[2],
                high[2],
            )
        body, wheel, door = (mesh for _, _, mesh in written)
        LOG.info(
            "  as the scene builds it: %d body + 4 x %d tyre + %d door = %d triangles",
            body.triangle_count,
            wheel.triangle_count,
            door.triangle_count,
            body.triangle_count + 4 * wheel.triangle_count + door.triangle_count,
        )
        LOG.info("  ground plane at y %+.2f, hub at y %+.2f", chassis.ground_y_m, chassis.hub_y_m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
