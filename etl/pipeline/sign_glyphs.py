"""The face of a traffic sign: its plate outlines and glyphs as flat polygons.

`signs.py` places these in the world and says what the layer is. Nothing here
reads a source or a region; every function is geometry in the plate's own
frame, drawn from the authored lengths in `Signs`.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from pipeline.config import (
    SIGN_ARROW_BENT_LEFT,
    SIGN_ARROW_BENT_RIGHT,
    SIGN_ARROW_DOUBLE,
    SIGN_ARROW_DOWN_LEFT,
    SIGN_ARROW_DOWN_RIGHT,
    SIGN_ARROW_LEFT,
    SIGN_ARROW_RIGHT,
    SIGN_ARROW_U,
    SIGN_ARROW_UP,
    SIGN_BACKSLASH,
    SIGN_BAR,
    SIGN_BOARD_TALL,
    SIGN_BOARD_WIDE,
    SIGN_CHEVRONS,
    SIGN_DISC,
    SIGN_OCTAGON,
    SIGN_RECT,
    SIGN_RECT_INFO,
    SIGN_RECT_MINIBUS,
    SIGN_RECT_PICKUP,
    SIGN_RECT_STAND,
    SIGN_RECT_WIDE,
    SIGN_SLASH,
    SIGN_TEE,
    SIGN_TEE_BAR,
    SIGN_TEXT,
    SIGN_TRIANGLE_DOWN,
    Signs,
)
from pipeline.geometry import ccw

# The prohibition bar's thickness as a fraction of a disc's diameter — on a disc
# `half_height_m` *is* the radius, so this coefficient is that fraction directly.
#
# ⚠️ **The one sign dimension here that is *measured* rather than authored.**
# Every other number in this layer carries `Q60`'s NOT-TO-SCALE debt, but a
# *proportion* survives a sheet with no scale, and TD prints one standard bar:
# `TS131` 0.097, `TS133` 0.097, `TS183` 0.098, read off the three cells' pixels.
# It shipped at **0.13** until 2026-08-23 — 34% too thick on every face that has
# one, which is what authoring a proportion by eye costs. `Q64`.
#
# ⚠️ **`SIGN_BAR` is measured too since `Q67`**, and this comment used to say the
# opposite — that its 0.22 stayed inline because it was authored where this is
# not. `sign_face_survey.py` measured it off the same cells: see
# `_NO_ENTRY_BAR_THICKNESS`.
_SLASH_THICKNESS = 0.097

# The white bar of a NO ENTRY plate, as a fraction of the disc's diameter — the
# same "on a disc `half_height_m` is the radius" identity `_SLASH_THICKNESS`
# uses, so this coefficient is the diameter fraction directly.
#
# ⚠️ **Measured, not authored** (`Q67`). `TS115`'s cell reads a bar **0.868** of
# the diameter long and **0.187** thick. This layer authored 0.66 by 0.22 — a
# quarter short and a sixth too thick — on the region's commonest sign by a wide
# margin, so it is the face the player sees wrong most often.
#
# 🔴 **The two bars are the same AREA to a tenth**, 0.145 against 0.162, and that
# is the finding rather than the numbers: a grader that compared area alone would
# have passed a visibly different bar. `sign_face_survey.py` grades extents for
# this reason, and this is the defect it was written against.
#
# ⚠️ A drawing coefficient of the plate, not a city constant: `Q100` moved it to
# `hongkong.py` and review sent it back — it drives no branch, it is
# `_SLASH_THICKNESS`'s sibling, and `CLAUDE.md`, `verify_hud.gd` and
# `no_entry_icon.gd` all cite this module as its home.
_NO_ENTRY_BAR_THICKNESS = 0.187


# --------------------------------------------------------------------------
# The face
# --------------------------------------------------------------------------
#
# Every shape below is returned as convex polygons in the plate's own frame:
# `(u, v)` in metres, `+u` to the **viewer's** right and `+v` up. Polygons are
# wound counter-clockwise in that frame, which `_place` maps to a normal along
# the plate's outward direction — see `signs.plate_frame` for why that holds.


# Every rectangular plate is just its two authored lengths, and `plate_extent_m`
# and `layer_polygons` both need the same set. A table rather than two parallel
# chains — `_ARROW_TURNS` is the file's own precedent — because the two sites had
# already drifted apart once by the time `P3-22` added three plates to both.
#
# ⚠️ **`disc` and `triangle_down` are deliberately NOT here**: each *derives* a
# width from one authored number rather than reading two, so a lookup would have
# to lie about what is authored.
_PLATE_RECTS: dict[str, Callable[[Signs], tuple[float, float]]] = {
    SIGN_RECT: lambda spec: (spec.rect_width_m, spec.rect_height_m),
    SIGN_RECT_WIDE: lambda spec: (spec.rect_wide_width_m, spec.rect_wide_height_m),
    SIGN_RECT_INFO: lambda spec: (spec.rect_info_width_m, spec.rect_info_height_m),
    SIGN_RECT_STAND: lambda spec: (spec.rect_stand_width_m, spec.rect_stand_height_m),
    SIGN_RECT_MINIBUS: lambda spec: (spec.rect_minibus_width_m, spec.rect_minibus_height_m),
    SIGN_RECT_PICKUP: lambda spec: (spec.rect_pickup_width_m, spec.rect_pickup_height_m),
    SIGN_BOARD_WIDE: lambda spec: (spec.board_wide_width_m, spec.board_wide_height_m),
    SIGN_BOARD_TALL: lambda spec: (spec.board_tall_width_m, spec.board_tall_height_m),
}


def plate_extent_m(spec: Signs, plate: str) -> tuple[float, float]:
    """Half-width and half-height of one plate outline, in metres.

    ⚠️ Every number this reads is **authored**. The TS index sheets are stamped
    "NOT TO SCALE" and refer dimensions out to working drawings the published
    `dataspec` bundle does not contain, so there is nothing to transcribe. This
    is the debt `Q60` recorded for railing height, restated.
    """
    if plate == SIGN_DISC:
        radius = 0.5 * spec.disc_diameter_m
        return radius, radius
    if plate == SIGN_TRIANGLE_DOWN:
        # An equilateral triangle standing on its point: the width that goes with
        # a given height, so one authored number sizes it.
        half_height = 0.5 * spec.triangle_height_m
        return half_height / math.sqrt(3.0) * 2.0, half_height
    if plate == SIGN_OCTAGON:
        # A regular octagon is as wide as it is tall, so `octagon_height_m` —
        # measured across the flats, which is how a STOP plate is specified —
        # gives both extents. ⚠️ **That squareness is checkable against the
        # publisher**: `Q68`'s corrected plate box reads TD's own `TS101` cell at
        # 269 x 269 px, which is why the box correction had to land first.
        half = 0.5 * spec.octagon_height_m
        return half, half
    if plate in _PLATE_RECTS:
        width_m, height_m = _PLATE_RECTS[plate](spec)
        return 0.5 * width_m, 0.5 * height_m
    raise ValueError(f"no extent for plate {plate!r}")


def layer_polygons(
    spec: Signs, draw: str, size: float, half_width_m: float, half_height_m: float
) -> list[np.ndarray]:
    """One face layer as convex polygons in the plate frame.

    `size` is a fraction of the plate's own extent, so a 600 mm disc and a 900 mm
    disc scale together — `ArrowGlyph.length_m`'s reason for keeping proportions
    off absolute numbers.
    """
    half_w = size * half_width_m
    half_h = size * half_height_m

    if draw == SIGN_DISC:
        return [disc(min(half_w, half_h), spec.disc_segments)]
    if draw == SIGN_BAR:
        # The white bar of a NO ENTRY plate. Its height is a proportion of the
        # plate rather than of `size`, so widening the bar does not thicken it.
        return [_rect(half_w, _NO_ENTRY_BAR_THICKNESS * half_height_m)]
    if draw in _PLATE_RECTS:
        return [_rect(half_w, half_h)]
    if draw == SIGN_TRIANGLE_DOWN:
        return [ccw([(-half_w, half_h), (half_w, half_h), (0.0, -half_h)])]
    if draw == SIGN_OCTAGON:
        return [_octagon(min(half_w, half_h))]
    if draw in (SIGN_SLASH, SIGN_BACKSLASH):
        # The prohibition bar at 45 degrees: `slash` upper-left to lower-right,
        # `backslash` mirrored. Thickness is `_SLASH_THICKNESS` of the diameter —
        # see the constant for why that number and not another.
        #
        # ⚠️ **`backslash` exists so a saltire is authored as TWO LAYERS** rather
        # than as one `cross` word returning both bars. A word returning two
        # polygons draws them at one `layer_lift_m`, so they would be coplanar
        # where they cross, and the config's record of the 4 mm NO ENTRY bar says
        # what coplanar layers on a sign plate look like. Two layers get two
        # lifts and the question does not arise.
        #
        # ⚠️ **Defined for square-extent plates only.** Every face using either
        # word is a `disc`, where `min()` is a no-op — but on a `rect_wide` a bar
        # has to *span*, and both numbers here would be wrong: `min()` confines
        # it to the inscribed square, and the plate's diagonal is
        # `atan2(half_h, half_w)` rather than 45 degrees. Nothing validates a
        # draw word against a plate, so a config could reach this.
        bar = _rect(min(half_w, half_h), _SLASH_THICKNESS * half_height_m)
        return _rotate([bar], -45.0 if draw == SIGN_SLASH else 45.0)
    if draw == SIGN_CHEVRONS:
        return _chevrons(half_w, half_h)
    if draw == SIGN_TEE:
        return _tee(half_w, half_h)
    if draw == SIGN_TEE_BAR:
        return _tee_bar(half_w, half_h)
    if draw == SIGN_ARROW_DOUBLE:
        return _arrow_double(half_w, half_h)
    if draw in _ARROW_TURNS:
        turn = _ARROW_TURNS[draw]
        # ⚠️ **A rotated arrow runs along the plate's *other* axis**, so the box
        # it is sized in has to be transposed with it. Sizing every glyph inside
        # `min(half_w, half_h)` confines it to the plate's square, which is
        # invisible on a disc and guts the wide ones: on a 0.60 x 0.25 m `TS733`
        # arrow plate it drew a **0.18 m** arrow with 0.21 m of white either
        # side. Diagonals keep the square, which is what they want.
        reach, cross = (half_h, half_w) if turn % 180.0 == 0.0 else (half_w, half_h)
        if turn % 90.0 != 0.0:
            reach = cross = min(half_w, half_h)
        return _rotate(_straight_arrow(reach, cross), turn)
    if draw in (SIGN_ARROW_BENT_LEFT, SIGN_ARROW_BENT_RIGHT):
        return _bent_arrow(half_w, half_h, -1.0 if draw == SIGN_ARROW_BENT_LEFT else 1.0)
    if draw == SIGN_ARROW_U:
        return _u_turn_arrow(half_w, half_h)
    if draw == SIGN_TEXT:
        # 🔴 **`text` has no polygons and must never quietly get some.** It is a
        # textured quad placed from `sign_text.TextCell.plate_rect`, and the only
        # code that may draw it is `_draw_plate`. Returning the plate outline
        # here — the obvious "reasonable default" — would paint a blank white
        # rectangle over the face and render as the wordless plate this whole
        # task exists to replace.
        raise ValueError(
            "sign layer 'text' is drawn from the atlas by _draw_plate, not from polygons"
        )
    raise ValueError(f"no geometry for sign layer {draw!r}")


# How far each straight arrow is turned from pointing up. `KEEP LEFT` and `KEEP
# RIGHT` are the diagonals; the index sheet draws them at 45 degrees below the
# horizontal, pointing down and out.
_ARROW_TURNS = {
    SIGN_ARROW_UP: 0.0,
    SIGN_ARROW_LEFT: 90.0,
    SIGN_ARROW_RIGHT: -90.0,
    SIGN_ARROW_DOWN_LEFT: 135.0,
    SIGN_ARROW_DOWN_RIGHT: -135.0,
}


def _straight_arrow(reach: float, cross: float) -> list[np.ndarray]:
    """A plain arrow pointing `+v`, `reach` long and at most `cross` half-wide.

    ⚠️ **Two lengths, not a box.** `reach` runs along the arrow and `cross`
    limits it across, so a glyph rotated onto a wide plate can use the plate's
    long axis. On a square plate the two are equal and the head is the 0.52 of
    `reach` it has always been, so discs are untouched.
    """
    stem_half = 0.20 * reach
    head_half = min(0.52 * reach, cross)
    head_base = reach - 1.05 * head_half
    return [
        _rect_between(-stem_half, stem_half, -reach, head_base),
        ccw([(-head_half, head_base), (head_half, head_base), (0.0, reach)]),
    ]


def _chevrons(half_w: float, half_h: float) -> list[np.ndarray]:
    """A deviation board's chevrons, pointing `-u`, filling the plate.

    ⚠️ **The count is derived from the plate's own aspect, not authored.** TD
    draws `TS414` with three solid chevrons and two outlined ones — the outline
    is the sheet saying "repeat as required" — so a chevron count is a property
    of how wide the board is rather than a number to transcribe. One chevron per
    plate-height of width, at least one, which gives `TS414`'s wide board three
    and `TS589`'s portrait board one, matching both cells.

    🔴 **Which way they point is NOT published, and the caller decides.** These
    are built pointing `-u` and `_draw_plate` mirrors them per instance — see
    `SignFace.mirror_by_side` and `Q66`. TD publishes no left/right code pair for a
    deviation board the way it does for `TS615`/`TS616`/`TS617`, so the sheet's
    drawing is indicative and the installed board is oriented physically.
    """
    span = 2.0 * half_h
    count = max(1, round(2.0 * half_w / span))
    pitch = 2.0 * half_w / count
    # Half the pitch is the barb's reach along `u`; the notch is what makes a
    # chevron read as an arrowhead rather than a triangle.
    barb = 0.62 * pitch
    notch = 0.30 * pitch
    # ⚠️ **Centred, because the row is narrower than the plate.** The drawn
    # extent is `(count - 1) * pitch + barb + notch`, which is short of the
    # board by `0.08 * pitch`; laying the first tip on the left edge put all of
    # that slack on the right and threw `TS589`'s single chevron 8% of the board
    # off-centre — small, visible, and invisible to every counter.
    out: list[np.ndarray] = []
    first = -0.5 * ((count - 1) * pitch + barb + notch)
    for index in range(count):
        tip = first + index * pitch
        # ⚠️ **Two quads, not one six-point outline, because a chevron is
        # CONCAVE.** `ColouredBuilder.polygon` fans from vertex 0 and says it takes a
        # convex polygon; fanning the notched outline emits triangles outside
        # the shape, half of them wound backwards. It cost `facing_away` **21**
        # on the first build — loudly, which is the one mercy: `signs.gdshader`
        # is `cull_back`, so the bad half would have gone missing rather than
        # drawn wrong. `_tee` splits for the same reason.
        for rise in (half_h, -half_h):
            out.append(
                ccw(
                    [
                        (tip, 0.0),
                        (tip + notch, 0.0),
                        (tip + barb + notch, rise),
                        (tip + barb, rise),
                    ]
                )
            )
    return out


# The T's crossbar, shared by `_tee` and the red bar `_tee_bar` lays over it.
# ⚠️ **Held here because the two were coupled only by coincidence**: the bar was
# inset against numbers `_tee` owned privately, so a nudge to the T would have
# left a red bar floating on white and nothing would have said so.
_TEE_BAR_HALF = 0.42
_TEE_BAR_BOTTOM = 0.34
_TEE_BAR_TOP = 0.66


def _tee(half_w: float, half_h: float) -> list[np.ndarray]:
    """The T of a NO THROUGH ROAD plate: a stem rising into a crossbar.

    Returned as two rectangles rather than one outline because the pipeline's
    builder fans convex polygons, and a T is not convex.
    """
    stem_half = 0.11 * half_w
    stem_bottom = -0.74 * half_h
    bar_half = _TEE_BAR_HALF * half_w
    bar_bottom = _TEE_BAR_BOTTOM * half_h
    bar_top = _TEE_BAR_TOP * half_h
    return [
        _rect_between(-stem_half, stem_half, stem_bottom, bar_bottom),
        _rect_between(-bar_half, bar_half, bar_bottom, bar_top),
    ]


def _tee_bar(half_w: float, half_h: float) -> list[np.ndarray]:
    """The red bar a NO THROUGH ROAD plate lays over the T's crossbar.

    Inset inside `_tee`'s crossbar on every side, so the white reads as a border
    around it exactly as the cell draws it — which is also why this is its own
    word: it is a second colour at a position no centred layer can reach.
    """
    inset_u = 0.80 * _TEE_BAR_HALF * half_w
    inset_v = 0.06 * half_h
    return [
        _rect_between(
            -inset_u,
            inset_u,
            _TEE_BAR_BOTTOM * half_h + inset_v,
            _TEE_BAR_TOP * half_h - inset_v,
        )
    ]


def _arrow_double(half_w: float, half_h: float) -> list[np.ndarray]:
    """`TS735`'s two arrows, pointing out from a shared gap at the centre.

    Built from two `_straight_arrow` glyphs rather than one bar with two heads,
    so the head proportions stay the ones every other arrow plate on the post
    uses and a stack reads as one family.
    """
    # ⚠️ **The gap is real and was missing.** `reach = 0.5 * half_w` put both
    # stem tails at exactly `u = 0`, so the two arrows abutted and drew as one
    # bar with two heads — which is what this docstring claimed it deliberately
    # was not. Found in review by measuring the shipped layer, not by looking.
    gap = 0.12 * half_w
    # ⚠️ `_straight_arrow` spans **±reach**, so an arrow occupying `gap..half_w`
    # is half that long. Setting `reach = half_w - gap` ran both arrows clean off
    # the plate, which the flat render showed instantly and no counter could.
    reach = 0.5 * (half_w - gap)
    cross = 0.62 * half_h
    out: list[np.ndarray] = []
    for turn, shift in ((-90.0, gap + reach), (90.0, -(gap + reach))):
        for polygon in _rotate(_straight_arrow(reach, cross), turn):
            moved = polygon.copy()
            moved[:, 0] += shift
            out.append(moved)
    return out


def _bent_arrow(half_w: float, half_h: float, side: float) -> list[np.ndarray]:
    """An arrow rising then turning to `side` (`-1` left, `+1` right).

    The TURN LEFT AHEAD / NO LEFT TURN shape: a stem up from the bottom of the
    plate, an elbow, and a head pointing across. Drawn from the same proportions
    as `_straight_arrow` so the two read as one family.
    """
    reach = min(half_w, half_h)
    stem_half = 0.20 * reach
    head_half = 0.46 * reach
    elbow = 0.15 * reach
    tip = side * reach
    head_base = tip - side * 1.05 * head_half
    return [
        _rect_between(-stem_half, stem_half, -reach, elbow + stem_half),
        _rect_between(
            min(0.0, head_base), max(0.0, head_base), elbow - stem_half, elbow + stem_half
        ),
        ccw(
            [
                (head_base, elbow - head_half),
                (head_base, elbow + head_half),
                (tip, elbow),
            ]
        ),
    ]


def _u_turn_arrow(half_w: float, half_h: float) -> list[np.ndarray]:
    """The NO U-TURNS glyph: up one side, over the top, and back down into a head.

    The top is a squared arch rather than a drawn semicircle. At 600 mm across,
    seen from a car, the two are the same picture and one of them is a ring of
    triangles per sign on 22 signs.
    """
    reach = min(half_w, half_h)
    stem_half = 0.16 * reach
    span = 0.52 * reach
    head_half = 0.40 * reach
    top = reach - stem_half
    head_tip = -reach
    head_base = head_tip + 1.05 * head_half
    return [
        _rect_between(-span - stem_half, -span + stem_half, -0.35 * reach, top + stem_half),
        _rect_between(-span - stem_half, span + stem_half, top - stem_half, top + stem_half),
        _rect_between(span - stem_half, span + stem_half, head_base, top + stem_half),
        ccw(
            [
                (span - head_half, head_base),
                (span + head_half, head_base),
                (span, head_tip),
            ]
        ),
    ]


def disc(radius: float, segments: int) -> np.ndarray:
    """A closed ring of `segments` points, counter-clockwise in `(u, v)`.

    ⚠️ **Public since `P3-17`, on `arrows.nearside`'s terms**: a second consumer
    is what makes a helper public here rather than copied. `pipeline/lamps.py`
    draws its column from this (the signal stage did too, until `P3-35a`
    removed it), and a second generator would be a
    second phase convention — see `_octagon` below for what that costs.
    """
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    return np.column_stack([radius * np.cos(angles), radius * np.sin(angles)])


def _octagon(half: float) -> np.ndarray:
    """A regular octagon `2 * half` across the flats, flat side up.

    ⚠️ **Offset half a step, and that is the whole shape.** Vertices at
    `k * 45` degrees give a corner at the top and read as a rotated square from
    a car; a STOP plate has a *flat* top, a flat bottom and flat sides with the
    corners cut off. So the vertices sit at `22.5 + k * 45`, and the radius is
    the circumscribed one that puts each flat at `half`.

    ⚠️ **`disc(half, 8)` is the trap** — the segment count is right and the
    phase is not, and the two differ by a 22.5 degree turn that renders
    perfectly as the wrong sign. So it is `disc` *turned*, which says that in
    the code rather than only in this paragraph, and keeps one generator.
    """
    return _rotate([disc(half / math.cos(math.radians(22.5)), 8)], 22.5)[0]


def _rect(half_w: float, half_h: float) -> np.ndarray:
    return _rect_between(-half_w, half_w, -half_h, half_h)


def _rect_between(u0: float, u1: float, v0: float, v1: float) -> np.ndarray:
    return ccw([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def _rotate(polygons: list[np.ndarray], degrees: float) -> list[np.ndarray]:
    """Every polygon turned about the plate's centre. Winding is preserved."""
    angle = math.radians(degrees)
    cos, sin = math.cos(angle), math.sin(angle)
    turn = np.array([[cos, sin], [-sin, cos]])
    return [polygon @ turn for polygon in polygons]
