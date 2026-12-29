"""The height of a road: every station's and every node's y.

`roads.py` builds the graph and calls these for its heights. At grade a road
follows the ground; off grade it takes its deck's measured surface, descends
to the street at a ramp's end, or is lifted or bridged where no structure is
published under it.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import NamedTuple

import numpy as np

from pipeline.config import (
    GroundProfile,
)
from pipeline.gltf import normalise
from pipeline.polyline import plan_lengths_2d
from pipeline.road_model import (
    Edge,
    _Counts,
    _Deck,
    _Pending,
    _Surfaces,
    resample,
    resample_anchored,
    simplify_mask,
)
from pipeline.terrain import HeightField
from pipeline.through_bores import through


def _levels_at_node(edges: Iterable[Edge]) -> dict[int, set[int]]:
    """Which elevation levels meet at each node.

    A node reached by more than one is `Q13`'s, and all 36 of the region's are
    ramps — 17 where the structure already reaches grade at the node, 13 where
    the publisher's `ELEVATION` attribute flips partway up, 5 tunnel portals and
    one stub. The 13 are why the level-0 side needs anything done to it at all:
    there the at-grade edge is itself 2.1 to 4.0 m up the ramp, drawn at ground
    level.

    ⚠️ **The levels rather than a "mixed" flag, because the two ramp ends ask
    different questions of the same node.** `_lifted_heights` asks whether
    *another* level is here, and `_descend` asks whether **level 0** is — it
    descends to the street, so a node without one has nothing to land on. Every
    mixed node in Wan Chai is `(-1, 0)` or `(0, 1)`, which makes the two agree
    here and is exactly why a flag would survive review: `elevation_levels`
    declares a level 2, and a `(1, 2)` node would send a descent to a street
    that is not there.
    """
    levels: dict[int, set[int]] = defaultdict(set)
    for edge in edges:
        levels[edge.from_node].add(edge.elevation_level)
        levels[edge.to_node].add(edge.elevation_level)
    return levels


def _ramp_ends(edge: Edge, levels: dict[int, set[int]]) -> tuple[bool, bool]:
    """Which of this edge's ends sit where a ramp changes level.

    Level -1 is a tunnel, which is a void — its portals are mixed nodes and
    there is no structure under them to find. `Q21` asks whether they should be
    drawn at all; nothing here can improve their height, and excluding them is
    what keeps `_lifted_heights` off them.
    """
    if edge.elevation_level < 0:
        return (False, False)
    reaches = (
        (lambda node: len(levels[node]) > 1)
        if edge.elevation_level == 0
        else (lambda node: 0 in levels[node])
    )
    return (reaches(edge.from_node), reaches(edge.to_node))


def _follow_ground(
    plan: np.ndarray, ground: HeightField, profile: GroundProfile
) -> tuple[np.ndarray, np.ndarray, int]:
    """Stations along an at-grade run dense enough to follow the ground, the
    ground under them, and how many stations the thinning was offered (`Q24`).

    Densify, ask the terrain, then drop the stations the straight line between
    their neighbours already explains. The thinning is what makes this cheap:
    densifying alone doubles the region's level-0 stations to take the
    carriageway sitting under proud ground from 1.797% to 0.107%, and thinning
    at 0.10 m reaches 0.110% for **+12%**. Wan Chai is mostly flat, and a flat
    street needs no vertex it does not already have.

    ⚠️ **Thinned between consecutive original vertices, never across them.**
    `simplify` keeps only its two endpoints, so one pass over the whole profile
    would drop source vertices that `simplify` has already decided are
    load-bearing *in plan* — the same trap `resample` records about restating a
    line at evenly spaced stations, arrived at from the other side. Running it
    per span, with the originals as the endpoints, makes their survival a
    property of the construction rather than something to check for.

    The profile is `(distance along the plan, sampled height)`, so `tolerance_m`
    is a vertical error in metres and means what the city file's table measured.

    A station the terrain does not cover carries no information to follow, so
    the holes are interpolated across for the *decision* only. The heights
    handed back are the raw samples, NaNs included, because `_from_terrain` is
    what fills them and it counts them on the way past. A span the terrain
    answers for fewer than twice keeps its ends and nothing else: one height
    describes no shape to follow, and inserting stations would invent detail.

    ⚠️ **The heights come back rather than being sampled again.** 97% of this
    function's cost is `HeightField.sample`, so asking it a second question
    about the stations that survived would be a third of the total for an answer
    already in hand — and two samplings of one point are also two chances to
    disagree.

    ⚠️ **Sampled before the no-gain test, which is not an oversight.** Where a
    run is already dense enough, `resample_anchored` hands back `plan` itself,
    so those are the plan's own stations and their heights are exactly what
    `_heights` would have had to compute anyway. Testing first would only force
    a second sample below. Measured: 104 of 692 edges take that path.
    """
    dense, anchors = resample_anchored(plan, profile.resample_m)
    y = ground.sample(dense[:, 0], dense[:, 1])
    offered = len(dense) - len(plan)
    if not offered:
        return plan, y, 0

    along = plan_lengths_2d(dense)
    keep = np.zeros(len(dense), dtype=bool)
    keep[anchors] = True
    for start, end in itertools.pairwise(anchors):
        if end - start < 2:
            continue
        span = y[start : end + 1]
        found = np.isfinite(span)
        if found.sum() < 2:
            continue
        span = np.interp(np.arange(len(span)), np.flatnonzero(found), span[found])
        keep[start : end + 1] |= simplify_mask(
            np.column_stack([along[start : end + 1], span]), profile.tolerance_m
        )
    return dense[keep], y[keep], offered


def _measured(
    item: _Pending, surfaces: _Surfaces, deck_m: float, levels: dict[int, set[int]]
) -> tuple[Edge, _Counts]:
    """One pending run with its heights, and a tally of where they came from.

    The four sources are chosen here rather than inside one branching height
    function, so what decides between them stays visible: the level, whether the
    edge meets a node another level also reaches, and — since `Q24` — whether
    the city asked at-grade roads to follow the ground.
    """
    level = item.edge.elevation_level
    ground, deck = surfaces.ground, surfaces.deck
    # Opposite ends of the same ramp, and `_ramp_ends` asks each its own
    # question: level 0 whether to *lift* this end onto a structure that reaches
    # past the node, level 1 and above whether to *descend* it to the street the
    # structure stops short of.
    ends = _ramp_ends(item.edge, levels) if deck is not None else (False, False)

    # One guard, so "sampling" is decided once rather than derived here and
    # negated again below — and so both fields are narrowed for everything after.
    if deck is None or ground is None or (level <= 0 and not any(ends)):
        # `Q24` follows the ground where there is ground to follow and the city
        # asked for it, and **level 0 only**. Every other level rides a flat
        # offset above or below the terrain, so following its shape would be a
        # change nothing has measured and nothing can see: a tunnel has no drawn
        # surface to fight, and an off-grade edge only reaches this branch when
        # the city declared no deck sampling at all.
        if ground is not None and surfaces.profile is not None and level == 0:
            plan, terrain, offered = _follow_ground(item.plan, ground, surfaces.profile)
            y, off_terrain = _from_terrain(terrain, deck_m)
            counts = _Counts(
                off_terrain=off_terrain,
                followed=len(plan) - len(item.plan),
                offered=offered,
                edges_followed=1,
            )
        else:
            y, counts = _heights(ground, item.plan, deck_m)
            plan = item.plan
        # 🔴 **The probe runs on THIS branch too, and that is the whole point.**
        # Every station here is off structure by construction — the branch is
        # taken when no deck was sampled — so `Q23`'s flag is all-False and its
        # suppression short-circuits. `e233`, `e55`, `e398`, `e207` and `e781`
        # are all here, and between them they carry every long unbroken blockage
        # in the region (`Q19`).
        bounded = _structure_bounded(deck, plan, y)
        counts.bounded = int(bounded.sum())
        return _shaped(item.edge, plan, y, np.zeros(len(plan), dtype=bool), bounded), counts

    plan = resample(item.plan, deck.thresholds.resample_m)
    terrain = ground.sample(plan[:, 0], plan[:, 1])
    fallback, off_terrain = _from_terrain(terrain, deck_m)
    counts = _Counts(off_terrain=off_terrain, added=len(plan) - len(item.plan))

    if level > 0:
        steep = (item.edge.source_id, item.edge.run) in deck.steep
        y, on_structure = _deck_heights(deck, plan, terrain, fallback, ends, counts, steep=steep)
    else:
        y, on_structure = _lifted_heights(deck, plan, terrain, fallback, ends, counts)
    counts.on_structure = int(on_structure.sum())
    bounded = _structure_bounded(deck, plan, y)
    counts.bounded = int(bounded.sum())
    return _shaped(item.edge, plan, y, on_structure, bounded), counts


def _shaped(
    edge: Edge,
    plan: np.ndarray,
    y: np.ndarray,
    on_structure: np.ndarray,
    structure_bounded: np.ndarray,
) -> Edge:
    """The pending edge with its polyline and its two structure flags filled in.

    See `_Pending`. Height and `on_structure` are filled together because they
    are one answer read twice: a station's height and what that height was
    measured from. `structure_bounded` is a **third** answer to a **different**
    question — see `_structure_bounded` — and it is filled here only because
    this is where a station stops moving.
    """
    return replace(
        edge,
        polyline=[
            (float(x), float(height), float(z))
            for x, height, z in zip(plan[:, 0], y, plan[:, 1], strict=True)
        ],
        on_structure=[bool(flag) for flag in on_structure],
        structure_bounded=[bool(flag) for flag in structure_bounded],
    )


def _structure_bounded(deck: _Deck | None, plan: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Whether structure stands beside each station, at the height a bumper meets.

    Answers `Q19`'s structure half. ⚠️ **This is not `on_structure` and must not
    be folded into it.** That flag says where a station's *height* came from;
    this says what is standing next to it. They coincide on a viaduct and come
    apart on its approach ramp, which is precisely the population that blocks:
    `e233` (0 of 17 stations on structure), `e55` (0 of 36) and `e398` (0 of 35)
    are walled ramps whose heights came from terrain, so `Q23`'s suppression
    never fired and `surface.py` drew them at the 10.24-12.48 m floor over
    surveyed carriageways of 5.42, 5.57 and 6.66 m.

    🔴 **A vertical ray cannot find a wall, and this does not try to.**
    `HeightField.from_meshes` drops near-vertical triangles outright, so a
    parapet's *side* is not in the index at all and a point-in-plan test would
    hit it with probability zero — the trap `carriageway_occupancy.py`'s header
    records against `Faces.heights_at`. What this finds is the parapet's **top**,
    which is horizontal, indexed, and is why a viaduct being a closed volume is
    load-bearing rather than incidental.

    🔴 **The low bound is what keeps this off `Q23`'s refusal.** `Q23` measured
    a vertical question and concluded *"a street on an abutment is a street"*,
    leaving 546 m deliberately wide. An abutment a road rests **on** answers this
    probe at the ribbon's own height, so `bound_low_m` excludes it by
    construction rather than by a rule that has to remember to.

    ⚠️ **`sample_lowest_above` returns a slab TOP.** A viaduct crossing overhead
    therefore answers with its deck rather than its soffit, several metres up and
    outside `bound_high_m` — which is what stops an ordinary street being
    narrowed for passing under one.
    """
    if deck is None or len(plan) < 2:
        return np.zeros(len(plan), dtype=bool)

    thresholds = deck.thresholds
    # Central differences, so an interior station's lateral follows the curve
    # rather than one of the two segments meeting at it. A zero-length step —
    # `dedupe` runs before this, but a resampled curve can still fold — normalises
    # to zero rather than raising, and `usable` then drops it: an unrotated zero
    # would probe the centreline and find the road the station is already on.
    #
    # ⚠️ Not `surface.mitres`, which is the repo's other centreline offset. That
    # one returns a *mitre-joined* vector, extended at a corner so ribbon quads
    # meet exactly; this wants a plain unit perpendicular. It would also close an
    # import cycle — `surface.py` imports this module.
    #
    # ⚠️ **`carriageway._stations` takes the opposite choice and both are right.**
    # It uses the *segment* normal, because "a ray cast off a smoothed direction
    # can leave the carriageway at a bend and find the wrong kerb" — it measures
    # one distance and a few degrees move it. This ORs a hit over 52 offsets on
    # both sides, so an angle error shifts which offset lands on the wall rather
    # than what is found; and it probes at the published vertices, where two
    # segments meet and there is no single segment normal to take.
    tangent = normalise(np.gradient(plan, axis=0))
    usable = np.any(tangent != 0.0, axis=1)
    lateral = np.column_stack([-tangent[:, 1], tangent[:, 0]])

    # Both signs, and the centreline itself is never probed: a station is
    # bounded by what stands *beside* it, and the road it is on is not a wall.
    steps = np.arange(thresholds.bound_step_m, thresholds.bound_reach_m, thresholds.bound_step_m)
    offsets = np.concatenate([-steps[::-1], steps]) if len(steps) else np.array([])

    bounded = np.zeros(len(plan), dtype=bool)
    if not len(offsets):
        return bounded

    # One call for the whole edge rather than one per offset: `sample_lowest_above`
    # loops per point in Python, and the loop is the cost whichever way it is fed.
    x = (plan[:, 0][:, None] + lateral[:, 0][:, None] * offsets[None, :]).ravel()
    z = (plan[:, 1][:, None] + lateral[:, 1][:, None] * offsets[None, :]).ravel()
    floor = np.repeat(y + thresholds.bound_low_m, len(offsets))
    tops = deck.field.sample_lowest_above(x, z, floor, slab_gap_m=thresholds.slab_gap_m)

    ceiling = np.repeat(y + thresholds.bound_high_m, len(offsets))
    hit = np.isfinite(tops) & (tops <= ceiling)
    return hit.reshape(len(plan), len(offsets)).any(axis=1) & usable


def _heights(
    ground: HeightField | None, plan: np.ndarray, deck_m: float
) -> tuple[np.ndarray, _Counts]:
    """Deck height per vertex, and a tally of those with no terrain under them.

    Resolves `Q11`. `elevation_levels` was always an offset per grade-separation
    level; what was missing was what it is an offset *from*. Taking it from the
    vertical datum puts every at-grade road four metres below the doorways on
    it, because Wan Chai's ground is not at the datum.
    """
    if ground is None:
        return np.full(len(plan), deck_m), _Counts()
    y, off_terrain = _from_terrain(ground.sample(plan[:, 0], plan[:, 1]), deck_m)
    return y, _Counts(off_terrain=off_terrain)


def _from_terrain(terrain: np.ndarray, deck_m: float) -> tuple[np.ndarray, int]:
    """The level's flat offset above sampled ground, with the holes filled.

    Split from `_heights` so the two structure samplers can reuse it as their
    fallback without sampling the terrain a second time — they need the raw
    terrain anyway, to gate their own answer against.
    """
    missing = ~np.isfinite(terrain)
    if not missing.any():
        return terrain + deck_m, 0

    # The median of what *was* sampled on this edge, or the region's ground
    # floor if the whole edge missed. Better than zero, and the count is
    # returned so a terrain that stops covering the region is visible.
    fill = np.nanmedian(terrain) if np.isfinite(terrain).any() else 0.0
    return np.where(missing, fill, terrain) + deck_m, int(missing.sum())


def _deck_heights(
    deck: _Deck,
    plan: np.ndarray,
    terrain: np.ndarray,
    fallback: np.ndarray,
    ends: tuple[bool, bool],
    counts: _Counts,
    *,
    steep: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """An off-grade carriageway's height, taken from the structure it is built on.

    Answers `Q20`. `elevation_levels` gives level 1 a flat +6.0 m, and real
    flyover decks do not oblige: measured against the shipped tiles the ribbon
    is |error| p90 **4.19 m** out, and sits *below* the deck — inside the
    structure — in 66% of samples.

    ⚠️ A station the structure does not cover falls back to the deck either
    side of it, **not** to the flat offset, and the difference is the whole
    quality of the result at the one place it matters most. `INFRASTRUCTURE`
    stops being modelled where a ramp reaches grade, so the last stretch of
    every touchdown is uncovered — and at 9 of `Q13`'s nodes that is precisely
    the node itself. Measured just inside the hole, the structure sits **-0.6 to
    +1.1 m** of the terrain: the ramp has arrived, and what is missing is a
    volume nobody modelled rather than a deck. Dropping those stations back to
    +6.0 m rebuilds the cliff this function exists to remove, exactly where it
    is most visible. Interpolating holds the deck across the hole instead, which
    closed four of the nine outright and took the worst of the rest from a
    6.00 m step to 1.63 m.

    Only an edge the structure does not cover **anywhere** falls back to the
    flat offset. That is `ISLAND EASTERN CORRIDOR`'s stub, whose every sample
    the terrain gate refuses, and it is the case the offset is still right for.
    An uncovered edge with a measured road at **both** ends is redrawn between
    them afterwards by `_bridge_uncovered` (`Q257`); this function only flags it.

    `on_structure` follows the claim each station's height makes. Where the deck
    is held across a hole by interpolation those stations *are* on the deck —
    that is the whole claim the interpolation makes — so reporting them as bare
    ground would contradict the height published beside them. A station `_descend`
    ramps to grade makes the opposite claim and is flagged false, which is the
    contract `ARCHITECTURE.md` already states: true where the height came from
    sampled structure.

    ⚠️ **Interpolating across a hole is not what fires in this region.** Measured
    over every level-1 edge in Wan Chai there is not one hole that is not at an
    edge end, so the paragraph above describes a branch with no case here and
    `_descend` handles all of them (`Q90`).
    """
    sampled = deck.field.sample_along(plan[:, 0], plan[:, 1], slab_gap_m=deck.thresholds.slab_gap_m)

    # A deck cannot sit below the ground under it. The structure class is not
    # only elevated carriageway — `ISLAND EASTERN CORRIDOR`'s 25 m stub samples
    # 8.2 m *under* the terrain, and the next lowest anywhere in the region is
    # 0.54 m under, so the threshold sits in a 7.6 m gap rather than on a guess.
    #
    # A NaN terrain makes this comparison False and keeps the sample, which is
    # right: with no ground to measure against there is nothing to reject it on.
    under = sampled < deck.floor(terrain)
    usable = np.isfinite(sampled) & ~under
    counts.gated = int(under.sum())
    counts.sampled = int(usable.sum())
    if not usable.any():
        counts.uncovered = True
        return fallback, np.zeros(len(plan), dtype=bool)

    # Along the edge rather than by station index: `resample` inserts stations
    # but never removes the source's own, so the spacing is not uniform and
    # counting stations would weight a densely drawn curve as if it were long.
    along = plan_lengths_2d(plan)
    # `clearance_m` on the sampled branch only. It is the road laid *on* the
    # deck, so it belongs wherever the deck is what decides the height — and
    # nowhere near the fallback above, which is not on a deck at all.
    y = np.interp(along, along[usable], sampled[usable]) + deck.thresholds.clearance_m
    return _descend(deck, along, terrain, y, usable, ends, counts, steep=steep)


def _descend(
    deck: _Deck,
    along: np.ndarray,
    terrain: np.ndarray,
    y: np.ndarray,
    usable: np.ndarray,
    ends: tuple[bool, bool],
    counts: _Counts,
    *,
    steep: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """An off-grade edge ramped down to the street its structure stops short of.

    Answers `Q90`. `INFRASTRUCTURE` stops being modelled where a ramp reaches
    grade, and `_deck_heights` answers a hole by interpolating across it — which
    at an edge *end* has nothing on the far side to interpolate to, so
    `np.interp` clamps to the first covered station. The ribbon is then held dead
    level in the air all the way to the node: **1.83 m** of it at node 175,
    `FLEMING ROAD`, a flyover visibly afloat over the street it lands on.

    The precondition is topological rather than a height test, which is
    `_lifted_heights`' rule at the other end of the same ramp: this end descends
    because a **level-0** edge meets it, and that street's height is what it
    descends to.

    ⚠️ **The two are not the same query, and nothing stops both firing.**
    `_deck_heights` gates on `sample_along`'s slab continuity and this on the
    hole it leaves; `_lifted_heights` gates on `sample_lowest_above` and
    `at_grade_m`. Where those disagree at a shared node the street would publish
    `terrain + lift + clearance_m` while this targets `terrain + level_zero_m`,
    re-opening a step at the node the descent exists to close. **Measured: the 16
    lifted ends and the 9 descended ends are disjoint in this region** — so that
    is a fact about the data, not a property of the construction, and it is
    recorded here rather than asserted away.

    🔴 **Bounded, and the bound keeps one edge out.** Eight of the region's
    nine end holes reconstruct at 2.0-6.8%, and opposed carriageways of one
    flyover agree to within a point. `MARSH ROAD`'s `e248` is the ninth and wants
    0.66 m over a 1.9 m hole — **35.8%** — so it is left standing, because a
    grade no road climbs is evidence that the missing metres were never a ramp.

    ⚠️ **The grade is measured to the drawn ribbon, `clearance_m` included.**
    Taken off the sampled deck top it reads about 0.2 m shallower over the same
    run, which understated every row of `Q90`'s first table; the cap has to be
    compared against what actually gets drawn.

    ⚠️ **A negative step is descended, and that is not an oversight.** `e365`
    at node 30 sits 0.43 m *below* its at-grade neighbours, and the node station
    rising to meet the street while the ribbon falls onto its deck is the right
    repair for how it renders. What it does not repair is `Q13`'s attribute flip
    underneath — a level-1 label on a run that is really at grade — so `abs`
    here is the sign being out of scope rather than discarded.

    ⚠️ **`touchdown_grade_pct` is recorded over the refusals as well as the
    keeps.** Appended below the guard it would be confined to
    `touchdown_max_grade_pct` by construction and would report a clean sweep
    whatever the data did — `Q58`'s `drawn_gauge_m` trap, caught in review in
    `arrows.py` and again in `roadmarks.py`. `len(touchdown_grade_pct) ==
    ends_descended + ends_over_grade + ends_steep` is the identity that says so.

    ⚠️ **`steep` is a run a person listed** (`deck.steep_descents`, `Q357`): its
    end over the cap comes down all the same and is counted `ends_steep`, apart
    from the keeps and the refusals. A hole with no length is still refused. `central`'s
    COTTON TREE DRIVE `e235`: 1.80 m over a 15.8 m hole is 11.4 %, the road past
    the hole climbs at 11.1 %, and refused it stood a wall across both lanes.

    ⚠️ **An end with no terrain under it has no height to descend to**, so it
    is left clamped and counted as `ends_no_target` — never appended to
    `touchdown_grade_pct`, because there is no grade to record.
    `_lifted_heights` records the mirror case as silent and points at
    `vertices_off_terrain`; that counter cannot isolate an end that wanted to
    descend and could not, which is why this one exists.

    ⚠️ **The precondition can no longer send a descent to a street that is
    not there.** `_ramp_ends` asks for level 0 at the node rather than for any
    second level, because `elevation_levels` declares a level 2 and a `(1, 2)`
    node is mixed with nothing at grade to land on. Every mixed node in Wan Chai
    is `(-1, 0)` or `(0, 1)`, so the weaker test agreed here and would have
    shipped.
    """
    out = y.copy()
    on_structure = np.ones(len(y), dtype=bool)
    for reaches_grade, start, step in ((ends[0], 0, 1), (ends[1], len(y) - 1, -1)):
        if not reaches_grade or usable[start]:
            continue
        if not np.isfinite(terrain[start]):
            counts.ends_no_target += 1
            continue
        index = start
        while 0 <= index < len(y) and not usable[index]:
            index += step
        if not 0 <= index < len(y):
            # Unreachable while `_deck_heights` returns early on an edge with no
            # usable sample at all, and spelled anyway: a backward walk that ran
            # out would leave `index` at -1, and reading the far end of the edge
            # as though it were the near deck is a plausible height from the
            # wrong place — the exact failure this function exists to remove. It
            # counts rather than vanishing, so no `continue` here can become the
            # quiet refusal `ends_no_target` was added for.
            counts.ends_no_target += 1
            continue

        grade = float(terrain[start]) + deck.level_zero_m
        run_m = abs(float(along[index]) - float(along[start]))
        # An infinite grade is what a zero-length run *means* here — a drop with
        # no road to lose it over — so it goes through the same guard as a steep
        # one rather than being skipped before the counter sees it.
        drop = abs(float(out[index]) - grade)
        percent = drop / run_m * 100.0 if run_m > 0.0 else float("inf")
        counts.touchdown_grade_pct.append(percent)
        if percent <= deck.thresholds.touchdown_max_grade_pct:
            counts.ends_descended += 1
        elif steep and np.isfinite(percent):
            counts.ends_steep += 1
        else:
            counts.ends_over_grade += 1
            continue

        # The uncovered run alone, so the first covered station keeps both the
        # height the structure gave it and its flag. `along` decreases with a
        # backward walk and so does the numerator, which is why one expression
        # serves both directions without sorting the pair.
        reach = slice(start, index) if step == 1 else slice(index + 1, start + 1)
        fraction = (along[reach] - along[start]) / (along[index] - along[start])
        out[reach] = grade + fraction * (float(out[index]) - grade)
        on_structure[reach] = False
    return out, on_structure


def _lifted_heights(
    deck: _Deck,
    plan: np.ndarray,
    terrain: np.ndarray,
    fallback: np.ndarray,
    ends: tuple[bool, bool],
    counts: _Counts,
) -> tuple[np.ndarray, np.ndarray]:
    """A level-0 edge raised onto the ramp it starts on, where it starts on one.

    At 13 of `Q13`'s 36 nodes the source's `ELEVATION` flips partway up a ramp,
    which leaves the at-grade side of the flip drawn 2.1 to 4.0 m below the
    structure it is on. Sampling only the off-grade side would move that cliff
    to mid-ramp rather than close it.

    The rule is topological, not a height threshold: an edge is on this ramp
    because it connects to the edge that is on it. `P2-7` measured the
    alternative — lowest slab top within a cap above terrain — and the ramp and
    flyover-deck populations separate at 4.95 m against 5.33 m, which is 0.38 m
    to place a threshold in, and it lifts about five times what is broken. The
    walk touches 16 edge ends, and `P2-7` measured every one of them descending
    to grade inside its own edge.

    The walk runs while the structure is unbroken from the node and the lift
    ends at the last station of it more than `at_grade_m` off the ground
    (`Q336`), so a touch of the ground part-way down does not end it and
    structure past a hole cannot restart it. Where the structure reaches the
    ground that leaves a residual step of at most `at_grade_m`, which is what
    bounds the value; where it stops in the air the ribbon is let down at
    `touchdown_max_grade_pct`.

    ⚠️ A station with no terrain under it reads as a lift of zero, so a hole in
    the ground mesh **at the node** leaves that end unlifted, and one part-way
    along stops the walk early. Deliberate — the lift is measured from the
    terrain, and there is nothing to measure from — but it means a terrain gap
    degrades this silently rather than loudly. `vertices_off_terrain` is where
    it would show.
    """
    at_grade = deck.thresholds.at_grade_m
    tops = deck.field.sample_lowest_above(
        plan[:, 0], plan[:, 1], deck.floor(terrain), slab_gap_m=deck.thresholds.slab_gap_m
    )
    lift = np.where(np.isfinite(tops), tops - terrain, 0.0)

    covered = np.isfinite(tops)
    along = plan_lengths_2d(plan)
    fall = deck.thresholds.touchdown_max_grade_pct / 100.0
    clearance = deck.thresholds.clearance_m

    raised = np.zeros(len(plan))
    let_down = np.full(len(plan), -np.inf)
    for lifted, start, step in ((ends[0], 0, 1), (ends[1], len(plan) - 1, -1)):
        # Spelled as the negation of the walk's own test so that a NaN lift
        # declines to start one. `sample_lowest_above` cannot produce a NaN here
        # — its floor is NaN wherever the terrain is, and a NaN floor admits
        # nothing — but a guard that is only safe because of a neighbour's NaN
        # handling is one refactor away from not being.
        if not lifted or not lift[start] > at_grade:
            continue
        counts.ends_lifted += 1
        # The ramp's own structure, unbroken from the node, and the last station
        # of it that stands off the ground (`Q336`). The first station within
        # `at_grade_m` is not the foot where the structure goes on and parts from
        # the ground again: the terrain models the same ramp's shoulder, touches
        # the deck and falls away under it, and a ribbon dropped to it there
        # lies under its own deck to the foot.
        last, first = start, None
        index = start
        while 0 <= index < len(plan) and covered[index]:
            if lift[index] > at_grade:
                last = index
            elif first is None:
                first = index
            index += step
        if first is not None and (last - first) * step > 0:
            counts.ends_carried_on += 1
        for station in range(start, last + step, step):
            # Maximum, not assignment: a short edge mixed at both ends is walked
            # twice, and the two runs may overlap in the middle.
            raised[station] = max(raised[station], lift[station])

        # A structure that stops while it still stands off the ground is `Q90`'s
        # hole at a level-0 end: the last metres of the ramp are not modelled.
        # The ribbon falls from the lip at the touchdown's steepest grade until
        # it meets the ground, where it used to step off in one station.
        beyond = last + step
        if not 0 <= beyond < len(plan) or covered[beyond]:
            continue
        reach = slice(beyond, len(plan)) if step == 1 else slice(0, last)
        lip = float(terrain[last] + lift[last] + clearance)
        falling = lip - fall * np.abs(along[reach] - along[last])
        far = -1 if step == 1 else 0
        if falling[far] > fallback[reach][far]:
            # Still in the air at the far node, where it would open the step
            # there instead: refused whole, as `_land_on_street` refuses a run
            # that cannot land inside its edge.
            counts.ends_not_let_down += 1
            continue
        if (falling > fallback[reach]).any():
            counts.ends_let_down += 1
            let_down[reach] = np.maximum(let_down[reach], falling)

    # `terrain + lift` is the slab top itself. The level's flat offset is what
    # level 0 means where there is no ramp, and it is not an offset to add on
    # top of one — a city that puts level 0 anywhere but zero would otherwise
    # find its ramps that far above the structure they are supposed to lie on.
    #
    # `clearance_m` rides with the lift for the same reason it does off-grade:
    # a lifted end is resting on a ramp deck, and the two surfaces would
    # otherwise interleave exactly as they did on the flyovers.
    # `raised > 0` is `Q23`'s signal as well as this function's own result, and
    # it is returned rather than recomputed downstream because nothing
    # downstream can: the walk's stopping rule is the only thing that knows
    # where the ramp ends, and it is spent by the time this returns. A slab at
    # or under the ground inside a carried run reads as street there: the
    # ground is the surface, and on an edge mixed at both ends the walk from
    # one ramp reaches the other across exactly such a run.
    on_structure = raised > 0.0
    return np.where(
        on_structure, terrain + raised + clearance, np.maximum(fallback, let_down)
    ), on_structure


def _bridge_uncovered(edges: list[Edge], uncovered: set[int], deck: _Deck) -> dict[int, int]:
    """Off-grade edges with no structure under them, drawn between the roads at their ends.

    `_deck_heights` puts an off-grade edge the structure covers **nowhere** on
    the level's flat offset, `terrain + 6.0 m` at level 1. That is right for
    `ISLAND EASTERN CORRIDOR`'s stub, which has nothing measured at its far end
    to meet. It is wrong for a short link that the source labels level 1 and that
    really lies on the ground between two roads with heights of their own.
    `TAI HANG ROAD`'s `e57` and `e59` in Causeway Bay run from the end of
    `MORETON TERRACE FLYOVER` at y 12.0 to the at-grade street at y 13.3, and
    the offset drew them at 16.3-19.3 m: a slab 4.3-6.0 m in the air at both
    ends, which a player reported as a road that becomes a disconnected spike.

    An end's target is the highest end, at that node, of an edge whose height
    was measured: anything not itself uncovered. Both ends need a target, so an
    edge open at one end keeps the offset (the corridor stub). The ribbon is
    linear between the two targets along the plan, and it is refused, keeping
    the offset, over `touchdown_max_grade_pct`, for `_descend`'s reason: a grade
    no road climbs is evidence the edge is not a link between those two roads.

    Edits `edges` in place and returns each bridged id with the change in its
    `structure_bounded` count, which the report already tallied off the offset.
    """
    tops: dict[int, float] = {}
    for edge in edges:
        if edge.id in uncovered:
            continue
        for node, point in ((edge.from_node, edge.polyline[0]), (edge.to_node, edge.polyline[-1])):
            tops[node] = max(tops.get(node, point[1]), point[1])

    bridged: dict[int, int] = {}
    for edge_id in sorted(uncovered):
        edge = edges[edge_id]
        start, end = tops.get(edge.from_node), tops.get(edge.to_node)
        if start is None or end is None:
            continue
        plan = np.asarray(edge.polyline)[:, [0, 2]]
        along = plan_lengths_2d(plan)
        length = float(along[-1])
        if length <= 0.0:
            continue
        if abs(end - start) / length * 100.0 > deck.thresholds.touchdown_max_grade_pct:
            continue
        y = start + (end - start) * along / length
        bounded = _structure_bounded(deck, plan, y)
        edges[edge_id] = replace(
            edge,
            polyline=[
                (float(point[0]), float(height), float(point[2]))
                for point, height in zip(edge.polyline, y, strict=True)
            ],
            structure_bounded=[bool(b) for b in bounded],
        )
        bridged[edge_id] = int(bounded.sum()) - sum(edge.structure_bounded)
    return bridged


class _Graded(NamedTuple):
    """What `_grade_bores` did: the bores it drew between their mouths, the
    most a floor moved, and the level-0 ends it brought down to a mouth."""

    bores: list[int]
    moved_m: float
    ends_lowered: int


def _grade_bores(edges: list[Edge]) -> _Graded:
    """A bore open at both ends, drawn on a straight grade between its mouths (`Q351`).

    A level -1 edge rides the level's flat offset under the terrain, and the
    terrain over a bore is the street on its roof: CONNAUGHT ROAD CENTRAL's
    three bores stood at -3 to -10 m between ramps that end at -1.5 to -2.0 m,
    a step of 5.5 to 6.8 m in one span at each mouth, where the car stopped
    dead. Nothing publishes a bore's floor, so it is the straight line between
    the two heights that are measured: the ramps' own, where the cutting is
    open to the survey.

    A mouth's height is the lowest a level-0 end there stands, read at its
    node and one station in. The second reading is for a node the roof covers:
    the ramp's first station samples the street overhead (node 367, 4.58 m over
    a ramp at -1.47 m one station on) and is brought down with the bore.

    Edits `edges` in place. Only `through_bores.through` picks a bore: one open
    at a single end keeps the offset (`Q21`).
    """
    picked = through([(e.elevation_level, e.from_node, e.to_node) for e in edges])
    if not picked:
        return _Graded([], 0.0, 0)
    mouths = {node for i in picked for node in (edges[i].from_node, edges[i].to_node)}
    ends: dict[int, list[tuple[int, bool]]] = defaultdict(list)
    for index, edge in enumerate(edges):
        if edge.elevation_level != 0 or len(edge.polyline) < 2:
            continue
        for node, last in ((edge.from_node, False), (edge.to_node, True)):
            if node in mouths:
                ends[node].append((index, last))

    floor: dict[int, float] = {}
    lowered = 0
    for node, meeting in ends.items():
        floor[node] = min(
            edges[index].polyline[at][1]
            for index, last in meeting
            for at in ((-1, -2) if last else (0, 1))
        )
        for index, last in meeting:
            line = list(edges[index].polyline)
            x, y, z = line[-1 if last else 0]
            if y > floor[node]:
                line[-1 if last else 0] = (x, floor[node], z)
                edges[index] = replace(edges[index], polyline=line)
                lowered += 1

    moved = 0.0
    for index in picked:
        edge = edges[index]
        start, end = floor[edge.from_node], floor[edge.to_node]
        along = plan_lengths_2d(np.asarray(edge.polyline)[:, [0, 2]])
        length = float(along[-1])
        y = start + (end - start) * (along / length if length > 0.0 else 0.0)
        moved = max(moved, float(np.abs(y - np.asarray(edge.polyline)[:, 1]).max()))
        edges[index] = replace(
            edge,
            polyline=[
                (float(point[0]), float(height), float(point[2]))
                for point, height in zip(edge.polyline, y, strict=True)
            ],
        )
    return _Graded([edges[i].id for i in picked], moved, lowered)


class _Raised(NamedTuple):
    """One edge `_land_on_street` raised: how many of its ends, by how much at
    most, and its change in `structure_bounded` count."""

    ends: int
    lift_m: float
    bounded: int


@dataclass(frozen=True)
class _Landing:
    """What `_land_on_street` did: each raised edge, and one entry per end it
    refused."""

    landed: dict[int, _Raised]
    unlanded: list[int]


def _land_on_street(edges: list[Edge], closed: set[int], deck: _Deck) -> _Landing:
    """At-grade edge ends raised to meet a deck that stops above the street (`P4-3`).

    `_descend`'s mirror, for the touchdowns it cannot make. Where
    `INFRASTRUCTURE` stops at or just short of the node with its top still
    0.3-0.5 m above the street, the deck end publishes that height plus
    `clearance_m` and the street publishes the terrain: a step of 0.17-0.66 m
    across the node at seven of Wan Chai's nodes. The deck cannot come down to
    meet it — at node 269, MARSH ROAD, a 10% descent sinks the road 0.24 m into
    the structure 5 m back, which is why `_descend` refused it at 35.8% — so the
    street rises to meet the deck. That is `Q90`'s reading of node 269: the real
    touchdown is part-way along the at-grade edge.

    Each level-0 end at a node an open off-grade edge reaches is lifted to the
    highest such deck end there and falls away at `touchdown_max_grade_pct`
    until it meets its own profile: `max(own, target - grade * s)`. Every
    level-0 end at the node takes it, so the junction stays one height. One
    vertex is inserted where the run meets the profile, which is what keeps the
    raised run exactly linear with no resampling: any original vertex inside the
    run is moved onto it, and every one beyond is untouched.

    The cap is the grade *used*, not only the bar: the steepest the stage keeps
    is also the shortest run of road it has to invent. A run that does not meet
    the profile before the edge's far end is refused and counted, never cut
    short, because a far node that moved would open a step there.

    `closed` — the off-grade edges still on the level's flat offset, with
    nothing under them and no road at one end — are never a target: lifting a
    street 6 m to meet `ISLAND EASTERN CORRIDOR`'s stub is the defect, not the fix.
    A deck end *below* the street is not lifted down to; `_descend` already
    owns that sign (`e365` at node 30).
    """
    tops: dict[int, float] = {}
    for edge in edges:
        if edge.elevation_level <= 0 or edge.id in closed:
            continue
        for node, point in ((edge.from_node, edge.polyline[0]), (edge.to_node, edge.polyline[-1])):
            tops[node] = max(tops.get(node, point[1]), point[1])

    grade = deck.thresholds.touchdown_max_grade_pct / 100.0
    landed: dict[int, _Raised] = {}
    unlanded: list[int] = []
    for index, edge in enumerate(edges):
        if edge.elevation_level != 0 or not ({edge.from_node, edge.to_node} & tops.keys()):
            continue
        points = np.asarray(edge.polyline, dtype=np.float64)
        flags = list(edge.on_structure)
        lift_m, ends = 0.0, 0
        for node, reverse in ((edge.from_node, False), (edge.to_node, True)):
            target = tops.get(node)
            if target is None or float((points[-1] if reverse else points[0])[1]) >= target:
                continue
            run = points[::-1] if reverse else points
            run_flags = flags[::-1] if reverse else flags
            raised = _ramp_down(run, run_flags, target, grade)
            if raised is None:
                unlanded.append(index)
                continue
            lift_m = max(lift_m, target - float(run[0, 1]))
            ends += 1
            points = raised[0][::-1] if reverse else raised[0]
            flags = raised[1][::-1] if reverse else raised[1]
        if not ends:
            continue
        bounded = _structure_bounded(deck, points[:, [0, 2]], points[:, 1])
        edges[index] = replace(
            edge,
            polyline=[(float(x), float(y), float(z)) for x, y, z in points],
            on_structure=flags,
            structure_bounded=[bool(b) for b in bounded],
        )
        landed[index] = _Raised(ends, lift_m, int(bounded.sum()) - sum(edge.structure_bounded))
    return _Landing(landed=landed, unlanded=unlanded)


def _ramp_down(
    run: np.ndarray, flags: list[bool], target: float, grade: float
) -> tuple[np.ndarray, list[bool]] | None:
    """`run`, whose first vertex stands below `target`, raised to it there and
    falling at `grade` until it meets the run's own heights; `None` where the fall
    does not meet them before the last vertex.
    """
    along = plan_lengths_2d(run[:, [0, 2]])
    above = (target - grade * along) - run[:, 1]
    meets = np.flatnonzero(above <= 0.0)
    if not len(meets):
        return None
    k = int(meets[0])
    # The fall crosses the profile inside segment (k - 1, k); `above` is linear
    # along it, so the crossing is one division.
    share = above[k - 1] / (above[k - 1] - above[k])
    crossing = run[k - 1] + share * (run[k] - run[k - 1])
    head = run[:k].copy()
    head[:, 1] = target - grade * along[:k]
    if share >= 1.0:
        return np.vstack([head, run[k:]]), list(flags)
    return (
        np.vstack([head, crossing, run[k:]]),
        [*flags[:k], False, *flags[k:]],
    )


def _node_heights(count: int, edges: Iterable[Edge]) -> list[float]:
    """One height per node, from the edge ends that meet there.

    A node has one plan position and, at `Q13`'s 36, two genuine heights. There
    is no correct single answer, so the rule picks the one that misleads least:
    **the level nearest grade, and the highest edge end on it.**

    Nearest grade because everything that reads a node position reads it for an
    at-grade purpose — `nearest_edge` refuses off-grade edges, and the fare
    stands snap in plan. Putting a junction on the flyover overhead, or 8 m down
    a tunnel portal, is the answer that is wrong for every current consumer.

    Highest on it for the reason `HeightField.sample` takes the maximum: where
    a road surface is multi-valued at one point, the drivable face is the top,
    and a node below a ribbon end is a node inside the road.

    Until `P2-7` this was whichever edge the source happened to list first. That
    was invisible while every edge at a level shared one flat offset, and stops
    being invisible the moment the ends are sampled independently.
    """
    tops: dict[int, dict[int, float]] = defaultdict(dict)
    for edge in edges:
        for node, point in ((edge.from_node, edge.polyline[0]), (edge.to_node, edge.polyline[-1])):
            by_level = tops[node]
            level, y = edge.elevation_level, point[1]
            by_level[level] = max(by_level.get(level, y), y)

    if len(tops) != count:
        # Unreachable: every node id is minted by `_Nodes.id_for` from an edge
        # end. Raised rather than defaulted because the default would be y=0,
        # which is the exact bug `terrain.py` exists to prevent, arriving
        # silently — see that module's docstring on Wan Chai's 4.29 m ground.
        raise ValueError(f"{count - len(tops)} nodes have no edge end to take a height from")

    # Ties — a node reached only by level -1 and level 1 — break downwards. No
    # such node exists in Wan Chai; the tie-break exists so that if one ever
    # does, it is decided here rather than by dictionary order.
    return [
        tops[node][min(tops[node], key=lambda level: (abs(level), level))] for node in range(count)
    ]
