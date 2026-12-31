"""Drawing an edge's ribbon and an area's kerb into the builder.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from pipeline.config import FORWARD, RoadSurface
from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.polyline import boundary, dedupe, mitres, plan_lengths
from pipeline.surface_codec import (
    _INSERTED,
    _STRAIGHT_M,
    MARKING_CLASS_CARRIAGEWAY,
    MARKING_CLASS_KERB,
    MARKING_DIRECTION,
    MARKING_DIRECTIONS,
    MARKING_LANES,
)
from pipeline.surface_kerbs import _runs
from pipeline.surface_mesh import _Builder, _lift, _Marking, _off_line
from pipeline.surface_model import _Edge, _End
from pipeline.surface_report import SurfaceReport


def _rail_stations(
    points: np.ndarray,
    runs: list[tuple[int, int]],
    rails: tuple[np.ndarray, ...],
    report: SurfaceReport,
) -> np.ndarray:
    """Which of the ribbon's stations the kerb rails are drawn from.

    `P3-13` inserts a pair of stations either side of every drawn restriction
    boundary so `COLOR_0.a` can turn on in half a metre instead of over a city
    block. **Only the carriageway strip reads that channel** — every kerb vertex
    in the region carries 255 — but the stations go into `_Edge.points`, which
    all four kerb strips are drawn from too. In Wan Chai that was 6,884 vertices
    of a one-draw-call surface saying nothing, about 18% of the road mesh, in
    every frame.

    So the kerbs take the stations they need and no more. Three kinds are
    needed, and the third is the one that is easy to miss:

    - the ribbon's own ends, which are where every rail stops;
    - a station some rail is genuinely not straight through (`_off_line`);
    - **the ends of every surviving kerb run.** `_hide_buried_kerbs` decides
      coverage per *quad*, so a run boundary is a station where the answer
      changes, and merging the two quads across it would silently move
      `buried_kerb_m` — the region's largest kerb number — with nothing failing.

    ⚠️ **`runs` must be the very lists the caller then draws**, not a fresh
    derivation of them. `_draw_edge` remaps each run into the returned stations
    with `searchsorted`, which is exact only because both of a run's ends are
    pinned here — hand it a second opinion and a quad silently spans a boundary.

    Everything else is collinear filler, and a rail that skips it is the same
    rail. `report.kerb_rail_offset_m` is how true that turned out to be.

    ⚠️ **A third of Wan Chai's stations are kept, and the finding is that they
    were never free.** `PROGRESS.md` priced `P3-13`'s kerb vertices by stubbing
    the insertion out entirely and reported all 6,884 as dead weight. 390 of
    the 1,179 are not: 252 carry a kerb height the chord across them does not
    have, and 138 are ends of a ribbon or of a buried-kerb run. Stubbing would
    have moved kerbs, quietly. What is actually free is 789 of them.
    """
    # Two stations at least, because `_shape` refuses to give an edge a ribbon
    # below that and `_draw_edge` is the only caller — so both ends exist.
    inserted = points[:, _INSERTED] == 1.0
    droppable = inserted.copy()
    droppable[0] = droppable[-1] = False
    for start, stop in runs:
        droppable[start] = droppable[stop - 1] = False

    if droppable.any():
        offset = np.zeros(len(points))
        for rail in rails:
            offset = np.maximum(offset, _off_line(rail))
        droppable &= offset <= _STRAIGHT_M
        report.kerb_rail_offset_m = max(
            report.kerb_rail_offset_m, float(offset[droppable].max(initial=0.0))
        )

    stations = np.flatnonzero(~droppable)
    # Counted off what survives, not off what was refused: an inserted station
    # pinned as a run end costs a rail vertex exactly as much as one a rail
    # bends through, and this field is the cost.
    report.kerb_rail_stations += int(inserted[stations].sum())
    return stations


def _measure_level_steps(
    ends: dict[tuple[int, int], list[_End]], edges: list[_Edge], report: SurfaceReport
) -> None:
    """Measure the vertical steps the graph leaves at grade transitions (`Q13`).

    Read off the level groups rather than off the heights, so this finds the
    nodes where the *network* changes level. Two edges meeting at one level
    differ in height only by the millimetre their coordinates were rounded to.

    Assigns rather than accumulates, unlike its sibling counters — there is one
    call site and a distribution is not a running total.
    """
    heights: dict[int, list[float]] = defaultdict(list)
    levels: dict[int, set[int]] = defaultdict(set)
    for (node, level), group in ends.items():
        levels[node].add(level)
        for end in group:
            points = edges[end.edge].points
            heights[node].append(float(points[0 if end.at_start else -1][1]))

    report.level_steps_m = sorted(
        max(heights[node]) - min(heights[node]) for node, found in levels.items() if len(found) > 1
    )


def _draw_edge(
    builder: _Builder,
    edge: _Edge,
    edge_id: int,
    style: RoadSurface,
    lane_width_m: float,
    report: SurfaceReport,
) -> bool:
    """The carriageway and both kerbs, between this edge's two trims."""
    points, offsets = edge.ribbon, edge.offsets
    if points is None or offsets is None or edge.left is None or edge.right is None:
        return False

    along = plan_lengths(points)
    # The ribbon as *drawn*, after both junction trims — so V = 0 and V = drawn
    # are where the carriageway actually stops and the cap takes over, which is
    # where the shader has to have faded its markings out. The published length
    # would leave a stub of lane line standing under every cap.
    drawn_m = float(along[-1])
    carriageway = _Marking(edge.marking_code(MARKING_CLASS_CARRIAGEWAY), drawn_m)
    kerb_marking = _Marking(edge.marking_code(MARKING_CLASS_KERB), drawn_m)
    kerb, rise = style.kerb_width_m, style.kerb_height_m
    # U is a lane coordinate: 0 at the nearside kerb line, `lanes` at the
    # offside one. The kerb runs off the ends of that range.
    #
    # ⚠️ **`outside` is not in the same units as U**, despite running in the
    # same coordinate. U is normalised to the drawn width, so one U-lane is
    # `2*half_width / lanes` — 5.12 m on a widened two-lane street — while
    # this divides by the *authored* 3.20 m. Measured on the shipped mesh, a
    # 0.5 m kerb is drawn 0.15625 U wide, which is 0.800 m at the
    # carriageway's own scale: out by exactly the 1.60x widening. Harmless
    # today because nothing reads a kerb's U — the markings shader excludes
    # the class outright — and left alone rather than corrected because
    # changing it moves shipped UVs for no visible gain. `_u_metres` is the
    # honest conversion, and the one to use for anything that has to land in
    # a real place.
    outside = kerb / lane_width_m
    lanes = float(edge.lanes)

    # Each boundary is stopped on its own account. The kerb stays welded to the
    # carriageway because the two share vertex indices, not positions — so a
    # corner that holds the road edge still and the kerb line moving simply
    # makes the lip wider there, which is what a real kerb does on a tight bend.
    left = _lift(edge.left, points, 0.0)
    right = _lift(edge.right, points, 0.0)
    left_top = _lift(edge.left, points, rise)
    right_top = _lift(edge.right, points, rise)
    left_out = _lift(edge.lip_left, points, rise)
    right_out = _lift(edge.lip_right, points, rise)

    # Rail order is the winding: `strip` faces out of the cross product of its
    # own along and across directions, so the two kerbs — being mirror images —
    # take their pairs in opposite orders. The carriageway is right-then-left
    # for the same reason. `test_surface.py` pins every one of these facings.
    # `COLOR_0.a` carries the restriction extent, and it lands on the right rail
    # because that rail *is* the offside kerb — `_rgba`'s note has the rest.
    # Published metres, so the trim comes back on: the runs were measured along
    # the graph's polyline and this is the ribbon after both ends were cut.
    published = along + edge.trim_start_m
    builder.strip(
        right,
        left,
        colour=style.surface_material.colour,
        along=along,
        across=(lanes, 0.0),
        marking=carriageway,
        alpha=(_extent(edge, OFFSIDE, published), _extent(edge, NEARSIDE, published)),
    )
    # The same two arrays, in the same order, so `DrawnSurface._strip_corners`
    # rebuilds the triangles just emitted and not a second opinion about them —
    # and only where `strip` drew, which below two stations it does not.
    if len(points) >= 2:
        report.ribbon_rails.append((edge_id, edge.level, (right, left)))

    # The riser has no plan width, so both its rails sit at the kerb line and
    # share its U. The lip is where U crosses the kerb — putting the ramp on the
    # riser instead would make an integer U stop meaning a lane boundary.
    #
    # Drawn in runs, because a kerb another carriageway has already covered is
    # not drawn at all — see `_hide_buried_kerbs`. A side with no mask yet is a
    # side nothing was asked about, and keeps the whole kerb it always had.
    #
    # ⚠️ **On fewer stations than the carriageway**, since the kerb reads none
    # of what the extra ones carry — `_rail_stations` has the argument and the
    # measurement. The runs are resolved once and both used and pinned from the
    # same list, which is what makes the `searchsorted` below exact rather than
    # nearest: a second derivation of them would not have to agree.
    #
    # ⚠️ Only the four *distinct* rails are offered for measurement. `left_top`
    # is `left` plus a constant height and `right_top` is `right` plus one, and
    # `_off_line` differences its input, so the two would return answers the
    # `maximum` already has.
    kerbs = [
        _runs(keep) if keep is not None else [(0, len(points))]
        for keep in (edge.kerb_left, edge.kerb_right)
    ]
    stations = _rail_stations(
        points, kerbs[0] + kerbs[1], (left, left_out, right, right_out), report
    )
    kerb_along = along[stations]
    near, near_top, near_out = left[stations], left_top[stations], left_out[stations]
    off, off_top, off_out = right[stations], right_top[stations], right_out[stations]
    strips = [
        (kerbs[0], near, near_top, (0.0, 0.0), True),
        (kerbs[0], near_top, near_out, (0.0, -outside), True),
        (kerbs[1], off_top, off, (lanes, lanes), True),
        (kerbs[1], off_out, off_top, (lanes + outside, lanes), True),
    ]
    if style.kerb_skirt_m > 0.0 and edge.level == 0:
        # The lip's outer face (`Q362`), facing away from the road: the riser's
        # pair of rails in the other order, at the lip's outer edge. Drawn and
        # not solid: the riser and the lip are what a car drives on.
        foot = rise - style.kerb_skirt_m
        near_foot = _lift(edge.lip_left, points, foot)[stations]
        off_foot = _lift(edge.lip_right, points, foot)[stations]
        strips += [
            (kerbs[0], near_out, near_foot, (-outside, -outside), False),
            (kerbs[1], off_foot, off_out, (lanes + outside, lanes + outside), False),
        ]
    for runs, lower, upper, across, solid in strips:
        for start, stop in runs:
            low = int(np.searchsorted(stations, start))
            high = int(np.searchsorted(stations, stop - 1)) + 1
            builder.strip(
                lower[low:high],
                upper[low:high],
                colour=style.kerb_material.colour,
                along=kerb_along[low:high],
                across=across,
                marking=kerb_marking,
                solid=solid,
            )
    return True


# 🔴 A KERB code, which is never a bare class: the codec holds "no lanes" and
# "no length" to mean a junction CAP and nothing else, and `verify_road_surface`
# refuses a kerb that says either. This kerb belongs to no edge, so it says the
# least a kerb can — one lane, one-way, no paint on it — and the markings
# shader excludes the class outright, so nothing reads the lane.
_AREA_KERB_CODE = float(
    MARKING_CLASS_KERB + MARKING_LANES * 1 + MARKING_DIRECTION * MARKING_DIRECTIONS[FORWARD]
)


def _draw_area_kerb(
    builder: _Builder,
    line: np.ndarray,
    style: RoadSurface,
    lane_width_m: float,
    *,
    lip: bool = True,
) -> float:
    """The riser and lip along one stretch of an area's kerb line; its length.

    `_draw_edge`'s LEFT kerb, strip for strip and in the same rail order — the
    line arrives walked with the road on its right, so outward is left of travel
    and `mitres` points there. The same strips so the same winding, which
    `downward_facing` checks over the whole mesh; with a lip, its outer face too.

    `lip=False` draws the riser alone: an island's ring, whose top is one slab
    (`surface_region.island_tops`) and would lie on the lip strip for strip.
    """
    line = dedupe(line)
    if len(line) < 2:
        return 0.0
    along = plan_lengths(line)
    plan = line[:, [0, 2]]
    out = boundary(line, mitres(line), style.kerb_width_m)
    foot, top = _lift(plan, line, 0.0), _lift(plan, line, style.kerb_height_m)
    lip_rail = _lift(out, line, style.kerb_height_m)
    marking = _Marking(_AREA_KERB_CODE, float(along[-1]))
    outside = style.kerb_width_m / lane_width_m
    strips = [(foot, top, (0.0, 0.0), True), (top, lip_rail, (0.0, -outside), True)]
    if style.kerb_skirt_m > 0.0:
        # The lip's outer face (`Q362`), as `_draw_edge` draws the nearside one.
        skirt = _lift(out, line, style.kerb_height_m - style.kerb_skirt_m)
        strips.append((lip_rail, skirt, (-outside, -outside), False))
    for lower, upper, across, solid in strips if lip else strips[:1]:
        builder.strip(
            lower,
            upper,
            colour=style.kerb_material.colour,
            along=along,
            across=across,
            marking=marking,
            solid=solid,
        )
    return float(along[-1])


def _extent(edge: _Edge, side: str, published: np.ndarray) -> np.ndarray:
    """`COLOR_0.a` for one rail: 255 where a restriction runs, 0 where none does.

    Two values and no third, because the alpha says *where* and the codec says
    *what* — a byte that also carried the kind would have to be read through a
    threshold that the across-the-road interpolation moves.

    Read at the stations `_insert_stations` put there, so an edge whose
    restriction starts mid-block has a station 0.25 m either side of that point
    and the ramp between them is half a metre. Without those this would still be
    correct and would still look wrong: the value is right at every station and
    linear in between.
    """
    inside = np.zeros(len(published), dtype=bool)
    for start, stop in edge.restrictions.get(side, ()):
        inside |= (published >= start) & (published <= stop)
    return np.where(inside, 255, 0).astype(np.uint8)
