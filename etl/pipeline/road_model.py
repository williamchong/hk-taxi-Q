"""The road graph's records, and the line operations that shape an edge.

`roads.py` builds the graph from these and says what the stage is. Nothing
here reads a source: the records are what the stage publishes and carries
between its passes, and the operations simplify, resample and clip one line.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from pipeline import kerbside
from pipeline.config import (
    DeckSampling,
    GroundProfile,
)
from pipeline.crs import inside_plan
from pipeline.polyline import plan_steps_2d
from pipeline.terrain import HeightField

# Two clipped points closer than this in both axes are the same point. Written
# as an absolute metre tolerance rather than through `np.allclose`, whose
# default `rtol=1e-5` would silently widen it to 15 mm at the far edge of a
# 1.5 km region — and which measured 25% of this stage's runtime, called once
# per segment of every centreline that crosses the boundary.
_JOIN_EPSILON_M = 1e-9


@dataclass(frozen=True)
class Node:
    id: int
    pos: tuple[float, float, float]
    kind: str


@dataclass(frozen=True)
class Edge:
    id: int
    source_id: int
    from_node: int
    to_node: int
    polyline: list[tuple[float, float, float]]
    # One flag per vertex of `polyline`: is this station resting on structure the
    # deck sampler actually found? `Q23`'s signal, and `surface.py` is the
    # consumer — it draws a road on a deck at its authored width, and could not
    # tell which stations those were from the graph alone. False everywhere for a
    # city that does not sample decks, which is what "no structure known" means.
    on_structure: list[bool]
    # One flag per vertex of `polyline`: does structure stand *beside* this
    # station, at the height a bumper meets it? `Q19`'s signal, and `surface.py`
    # is again the consumer — a carriageway with a wall down each side is drawn
    # at its own width, for the reason `Q23` already gives about a deck.
    #
    # ⚠️ **Not `on_structure`, and not implied by it either way.** That flag is
    # height *provenance*; this is what is next to the road. They coincide on a
    # viaduct and come apart on its approach ramp — `e233` is on structure at
    # none of its 17 stations and bounded at 6 of them. A consumer reading one
    # for the other gets the Wan Chai Interchange wrong in both directions.
    structure_bounded: list[bool]
    direction: str
    lanes: int
    width_m: float
    speed_limit_kph: int
    bus_lane: bool
    tram_tracks: bool
    elevation_level: int
    road_name: dict[str, str | None]
    # Runs of this edge's two kerbs that a published no-stopping restriction
    # covers, measured along **this** polyline (`P3-13`). Empty where the source
    # says nothing, which is the honest answer and the one a consumer should
    # draw no line for. Filled after every edge exists, because the join is
    # geometric and an edge cannot find its own restriction alone.
    kerbside: tuple[kerbside.Restriction, ...] = ()
    # A street no traffic is sent down (`Q359`): a tunnel's open approach, cut
    # off a bore that stays shut, ends at the fence's row. It is drawn and it
    # collides, so the player drives it; it takes no traffic, parked vehicle,
    # fare or route.
    closed: bool = False
    # How `width_m` was arrived at (`Q95`). `authored` is `lanes x lane_width_m`,
    # what every edge carried before the survey; the others name the rule that
    # licensed a measurement. ⚠️ **A consumer may no longer assume
    # `width_m == lanes x lane_width_m`** — that is what this field exists to say,
    # and why the schema bumps rather than the bytes changing under a reader that
    # would go on deriving a lane count from a width it no longer matches.
    width_source: str = "authored"
    # How `lanes` was arrived at (`Q94`). `authored` is `lanes_for(speed_limit)`,
    # the two-line table every edge carried before the survey; `measured` is the
    # count TD's own through-lane range resolves the measured width to; `arrows`
    # is a row of turn arrows across the carriageway resolving a bracket TD's
    # range left ambiguous, which is the one reading here owing nothing to a
    # width.
    # 🔴 **There was a fourth, `floored`, and `Q114` removed it.** A resolved
    # bracket of one lane was published as two because `RoadGraph.lane_offset`
    # puts a one-lane road's lane centre on the centreline. That is one
    # consumer's constraint, enforced in that consumer now — because a second
    # consumer, `road_markings.gdshader`, cuts the drawn ribbon into `lanes`
    # strips and was painting the floored lane onto the road.
    # 🔴 **`deck_capped` is a REFUSAL and not a reading** (`Q114`). Off-grade
    # nothing publishes a lane count at all, so `lanes` is the speed-limit
    # table; where that names more lanes than the edge's own deck could hold
    # under TPDM 4.3.9.8, the count is cut to the deck's ceiling and this says
    # so. ⚠️ **It never raises a count** — 8 of the region's 36 deck edges are
    # authored below their ceiling and none of them moves.
    # 🔴 **`arrows_unmeasured` is the one reading that stands on an AUTHORED
    # width** (`Q130`): where the survey licensed no width, a row of two or more
    # arrows abreast raises the speed-limit table's count to what is painted.
    # It never lowers one — the row is a lower bound.
    # ⚠️ **Not implied by `width_source`.** Many measured widths bracket
    # ambiguously with no arrow row to settle them, so `width_source: one_way_uncrossed` with
    # `lanes_source: authored` is the commonest measured edge rather than a
    # contradiction.
    lanes_source: str = "authored"
    # 🔴 **How many of `lanes` carry THIS edge's direction, where a row of turn
    # arrows stated it (`Q126`); `None` where none did.** Set only on a two-way
    # edge whose widest row states the count that stands — the row is a lower
    # bound on the count, so a split of a count it does not reach is a split of
    # nothing. `published_lanes_forward` is what the document carries: this
    # where it is set, `lanes` on a one-way edge, half the count on an even
    # two-way one, and `None` on an odd two-way count nobody split.
    lanes_forward: int | None = None
    # Which publishers supplied the stations behind `width_m`, joined on `+` and
    # empty where the width is authored (`Q94`). 🔴 **The three do not measure
    # the same quantity**: HyD's `pavement_polygon` carves traffic islands and
    # run-ins out of the carriageway, so it reads the trafficable surface where
    # TD's and iB1000's lines run on to the kerb — p10 **-3.39 m** apart across
    # this region. A consumer treating every measured width as one population is
    # making `Q57`'s generalisation, and this is the field that lets it not.
    # ⚠️ **A set, not a winner**: the survey picks a publisher per *station* and
    # the mixture is common, so a dominant-publisher field would separate a 51%
    # edge from a 49% one over a single station.
    #
    # ⚠️ **Empty rather than `"authored"`, and that break with the two `_source`
    # fields beside it is deliberate.** Those enumerate a *provenance kind*, and
    # `authored` is a legitimate member of that vocabulary. This one enumerates
    # *publisher names*, and `authored` is not a publisher — writing it here
    # would hand a consumer splitting on `+` the token `authored` as though a
    # fourth source had read the edge. An authored width was read by none of
    # them, and the empty set is what says so.
    width_publisher: str = ""
    # Which INDEPENDENT reading confirmed a `hyd_strip` width, and empty on
    # every other source (`Q128`). 🔴 **The strip is published only because
    # something agreed with it**: alone it reads |p90| 2.53 m against the ray
    # survey's own widths and 4.69 m on the short edges it exists for, which
    # is no better than the invented `lanes x lane_width_m` it replaces.
    # Confirmed it reads 1.17 / 1.35 m. So this names the evidence rather
    # than decorating it, and a consumer can tell the two apart.
    # ⚠️ **Never folded into `width_publisher`** — see that field: the voter
    # published no geometry and is not a publisher.
    width_confirmed_by: str = ""
    # 🔴 **How far the DRAWN ribbon is shifted off this centreline, and it is
    # SIGNED (`Q103`).** Positive is left of travel — `surface.mitres`' frame,
    # which is the frame the ribbon is actually built in, because a consumer
    # that has to negate a published number to use it is `Q78` waiting to
    # happen. ⚠️ **The station survey measures in the OPPOSITE frame**
    # (`carriageway._stations` is right of travel), so `_reassign` negates once,
    # by name, and `test_the_published_offset_is_the_negation_of_the_survey`
    # fails if either side moves.
    #
    # ⚠️ **The centreline itself does NOT move.** It is a published government
    # geometry and `Q54` forbids editing one; this says the *paint* is not
    # centred on it, which is a different claim and the true one. Off-grade the
    # ribbon and the deck disagree by p50 0.75 m and up to 4.90 m, and no
    # publisher draws a viaduct deck edge to correct it against.
    offset_m: float = 0.0
    # How `offset_m` was arrived at. `none` is a ribbon centred on its
    # centreline, which is every level-0 edge and every off-grade edge the deck
    # walk could not measure; `deck` is the structure the ribbon is drawn on.
    offset_source: str = "none"
    # 🔴 **The deck's two edges per vertex, in the LEFT-of-travel frame
    # (`Q107`).** `[(left_m, right_m), ...]`, one pair per polyline vertex, so
    # the structure occupies `[-right_m, +left_m]` about the centreline there.
    # Empty everywhere the deck walk published nothing, which is every level-0
    # edge. ⚠️ **`width_m` and `offset_m` are aggregates OF this** — the median
    # sum and the median difference — so the three can disagree along an edge
    # and that disagreement is the point rather than an inconsistency.
    deck_rim_m: tuple[tuple[float, float], ...] = ()
    # Which run of `source_id` this is, after clipping split the feature: the
    # second half of the identity `(source_id, run)` that survives across
    # regions (`Q116`). `edge_id` is a per-region ordinal and does not.
    run: int = 0
    # The region that owns this edge, where it is not this one (`P5-7e`). Set on
    # every entry of `foreign_edges` and on nothing in `edges`.
    foreign: str | None = None
    # Which class of street this is (`STREET_CLASSES`), from the published street
    # hierarchy joined by street code (`_StreetIndex`). None where the city
    # publishes none, or this edge carries no code or has no same-code segment
    # in reach — drawn as a minor road, never guessed from its width.
    street_class: str | None = None


@dataclass(frozen=True)
class TurnRestriction:
    from_edge: int
    via_node: int
    to_edge: int


@dataclass
class _Counts:
    """Where one edge's heights came from.

    Returned rather than written straight into `RoadReport`, which is the
    convention `_heights` already set and the samplers were breaking. It also
    keeps them callable from a test without building a report to inspect —
    and the three functions carrying `P2-7`'s decisions are the ones that most
    need to be.
    """

    off_terrain: int = 0
    added: int = 0
    sampled: int = 0
    gated: int = 0
    ends_lifted: int = 0
    # Of those: walked on past a touch of the ground to where the structure last
    # stands off it, and let down from a structure that stops in the air (`Q336`).
    ends_carried_on: int = 0
    ends_let_down: int = 0
    ends_not_let_down: int = 0
    ends_descended: int = 0
    ends_over_grade: int = 0
    # Over the cap and brought down all the same, the run listed in
    # `deck.steep_descents` (`Q357`): apart from `ends_descended`, so the keeps
    # under the cap stay a population the cap alone decided.
    ends_steep: int = 0
    ends_no_target: int = 0
    touchdown_grade_pct: list[float] = field(default_factory=list)
    # An off-grade edge `_deck_heights` found no usable structure under at all,
    # so its heights are the level's flat offset. `build_region` collects it for
    # `_bridge_uncovered`.
    uncovered: bool = False
    on_structure: int = 0
    # `Q19`'s counter. Kept apart from `on_structure` rather than folded in, for
    # the reason the two flags are kept apart: one number covering both would
    # report a walled ramp as a deck.
    bounded: int = 0
    # `Q24`'s stations, kept apart from `added` rather than folded into it: the
    # two are added for different reasons on different edges, and one number
    # covering both would report the at-grade work as deck sampling.
    #
    # `offered` is what the resample inserted before thinning and `followed` is
    # what survived it; `edges_followed` is 1 for an edge that took the path at
    # all, which is not the same as one that gained a station.
    followed: int = 0
    offered: int = 0
    edges_followed: int = 0


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------


def simplify(points: np.ndarray, tolerance_m: float) -> np.ndarray:
    """Douglas-Peucker: drop vertices no further than `tolerance_m` off the line.

    Endpoints are always kept, which is what makes this safe to run before node
    snapping — the coordinates two edges meet at are exactly the ones this
    cannot move.

    Iterative rather than recursive: an over-densified centreline here runs to
    54,330 vertices, and the recursion depth that produces is a stack overflow
    on nearly-collinear input, which is precisely the input that produces it.
    """
    return points[simplify_mask(points, tolerance_m)]


def simplify_mask(points: np.ndarray, tolerance_m: float) -> np.ndarray:
    """Which vertices `simplify` keeps, as a boolean mask.

    Split out because `Q24` thins a *height profile* and then has to apply the
    answer to the plan positions those heights were sampled at — so it needs the
    selection, not the selected points. Recovering the mask by matching returned
    rows back to their sources would be a float comparison standing in for an
    identity the algorithm already knows.
    """
    if tolerance_m <= 0.0 or len(points) < 3:
        return np.ones(len(points), dtype=bool)

    keep = np.zeros(len(points), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        offsets = _perpendicular_distance(points[start + 1 : end], points[start], points[end])
        worst = int(offsets.argmax())
        if offsets[worst] > tolerance_m:
            split = start + 1 + worst
            keep[split] = True
            stack.append((start, split))
            stack.append((split, end))
    return keep


def resample(plan: np.ndarray, spacing_m: float) -> np.ndarray:
    """A plan polyline with stations inserted until no two are `spacing_m` apart.

    Every existing vertex is kept to the bit and only interior stations are
    added, so the line's shape in plan is untouched: this exists to ask the
    height field more questions along the same road, not to redraw it. Restating
    the line at evenly spaced stations instead — the obvious way to write this —
    would discard exactly the vertices `simplify` has just finished deciding are
    load-bearing, and cut every corner it left in.

    Justified by the worst vertex gap rather than the typical one. `P2-7`
    measured off-grade spacing at median 10.8 m, and sampling at today's
    vertices alone already clears the ±0.5 m criterion at p90. What it does not
    clear is the maximum: a 71.5 m gap on `FLEMING ROAD` spans structure
    climbing 4.25 to 5.05 m, a chord across it is 4.84 m out, and that is the
    defect the `P2-5` drive found. p90 hides it; the maximum is the acceptance.

    Station count is `edge length / spacing_m` with no ceiling, so this is the
    one place a mistyped `resample_m` in a city file turns into an allocation
    rather than an error. `config.py` refuses zero and negatives, which bounds
    it in practice; nothing bounds a typed `0.01`.
    """
    return resample_anchored(plan, spacing_m)[0]


def resample_anchored(plan: np.ndarray, spacing_m: float) -> tuple[np.ndarray, np.ndarray]:
    """`resample`, and where each of the *original* vertices ended up in it.

    ⚠️ **The arithmetic `resample` documents lives here** — both traps it names
    are properties of this body: only interior stations are added, so a line's
    plan shape is untouched; and the station count is `edge length / spacing_m`
    with no ceiling, so a mistyped `resample_m` becomes an allocation rather
    than an error.

    The anchors are split out because `Q24` thins the stations back down and
    must not thin away a vertex `simplify` decided was load-bearing in plan.
    Knowing which they are is the whole of what makes that safe, and the indices
    are a by-product of the arithmetic below — recovering them afterwards would
    mean comparing floats for an identity this function already has.
    """
    if spacing_m <= 0.0 or len(plan) < 2:
        return plan, np.arange(len(plan))

    steps = plan_steps_2d(plan)
    # At least one piece per segment, so a repeated vertex survives rather than
    # dividing by zero on its way to being dropped.
    pieces = np.maximum(np.ceil(steps / spacing_m).astype(np.int64), 1)
    # The exclusive prefix sum of `pieces` is where each segment's own start
    # vertex lands, and the total is where the final vertex does — so `anchors`
    # is that prefix sum with the end appended, and the two uses below are one
    # array rather than two spellings of it.
    anchors = np.concatenate([np.cumsum(pieces) - pieces, [int(pieces.sum())]])
    if not (pieces > 1).any():
        return plan, anchors

    # Each new station's position within its own segment, as a fraction. The
    # subtracted term is that same prefix sum — the idiom `terrain.py` spreads
    # triangles across cells with, and for the same reason: a Python loop over
    # segments is what this stage cannot afford per edge.
    starts = np.repeat(np.arange(len(steps)), pieces)
    within = np.arange(anchors[-1]) - np.repeat(anchors[:-1], pieces)
    fraction = (within / np.repeat(pieces, pieces))[:, None]
    # Fraction zero reproduces the original vertex exactly, which is what makes
    # "every vertex is kept" true rather than approximately true.
    stations = plan[starts] + fraction * (plan[starts + 1] - plan[starts])
    return np.vstack([stations, plan[-1]]), anchors


def clip(
    points: np.ndarray,
    high: tuple[float, float],
    *,
    min_length_m: float,
    low: tuple[float, float] = (0.0, 0.0),
) -> list[np.ndarray]:
    """The runs of a polyline that lie inside `low`-`high`, in game plan metres.

    Roads are cut at the region boundary rather than kept whole the way
    buildings are. A building overhanging its tile is half a footprint; a road
    feature overhanging the region is the Central-Wan Chai Bypass, which enters
    the geodatabase's spatial filter because its bounding box grazes the region
    and then runs 570 m out into the harbour. Left whole, 14.2% of the region's
    road length would be geometry no one can drive on — and `P1-4` would build
    a ribbon mesh for all of it.

    Cutting is safe here in a way it is not for a mesh: a polyline cut in two is
    two polylines, with no open shell and nothing to seam. The cut point becomes
    an ordinary endpoint node, which is what the map edge should be anyway.

    Runs shorter than `min_length_m` are dropped — a feature clipping a corner
    of the region contributes a stub no vehicle can occupy.

    ⚠️ **This rectangle is no longer the region join (`Q116`, `P5-7e`).** Two
    neighbours built on their own rectangles met at a hard edge with no
    continuing graph, ribbon, kerb run or lamp row. The box is now
    `Config.clip_extent` — the union of the region and its declared neighbours,
    with `low` below `(0, 0)` where a neighbour lies west or north — so a
    crossing feature is kept whole across the internal line and cut only at the
    outer edge of declared territory. Which region publishes it as its own is
    `build_region`'s ownership rule; the rectangle stays as the sheet selector.
    """
    if len(points) < 2:
        # A NULL or single-vertex geometry is legal in a geodatabase and is not
        # a road. Returned as nothing here rather than allowed through, because
        # the caller indexes `[0]` and `[-1]` to find the edge's end nodes.
        return []

    runs: list[np.ndarray] = []

    # The overwhelming majority of centrelines are wholly inside, and the walk
    # below is a Python loop over every vertex — 175,610 of them in this region,
    # three quarters belonging to five over-densified features that never leave
    # it. Testing the whole array first keeps that off the slow path. It still
    # goes through `_close`, so the minimum length is one rule rather than two.
    if inside_plan(points[:, 0], points[:, 1], low, high).all():
        _close(runs, points, min_length_m)
        return runs

    current: list[np.ndarray] = []
    for start, end in itertools.pairwise(points):
        span = _segment_inside(start, end, high, low)
        if span is None:
            _close(runs, current, min_length_m)
            current = []
            continue

        enter, leave = start + span[0] * (end - start), start + span[1] * (end - start)
        if not current:
            current = [enter]
        elif abs(current[-1][0] - enter[0]) > _JOIN_EPSILON_M or (
            abs(current[-1][1] - enter[1]) > _JOIN_EPSILON_M
        ):
            # The line left the region and came back within one segment.
            _close(runs, current, min_length_m)
            current = [enter]
        current.append(leave)

    _close(runs, current, min_length_m)
    return runs


def _close(
    runs: list[np.ndarray], current: Sequence[np.ndarray] | np.ndarray, min_length_m: float
) -> None:
    if len(current) < 2:
        return
    run = np.asarray(current)
    if float(plan_steps_2d(run).sum()) >= min_length_m:
        runs.append(run)


def _segment_inside(
    start: np.ndarray,
    end: np.ndarray,
    high: tuple[float, float],
    low: tuple[float, float] = (0.0, 0.0),
) -> tuple[float, float] | None:
    """Liang-Barsky: the parameter interval of a segment inside the rectangle."""
    delta = end - start
    lower, upper = 0.0, 1.0
    for axis in (0, 1):
        for gradient, offset in (
            (-delta[axis], start[axis] - low[axis]),
            (delta[axis], high[axis] - start[axis]),
        ):
            if gradient == 0.0:
                # Parallel to this edge: either wholly on the right side or not
                # in the rectangle at all, and no interval to narrow.
                if offset < 0.0:
                    return None
                continue
            crossing = offset / gradient
            if gradient < 0.0:
                if crossing > upper:
                    return None
                lower = max(lower, crossing)
            else:
                if crossing < lower:
                    return None
                upper = min(upper, crossing)
    return (lower, upper) if lower < upper else None


def _perpendicular_distance(points: np.ndarray, start: np.ndarray, end: np.ndarray) -> np.ndarray:
    line = end - start
    length = float(np.hypot(*line))
    if length == 0.0:
        # A closed segment has no line to measure against, so fall back to
        # distance from the shared endpoint. Without this a loop road — a
        # roundabout drawn as one feature — collapses to nothing.
        return np.hypot(*(points - start).T)
    # The 2D cross product, written out: `np.cross` dropped support for
    # 2-vectors in numpy 2.0.
    offset = points - start
    return np.abs(line[0] * offset[:, 1] - line[1] * offset[:, 0]) / length


@dataclass(frozen=True)
class _Pending:
    """One clipped, simplified run, held until the graph's levels are known.

    ⚠️ `edge.polyline` and `edge.on_structure` are empty until `_shaped` fills
    them, and they are the only fields that are not already final. Empty rather
    than provisional on purpose:
    a placeholder height is a plausible number that would survive a missed
    assignment, whereas an empty list cannot be mistaken for geometry and
    `_node_heights` indexes `polyline[0]` on every edge — so a run that somehow
    escaped the second pass raises there rather than shipping a flat road.
    """

    edge: Edge
    plan: np.ndarray


@dataclass(frozen=True)
class _Deck:
    """The structure to sample and the thresholds for reading it, both present.

    A type rather than a convention. The alternative — three optional fields and
    a `samples_structure` flag the samplers trust their caller to have checked —
    makes "this city samples decks" something each sampler has to re-assert, and
    an assertion is what you write when the shape cannot say it. Narrowing
    `_Surfaces.deck` once says it for every caller downstream.
    """

    field: HeightField
    thresholds: DeckSampling
    # What `elevation_levels` maps level 0 to: the height a touchdown descends
    # *to* (`Q90`). The one quantity a deck sampler needs that is not about the
    # deck, and it is here rather than a fifth argument to `_measured` because
    # the descent is deck sampling — it exists only where a deck stops.
    #
    # Read from the city rather than assumed zero because the target is the
    # **unlifted** street, which is `_from_terrain`'s `terrain + deck_m` at level
    # 0 — so a city that puts level 0 anywhere but zero would otherwise land its
    # ramps that far off the road they meet. ⚠️ Not `_lifted_heights`' reasoning,
    # which says the opposite about its own end: a *lifted* end deliberately does
    # not add the flat offset, because it is resting on a ramp deck rather than
    # on the ground the offset is measured from.
    level_zero_m: float
    # This region's `deck.steep_descents`: the runs `_descend` brings down over
    # the cap (`Q357`).
    steep: frozenset[tuple[int, int]] = frozenset()

    def floor(self, terrain: np.ndarray) -> np.ndarray:
        """The lowest a structure sample may sit and still be a deck.

        One expression shared by both samplers, which reach it by different
        routes — one rejects what falls below it, the other asks for the lowest
        slab above it. Written twice they would drift silently, and a wrong
        floor changes heights without changing anything that looks like an error.
        """
        return terrain - self.thresholds.max_below_terrain_m


@dataclass(frozen=True)
class _Surfaces:
    """What the road stage samples heights from, and how closely.

    All three are optional and independently so: a city may take its heights
    from the terrain without sampling decks or following the ground, and
    `load_config` refuses either of the latter two without the first.

    `profile` is thresholds rather than a field because it has no geometry of
    its own — it says how finely to ask `ground`, which is why it sits here
    beside it rather than pairing with a field the way `_Deck` does.
    """

    ground: HeightField | None
    deck: _Deck | None
    profile: GroundProfile | None
