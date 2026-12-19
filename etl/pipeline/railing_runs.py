"""One railing run drawn: clipped to what is visible, unfolded, and tiled in panels.

`railings.py` calls `_draw_run` for each run it has assigned to a kerb;
`railing_ribbons.py` holds the `Ribbon` a run is cut from.
"""

from __future__ import annotations

import itertools
from typing import NamedTuple

import numpy as np

from pipeline.config import RailingClass
from pipeline.kerbside import NEARSIDE
from pipeline.placements import (
    Placement,
    pitch_between,
    placement,
)
from pipeline.polyline import bearing_deg, plan_lengths_2d
from pipeline.railing_report import ClassReport, RailingReport
from pipeline.railing_ribbons import Ribbon, _station


def _visible(ribbon: Ribbon, side: str, start_m: float, end_m: float) -> list[tuple[float, float]]:
    """A ribbon-metre range split around the stretches that draw no kerb.

    ⚠️ **This is the guard that keeps a fence off the middle of the road.** A
    1.6x-widened opposed pair merges into one surface, `surface.py` stops
    drawing the swallowed kerbs, and a railing joined to one of those is a fence
    standing in traffic. The ranges are the surface stage's own answer, read
    from its manifest rather than recomputed here.
    """
    kept = [(start_m, end_m)]
    for low, high in ribbon.hidden.get(side, []):
        split: list[tuple[float, float]] = []
        for piece_start, piece_end in kept:
            if high <= piece_start or low >= piece_end:
                split.append((piece_start, piece_end))
                continue
            if piece_start < low:
                split.append((piece_start, low))
            if high < piece_end:
                split.append((high, piece_end))
        kept = split
    return kept


def _draw_run(
    stands: list[Placement],
    ribbon: Ribbon,
    klass: RailingClass,
    side: str,
    start_cell: int,
    stop_cell: int,
    code: str,
    sample_m: float,
    report: RailingReport,
    occupied: dict[int, dict[str, int]] | None = None,
    *,
    min_station_gap_m: float,
    fold_tolerance_deg: float,
    bend_report_deg: float,
) -> None:
    """One merged run of one class, clipped to the ribbon and to its drawn kerb.

    Every bar and dimension comes off `klass`; the four floats passed beside it
    are the block's, taken as floats rather than as the whole `Railings` so the
    signature states that split instead of a paragraph having to. `sample_m` is
    the cell pitch this run's extent is expressed in; `min_station_gap_m` and
    `fold_tolerance_deg` are `_distinct`'s and `_folded`'s bars, and they are
    shared for the same reason the join is — they are properties of the offset
    ribbon, which every class stands on, and not of what is being drawn on it.
    `bend_report_deg` is `_tile`'s.

    Since `P5-5` a run appends panel stands to `stands` rather than strips to a
    builder — see `_tile`.

    `occupied` is the run's own cell table, used only to count the metres drawn
    across bridged gaps — see `_bridged_m`. Optional so a test can drive one run
    without building one.
    """
    report_class = report.klass(klass.id)
    report_class.runs += 1
    published_start = start_cell * sample_m
    published_end = (stop_cell + 1) * sample_m
    if published_end - published_start < klass.min_run_m:
        report_class.runs_dropped += 1
        report_class.metres_dropped_short += published_end - published_start
        return

    start_m = published_start - ribbon.trim_start_m
    end_m = published_end - ribbon.trim_start_m
    clipped_start = min(max(start_m, 0.0), ribbon.length_m)
    clipped_end = min(max(end_m, 0.0), ribbon.length_m)
    report_class.metres_outside_ribbon += (end_m - start_m) - (clipped_end - clipped_start)
    if clipped_end - clipped_start <= 0.0:
        return

    visible = _visible(ribbon, side, clipped_start, clipped_end)
    report_class.metres_on_buried_kerb += (clipped_end - clipped_start) - sum(
        high - low for low, high in visible
    )

    drawn: list[tuple[float, float]] = []
    for low, high in visible:
        if high - low < klass.min_run_m:
            # A sliver left between two buried stretches is a panel, not a
            # fence. Counted apart from the short-run refusals above because it
            # is measured in ribbon metres and they are measured in published
            # ones.
            report_class.metres_dropped_sliver += high - low
            continue
        at = np.arange(low, high, klass.station_m)
        at = np.append(at, high) if at[-1] < high else at
        plan = np.empty((len(at), 2))
        deck = np.empty(len(at))
        for row, distance in enumerate(at):
            plan[row], deck[row] = _station(ribbon, klass.id, side, float(distance))

        kept = _distinct(plan, min_station_gap_m)
        report_class.stations_merged += int(len(plan) - kept.sum())
        if kept.sum() < 2:
            # Every station of this piece is one place, so there is no fence
            # line to draw along. Counted apart from the slivers rather than
            # folded into them: a sliver is a short piece of real fence and this
            # is a piece with no extent on the drawn rail at all, and the two
            # would want opposite fixes. 0 in this region and reachable, so
            # mutation-check it rather than reading its value.
            report_class.metres_dropped_collapsed += high - low
            continue
        at, plan, deck = at[kept], plan[kept], deck[kept]

        facing, folded, unfolded = _unfold(
            _facing(plan, ribbon, at), plan, ribbon, at, fold_tolerance_deg
        )
        report_class.stations_folded += folded
        report_class.stations_unfolded += unfolded
        tiled_m = _tile(stands, _Piece(plan, deck, facing), klass, report_class, bend_report_deg)
        drawn.append((low, high))
        report_class.drawn_m += tiled_m
        report_class.drawn_m_by_type[code] = report_class.drawn_m_by_type.get(code, 0.0) + tiled_m
        if side == NEARSIDE:
            report_class.drawn_m_nearside += tiled_m

    if occupied is not None:
        report_class.metres_bridged += _bridged_m(
            drawn, occupied, start_cell, stop_cell, ribbon, sample_m
        )


class _Piece(NamedTuple):
    """One visible piece of a run, resolved: where its stations stand, the deck
    under each, and the direction each faces after `_unfold`. What `_draw_run`
    hands `_tile`, as one thing rather than three parallel arrays."""

    plan: np.ndarray
    deck: np.ndarray
    facing: np.ndarray


def _tile(
    stands: list[Placement],
    piece: _Piece,
    klass: RailingClass,
    report: ClassReport,
    bend_report_deg: float,
) -> float:
    """Lay one visible piece of run as rigid panels; returns the metres of panel laid.

    🔴 **`round(length / panel_m)` panels, centred on the piece, never one
    stretched** (`P5-5`). A panel is a standard unit and a run is a whole
    number of them, so a piece's ends move by at most half a panel each — the
    residual is `metres_snapped` — and a piece shorter than half a panel lays
    none and is snapped away whole. Centred rather than left-aligned so the
    residual is split between the two ends instead of piled at one.

    Each panel takes its **yaw from the chord** of the fence line under it and
    its **pitch from the deck** at that chord's two ends, so a panel lies along
    the piece rather than across a bend and along the grade rather than
    stepping. Which way the panel faces comes from the run's own `facing` at
    the panel's centre — the direction `_unfold` settled — so the road is on
    the panel's east whichever way the chord happened to run.

    ⚠️ **The joints are counted, never closed.** Two rigid panels meeting at an
    angle open a wedge between their far faces of `2 x thickness x tan(a / 2)`;
    it is recorded at every joint and a joint past `bend_report_deg` is a
    `bend`. Turning or stretching a panel to hide the wedge would be `Q54`'s
    invented fence at a second layer.
    """
    along = plan_lengths_2d(piece.plan)
    total = float(along[-1])
    width = klass.panel_m
    # `floor(x + 0.5)`, not `round`: Python rounds a half to even, so a piece
    # of exactly 2.5 panels would lay 2 and one of 3.5 would lay 4.
    count = int(np.floor(total / width + 0.5))
    report.metres_snapped += abs(total - count * width)
    if count == 0:
        return 0.0
    report.panels += count
    offset = 0.5 * (total - count * width)

    # The `count + 1` panel boundaries and the `count` centres, each sampled
    # once: a boundary is one panel's head and the next one's tail. The
    # boundaries clamp to the piece — a snapped-out end panel takes its chord
    # over what is there — and a centre never needs to, because the residual is
    # under half a panel by construction.
    edges = np.clip(offset + np.arange(count + 1) * width, 0.0, total)
    centres = offset + (np.arange(count) + 0.5) * width
    edge_x = np.interp(edges, along, piece.plan[:, 0])
    edge_z = np.interp(edges, along, piece.plan[:, 1])
    edge_y = np.interp(edges, along, piece.deck)
    centre_x = np.interp(centres, along, piece.plan[:, 0])
    centre_z = np.interp(centres, along, piece.plan[:, 1])
    centre_y = np.interp(centres, along, piece.deck)
    # Sign only, below: which side of the chord the road is on. Interpolated
    # between two unit facings it shrinks but cannot cross zero unless the two
    # differ by a right angle, which `_unfold` has already repaired.
    toward_x = np.interp(centres, along, piece.facing[:, 0])
    toward_z = np.interp(centres, along, piece.facing[:, 2])

    axes: list[np.ndarray] = []
    for index in range(count):
        chord = np.array([edge_x[index + 1] - edge_x[index], edge_z[index + 1] - edge_z[index]])
        length = float(np.hypot(*chord))
        axis = chord / length if length > 0.0 else np.array([0.0, -1.0])
        y_tail, y_head = float(edge_y[index]), float(edge_y[index + 1])
        # The road must lie to the panel's right — `+X` in the unit's frame —
        # and `right` of a heading `(sin h, -cos h)` is `(cos h, sin h)`.
        right = np.array([-axis[1], axis[0]])
        if toward_x[index] * right[0] + toward_z[index] * right[1] < 0.0:
            axis = -axis
            y_tail, y_head = y_head, y_tail
        stands.append(
            placement(
                klass.id,
                (float(centre_x[index]), float(centre_y[index]), float(centre_z[index])),
                bearing_deg(axis),
                pitch_deg=pitch_between(y_head - y_tail, length),
            )
        )
        axes.append(axis)

    for previous, axis in itertools.pairwise(axes):
        # Unsigned, as lines: which way each panel's north points was decided
        # by the road side above, and a bend is a bend whichever way its two
        # panels were stood.
        angle = float(np.degrees(np.arccos(min(1.0, abs(float(np.dot(previous, axis)))))))
        report.joints += 1
        report.joint_gap_m.append(2.0 * klass.thickness_m * float(np.tan(np.radians(0.5 * angle))))
        if angle > bend_report_deg:
            report.bends += 1
    return count * width


def _bridged_m(
    drawn: list[tuple[float, float]],
    occupied: dict[int, dict[str, int]],
    start_cell: int,
    stop_cell: int,
    ribbon: Ribbon,
    sample_m: float,
) -> float:
    """Drawn metres standing where the source published no railing.

    ⚠️ **`merge_runs` bridges gaps up to `bridge_gap_m`, and those metres are
    drawn without ever having been sampled.** Inherited from `kerbside.py`, and
    right for the same reason — a break shorter than a car is a digitising
    artefact rather than a gap in a fence — but this stage argues that every
    metre it draws is accounted for, and without this counter the partition is
    out by 400 m in Wan Chai with nothing saying so.

    Exact rather than estimated: only the part of an unsampled cell that
    survived the ribbon clip and the buried-kerb cut is counted, which is why
    it takes the drawn ranges rather than the run's own extent.
    """
    bridged = 0.0
    for cell in range(start_cell, stop_cell + 1):
        if cell in occupied:
            continue
        low = cell * sample_m - ribbon.trim_start_m
        high = low + sample_m
        for start, stop in drawn:
            bridged += max(0.0, min(stop, high) - max(start, low))
    return bridged


def _distinct(plan: np.ndarray, min_gap_m: float) -> np.ndarray:
    """Mask of the stations that are their own place on the fence line (`Q112`).

    🔴 **Two stations at one point are not a panel, and the slab is what made
    that visible.** `_station` interpolates in the *centreline's* parameter, so
    a duplicated ribbon vertex — or a vertex the junction trim lands exactly on
    — puts two stations at the same plan point with two different `_facing`
    directions. As a sheet that quad has no area and `MIN_TWICE_AREA_M2` deleted
    it silently. As a slab it does: the far face is `plan - facing x thickness`,
    so two different facings at one point pull the far rail apart and generate a
    panel across the fence out of nothing, wound however the two facings happen
    to differ. `e480`'s bollard row and `e530`'s CRAIL2 are three of `Q112`'s
    nine survivors between them.

    Greedy from the first station, so the kept ones are at least `min_gap_m`
    apart along the drawn line and the run keeps the place it starts at.

    ⚠️ **This is not the collapse bar moved earlier.** `MIN_TWICE_AREA_M2` is a
    property of a triangle and this is a property of the fence — 27 steps of
    5,532 are under a centimetre in this region against 19 at exactly zero, and
    the eight in between are the ones the area bar was letting through.
    """
    keep = np.zeros(len(plan), dtype=bool)
    if len(plan) == 0:
        return keep
    keep[0] = True
    last = plan[0]
    for index in range(1, len(plan)):
        if float(np.hypot(*(plan[index] - last))) > min_gap_m:
            keep[index] = True
            last = plan[index]
    return keep


def _folded(plan: np.ndarray, ribbon: Ribbon, at: np.ndarray, tolerance_deg: float) -> np.ndarray:
    """Per step, whether the offset rail has doubled back on its own centreline.

    🔴 **The measurement that answers `Q112`'s open question.** Around a tight
    bend the fence stands on the *inside* of the turn, so equal steps in the
    centreline's parameter map to unequal — and occasionally reversed — steps on
    the offset rail: at `e530` CRAIL2 the centreline turns through most of a
    right angle in 2.7 m, and two consecutive stations 0.44 m apart on the rail
    span 1.97 m of centreline **at 78.19 degrees to it**. The offset has folded,
    and where it has, `_facing`'s direction back to the road is not across the
    fence at all — it runs along it, which is the state `Q112` recorded and
    could not name.

    ⚠️ **The chord stays the CENTRELINE's although `_facing` aims at
    `Ribbon.middle` since `P3-35d`, and that is not an oversight**: a fold is a
    property of the parameter the stations were interpolated in, which is the
    centreline's (`_station`), and the middle is itself an offset line that can
    fold on the inside of the same bend.

    Measured against the centreline chord over the **same parameter span** the
    step was interpolated from, so it is a property of the two published lines
    and not of the winding. ⚠️ **That independence is the whole point**: keying
    the repair on the fence's squareness would be keying it on `facing_away`'s
    own predicate, and the counter would then read 0 by construction — `Q58`'s
    trap, and the reason `Q112` refused the two cheap escapes. The two orderings
    genuinely differ: `e434` and `e439` fold at 0.00 degrees while sitting at
    0.84 squareness, and `e357` is the other way round.

    ⚠️ **A step with no chord to be judged against is folded**, because a step
    that spans no centreline has no direction of its own to defend.

    The population over this region is 4 steps of 5,532 at 30 degrees and 3 at
    45-60, against a p50 of **0.00** and a p99 of 2.65 — a plateau, which is
    what `Q72` asked of a rule with one free value and did not get.
    """
    centre = np.column_stack(
        [
            np.interp(at, ribbon.along, ribbon.points[:, 0]),
            np.interp(at, ribbon.along, ribbon.points[:, 2]),
        ]
    )
    step = plan[1:] - plan[:-1]
    chord = centre[1:] - centre[:-1]
    step_m = np.hypot(step[:, 0], step[:, 1])
    chord_m = np.hypot(chord[:, 0], chord[:, 1])
    judged = (step_m > 0.0) & (chord_m > 0.0)
    cosine = np.zeros(len(step))
    cosine[judged] = np.clip(
        (step[judged] * chord[judged]).sum(axis=1) / (step_m[judged] * chord_m[judged]), -1.0, 1.0
    )
    return ~judged | (cosine < float(np.cos(np.radians(tolerance_deg))))


def _unfold(
    facing: np.ndarray, plan: np.ndarray, ribbon: Ribbon, at: np.ndarray, tolerance_deg: float
) -> tuple[np.ndarray, int, int]:
    """`_facing`, with the folded stations taking a facing from along the run.

    🔴 **`Q112`'s answer, and it is a rule about runs rather than about quads.**
    A fence has continuity: where the offset has folded (`_folded`) the
    direction `_facing` reads says nothing about which side of that panel the
    road is on, but the stations that still have an unfolded step do, and they
    are the same fence. So a station **every** one of whose steps folds — which
    at the end of a run means its single step — takes the facing of the nearest
    station that has one.

    🔴 **"Every step", not "any step", and the difference is measured.** A
    station that also bounds an unfolded step has a run direction of its own,
    and its own facing is the one the good panel beside it needs: marking both
    ends of a folded step instead repaired `e642` CRAIL1's station 18, whose
    facing was serving its own panel perfectly, and drove that panel's far face
    to **-0.55**. The fence there pivots almost in place through 90 degrees
    while the road turns around it, so a donor two stations away is 30 degrees
    wrong. `e530`'s station 0 is the opposite case — it opens the run *on* the
    folded step, so it has no direction of its own at all.

    🚫 **What this deliberately is not.** It does not drop the triangles and it
    does not wind each quad to whatever normal it was handed — both drive
    `facing_away` to 0 *by construction*, which is the one counter that can see
    this layer built backwards (`Q58`; the tramway shipped 5,111 of 5,112
    triangles facing the ground exactly that way). The repaired facing is a
    measured direction copied from a real neighbour, so it can still disagree
    with the quad it is given to, and the counter still grades the outcome.

    🚫 **Nor is it a re-stationing.** The fold is caused by `_station`
    interpolating in the centreline's parameter, and that choice is defended
    where it is made — it is what puts a station exactly on the edge being
    drawn. Re-parameterising on the rail would move every station on every bend
    in the region to repair a handful, which is not proportionate.

    Returns the facing, the number of stations found folded, and the number
    actually repaired. The two are published apart because a run with no
    unfolded station anywhere has no donor, keeps its own facings, and would
    otherwise be a silent no-op.
    """
    folded = _folded(plan, ribbon, at, tolerance_deg)
    # A step off the end of the run is folded: it is not a direction this
    # station could have used, which is the same standing as one that folds.
    arriving = np.concatenate([[True], folded])
    leaving = np.concatenate([folded, [True]])
    bad = arriving & leaving
    if not bad.any() or bad.all():
        return facing, int(bad.sum()), 0

    donors = np.flatnonzero(~bad)
    repaired = facing.copy()
    for index in np.flatnonzero(bad):
        repaired[index] = facing[donors[int(np.argmin(np.abs(donors - index)))]]
    return repaired, int(bad.sum()), int(bad.sum())


def _facing(plan: np.ndarray, ribbon: Ribbon, at: np.ndarray) -> np.ndarray:
    """Unit direction, per station, from the fence back toward the road's middle.

    Derived from the two lines rather than from the fence's own heading: at a
    mitre the fence and the road are not parallel. 🔴 **The middle of the ROAD
    (`Ribbon.middle`), not the centreline** — they are one line on a symmetric
    road, and on one lying wholly to one side of its centreline the centreline
    is BEHIND the fence nearer it.

    ⚠️ **Right except where the offset has folded**, which is `_unfold`'s
    business and is measured rather than assumed — see `_folded` for what that
    means and why it is not this function's job to notice.
    """
    middle = np.column_stack(
        [
            np.interp(at, ribbon.along, ribbon.middle[:, 0]),
            np.interp(at, ribbon.along, ribbon.middle[:, 1]),
        ]
    )
    across = middle - plan
    length = np.hypot(across[:, 0], across[:, 1])
    unit = across / np.where(length > 0.0, length, 1.0)[:, None]
    return np.column_stack([unit[:, 0], np.zeros(len(unit)), unit[:, 1]]).astype(np.float32)
