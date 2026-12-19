"""The arrows as laid, read back: stacking, rows abreast and the lane count.

`arrows.py` records a `_Laid` per arrow it places and grades the lot here.
⚠️ `_row_reading` is one side of a grader pair with
`carriageway._row_reading` (`Q126`): this module never imports
`pipeline.carriageway`, and `tests/test_grader_copies.py` holds it to that.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Callable, Iterator
from typing import NamedTuple

import numpy as np

from pipeline.arrow_report import ArrowReport
from pipeline.drawnroad import Ribbon


class _Laid(NamedTuple):
    """One arrow as it was actually placed, for the stacking and row checks.

    ⚠️ **`slot_at` and `lane` are the SLOT `_lane_of` chose; `along_m` and
    `offset_m` are where the publisher put it.** The two are different
    populations and the row reading needs the second — see `_count_rows`.
    Since `P3-36` the arrow is drawn at `placed`, which is the published
    position unless the slot had to carry it (`_placed_offset`).
    """

    slot_at: np.ndarray
    edge: int
    lane: int
    movements: tuple[str, ...]
    length_m: float
    # Distance along the host edge, and the published offset across it. Both
    # are the *unregistered* figures, before the lane snap.
    along_m: float
    offset_m: float
    # Pointing against the host edge's own direction — reachable only on a
    # two-way edge, since `against_one_way` refuses it on a one-way one. What
    # splits a row into the two flows (`Q126`).
    backward: bool = False
    placed: np.ndarray | None = None


def _count_overlapping(laid: list[_Laid], report: ArrowReport) -> None:
    """Pairs of arrows drawn on top of each other, by `_count_stacked`'s own bar."""
    edges: dict[int, list[_Laid]] = defaultdict(list)
    for arrow in laid:
        if arrow.placed is not None:
            edges[arrow.edge].append(arrow)
    for host in edges.values():
        for a, b in itertools.combinations(host, 2):
            if float(np.hypot(*(a.placed - b.placed))) < 0.5 * min(a.length_m, b.length_m):
                report.overlapping_drawn += 1


def _count_stacked(laid: list[_Laid], report: ArrowReport) -> None:
    """Pairs of drawn arrows that landed on top of each other.

    Why this stage needs the counter at all is on `ArrowReport.stacked_pairs`.

    ⚠️ **The bar is derived, not authored**: half the shorter glyph's own
    length, because two arrows whose centres are closer than that overlap for
    certain whatever their headings. Same lane of the same edge, so arrows in
    adjacent lanes and arrows repeated along a lane are not counted.
    """
    # ⚠️ **`(edge, lane)` is the gate, so grouping on it first is exact rather
    # than an approximation.** Measured 9.3 ms to 0.38 ms here and 1.47 s to
    # 41 ms at ten thousand arrows; Wan Chai is 1.5 km² and the second city is
    # the business case, so the scaling is the reason rather than today's number.
    # ⚠️ **Unlike `lamps._merge`, which declines the same
    # kind of reduction**: that needs a uniform cell hash over a continuous
    # radius and is left because `read_*` pushes the region bbox into OGR. Here
    # the classes are discrete and already computed, so there is nothing to
    # decline.
    lanes: dict[tuple[int, int], list[_Laid]] = defaultdict(list)
    for arrow in laid:
        lanes[(arrow.edge, arrow.lane)].append(arrow)

    for slot in lanes.values():
        for a, b in itertools.combinations(slot, 2):
            if float(np.hypot(*(a.slot_at - b.slot_at))) >= 0.5 * min(a.length_m, b.length_m):
                continue
            report.stacked_pairs += 1
            if a.movements != b.movements:
                report.stacked_disagreeing += 1


def _runs(arrows: list[_Laid], key: Callable[[_Laid], float]) -> Iterator[list[_Laid]]:
    """Split arrows into runs whose neighbours sit within half a glyph of each other.

    ⚠️ **The bar is derived, not authored**, and it is `_count_stacked`'s: half
    the shorter glyph's own length, the distance at which two symbols would
    overlap if they shared a lane. `Q94` read the region with an asserted 1.6 m
    and nothing behind it. One bar serves both axes — along the road it separates
    two *rows*, across it two *lanes* — so there is one free value here rather
    than two, and it is not free.

    ✅ **Swept rather than argued** (`Q72` rejected a pairing rule whose count ran
    8 -> 29 -> 49 -> 80 over a free radius). Over the 4 m glyph:

        bar    1.00 m  1.50  2.00  2.50  3.00  4.00
        more       28    30    30    30    24     0
        at four     9     9     9     9     3     0

    Flat across 1.50-2.50 with the shipped 2.00 in the middle of it, and the
    plateau ends exactly where the bar passes **3.0 m** — TPDM 4.3.9.8's
    narrowest through lane — because past that it merges two real lanes into
    one. The collapse is the bar meeting a published dimension, not a tuning
    cliff.
    """
    # ⚠️ **Guarded although no caller can reach it today.** `_count_rows` groups
    # into a `defaultdict` it only ever appends to, and this function never
    # yields an empty run, so both call sites hand it something. That is a
    # caller's invariant rather than this function's, and the refactors that
    # would break it are ordinary ones — filtering `laid` before grouping, or
    # seeding a key per ribbon so arrow-less edges report 0.
    ordered = sorted(arrows, key=key)
    if not ordered:
        return
    run = [ordered[0]]
    for previous, arrow in itertools.pairwise(ordered):
        if key(arrow) - key(previous) >= 0.5 * min(previous.length_m, arrow.length_m):
            yield run
            run = []
        run.append(arrow)
    yield run


def _count_rows(laid: list[_Laid], ribbons: dict[int, Ribbon], report: ArrowReport) -> None:
    """The lane count each edge's own arrows state (`Q94`).

    A row of turn arrows *across* a carriageway is a lane count written down by
    the publisher rather than derived from anything — `e505` STEWART ROAD
    carries left | left-or-right | right at one station, which is a three-lane
    approach stated. That makes this the one lane count in the bundle owing
    nothing to a width, and therefore the only thing able to grade one.

    🔴 **Clustered on the PUBLISHED offset, never on the placed one.** The lane
    snap is the quantity under test; grouping on where an arrow was *drawn*
    would report `ribbon.lanes` back to itself and read as agreement whatever
    the graph said — `Q72`'s tautology, which certified a whole region's signs
    as correct while every one faced the wrong way.

    ⚠️ **An edge's count is the widest row it carries, not its rows averaged.**
    A carriageway that holds three arrows abreast has three lanes at that
    station whatever the rest of it is painted with, and a mean would let a long
    edge with one marked junction read as two.

    🔴 **On a two-way edge the row is read BY DIRECTION (`Q126`)** —
    `carriageway._row_reading`'s rule, restated: each run across the road is a
    lane and its arrows say which flow it carries, so two forward arrows
    abreast are two forward lanes *plus the one the other flow cannot be
    without*, three in all, and the split is `max(forward, 1)`. A run pointing
    both ways at once states no split. "Widest" is by the count stated, then by
    arrows painted. ⚠️ An edge no ribbon covers is read as one-way, which is the
    reading that adds nothing.
    """
    by_edge: dict[int, list[_Laid]] = defaultdict(list)
    for arrow in laid:
        by_edge[arrow.edge].append(arrow)

    for edge, arrows in by_edge.items():
        ribbon = ribbons.get(edge)
        two_way = ribbon is not None and not ribbon.one_way
        # Rows along the edge, then lanes across each row, on the same bar.
        _, widest, forward = max(
            (_row_reading(row, two_way=two_way) for row in _runs(arrows, _along)),
            key=lambda reading: (reading[1], reading[0]),
        )
        report.implied_lanes[edge] = widest
        if forward is not None:
            report.implied_lanes_forward[edge] = forward
        if ribbon is not None and widest > ribbon.lanes:
            report.edges_implying_more_lanes += 1


def _row_reading(row: list[_Laid], *, two_way: bool) -> tuple[int, int, int | None]:
    """What one row of arrows abreast states: `(painted, lanes, forward)`.

    `painted` is how many stand abreast, `lanes` the count that states, and
    `forward` its forward share — `None` on a one-way edge and on a run that
    points both ways. ⚠️ Deliberately the tuple and not `carriageway.LaneRow`:
    this stage is the second implementation, and the one check on the pair is
    that they agree without sharing a line.
    """
    lanes = list(_runs(row, _offset))
    painted = len(lanes)
    if not two_way:
        return painted, painted, None
    forward = backward = 0
    for lane in lanes:
        against = [arrow.backward for arrow in lane]
        if not any(against):
            forward += 1
        elif all(against):
            backward += 1
    if forward + backward != painted:
        return painted, painted, None
    return painted, max(forward, 1) + max(backward, 1), max(forward, 1)


def _grade_against_the_graph(graph: dict, report: ArrowReport) -> None:
    """Diff this stage's lane row against `carriageway.py`'s (`Q94`).

    🔴 **The only check on a measurement the region implements twice.** That
    stage needs the row before any ribbon exists, and cannot import this module
    — `arrows` imports `roads`, `roads` imports `carriageway` — so the
    clustering is written out a second time there. `carriageway_margin.py`
    against `pipeline/carriageway.py` is the same arrangement one dimension
    over, and the rule is the same: **they are expected to agree and a
    divergence is a finding**, never something to reconcile by importing one
    into the other.

    ⚠️ **Graded only where that stage PUBLISHED a row**, not across all 306
    arrow-carrying edges. It refuses rows this stage keeps — a row of a single
    arrow, a row falling outside its own width bracket — so the two disagree
    there by design, and a counter spanning both populations would report that
    design as a defect. On an edge it published, `lanes` **is** the row it read,
    so anything but 0 here means the two clusterings diverged.
    """
    for edge in graph["edges"]:
        edge_id = int(edge["id"])
        # 🔴 **The split is graded wherever the count agrees (`Q126`)**, not
        # only where the count was published from a row: `roads.py` publishes
        # a row's split on any two-way edge whose count the row reaches,
        # authored or measured, so on every such edge `lanes_forward` **is**
        # the row's forward share and anything else is the two clusterings
        # disagreeing about which way an arrow points.
        forward = report.implied_lanes_forward.get(edge_id)
        if forward is not None and report.implied_lanes.get(edge_id) == int(edge["lanes"]):
            report.lanes_split_published += 1
            if edge["lanes_forward"] != forward:
                report.lanes_split_disagreement += 1
        # `arrows_unmeasured` is a row's count published without a bracket
        # (`Q130`) — the same reading, so the same grade.
        if str(edge.get("lanes_source")) not in ("arrows", "arrows_unmeasured"):
            continue
        report.lanes_row_published += 1
        if report.implied_lanes.get(edge_id) != int(edge["lanes"]):
            report.lanes_row_disagreement += 1


def _along(arrow: _Laid) -> float:
    return arrow.along_m


def _offset(arrow: _Laid) -> float:
    return arrow.offset_m
