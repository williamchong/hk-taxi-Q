"""The published arrow symbols and the glyph each one is drawn as.

`read_symbols` reads the publisher's points into `Symbol`s and
`glyph_polygons` turns a movement set into its outline; `arrows.py`
places and draws them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pipeline import gdb
from pipeline.arrow_report import ArrowReport
from pipeline.config import (
    ARROW_AHEAD,
    ARROW_LEFT,
    ARROW_RIGHT,
    Arrows,
    Config,
    GameTransform,
)
from pipeline.fetch import source_reads
from pipeline.polyline import (
    game_heading_deg,
)

# What `ELEVATION` says when a symbol is at grade. The column is a structure
# identifier — `A01`, `A03` — and null is the ground. 1,328 of the region's 1,365
# symbols are null; the rest are on a structure — `A01` the decks, stood by
# `stand_on_decks` since `P3-37b`, `A03` the bores `Q21` keeps shut.
#
# ⚠️ Not config. It is the source's own encoding of "no structure", not a
# threshold anyone may tune, and a city whose publisher spells it differently
# needs a reader change rather than a number.
_AT_GRADE = ("", "none", "null", "<na>")


@dataclass(frozen=True)
class Symbol:
    """One published marking symbol, in game plan space."""

    code: str
    x: float
    z: float
    # Game heading in degrees clockwise from north (`-Z`).
    #
    # ⚠️ **Converted on the way in, once.** `ANGLE` is a mathematical angle —
    # counter-clockwise from east — and `(90 - ANGLE) mod 360` is the game
    # heading. Measured on the 314 `RM1017` straight-ahead symbols within 4 m of
    # a level-0 centreline: this reading lands **p50 0.9 deg** from the host
    # edge's own heading against 52.0 for the raw value and 38.0 for `ANGLE + 90`.
    # `hong_kong.yaml` carries the table; `tests/test_arrows.py` asserts it
    # against the heading `fares.Snap` publishes, which is `surface.mitres`'s
    # own frame, rather than against this comment.
    heading_deg: float


def read_symbols(
    city: Config,
    spec: Arrows,
    region_id: str,
    transform: GameTransform,
    report: ArrowReport,
    *,
    sources_root: Path | None,
    deck: list[Symbol] | None = None,
) -> list[Symbol]:
    """Every published turn-arrow symbol in the region, in game plan space.

    Everything refused here is refused on what the *publisher* says — a code
    outside the glyph table, a symbol on a structure, an empty geometry — and
    each refusal is counted rather than logged, because the counts are what
    `Q58` says has to be able to see this stage fail.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)

    symbols: list[Symbol] = []
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=city.projected_bounds(region_id).bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        codes = layer.column(spec.layer.field("code"))
        bearings = layer.column(spec.layer.field("bearing"))
        levels = layer.column(spec.layer.field("level"))
        sizes = layer.column(spec.layer.field("size"))
        owners, plan = gdb.points(layer)
        if len(owners) == 0:
            continue
        game_x, _, game_z = transform.to_game(plan[:, 0], plan[:, 1])

        for row, owner in enumerate(owners):
            report.symbols += 1
            code = str(codes[owner])
            if code not in spec.glyphs:
                report.not_a_turn_arrow += 1
                continue
            if str(levels[owner]).strip().lower() not in _AT_GRADE:
                # On a structure, so not the street's: the nearest level-0 edge
                # to a symbol on a deck is the street underneath it. ⚠️ This
                # read "`Q13` keeps the elevated network closed" until `Q111`
                # opened level 1; the decks' own arrows are `stand_on_decks`'.
                report.on_structure += 1
                if deck is not None and str(levels[owner]).strip().upper() in spec.deck_codes:
                    # 🔴 Refused above as it always was, and ALSO handed to
                    # the decks (`P3-37b`), counted in `report.deck` only.
                    report.deck.symbols += 1
                    x, z, bearing = float(game_x[row]), float(game_z[row]), float(bearings[owner])
                    if math.isfinite(x) and math.isfinite(z) and math.isfinite(bearing):
                        report.deck.candidates += 1
                        deck.append(Symbol(code, x, z, game_heading_deg(bearing)))
                    else:
                        report.deck.empty_geometry += 1
                continue
            x, z, bearing = float(game_x[row]), float(game_z[row]), float(bearings[owner])
            if not (math.isfinite(x) and math.isfinite(z) and math.isfinite(bearing)):
                # `POINT EMPTY` is spelled NaN in WKB and `gdb.points` passes it
                # through by design. Refused here, where the meaning is known.
                report.empty_geometry += 1
                continue
            report.candidates += 1
            size = float(sizes[owner]) if sizes[owner] is not None else float("nan")
            if math.isfinite(size):
                report.symbol_size.append(size)
            symbols.append(Symbol(code=code, x=x, z=z, heading_deg=game_heading_deg(bearing)))
    return symbols


# --------------------------------------------------------------------------
# The glyph
# --------------------------------------------------------------------------

_SIDES = {ARROW_LEFT: -1.0, ARROW_RIGHT: 1.0}


def glyph_polygons(spec: Arrows, movements: tuple[str, ...], length_m: float) -> list[np.ndarray]:
    """One arrow as convex polygons in its own frame, `(u, v)` in metres.

    `+v` is the way the arrow points and `+u` is to its right; the origin is the
    symbol's own published point.

    ⚠️ **The origin is taken to be the glyph's centre, and that is an
    assumption.** The publisher gives an insertion point and a `LENGTH` and does
    not say which end the point is. Centre is the least-wrong reading: if the
    convention is really the tail, an arrow is out by half its length along the
    road it is already on, which no driver navigates by — and anchoring at the
    tail when the truth is the centre is out by twice as much. It is recorded
    here because nothing downstream can detect it.

    Every polygon is wound counter-clockwise in `(u, v)`. `_place` maps that
    frame into the world with a **negative determinant**, so counter-clockwise
    here is clockwise in the `(x, z)` plane, which is what faces `+Y`.
    `ArrowReport.inverted` is what actually holds that end.

    🔴 **The proportions are TD's, measured, since `Q93`.** `CT174/51-5(1)F`
    publishes `LENGTH` for these codes and nothing else, so the shape can only
    come from the pictogram; read off it at 700 dpi, every authored figure was
    wrong, and one of them was a defect rather than a difference. See
    `config.Arrows` for the table and for what the straight-arm model still does
    not reproduce.
    """
    head_length = spec.head_length_frac * length_m
    head_width = spec.head_width_frac * length_m
    nose_width = spec.stem_width_nose_frac * length_m
    tail_width = spec.stem_width_tail_frac * length_m
    reach = spec.branch_reach_frac * length_m
    branch_length = spec.branch_head_length_frac * length_m
    branch_width = spec.branch_head_width_frac * length_m
    tip = 0.5 * length_m

    polygons: list[np.ndarray] = []
    if ARROW_AHEAD in movements:
        stem_top = tip - head_length
        polygons.append(
            ccw([(0.0, tip), (-0.5 * head_width, stem_top), (0.5 * head_width, stem_top)])
        )
        # Measured on `RM1027` rather than derived from the head, which is what
        # it used to be: the drawing places the branch 0.145 of a length below
        # the ahead head's base, and tying the two meant a change to the head
        # silently moved the branch.
        elbow = stem_top - spec.branch_drop_frac * length_m
    else:
        # No ahead head, so the branch sits at the nose and the stem runs to it.
        stem_top = tip - 0.5 * branch_width
        elbow = stem_top

    polygons.append(
        ccw(
            [
                (-0.5 * tail_width, -tip),
                (0.5 * tail_width, -tip),
                (0.5 * nose_width, stem_top),
                (-0.5 * nose_width, stem_top),
            ]
        )
    )

    # The stem's own width where the branch leaves it, so the arm is as thick as
    # the shaft it grows out of. `np.interp` clamps, which is what keeps a glyph
    # whose branch sits above `stem_top` from extrapolating past `nose_width`.
    arm_width = float(np.interp(elbow, (-tip, stem_top), (tail_width, nose_width)))
    for movement in movements:
        side = _SIDES.get(movement)
        if side is None:
            continue
        # 🔴 **`branch_length`, never `head_length`.** Reusing the ahead head's
        # length here made this negative — a reach of 0.28 against a head of
        # 0.325 — so the turn head's base landed on the *far* side of the stem
        # and swallowed it on 416 of 747 arrows. `config.py` refuses a city
        # where `branch_reach_frac` does not exceed `branch_head_length_frac`,
        # because a comment did not stop it once already.
        shoulder = side * (reach - branch_length)
        polygons.append(
            ccw(
                [
                    (0.0, elbow - 0.5 * arm_width),
                    (shoulder, elbow - 0.5 * arm_width),
                    (shoulder, elbow + 0.5 * arm_width),
                    (0.0, elbow + 0.5 * arm_width),
                ]
            )
        )
        polygons.append(
            ccw(
                [
                    (side * reach, elbow),
                    (shoulder, elbow + 0.5 * branch_width),
                    (shoulder, elbow - 0.5 * branch_width),
                ]
            )
        )
    return polygons


def ccw(points: list[tuple[float, float]] | np.ndarray) -> np.ndarray:
    """The polygon, wound counter-clockwise.

    Winding is corrected rather than hand-kept per shape: a turn head is the
    mirror of its opposite, so half of them come out reversed from the same
    expression, and a reversed one renders as **nothing** under `cull_back`
    rather than as anything a frame would show (`Q58`).
    """
    ring = np.asarray(points, dtype=np.float64)
    shifted = np.roll(ring, -1, axis=0)
    twice_area = float(np.sum(ring[:, 0] * shifted[:, 1] - shifted[:, 0] * ring[:, 1]))
    return ring if twice_area > 0.0 else ring[::-1]
