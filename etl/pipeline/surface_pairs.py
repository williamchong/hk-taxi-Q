"""Opposed pairs: `_read_offside`, `_opposed_gaps` and the gap between two ribbons.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from pipeline.config import FORWARD, RoadSurface
from pipeline.geometry import edge_distances
from pipeline.gltf import normalise
from pipeline.surface_codec import _WIDTH, MARKING_CENTRE_MAX
from pipeline.surface_model import _Edge
from pipeline.surface_report import SurfaceReport


def _read_offside(
    edges: list[_Edge], style: RoadSurface, report: SurfaceReport
) -> dict[tuple[int, int], float]:
    """What each edge's offside boundary actually is, once every ribbon exists.

    Returns the mutual opposed pairs it found, by **list position**, for
    `build_region` to publish against the graph's own ids (`Q125`).

    Two questions with one answer between them, and neither can be asked of an
    edge on its own — which is why this runs after `_hide_buried_kerbs` rather
    than in `_prepare`.

    **Is `U = lanes` a kerb?** On an ordinary street, yes. On one half of a dual
    carriageway drawn as an opposed pair it is the middle of the road, and a
    kerbside double yellow put there is a no-stopping line down the centre of a
    street — the loudest way to be wrong about a marking. `_hide_buried_kerbs`
    has already decided this for its own purposes: a kerb it declined to draw is
    one lying inside a neighbour's carriageway. Reusing its verdict rather than
    re-deriving one is the point; a second geometric test would be a second thing
    to keep in step, and this one is already graded by the kerb it hides.

    ⚠️ **`.all()` rather than a share, because the codec cannot say more.** The
    carriageway is one strip carrying one code, so this is a per-edge summary of
    a per-segment answer and the conservative reading is the only honest one.
    Measured on Wan Chai it costs 10 two-way edges their offside line to partial
    burial and buys 280 one-way edges theirs, which is why it is worth the
    coarseness.

    **Where do the two flows meet?** Midway between the two *centrelines*, which
    an edge cannot see from its own lane coordinate — the ribbons overlap, so
    both edges' `U = lanes` sit inside the other's carriageway rather than at the
    join. Published as `centre_step`, in sixteenths of a lane beyond the
    centreline.

    🔴 **Pairs are found geometrically, and shared endpoints found six of them.**
    `P1-4` recorded the endpoint rule as a lower bound and it was a far lower one
    than "lower bound" suggests: Road Network v2 gives each carriageway of a dual
    road its own nodes, so the two halves share a node where they meet a junction
    and almost never share both. **12 of this region's 621 one-way level-0 edges**
    matched, and the other 609 drew two overlapping ribbons with nothing between
    the flows — which is what a player sees from the driving seat on HARBOUR ROAD
    and on every other dual carriageway here. `_opposed_gaps` is what replaced it.

    ⚠️ **A missed pair still costs the centre line and never a yellow line down
    the middle of a road**, and that is unchanged: the two markings rest on
    different tests. The kerbside yellow needs only `offside_kerb`, which comes
    from the buried-kerb geometry above and is decided whether or not a pair was
    identified.
    """
    gaps = _opposed_gaps(edges, style, report)
    pairs: dict[tuple[int, int], float] = {}

    for index, edge in enumerate(edges):
        # `None` means the pass had nothing to say. It is unreachable for an edge
        # that draws — `_shape` sets `lip_right` beside `right` — and the reading
        # that matches it is "no neighbour objected", so the kerb stands.
        edge.offside_kerb = edge.kerb_right is None or bool(edge.kerb_right.all())

        vote = gaps.get(index)
        if vote is None:
            continue
        gap = vote.gap_m
        report.opposed_pair_ends += 1
        # 🔴 **Collected before the range guard below, and that is deliberate.**
        # `centre_step` is what the *shader* can draw and `steps < 8 * lanes` is
        # what its lane coordinate can reach; the geometry `roadmarks.py` draws
        # between two centrelines has no such limit, because it is not expressed
        # in either half's lane coordinate. Collecting after the guard would hide
        # a pair from the fallback for a reason that does not apply to it.
        # ⚠️ Once per pair, by list position, so the unordered key is what
        # de-duplicates the two ends rather than a caller remembering to.
        pairs[(min(index, vote.partner), max(index, vote.partner))] = gap

        steps = round((gap / 2.0) / _u_metres(edge) * 16.0)
        # ⚠️ **Bounded by the carriageway, not by the field.** Six bits reach 3.94
        # lanes, but a join is only *visible* while `lanes/2 + steps/16 < lanes`,
        # i.e. `steps < 8 * lanes`. A pair separated by more than its own width
        # passes a field-range check, publishes, and draws nothing — which is the
        # failure this first shipped with, found by looking at a frame rather
        # than by a check. Zero is refused for its own reason: a measured
        # separation of nothing is a measurement that did not work.
        if not 0 < steps < min(8 * edge.lanes, MARKING_CENTRE_MAX):
            report.opposed_pairs_unpublishable += 1
            continue
        edge.centre_step = steps + 1

    return pairs


class _Ribbon(NamedTuple):
    """One one-way ribbon as the opposed-pair search sees it.

    ⚠️ **Scalars, not the `(2,)` arrays they were read from, and that is measured
    rather than preferred.** The filter in `_opposed_gaps` runs over every ordered
    pair of one-way ribbons — **387,122** on this region — and throws away 99.8%
    of them, so what it costs is numpy's per-call dispatch and not the geometry it
    guards. The identical loop reading `np.ndarray` bounds and taking `.any()`
    ran **395 ms** against **34 ms** here, while `edge_distances` — the thing being
    guarded — costs **30 ms** in total. Bundling them in one tuple rather than four
    dicts is the same move for the same reason: one lookup per candidate.
    """

    plan: np.ndarray
    # Unit chord, and zero where the ribbon has none — a loop edge, whose two ends
    # coincide. Zero fails every anti-parallel test rather than passing it, which
    # is the right way round: a ribbon with no direction has no opposed half.
    ux: float
    uz: float
    low_x: float
    low_z: float
    high_x: float
    high_z: float


class _Vote(NamedTuple):
    """One ribbon's chosen opposed half, and how far away it runs."""

    partner: int
    gap_m: float


def _opposed_gaps(
    edges: list[_Edge], style: RoadSurface, report: SurfaceReport
) -> dict[int, _Vote]:
    """Each opposed half's partner and how far apart the two run, by list position.

    ⚠️ **The partner travels with the gap since `Q125`, and it is the same
    vote.** `_read_offside` needs only the separation, because the shader's join
    is an offset from the edge's own centreline; `roadmarks.py` draws the join
    as geometry where no survey line covers it, and a line between two
    carriageways cannot be built from a distance alone. Returning the `_Vote`
    rather than a second search is what keeps the two consumers on one pairing.

    A one-way ribbon's partner is the one-way ribbon at the same elevation level
    that runs **anti-parallel** to it and lies **inside its own drawn width** —
    nearest first, and only where the two choose each other.

    🔴 **The search distance carries no knob, because it is the publish guard
    read backwards.** `_read_offside` puts the join at `gap / 2` metres offside of
    the centreline and refuses anything the ribbon cannot show, which is
    `steps < 8 * lanes`; substituting `_u_metres` reduces that to `gap` under the
    drawn width exactly. So a candidate further away than this could never have
    published, and bounding the search by it adds no value that was not already
    in the range check. `Q72` rejected a pairing rule built on a free radius whose
    count ran 8 → 29 → 49 → 80 as the radius went 10 → 30 m; there is no radius
    here to sweep.

    ⚠️ **`reach` is each edge's OWN width, so the bound is one-sided per vote** —
    A can reach B while B cannot reach A. Mutuality is what closes it: the
    effective bound on a published pair is `min(reach_a, reach_b)`, and that is
    intended rather than incidental, because the join has to be visible on both.

    ⚠️ **The one free value is the angle, so it is config and it is swept** —
    `roads.surface.opposed_pair_bearing_deg`, with the sweep pasted beside it in
    `hong_kong.yaml`. It is deliberately a second value from
    `carriageway_survey.width_bounds.pair_bearing_tolerance_deg`; see the field.

    🔴 **Mutual, and that is not tidiness.** Each half computes the join in its
    own lane coordinate, so two halves naming different partners name different
    lines — the 3.9 m double line `P3-12` shipped on FLEMING ROAD and then
    removed. `opposed_pairs_one_sided` counts the votes that were not returned,
    so a rule that started matching one way only shows up as a number rather than
    as a pair of lines nobody is looking at.

    ⚠️ **Anti-parallel is measured on the ribbon chord, not on the published
    polyline.** Both halves of a pair bend together, so the chord is enough; what
    it must not be is the untrimmed centreline, because a pair found by geometry
    has no shared node to be dragged toward and the trims are what the gap below
    is measured over.
    """
    plans: dict[int, np.ndarray] = {}
    for index, edge in enumerate(edges):
        # `_Edge` carries the published direction verbatim, so this asks the
        # ribbons rather than taking a second list to keep in step with them.
        if edge.direction != FORWARD:
            continue
        plan = _ribbon_plan(edge)
        if plan is not None and len(plan) >= 2:
            plans[index] = plan

    # One `normalise` over every chord rather than a helper per ribbon: the zero
    # row it promises to leave at zero is exactly what a loop edge needs, and
    # `reshape` is what keeps the empty region a `(0, 2)` rather than a `(0,)`.
    order = list(plans)
    chords = np.array([plans[index][-1] - plans[index][0] for index in order]).reshape(-1, 2)
    ribbons = {
        index: _Ribbon(
            plans[index],
            float(unit[0]),
            float(unit[1]),
            float(plans[index][:, 0].min()),
            float(plans[index][:, 1].min()),
            float(plans[index][:, 0].max()),
            float(plans[index][:, 1].max()),
        )
        for index, unit in zip(order, normalise(chords), strict=True)
    }
    # Anti-parallel within the tolerance is a dot product at or below `-cos`,
    # which is one multiply per candidate against an `arccos`.
    limit = -float(np.cos(np.radians(style.opposed_pair_bearing_deg)))
    # Keyed on the unordered pair, because `_pair_gap_m` is symmetric by
    # construction and both orderings are reached: 871 calls over 444 distinct
    # pairs on this region, so half of them were recomputation.
    measured: dict[tuple[int, int], float] = {}

    votes: dict[int, _Vote] = {}
    for index, here in ribbons.items():
        edge = edges[index]
        # 🔴 **The drawn width plus ONE KERB, and the kerb is what makes this a
        # reading rather than a radius** (`Q125`). Two ribbons separated by less
        # than a kerb are not two roads with something between them: they are one
        # drawn surface with a seam, and `_paint_flanks` decided exactly that
        # question with exactly this value until `P3-35e` deleted it — *a flank
        # thinner than the kerb is not drawn*. EXPO DRIVE EAST is the site: its two carriageways are
        # **10.485 m** apart against a **10.24 m** floor, so they miss by
        # **0.245 m** of seam and the player sees one wide road with opposing
        # traffic on it. ⚠️ **Swept, and flat where it matters**: 50 pairs at
        # +0.00, **54 at +0.25 and +0.50**, 57 at +1.0, 65 at +2.0, 74 at +4.0
        # with `opposed_pairs_one_sided` climbing 7 → 18, which is `Q117`'s own
        # reading of a rule announcing its own failure.
        #
        # ⚠️ **It widens what is FOUND and not what is drawn in the codec.**
        # `centre_step`'s own guard — `steps < 8 * lanes`, the lane coordinate's
        # reach — refuses every pair this term adds, so `TEXCOORD_1` and
        # `roads.glb` are byte-identical and only `opposed_pairs_unpublishable`
        # moves. The pairs reach the geometry, which is not drawn in any lane
        # coordinate and does not have that limit.
        reach = _drawn_width_m(edge) + style.kerb_width_m
        # Hoisted: the search box is this ribbon's own bounds grown by `reach`,
        # and it does not move as the candidates are walked.
        low_x, low_z = here.low_x - reach, here.low_z - reach
        high_x, high_z = here.high_x + reach, here.high_z + reach
        best: _Vote | None = None
        for other, there in ribbons.items():
            if other == index or edges[other].level != edge.level:
                continue
            # ⚠️ **Spelled out rather than shared with `_Occluders.cover`, which
            # runs the same reject.** That one walks a bucketed handful and can
            # afford `(low > high).any()` on `(2,)` arrays; this walks every pair,
            # and the array form is the 361 ms `_Ribbon` records. The duplication
            # is the price of that, and it is a *bound*, not a reading.
            if there.low_x > high_x or there.high_x < low_x:
                continue
            if there.low_z > high_z or there.high_z < low_z:
                continue
            if here.ux * there.ux + here.uz * there.uz > limit:
                continue
            key = (min(index, other), max(index, other))
            if (gap := measured.get(key)) is None:
                gap = _pair_gap_m(here.plan, there.plan)
                measured[key] = gap
            if not 0.0 < gap < reach:
                continue
            if best is None or gap < best.gap_m:
                best = _Vote(other, gap)
        if best is not None:
            votes[index] = best

    def returned(index: int, other: int) -> bool:
        """Did `other` vote for `index` back?"""
        vote = votes.get(other)
        return vote is not None and vote.partner == index

    report.opposed_pairs_one_sided += sum(
        1 for index, vote in votes.items() if not returned(index, vote.partner)
    )
    return {index: vote for index, vote in votes.items() if returned(index, vote.partner)}


def _pair_gap_m(here: np.ndarray, there: np.ndarray) -> float:
    """The separation two opposed halves both agree on, in metres.

    ⚠️ **Measured symmetrically, and it has to be.** Each half of a pair publishes
    its own offset and the two are supposed to name the *same* line. A one-sided
    measure — this edge's stations against the partner's segments — lets them
    disagree, and they did: the region's pairs landed their two lines up to 3.9 m
    apart. The mean of both directions is equal by construction whichever half is
    asking, which is also what lets the caller memoise it on the unordered pair.
    """
    return 0.5 * (_centreline_gap_m(here, there) + _centreline_gap_m(there, here))


def _drawn_width_m(edge: _Edge) -> float:
    """This ribbon's representative drawn width, in metres.

    The median for `_u_metres`' reason: since `Q23` the half-width varies per
    station, so no single scalar is exact and the median is the representative
    one.
    """
    return 2.0 * float(np.median(edge.points[:, _WIDTH]))


def _u_metres(edge: _Edge) -> float:
    """What one lane-coordinate unit is worth on the ground, in metres.

    ⚠️ **Not `lane_width_m`.** U is normalised to the ribbon *as drawn* — that is
    what makes an integer U a lane boundary whatever the widening did — so one
    U-lane is the drawn width over the lane count: **5.12 m** on a widened
    two-lane street against the 3.20 m the config authors. Dividing by the
    authored width puts a join 1.6x too far out, which on a two-lane ribbon
    lands it past `U = lanes` and off the carriageway entirely.

    ⚠️ Since `Q23` the half-width varies per station while `across` is constant
    per strip, so U is renormalised at every station and no single scalar is
    exact. The median is the representative one; every opposed pair in this
    region is flat-widthed, so today it is also exact.
    """
    return _drawn_width_m(edge) / edge.lanes


def _centreline_gap_m(here: np.ndarray, there: np.ndarray) -> float:
    """How far one drawn ribbon runs from its opposed partner's, in plan.

    ⚠️ **Takes the plans the caller already holds rather than two `_Edge`s**:
    `_ribbon_plan` is fancy indexing and so allocates a fresh copy every call,
    and `_opposed_gaps` has every one of these arrays in hand. There is no
    `None` case left for the same reason — it only builds a plan for a ribbon
    with two stations or more, so an absent one never reaches here.

    ⚠️ **Measured on the ribbon, not on the centreline, and that is the whole
    correctness of it.** A pair is found by shared endpoints, so the two
    centrelines *touch* at both ends — those stations contribute an exact 0.0,
    and on a four-station edge they are half the sample, which drags the median
    to half the true separation. Measured on Wan Chai: Fleming read **3.85 m**
    against a true **7.98 m**, and each half of the pair then published a
    different offset and drew its own line, 3.9 m apart. The ribbon is already
    trimmed back from both nodes for the junction cap, so it carries no shared
    station and no zero.
    """
    return float(np.median(edge_distances(here, there, closed=False)))


def _ribbon_plan(edge: _Edge) -> np.ndarray | None:
    """This edge's drawn ribbon in plan, or `None` if it draws nothing."""
    if edge.ribbon is None or len(edge.ribbon) == 0:
        return None
    return edge.ribbon[:, [0, 2]]
