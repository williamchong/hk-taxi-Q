"""Measure each level-0 edge's carriageway width from what the publishers drew (`Q95`).

`roadgraph.json`'s `width_m` was `lanes x lane_width_m` on every edge — 6.4 m on
720 of the region's 737 — which `Q95` established is not merely underived but
**outside** TD's published range: Table 3.4.2.1 puts a two-lane single
carriageway at 7.3 m minimum and allows 6.75 m only *per direction* of a dual.
This stage replaces that number with a measurement wherever two publishers
license one, and leaves it authored where they do not.

🔴 **This is a second implementation of a survey `tools/carriageway_margin.py`
already performs, and the duplication is deliberate.** `CLAUDE.md` records that
the tool "shares no code with what it grades" — that independence is the only
reason its verdict on the shipped ribbon means anything, and importing this
module into it, or it into this one, would retire the grader to save six hundred
lines. The two are expected to *agree*; where they do not, that is a finding
about one of them, which is exactly what a grader is for. `Q95`.

⚠️ **Nothing here may be a bound of its own.** Every figure this stage refuses
on comes from `carriageway_survey.width_bounds` in the city file, transcribed
from TD's Transport Planning & Design Manual under hard rule 3 — the second city
has its own manual. The classification rule is `Q95`'s: `beyond = span - own` is
the room an opposed carriageway would need, and under one through lane there is
none, so the ray stopped at the far kerb of the road it was walking.

⚠️ **It runs where `_kerbside` runs and for `_kerbside`'s reason** — after every
edge exists, because the join is geometric rather than by key. A station needs
to know which graph nodes are near it and which centreline lies across its far
ray, and neither question can be asked while the edge list is still being built.
"""

from __future__ import annotations

import itertools
import logging
import math
from collections import defaultdict
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass, field
from typing import Any, NamedTuple

import numpy as np

from pipeline import carriageway_area, gdb
from pipeline.config import (
    BOTH,
    CARRIAGEWAY_AREA,
    FORWARD,
    CarriagewayEdge,
    Config,
    WidthBounds,
)
from pipeline.crs import GameTransform
from pipeline.fetch import source_reads
from pipeline.geometry import orient
from pipeline.polyline import (
    Segments,
    axis_residual_deg,
    directed_residual_deg,
    game_heading_deg,
    plan_lengths,
    plan_lengths_2d,
)
from pipeline.terrain import HeightField

log = logging.getLogger(__name__)

# Station spacing along an edge, and how far from a graph node a station is
# discarded. Both match the instrument's defaults, because two surveys that
# walk differently cannot be compared and comparison is the whole point of
# keeping the second one.
STATION_M = 4.0
JUNCTION_M = 12.0
# How far a perpendicular may travel before the station is unmeasurable. A cap
# rather than unbounded, because an uncapped ray finds *something* eventually
# and calls it a kerb.
MAX_RAY_M = 15.0
# Stations an edge needs before its median is read. Three is the instrument's,
# and it is what stops a 6 m stub publishing a width off one lucky ray.
MIN_STATIONS = 3
# What an edge resting on exactly two may do instead (`Q128`). 🔴 **The one thing
# that can stand in for the third station is that the two already say the same
# thing** — a median of two is a mean of two rays, so `MIN_STATIONS`' own
# objection is answered by agreement rather than by count, and a plain `n >= 2`
# would leave it standing. The tolerance is deliberately NOT a constant: it is
# this region's own mid-block leave-one-out scatter (`_station_scatter`), because
# half a metre is a different reading on a lane and on a dual carriageway, and a
# number chosen here would be the unsourced bar `Q113` was caught by.
MIN_AGREEING_STATIONS = 2
# The `width_source` a confirmed HyD strip publishes (`Q128`). A FIFTH value
# beside `authored`, `two_way_span`, `one_way_uncrossed` and `deck`, which is
# why `ROADGRAPH_SCHEMA` moved: a consumer reading that set as closed — and
# `centreline_error.py` reads it as an allowlist — is wrong, not merely
# looking at different bytes.
BASIS_STRIP = "hyd_strip"
# Which percentile of that scatter becomes the tolerance. The p90 is the
# grader's own (`Q127` read 2.77 m on Wan Chai), so the two surveys admit the
# same edges; a median would admit a pair disagreeing by more than half the
# instrument's own stations do.
AGREEMENT_PERCENTILE = 90.0
# Stations a DECK width needs. Still three, and `_deck_width_or_none` records why
# the two bars parted rather than pointing at this one.
DECK_MIN_STATIONS = 3

# Cell size of the segment index. ⚠️ **A lookup accelerator and nothing else** —
# it changes runtime and no published number, unlike the resolution constants in
# `clearance.py` that `Q51` found were deciding a count. The assertion that keeps
# it that way is that a cell is only ever used to *gather* candidates, which are
# then tested exactly.
_INDEX_CELL_M = 20.0


@dataclass
class CarriagewayReport:
    """What the survey measured, and what it refused.

    🔴 **The counters are derived from one unfiltered population**, never
    accumulated beside the guard that refuses. `Q95` built the instrument that
    way after `Q58`'s `drawn_gauge_m` trap had shipped in four stages, and the
    same rule holds here: `widths` carries every edge that got a median, and the
    bounds are applied where the number is read.
    """

    # Every level-0 edge that got a median, measured before anything is refused.
    spans_m: dict[int, float] = field(default_factory=dict)
    own_m: dict[int, float] = field(default_factory=dict)
    # The width finally assigned, per edge. A subset of `spans_m`'s keys.
    assigned_m: dict[int, float] = field(default_factory=dict)
    # Why each assigned edge was licensed, so a reader can tell a two-way span
    # from a one-way one that never crossed a median. They are different
    # measurements and pooling them is `Q57`'s generalisation.
    basis: dict[int, str] = field(default_factory=dict)
    # 🔴 **Which publishers supplied the stations behind each median, and it is a
    # SET rather than a winner** (`Q94`). The three do not measure the same
    # quantity: HyD carves traffic islands, run-ins and car parks out of its
    # carriageway, so it reads the *trafficable* surface where the two line
    # publishers run on to the kerb — worth p10 **-3.39 m** across this region.
    # Pooling those into one `width_m` without saying which is `Q57`'s
    # generalisation, a property established on one population and quoted for
    # another.
    #
    # ⚠️ **A set joined on `+`, never a dominant publisher**, because the loop
    # picks per *station* and the mixture is the common case: 201 edges here are
    # iB1000 alone, 21 are HyD alone, and **66 are mixed**. A "winner" would put
    # a 51% edge and a 49% edge in different populations over one station.
    publishers: dict[int, str] = field(default_factory=dict)

    stations_walked: int = 0
    stations_spanned: int = 0
    edges_walked: int = 0
    # Edges with a median that no rule licensed a width from.
    unattributed: int = 0
    # Assigned widths that fall under the manual's own two-lane minimum. TD's
    # table is headed *Minimum* and 3.4.2.2 lets a width fall below it, so this
    # is reported and never refused — refusing would delete Wan Chai's real
    # back streets and publish a region that agrees with the standard by
    # construction.
    under_minimum: int = 0

    # ── The two-station licence (`Q128`) ───────────────────────────────────
    #
    # The tolerance this region's own stations produced, and what it admitted and
    # refused. ⚠️ **`stations_two_disagreeing` is reachable at zero and must be
    # mutation-checked rather than read** (`Q72`): a build where every two-station
    # edge happens to agree is indistinguishable from one where the test was
    # deleted. ⚠️ `agree_m` is `None` where the region produced no scatter at all,
    # which licenses nothing extra rather than falling back to a number.
    agree_m: float | None = None
    stations_two_agreeing: int = 0
    stations_two_disagreeing: int = 0

    # ── The confirmed HyD strip (`Q128`) ───────────────────────────────────
    #
    # What the area reading found, and where each candidate went. ⚠️ **The
    # refusals are the half worth reading**: `strip_unconfirmed` is the count
    # the design rests on — the strip alone reads |p90| 2.53 m and is no better
    # than the invented width — so a fall towards zero means the confirmation
    # has stopped confirming, not that the reading improved.
    # 🔴 **`strip_agreement_m` is the only place in the BUNDLE the strip can be
    # graded, and it is NOT free — it costs 7.2 s of a 24 s stage.** The raster
    # walks every level-0 edge, and 59.6% of the stations belong to edges a ray
    # already measured, whose strip is read only to be compared and thrown away.
    # Skipping them is byte-identical on every published width (measured) and
    # loses exactly this line, so the cost is the instrument's price and not
    # waste. Its LENGTH is how many edges both read — a separate count would be
    # the same filter written twice and free to disagree.
    # It is recorded and never gated: those edges publish
    # the ray's answer whatever it says, so a widening spread is a finding to
    # go and look at. ⚠️ It is NOT the licence — `Q127` grades the strip
    # against the survey on the same population and reads |p90| 2.53 m, so a
    # tight median here is agreement about the easy edges, not about the
    # short ones the strip is published on.
    strip_rings: int = 0
    strip_stations_unsurveyed: int = 0
    strip_read: int = 0
    # The strip's two refusals (`AreaReport`), carried so the stage can print
    # them: counted there and read nowhere until 2026-11-14.
    strip_under_covered: int = 0
    strip_all_mouth: int = 0
    strip_agreement_m: list[float] = field(default_factory=list)
    strip_outside_bounds: int = 0
    strip_unconfirmed: int = 0
    # Which reading confirmed each published strip, by edge id.
    confirmed_by: dict[int, str] = field(default_factory=dict)

    # ── The lane count, bracketed off the width above (`Q94`) ──────────────
    #
    # 🔴 **The bracket for every assigned width, recorded before anything is
    # read from it**, which is what lets every counter below be a property. The
    # class docstring's rule is not decoration here: a `lanes_ambiguous`
    # incremented beside the guard that refuses would count only the edges the
    # rule declined, and could never say how much of the population that was.
    lanes_bracket: dict[int, tuple[int, int]] = field(default_factory=dict)
    # The count finally published, and why. A subset of `lanes_bracket`'s keys.
    lanes: dict[int, int] = field(default_factory=dict)
    lanes_basis: dict[int, str] = field(default_factory=dict)
    # ⚠️ **A finding, not a counter.** TPDM 3.4.2.7 forbids dividing a two-way
    # single carriageway into three lanes other than as a climbing lane, so an
    # unambiguously odd bracket of three or more on a two-way edge is a
    # statement about the measurement or the `direction` field — reported, and
    # never corrected into agreement.
    lanes_odd_two_way: list[int] = field(default_factory=list)

    # ── The lane row, and what it was allowed to resolve (`Q94`) ───────────
    #
    # Every arrow-carrying edge's stated count, whether or not this stage has a
    # bracket for it — so what `roads.py` logs is the whole population this stage
    # read, not the subset it could act on.
    # ⚠️ **This is NOT what grades the two implementations against each other.**
    # That is `arrows._grade_against_the_graph`, which reads `lanes_source` back
    # out of `roadgraph.json` and so covers only the edges a row was published
    # on. Nothing serialises this dict, so widening it buys no coverage until
    # something does.
    lane_rows: dict[int, LaneRow] = field(default_factory=dict)
    # 🔴 **A row BELOW its bracket is an unpainted lane, not a narrower road.**
    # A lane carrying no turn arrow is invisible to the row, which makes the row
    # a lower bound — so this is reported and never used. **7** edges today.
    lanes_row_below_bracket: list[int] = field(default_factory=list)
    # 🔴 **A row ABOVE its bracket is a finding about one of the two readings.**
    # `e403` reads 7.70 m with four arrows abreast — 1.9 m a lane — so either the
    # width under-reads (HyD carves islands and run-ins out and publishes the
    # *trafficable* surface, p10 -3.39 m below iB1000's kerb-to-kerb) or the row
    # over-counts. **6** edges today. Reported; go and look; never retuned.
    # ⚠️ **A row agreeing with the published count is filed as agreement, not
    # here**, even where it sits outside its bracket — see `_resolve_with_rows`.
    lanes_row_over_bracket: list[int] = field(default_factory=list)
    # Rows of a single arrow, which state a marking rather than a lane count.
    # See `_resolve_with_rows` for why they are refused rather than floored.
    lanes_row_single: list[int] = field(default_factory=list)
    # Rows agreeing with a bracket the width already resolved on its own — two
    # readings sharing no input, landing on the same integer. Nothing to
    # publish; counted because it is the only free cross-check either has.
    lanes_row_agreeing: list[int] = field(default_factory=list)
    # 🔴 **Two-way edges whose row put a count back that 3.4.2.7 had struck out**
    # (`Q126`). The manual's clause removes the odd counts from an *ambiguous*
    # two-way bracket; a row of two arrows abreast in one direction of a two-way
    # street is that clause's own exception painted on the road — a lane added
    # at the approach — so the count is read against TD's width range alone.
    # A subset of `lanes` with basis `arrows`; listed apart because it is the
    # one place a row overrides a narrowing rather than resolving a range.
    lanes_row_odd_two_way: list[int] = field(default_factory=list)
    # 🔴 **Counts a row RAISED where no width was licensed at all**
    # (`_raise_unmeasured_with_rows`), published as `lanes_source:
    # arrows_unmeasured`. Kept OUT of `lanes` on purpose: every counter above
    # ranges over measured widths and `lanes` is "a subset of `lanes_bracket`'s
    # keys", which this population is by definition not.
    lanes_unmeasured: dict[int, int] = field(default_factory=dict)
    # Unmeasured edges whose row stated a count at or under the authored one —
    # the row is a lower bound, so that says nothing and nothing moves.
    lanes_row_unmeasured_not_above: list[int] = field(default_factory=list)

    # ── The deck a ribbon is drawn on (`Q103`) ─────────────────────────────
    #
    # 🔴 **A different truth side from everything above, and the reason is
    # measured.** Every field above reads what a *publisher* drew. Off-grade
    # those lines are a 2D plan projection, so a ray from a deck centreline
    # finds the kerb of the street underneath — they license 5 of 45 level-1
    # edges and 2 of the 5 would publish a width wider than the deck. The only
    # source that knows where a viaduct deck is, is the model, and `roads.py`
    # already reads it as a `HeightField` for the polyline's own height.
    #
    # ⚠️ **`roads._reassign` publishes both** as `width_m` / `offset_m` with
    # `width_source: deck`, and `schema_version` 9 exists because of it. They
    # were recorded and unread for exactly one commit, which is what let the
    # walk be graded against `deck_margin.py` before the bundle moved.
    deck_span_m: dict[int, float] = field(default_factory=dict)
    # 🔴 **SIGNED, in `_stations`' RIGHT-of-travel frame, and that is not the
    # frame `surface.mitres` draws in.** The two normals in this repo are
    # opposite on purpose (`CLAUDE.md`), so whatever finally consumes this owes
    # a *named* negation and a mutation check — `Q78`'s defect is precisely an
    # unsigned magnitude that could not report the direction of its own move.
    # Positive means the deck's centre lies right of the published centreline.
    deck_offset_m: dict[int, float] = field(default_factory=dict)
    # 🔴 **The same deck, per published VERTEX and not collapsed (`Q107`).**
    # `(left_m, right_m)` per vertex in `surface.mitres`' LEFT-of-travel frame,
    # already negated out of `_stations`' right one — so the deck occupies
    # `[-right_m, +left_m]` about the published centreline and a consumer owes
    # no further sign work. `deck_span_m` and `deck_offset_m` are the median of
    # the sum and of the difference of these, which is what `Q103` shipped and
    # what could not fit a deck that changes width along its length.
    #
    # ⚠️ **Interpolated onto the vertices, never one value per station.** The
    # walk runs at `STATION_M` and the polyline's vertices are wherever the
    # publisher put them; `surface.py` needs the latter, because its ribbon is
    # built from `published_half_widths`, which is per vertex.
    deck_rim_m: dict[int, list[tuple[float, float]]] = field(default_factory=dict)
    # ── The most lanes a deck can hold, as a CEILING and never an assignment ──
    #
    # 🔴 **`Q114`. It refuses a count and never publishes one.** No turn arrows
    # are painted on any bridge deck in this region and the line publishers'
    # 2D rays find the street underneath, so off-grade there is no lane-count
    # evidence at all and `lanes` is `lanes_for(speed_limit)` — the speed-limit
    # table, which reads a 70 kph slip road as three lanes and drew 1.15 m
    # strips on `e306` CANAL ROAD FLYOVER (`Q113` B).
    #
    # ⚠️ **Bracketing the deck width and PUBLISHING the result is refused**, and
    # `Q113` refused it first: a deck span is a reading `Q103` took off the
    # structure, not a carriageway a publisher surveyed, so assigning a count
    # from it would give `lanes` a provenance the width does not have. What is
    # licensed is the other direction — paint cannot be wider than the structure
    # it is painted on, which is the same licence `Q107` already took to cut the
    # ribbon to `deck_rim_m` — so a count the deck cannot hold is refused and a
    # count it can hold is left exactly as authored. 🔴 **One-sided on purpose**:
    # 8 of this region's 36 deck edges are authored *below* their deck bracket
    # and not one of them moves.
    #
    # ⚠️ **Floored at 1**, because a deck narrower than TPDM's own through lane
    # brackets to zero and a road with no lanes cannot be drawn at all.
    #
    # ⚠️ **There is deliberately NO "edges the ceiling bit on" list beside this.**
    # One was written and removed in review: it appended on `edge.lanes > ceiling`
    # — the *authored* count — while `roads.py` cuts against whatever count
    # stands, which is the ray-licensed one where there is one. The two agree
    # only because an off-grade edge never reaches `report.lanes`, a condition in
    # another module, so it was a counter naming a population this code does not
    # act on. `roads.py` derives it from the `lanes_source` it actually wrote.
    deck_lane_ceiling: dict[int, int] = field(default_factory=dict)
    # Stations whose centreline stood on no deck at all — the ribbon is off its
    # own structure there, which is the defect this exists to size.
    deck_stations_off: int = 0
    deck_stations_on: int = 0
    # Off-grade edges the walk could not reduce to a width — too few stations
    # survived the junction guard, or too few found a deck at all.
    # ⚠️ **Named for what it counts.** It was `deck_edges_unsampled`, which
    # reads as "no deck field", and that case never reaches this counter: it is
    # only touched where a field *is* present. These edges keep their authored
    # width, never a publisher's.
    deck_edges_unmeasured: int = 0
    # Stations where the walk hit `DECK_MAX_LATERAL_M` before the deck ended, so
    # the span is a lower bound. ⚠️ Kept as a measurement rather than refused —
    # a tenth of directions reach the cap on the widest interchanges — but a
    # rising count means the cap has stopped clearing the decks it is sized for.
    deck_stations_saturated: int = 0
    # Stations whose deck carries an opposed road too, cut to the middle of the
    # two (`Q306`).
    deck_stations_shared: int = 0
    # The same, left whole: the share would not hold one through lane.
    deck_stations_unshared: int = 0

    @property
    def measured(self) -> int:
        return len(self.assigned_m)

    @property
    def lanes_resolved(self) -> int:
        """Brackets that named one count, before the floor is applied."""
        return sum(1 for low, high in self.lanes_bracket.values() if low == high)

    @property
    def lanes_ambiguous(self) -> int:
        """Brackets TD's own range does not resolve. These keep the authored count."""
        return sum(1 for low, high in self.lanes_bracket.values() if high > low)

    @property
    def lanes_unresolved(self) -> int:
        """Ambiguous brackets the arrow row did not resolve either.

        ⚠️ **Not `lanes_ambiguous`, and the two stopped being the same number in
        `Q94`.** An ambiguous bracket used to mean "keeps the authored count",
        and the log line said so; since the row can resolve one, the population
        that falls back to the authored count is this narrower one. Kept as two
        properties rather than one corrected in place, because the *bracket*
        being ambiguous is still the thing `_lane_bracket` is graded on.
        """
        return sum(
            1
            for edge_id, (low, high) in self.lanes_bracket.items()
            if high > low and edge_id not in self.lanes
        )

    @property
    def lanes_single(self) -> int:
        """Measured widths resolving to ONE lane — a population, not a leftover.

        ⚠️ **Not every single-lane edge in the finished graph**, and the two
        differ by exactly the deck cap: `roads.py` may cut an off-grade count to
        1 after this report is written, and it does on 3 of this region's edges
        — 57 here against 60 published. Widening the wording to "edges published
        as one lane" would make this report claim something about a document it
        does not write, which is a claim it cannot keep.

        🔴 **It replaces `lanes_floored`, and that counter was WRITE-ONLY** —
        defined here and read by nothing, in a repo whose own rule is that a
        counter describing a population the code did not act on is the thing to
        go looking for. What it counted no longer exists: since `Q114` a
        resolved bracket of one is published as one.

        ⚠️ **This one is read** — `roads.py` logs it — and it has to be, because
        it is exactly the population `RoadGraph.lane_offset`'s floor now stands
        over. At zero the floor has stopped mattering; growing, more of the
        region is drawn with no lane line down the middle of it.
        """
        return sum(1 for count in self.lanes.values() if count == 1)


@dataclass(frozen=True)
class _Segments:
    """A segment soup with a uniform grid over it, in the frame it was read in.

    Built rather than borrowed: `geometry.py` offers the exact predicates
    (`orient`) and no index, and an index is what turns 13,500 stations against
    29,000 segments from a minute into a second.
    """

    starts: np.ndarray
    ends: np.ndarray
    buckets: dict[tuple[int, int], list[int]]

    @staticmethod
    def build(starts: np.ndarray, ends: np.ndarray) -> _Segments:
        buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for row, (a, b) in enumerate(zip(starts, ends, strict=True)):
            lo = np.minimum(a, b) / _INDEX_CELL_M
            hi = np.maximum(a, b) / _INDEX_CELL_M
            for cx in range(int(np.floor(lo[0])), int(np.floor(hi[0])) + 1):
                for cy in range(int(np.floor(lo[1])), int(np.floor(hi[1])) + 1):
                    buckets[(cx, cy)].append(row)
        return _Segments(starts, ends, buckets)

    def near(self, origin: np.ndarray, direction: np.ndarray, reach: float) -> np.ndarray:
        """Candidate rows whose cell the probe passes through.

        Gathers over the probe's bounding cells rather than walking the ray in
        order. Order would let an early exit skip the exact test, and the exact
        test is what makes the cell size inert.
        """
        far = origin + direction * reach
        lo = np.minimum(origin, far) / _INDEX_CELL_M
        hi = np.maximum(origin, far) / _INDEX_CELL_M
        rows: list[int] = []
        for cx in range(int(np.floor(lo[0])), int(np.floor(hi[0])) + 1):
            for cy in range(int(np.floor(lo[1])), int(np.floor(hi[1])) + 1):
                rows.extend(self.buckets.get((cx, cy), ()))
        return np.unique(np.asarray(rows, dtype=np.int64)) if rows else np.empty(0, np.int64)

    def first_hit(self, origin: np.ndarray, direction: np.ndarray, reach: float) -> float | None:
        """Distance to the NEAREST crossing within `reach`, or None.

        🔴 **The nearest, not the first found.** A bucket holds its segments in
        insertion order, so taking the first hit inside one makes the answer
        depend on which sheet was read first — `tools/carriageway_margin.py`'s
        own test file opens by naming that as the quiet failure its tests exist
        for, and the same trap is reachable here.

        Crossing is decided by `geometry.orient`, the pipeline's own predicate,
        and only the surviving segments have a distance computed. That split is
        what keeps a degenerate segment — a repeated vertex, whose direction is
        undefined — out of the arithmetic rather than inside it producing a
        silent zero.
        """
        _, distance = self.hits(origin, direction, reach)
        return float(distance.min()) if len(distance) else None

    def hits(
        self, origin: np.ndarray, direction: np.ndarray, reach: float
    ) -> tuple[np.ndarray, np.ndarray]:
        """Every segment the probe crosses within `reach`: its row and how far along."""
        rows = self.near(origin, direction, reach)
        far = origin + direction * reach
        a, b = self.starts[rows], self.ends[rows]

        # Proper crossing, both ways round, via the pipeline's own orientation
        # test. Collinear touches fall out: `orient` returns 0 and the strict
        # sign comparison rejects it, which is the right answer for a kerb the
        # ray runs along rather than through.
        d1, d2 = orient(a, b, origin), orient(a, b, far)
        d3, d4 = orient(origin, far, a), orient(origin, far, b)
        crosses = (d1 * d2 < 0.0) & (d3 * d4 < 0.0)
        rows, a, b = rows[crosses], a[crosses], b[crosses]
        # Distance along the probe to each crossing. The denominator cannot
        # vanish here: a segment parallel to the probe cannot have produced
        # opposite signs above.
        seg = b - a
        denominator = direction[0] * seg[:, 1] - direction[1] * seg[:, 0]
        offset = a - origin
        distance = (offset[:, 0] * seg[:, 1] - offset[:, 1] * seg[:, 0]) / denominator
        ahead = distance > 0.0
        return rows[ahead], distance[ahead]


def _read_publisher(
    city: Config,
    spec: CarriagewayEdge,
    region_id: str,
    transform: GameTransform,
) -> _Segments:
    """One publisher's carriageway edge, in the frame the graph is already in.

    ⚠️ **Both grade filters are EXCLUSIONS, and that is the opposite of the
    obvious reading.** At grade is the *unmarked* case in both files — a null
    relative level in TD's drawings, a code absent from iB1000's list — so an
    inclusion filter keeps 57% of the layer, all of it flyover, and still
    reports a plausible number. `Q57` measured that the drawings' commonest
    relative level is the elevated one.
    """
    wanted, off_grade = set(spec.codes), set(spec.off_grade_codes)
    elevation_field = spec.elevation_field
    starts: list[np.ndarray] = []
    ends: list[np.ndarray] = []
    # Both frames widened together (`P5-7c`): a wide bbox over the narrow sheet
    # list would stop a tiled publisher at the sheets' own edge, ~85 m past the
    # shared line, and read as silence where the reach asked for 133 m.
    bbox = city.read_box(region_id).bbox
    reads = source_reads(city, spec, region_id, root=None, bounds=city.read_bounds(region_id))
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        codes = layer.column(spec.layer.field("edge_type"))
        levels = layer.column(elevation_field) if elevation_field else None
        area = spec.geometry == CARRIAGEWAY_AREA
        if area:
            owners, rings = gdb.polygons(layer)
            runs = [
                (owner, ring) for owner, part in zip(owners, rings, strict=True) for ring in part
            ]
        else:
            owners, parts = gdb.polylines(layer)
            runs = list(zip(owners, parts, strict=True))
        run_starts: list[np.ndarray] = []
        run_ends: list[np.ndarray] = []
        for owner, points in runs:
            if str(codes[owner]) not in wanted:
                continue
            if levels is not None and str(levels[owner]) in off_grade:
                continue
            projected = np.asarray(points, dtype=np.float64)
            game_x, _, game_z = transform.to_game(projected[:, 0], projected[:, 1])
            plan = np.column_stack([game_x, game_z])
            keep = np.any(np.diff(plan, axis=0) != 0.0, axis=1)
            if not keep.any():
                continue
            run_starts.append(plan[:-1][keep])
            run_ends.append(plan[1:][keep])
        if area:
            run_starts, run_ends = _union_boundary(run_starts, run_ends)
        starts.extend(run_starts)
        ends.extend(run_ends)
    if not starts:
        return _Segments.build(np.empty((0, 2)), np.empty((0, 2)))
    return _Segments.build(np.vstack(starts), np.vstack(ends))


def _union_boundary(
    starts: list[np.ndarray], ends: list[np.ndarray]
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """The outline of a set of abutting polygons, with the seams between them gone.

    🔴 **Without this an area publisher measures the wrong thing, and plausibly.**
    HyD tiles Wan Chai's carriageway into **552** polygons; the boundary between
    two of them is a maintenance division, not a kerb, and a ray stops at the
    first one it crosses. The result is a width that is short by however far the
    nearest seam happens to lie — a number in the right range, on the right road,
    and wrong.

    A seam is a segment two polygons both draw, so it appears **twice** and the
    union's own edge appears once. Dropping every repeat leaves the outline.

    ✅ **Measured against the method that needs no such rule**: walking outward
    until the point leaves every polygon steps through seams by construction.
    Over 126 stations the two agree to a **max of 0.037 m**, all of it the walk's
    own 0.02 m step, so this is the same measurement at a fraction of the cost.

    ⚠️ **It assumes abutting polygons share vertices exactly**, which is a
    property of the publisher rather than of geometry. Where they do not, a seam
    survives as two near-coincident single segments and the ray stops on it —
    which is why the agreement above is checked rather than assumed. In this
    region 2,418 segments are shared and 51 appear three times or more; those
    are dropped as well, on the same rule.
    """
    if not starts:
        return [], []
    first, second = np.vstack(starts), np.vstack(ends)
    # Rounded so float noise cannot part two vertices the publisher drew as one,
    # and canonically ordered so a seam drawn in opposite directions by its two
    # owners — which is the usual case — still matches itself.
    a, b = np.round(first, 3), np.round(second, 3)
    swap = (a[:, 0] > b[:, 0]) | ((a[:, 0] == b[:, 0]) & (a[:, 1] > b[:, 1]))
    key = np.hstack([np.where(swap[:, None], b, a), np.where(swap[:, None], a, b)])
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    once = counts[inverse.ravel()] == 1
    return [first[once]], [second[once]]


def _stations(plan: np.ndarray, spacing_m: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """Evenly spaced points along a polyline with the unit normal at each.

    The normal is taken from the *segment* the station sits on rather than from
    a smoothed tangent, because a ray cast off a smoothed direction can leave
    the carriageway at a bend and find the wrong kerb.
    """
    steps = np.diff(plan, axis=0)
    lengths = np.hypot(steps[:, 0], steps[:, 1])
    total = float(lengths.sum())
    if total <= 0.0:
        return []
    edges_at = np.concatenate([[0.0], np.cumsum(lengths)])
    out: list[tuple[np.ndarray, np.ndarray]] = []
    for along in np.arange(spacing_m * 0.5, total, spacing_m):
        index = int(np.searchsorted(edges_at, along, side="right") - 1)
        index = min(max(index, 0), len(steps) - 1)
        if lengths[index] <= 0.0:
            continue
        unit = steps[index] / lengths[index]
        point = plan[index] + unit * (along - edges_at[index])
        out.append((point, np.array([-unit[1], unit[0]])))
    return out


def _median_or_none(values: list[float]) -> float | None:
    return float(np.median(values)) if len(values) >= MIN_STATIONS else None


def _station_scatter(spans: dict[int, list[float]], licensed: Container[int]) -> list[float]:
    """Mid-block station scatter: |width - median of the edge's OTHER stations|.

    The floor a two-station edge has to agree within. ⚠️ **Leave-one-out, not the
    edge's own median**, which contains the station and shrinks its error by
    construction — `Q58`'s trap in the one number the admission rests on.

    ⚠️ **Read over the edges whose median the BOUNDS admit, not over the edges
    the licence attributed a width to.** The two refuse different things and only
    one of them is about the rays: `_license` decides what a span *means* — a
    carriageway, or a kerb-to-kerb span across a median it cannot resolve — and
    an edge refused there was measured perfectly well. The bounds decide whether
    the rays stayed on the road at all. Narrowing this to the attributed set
    reads the tolerance off 290 edges instead of 399 and tightens it 2.77 → 2.13
    m, which is the licence's own opinion leaking into the instrument's noise.

    This is `tools/carriageway_margin.mouth_noise` a second time, deliberately —
    the survey exists twice and sharing a core would retire the only independent
    check on the reading. Every station here is already clear of `JUNCTION_M`,
    which is what that tool's `near_junction` filter does on its own side.
    """
    scatter: list[float] = []
    for edge_id, widths in spans.items():
        if edge_id not in licensed or len(widths) < MIN_STATIONS:
            continue
        for index, width in enumerate(widths):
            others = widths[:index] + widths[index + 1 :]
            scatter.append(abs(width - float(np.median(others))))
    return scatter


def _assign(
    report: CarriagewayReport,
    edge,  # `roads.Edge`, left unannotated as `_license` does: `roads` imports this
    span: float,
    nears: list[float],
    answered: set[str],
    bounds: WidthBounds,
) -> None:
    """Licence one edge's reduced span, and bracket a lane count off it.

    Extracted at `Q128` so the three-station and two-station licences run the
    *same* code rather than two copies that could drift — the second is meant to
    add edges, not to read them differently.
    """
    own = 2.0 * float(np.median(nears))
    report.spans_m[edge.id] = span
    report.own_m[edge.id] = own
    report.publishers[edge.id] = "+".join(sorted(answered))

    width, basis = _license(edge, span, own, bounds)
    if width is None:
        report.unattributed += 1
        return
    _publish(report, edge, width, basis, bounds)


def _publish(
    report: CarriagewayReport,
    edge,  # `roads.Edge`, as above
    width: float,
    basis: str,
    bounds: WidthBounds,
) -> None:
    """Record one edge's width and bracket a lane count off it.

    Split from `_assign` at `Q128` for the strip reading, which arrives as a
    width already and never as a span: `_license`'s whole job is to decide
    whether a kerb-to-kerb span *is* this edge's carriageway, and a run measured
    through the centreline of HyD's own paint has not crossed anything to be
    asked about. Everything after that decision is common, and this is it.
    """
    report.assigned_m[edge.id] = width
    report.basis[edge.id] = basis
    if width < bounds.min_m:
        report.under_minimum += 1

    bracket = _lane_bracket(width, bounds, two_way=edge.direction == BOTH)
    report.lanes_bracket[edge.id] = bracket
    low, high = bracket
    if low == high and low >= 3 and low % 2 and edge.direction == BOTH:
        report.lanes_odd_two_way.append(edge.id)
    count, lanes_basis = _lanes(bracket)
    if count is not None:
        report.lanes[edge.id] = count
        report.lanes_basis[edge.id] = lanes_basis


def _row_widths(rows: dict[int, list[_Symbol]]) -> dict[int, float]:
    """`lane pitch x arrows abreast` — the one width reading here owing nothing to a kerb.

    Two arrows painted abreast are one lane apart, so the gap between the lane
    runs of a row is a lane width TD measured on the ground. ⚠️ **A lower bound
    and nothing more**: an unpainted lane is invisible to it, exactly as it is to
    `_row_reading`'s count. That is why this only ever CONFIRMS a strip and is
    never published on its own — `Q127` graded it at |p90| 3.47 m alone.

    ⚠️ **A row of one arrow states no pitch**, the same `_ROW_MIN` a row of one
    states no count: there is no gap to measure. The pitch is pooled over every
    row on the edge and multiplied by the WIDEST, on `_widest_rows`' own rule.
    """
    out: dict[int, float] = {}
    for edge_id, symbols in rows.items():
        pitches: list[float] = []
        widest = 0
        for row in _runs(symbols, _along):
            lanes = list(_runs(row, _across))
            widest = max(widest, len(lanes))
            if len(lanes) < _ROW_MIN:
                continue
            centres = sorted(float(np.mean([_across(symbol) for symbol in lane])) for lane in lanes)
            pitches.extend(float(gap) for gap in np.diff(centres))
        if pitches and widest >= _ROW_MIN:
            out[edge_id] = float(np.median(pitches)) * widest
    return out


def _street_widths(edges: list, measured: dict[int, float]) -> dict[int, float]:
    """The median measured width of the other edges on the same street.

    A street is `(published name, direction)`: a two-way street never lends to a
    one-way carriageway, because they are not the same measurement (`Q57`).

    ⚠️ **Leave-one-out, even though nothing here is being graded.** An edge in
    its own donor pool borrows partly from itself, which on a street with one
    measured edge means borrowing its own answer — and this reading exists to be
    an *independent* second opinion on the strip. The grader's own borrow is
    leave-one-out for the same reason wearing a different hat (`Q127`).
    """
    named = [
        (edge, (name, edge.direction == BOTH))
        for edge in edges
        if (name := edge.road_name.get("en") or edge.road_name.get("zh"))
    ]
    on_street: dict[tuple[str, bool], list[tuple[int, float]]] = defaultdict(list)
    for edge, street in named:
        width = measured.get(edge.id)
        if width is not None:
            on_street[street].append((edge.id, width))
    out: dict[int, float] = {}
    for edge, street in named:
        others = [width for other, width in on_street[street] if other != edge.id]
        if others:
            out[edge.id] = float(np.median(others))
    return out


def _confirmed(
    strip: dict[int, float],
    voters: dict[str, dict[int, float]],
    within_m: float,
    already_measured: Container[int],
) -> dict[int, tuple[float, str]]:
    """Each strip width an independent reading lands within `within_m` of, and which.

    🔴 **The ray survey is NOT a voter and may never become one.** On an edge it
    measured it *is* the answer, so "agrees with another reading" degenerates
    into "agrees with the answer" — `Q127` measured the combinations at 0.63 m by
    construction that way. It does not appear in `voters`, and the assertion
    below is the other half of that: no edge the survey licensed is offered a
    strip at all, so the two can never be asked about the same edge.

    ⚠️ **The strip alone is not enough and that is the whole design.** `Q127`
    graded it at |p90| 2.53 m pooled and 4.69 m on short edges — no better than
    the invented width it replaces. Confirmed it reads 1.17 / 1.35 m.

    ⚠️ **First voter in iteration order wins the attribution**, and the order is
    the caller's. It names which reading agreed, so it must not be a `set`.
    """
    out: dict[int, tuple[float, str]] = {}
    for edge_id, width in strip.items():
        assert edge_id not in already_measured, (
            f"e{edge_id} carries a ray-survey width and was offered a strip; "
            "the survey would be confirming itself"
        )
        for name, reading in voters.items():
            other = reading.get(edge_id)
            if other is not None and abs(other - width) <= within_m:
                out[edge_id] = (width, name)
                break
    return out


def _stations_agree(spans: list[float], agree_m: float | None) -> bool:
    """Whether two stations say the same thing closely enough to stand for three.

    🔴 **This is the whole of the two-station licence** — `MIN_STATIONS`'
    objection is that a median of two is a mean of two rays, and the only answer
    is that the two already agree. ⚠️ **A region with no tolerance refuses**,
    rather than admitting everything: `None` means this region's own stations
    never said what their scatter is, which is not permission.
    """
    return agree_m is not None and abs(spans[0] - spans[1]) <= agree_m


def _agree_m(scatter: list[float]) -> float | None:
    """The tolerance two stations must agree within, or `None` where nothing says.

    ⚠️ **A region with no scatter licenses nothing extra**, rather than falling
    back to a default: the whole point is that the bar is this region's own
    reading, and a region too small to produce one has not said what its rays do.
    """
    return float(np.percentile(scatter, AGREEMENT_PERCENTILE)) if scatter else None


# Which percentile of an edge's deck spans becomes its published width.
#
# 🔴 **Not the median, and the asymmetry is the whole reason** (`Q103`). Every
# other width in this stage is a median, because at grade a ribbon drawn too
# wide lands on **tarmac** — the error is invisible and costs nothing. Off-grade
# the same error lands on **air**, and a deck's span varies along its own edge
# (a ramp tapers), so one number per edge cannot fit all of it. A median splits
# the difference and hangs at every station below it: measured, it took
# `deck_margin.py`'s stations-with-some-hang from 53.4% to **85.5%** even as it
# took the hanging *area* down. A low percentile buys the incidence back by
# giving up drawn width where the deck narrows, which is the side of the trade
# a player can survive.
#
# ⚠️ **Swept, and there is no plateau — this is a position on a trade curve
# rather than an optimum**, so it is a judgement and the numbers are the whole
# argument. `overhang.py`'s hanging fraction and `deck_margin.py`'s
# stations-with-some-hang, over the shipped bundle:
#
#     percentile   drawn m2   hanging   hang m2   stations hanging
#     authored        52661     10.3%      5449         53.4%
#     p0  (min)       56574      5.3%      3007         66.0%
#     p10             59286      5.6%      3326         75.0%
#     p25             60885      6.2%      3796         80.7%
#     p50 (median)    62808      7.0%      4380         85.5%
#
# 🔴 **p0 is 0.3 points better and is rejected: it is an extremum, not a
# statistic.** The minimum span is whatever the single worst station on the edge
# read, so one unbridged hole or one station at a taper shrinks the whole
# ribbon — the failure mode `_median_or_none` exists to avoid everywhere else in
# this stage. p10 buys robustness for 0.3 points.
# ⚠️ **Stations-with-some-hang is worse than authored at every percentile, and
# that is not a regression being hidden**: the authored 6.40 m ribbon fits
# inside most decks *because it is too narrow to be the road*, which is the
# defect. The area is the metric that moved — 5449 to 3326 m2, down 39%.
DECK_WIDTH_PERCENTILE = 10.0


def _deck_width_or_none(values: list[float]) -> float | None:
    """One edge's published deck width, or None below `DECK_MIN_STATIONS`.

    🔴 **The two licences PARTED at `Q128` and this bar did not follow.** It read
    `MIN_STATIONS` when both reductions were a count, on the rule that an edge
    measured on two stations is not measured whichever source answered. The
    publishers' bar is now two stations *that agree*, and agreement cannot be
    asked of this one: they reduce with a **median**, which two agreeing rays
    estimate soundly, and this reduces with `DECK_WIDTH_PERCENTILE`. A p10 over
    two values is the smaller of them nudged a tenth of the way toward the
    larger — `[8.0, 12.0]` publishes **8.4** — so a two-station deck width *is*
    the one lucky ray `MIN_STATIONS` was written against, and no tolerance
    repairs a reduction that is not a median.

    ⚠️ **Reachable, and refused on purpose**: Wan Chai has 2 edges that would
    publish a deck width at two stations (`e729` 11.32 m, `e731` 15.53 m) and
    Causeway Bay none. Keeping this bar is what leaves the whole off-grade
    network — and `Q107`'s rim clamp with it — inert across `Q128`.
    """
    if len(values) < DECK_MIN_STATIONS:
        return None
    return float(np.percentile(values, DECK_WIDTH_PERCENTILE))


# How far either side of a centreline the deck walk looks, and how finely. The
# reach clears the widest authored off-grade ribbon (9.60 m, so 4.80 m a side)
# with room for a deck wider than the paint, which is the common case; the step
# is the resolution every number below is quantised to.
DECK_MAX_LATERAL_M = 12.0
DECK_ACROSS_M = 0.10
# How far a lateral sample may sit from the station's own slab height and still
# be the same deck. A deck is not level across its width — it is cambered, and
# it is drawn as a decimated mesh — so this cannot be zero; and it must stay
# well under a storey or the walk steps onto the deck above at an interchange.
#
# 🔴 **0.40 m because that is `tools/deck_margin.py`'s `--attribute-within-m`,
# and the two are REQUIRED to agree.** They are two implementations of one
# measurement (`CLAUDE.md`), so a tolerance chosen independently here would make
# every divergence between them unreadable — is it the reading, or is it the
# bar? Measured: at 0.75 m this walk read p50 **+2.38 m** wider than that tool
# over the 8 edges both license, against the width survey's own p50 0.005 m.
DECK_TOLERANCE_M = 0.40

# How wide an interior hole may be before it stops being a hole in the model and
# starts being a real void between two decks. 🔴 **Sourced, not chosen, and
# shared with `tools/deck_margin.py` for `DECK_TOLERANCE_M`'s reason** — that
# tool measured the gap distribution as bimodal (p50 0.40 m, then a separate
# tail at p90 3.37 m), and 1.0 sits between the two clusters.
DECK_BRIDGE_M = 1.0

# 🔴 **The comparison is SLAB to SLAB, and the ribbon is not the slab.**
# `roads._deck_heights` publishes `polyline.y` as the sampled structure *plus*
# `deck.clearance_m`, so the road surface floats above the deck it rests on by
# design. Comparing a lateral structure sample against that height spends the
# whole tolerance on a constant offset before the camber is even reached —
# which is half of the divergence above, and it is subtracted rather than
# absorbed into a wider bar.


def _deck_reach(
    field: HeightField,
    slab_gap_m: float,
    point: np.ndarray,
    normal: np.ndarray,
    sign: float,
    deck_y: float,
) -> tuple[float, bool] | None:
    """How far the deck continues one way, and whether the walk clipped it.

    `None` where the centreline is not on a deck at all.

    ⚠️ **A walk outward from the centreline, not a hit test.** The question is
    which deck *this station stands on*, so the run has to be contiguous from
    the centre out: a hit test would find the deck on the far side of a gap and
    report a span across thin air. `sample_along` is handed the walk in order
    for the same reason it is handed the polyline in `roads._deck_heights` —
    consecutive samples resolve a stack by continuity rather than by a seed.
    """
    offsets = np.arange(0.0, DECK_MAX_LATERAL_M + DECK_ACROSS_M, DECK_ACROSS_M)
    heights = field.sample_along(
        point[0] + sign * normal[0] * offsets,
        point[1] + sign * normal[1] * offsets,
        slab_gap_m=slab_gap_m,
    )
    on = np.isfinite(heights) & (np.abs(heights - deck_y) <= DECK_TOLERANCE_M)
    if not on[0]:
        # The centreline itself is not on this deck, so there is no run to walk.
        return None

    # 🔴 **Interior gaps up to `DECK_BRIDGE_M` are closed first, and without this
    # the walk is a hole detector rather than a deck measurement.** `Q19`
    # measured this estate as *not watertight*, so a contiguous run of structure
    # at slab height terminates at the first hole. Measured here: unbridged, this
    # walk read p50 **-3.65 m** against `tools/deck_margin.py` over the edges
    # both license — systematically narrow, which is the signature that tool
    # documents for its own unbridged form.
    hits = np.flatnonzero(on)
    max_gap = round(DECK_BRIDGE_M / DECK_ACROSS_M)
    for low, high in itertools.pairwise(hits):
        if 1 <= high - low - 1 <= max_gap:
            on[low + 1 : high] = True

    # `on[0]` is True above and the bridging only ever assigns True, so
    # `ends[0]` is never 0 and `ends[0] - 1` cannot wrap to the far end.
    ends = np.flatnonzero(~on)
    if not len(ends):
        # The deck ran past the walk, so this reach is a LOWER BOUND rather than
        # a measurement. ⚠️ Reported through `saturated` rather than refused:
        # roughly a tenth of directions reach the cap on this region's widest
        # interchanges, and refusing them would throw away the decks the walk
        # exists to find. The caller counts it; nothing here retunes on it.
        return float(offsets[-1]), True
    return float(offsets[ends[0] - 1]), False


@dataclass(frozen=True)
class _DeckFlows:
    """The off-grade one-way centrelines, to ask which other road a deck carries (`Q306`).

    A flyover drawn as one slab carries both its carriageways, and a walk out
    from either centreline finds the whole of it: Canal Road Flyover's `e272`
    and `e338`, 10.1 m apart, published 14.8 and 17.0 m, each shifted toward the
    other, and their lanes ran through each other.
    """

    segments: _Segments
    units: np.ndarray
    # Ribbon heights at each segment's two ends.
    heights: np.ndarray
    edge_ids: np.ndarray
    min_cos: float
    # The narrowest share of a deck that is a road's: one through lane.
    min_width_m: float

    @staticmethod
    def build(edges: list, bounds: WidthBounds) -> _DeckFlows:
        one_way = [
            (edge.id, np.asarray(edge.polyline, dtype=np.float64))
            for edge in edges
            if edge.elevation_level != 0 and edge.direction != BOTH
        ]
        # No segment of its own, so a region with no such road stacks to empty.
        none = np.empty((0, 3))
        starts = np.vstack([none, *(line[:-1] for _, line in one_way)])
        ends = np.vstack([none, *(line[1:] for _, line in one_way)])
        ids = np.repeat([id_ for id_, _ in one_way], [len(line) - 1 for _, line in one_way])
        steps = (ends - starts)[:, [0, 2]]
        lengths = np.hypot(steps[:, 0], steps[:, 1])
        return _DeckFlows(
            _Segments.build(starts[:, [0, 2]], ends[:, [0, 2]]),
            steps / np.where(lengths > 0.0, lengths, 1.0)[:, None],
            np.column_stack([starts[:, 1], ends[:, 1]]),
            ids,
            math.cos(math.radians(bounds.pair_bearing_tolerance_deg)),
            bounds.hard_min_m,
        )

    def opposed_at(
        self,
        edge_id: int,
        point: np.ndarray,
        across: np.ndarray,
        travel: np.ndarray,
        ribbon_y: float,
        reach_m: float,
        slab_gap_m: float,
    ) -> float | None:
        """Metres from `point` along `across` to the nearest opposed centreline, or None.

        Within `slab_gap_m` of this ribbon's height: past that it is the road on
        a deck over or under this one.
        """
        rows, distance = self.segments.hits(point, across, reach_m)
        if not len(rows):
            return None
        a, b = self.segments.starts[rows], self.segments.ends[rows]
        steps = b - a
        along = ((point + across * distance[:, None] - a) * steps).sum(axis=1)
        share = along / (steps * steps).sum(axis=1)
        heights = self.heights[rows, 0] * (1.0 - share) + self.heights[rows, 1] * share
        opposed = (
            (self.edge_ids[rows] != edge_id)
            & (self.units[rows] @ travel <= -self.min_cos)
            & (np.abs(heights - ribbon_y) <= slab_gap_m)
        )
        return float(distance[opposed].min()) if opposed.any() else None


def _rims_at_vertices(
    rims: list[tuple[float, float, float]], along_edge: np.ndarray
) -> list[tuple[float, float]]:
    """The walk's per-station rims, interpolated onto the published vertices.

    🔴 **No negation arises here, and saying why is the point (`Q107`).** The
    frame difference between `_stations`' RIGHT normal and `surface.mitres`'
    LEFT one is paid once, by `roads._reassign`, on `offset_m` — a **signed**
    quantity, where a frame flip changes the answer. These two are *unsigned
    reaches already named for their side of travel*: `_deck_reach` with
    `sign=-1.0` runs against the right normal and is therefore the LEFT reach,
    which is the variable `_walk_the_deck` calls `left`. So the pair carries its
    own frame in its names, and the deck occupies `[-right_m, +left_m]` about
    the centreline in the left frame with no arithmetic applied.

    ⚠️ **Do not "restore consistency" by negating one of them here.** A second
    negation on top of `roads._reassign`'s would mirror every off-grade
    carriageway, and it would render as a city.
    `test_the_rims_reconstruct_the_span_and_the_offset` pins the pair against
    the two aggregates it decomposes, which is what fails if either moves.

    ⚠️ **Interpolation, not nearest.** A deck edge is a line, and the vertices
    are not the stations — `_stations` walks at `STATION_M` while the polyline's
    vertices are wherever the publisher put them, as close as 0.45 m apart
    (`Q103`). Nearest-station would step the rim and put a visible notch in the
    ribbon at every vertex that fell between two stations.

    ⚠️ **Refused stations leave no gap marker and the interpolation spans
    them.** A station off the deck contributes nothing here — it is the defect
    being sized, not a zero-width deck — so a run of them is bridged by the two
    good stations either side. That is the same reading `DECK_BRIDGE_M` already
    takes of a hole inside one station's reach, and the alternative is a ribbon
    that collapses to nothing wherever the model has a gap.
    """
    if not rims:
        return []
    # Column slices of one array, as `surface._deck_rims` reads the published
    # pairs, so the two rim readers look alike.
    walked = np.asarray(rims, dtype=np.float64)
    alongs, lefts, rights = walked[:, 0], walked[:, 1], walked[:, 2]
    # `np.interp` needs its sample points ascending; `_stations` walks forward,
    # but a polyline that doubles back can emit two stations at the same
    # along-distance, so the sort is not decoration.
    order = np.argsort(alongs, kind="stable")
    at_left = np.interp(along_edge, alongs[order], lefts[order])
    at_right = np.interp(along_edge, alongs[order], rights[order])
    return [(float(left), float(right)) for left, right in zip(at_left, at_right, strict=True)]


def _walk_the_deck(
    report: CarriagewayReport,
    deck: tuple[HeightField, float, float],
    flows: _DeckFlows,
    edge_id: int,
    point: np.ndarray,
    normal: np.ndarray,
    plan: np.ndarray,
    along_edge: np.ndarray,
    heights: np.ndarray,
    spans: list[float],
    offsets: list[float],
    rims: list[tuple[float, float, float]],
) -> None:
    """One station's deck span and the centreline's signed offset from it.

    🔴 **`rims` records the two reaches SEPARATELY, and that is the whole of
    `Q107`.** `spans` and `offsets` are a sum and a difference, and a per-edge
    median of each is what `Q103` published — one width and one offset for a
    deck that varies along its length. The pair kept here is
    `(along_m, left, right)` per station, in this walk's own RIGHT-of-travel
    frame, so `roads.py` can publish where the deck's two edges actually are and
    `surface.py` can stop the paint at them.

    ⚠️ **The reference height is the ribbon's own `y`, interpolated along the
    edge** — not the deck's, which is the quantity being looked for. `roads.py`
    has already sampled the structure to build that `y` and added
    `deck.clearance_m` on top of it, so the road surface sits just above the
    slab it rests on and `DECK_TOLERANCE_M` has to cover that lift as well as
    the camber.

    ⚠️ **A station is dropped, never defaulted, where the centreline stands on
    no deck.** That is the defect being sized, so scoring it as a zero-width
    deck would fold the thing being measured into the measurement.

    🔴 **A deck shared with an opposed road is this road's to the middle of the
    two and no further (`Q306`).** Only where the walk reaches the other
    centreline on one run of structure: two decks with a void between are each
    their own. The two reaches meet at one line, so the two ribbons cannot
    cross. A road the same way is left alone — it merges, and at a gore the
    middle would pinch both. Nor is a share too narrow for one through lane
    believed: there the centreline is off its carriageway's middle (`e208`'s
    tail, 0.1 m from its rim), and the few such stations are the p10 that the
    whole edge is drawn at.
    """
    field, slab_gap_m, clearance_m = deck
    # Bound once: `_along_at` is a per-segment projection over the whole
    # polyline, and both readers below want the same answer by construction
    # rather than by two calls agreeing.
    along_m = _along_at(plan, along_edge, point)
    ribbon_y = float(np.interp(along_m, along_edge, heights))
    deck_y = ribbon_y - clearance_m
    reaches = [_deck_reach(field, slab_gap_m, point, normal, sign, deck_y) for sign in (+1.0, -1.0)]
    if any(reach is None for reach in reaches):
        report.deck_stations_off += 1
        return
    # `_stations`' normal is right of travel, so travel is that turned back.
    travel = np.array([normal[1], -normal[0]])
    cut = list(reaches)
    shared = False
    for side, sign in enumerate((+1.0, -1.0)):
        reach, capped = reaches[side]
        # Past the cap the slab runs on unwalked, and a road out there still
        # halves the reach.
        look_m = 2.0 * reach if capped else reach
        other = flows.opposed_at(
            edge_id, point, sign * normal, travel, ribbon_y, look_m, slab_gap_m
        )
        if other is not None:
            cut[side] = (other / 2.0, False)
            shared = True
    if shared:
        if cut[0][0] + cut[1][0] >= flows.min_width_m:
            reaches = cut
            report.deck_stations_shared += 1
        else:
            report.deck_stations_unshared += 1
    (right, right_capped), (left, left_capped) = reaches
    report.deck_stations_on += 1
    if right_capped or left_capped:
        report.deck_stations_saturated += 1
    spans.append(right + left)
    # 🔴 **Positive is RIGHT of travel**, because `_stations` emits the right
    # normal. `surface.mitres` is the left one and the two are opposite on
    # purpose, so a consumer owes a named negation (`CLAUDE.md`, `Q78`).
    offsets.append(0.5 * (right - left))
    # ⚠️ **Recorded only where BOTH reaches were found**, which is below the
    # `deck_stations_off` return: a station with one rim has no span and must
    # not contribute half of one. The along-distance is what lets these be
    # interpolated onto the published vertices, which are not these stations —
    # `_stations` walks at `STATION_M` and the polyline does not.
    rims.append((along_m, left, right))


def _along_at(plan: np.ndarray, along_edge: np.ndarray, point: np.ndarray) -> float:
    """Arc length of a station that lies on this polyline.

    ⚠️ **Projected onto the segment, never snapped to the nearest vertex.**
    `_stations` places points *between* vertices by construction, so a nearest-
    vertex reading would quantise every height to the source's own drawing
    density — coarse on a long straight, which is exactly where a ramp's height
    is changing fastest.
    """
    starts, ends = plan[:-1], plan[1:]
    steps = ends - starts
    lengths_sq = (steps * steps).sum(axis=1)
    safe = np.where(lengths_sq > 0.0, lengths_sq, 1.0)
    t = np.clip(((point - starts) * steps).sum(axis=1) / safe, 0.0, 1.0)
    feet = starts + steps * t[:, None]
    index = int(np.hypot(*(feet - point).T).argmin())
    return float(along_edge[index] + t[index] * np.sqrt(lengths_sq[index]))


def measure(
    city: Config,
    region_id: str,
    transform: GameTransform,
    edges: list,
    nodes: np.ndarray,
    deck: tuple[HeightField, float, float] | None = None,
) -> CarriagewayReport:
    """Per-edge carriageway width, or nothing where the publishers do not license one.

    The rule, and every figure in it is TD's rather than this project's:

    - **span** — both kerbs at one station, from a single publisher. A publisher
      that answers only one side is not used, because a span assembled from two
      sources is two different registrations of the same street.
    - **own** — twice the *near* ray, the carriageway the centreline is drawn in.
    - **beyond** = span - own, the room an opposed carriageway would need. Under
      `hard_min_m` there is not one through lane of it, so the ray never crossed
      a median and the span **is** this edge's width.

    🔴 **A two-way edge is its span and a one-way edge usually is not.** 621 of
    the region's 737 level-0 edges are one-way and Hong Kong runs those as
    opposed pairs, so the centreline sits inside one carriageway and the ray may
    legitimately span both. That is the whole reason `beyond` exists; without it
    this stage would draw both halves of Hennessy Road on each half of it.
    """
    survey = city.carriageway_survey
    if survey is None or survey.width_bounds is None:
        return CarriagewayReport()
    bounds = survey.width_bounds

    publishers = [
        (spec.name, _read_publisher(city, spec, region_id, transform)) for spec in survey.edges
    ]
    report = CarriagewayReport()
    # 🔴 **Config, not a constant, and it defaults to level 0 alone (`Q103`).**
    # `clearance.walk(levels=...)`'s rule at a second key: the knob exists so an
    # off-grade measurement is *reachable* without the bundle changing, and
    # moving the default re-publishes `roadgraph.json` for 60 edges. See
    # `CarriagewaySurvey.levels` for why these publishers fail unsafely up there.
    walked = [
        edge for edge in edges if edge.elevation_level in survey.levels and len(edge.polyline) > 1
    ]
    report.edges_walked = len(walked)
    flows = _DeckFlows.build(walked, bounds)
    # Every walked edge's spanned stations, and the edges resting on exactly two
    # of them — both only readable once the loop has finished. See the licence
    # below the loop for why the decision cannot be taken inside it.
    walked_spans: dict[int, list[float]] = {}
    # `roads.Edge` is unannotated throughout this module — `roads` imports it,
    # so no import exists — which is `_license`'s own convention.
    pending: list[tuple[Any, list[float], list[float], set[str]]] = []

    for edge in walked:
        polyline = np.asarray(edge.polyline, dtype=np.float64)
        plan = polyline[:, [0, 2]]
        # 🔴 **Off-grade is the deck's to answer and the publishers' to keep out
        # of (`Q103`).** Their lines are a 2D plan projection, so a ray from a
        # deck centreline finds the kerb of the street underneath — 2 of the 5
        # level-1 edges they license read *wider* than the deck.
        # `hong_kong.yaml` states this as the rule and this is where it holds.
        #
        # ⚠️ **A latent hole rather than a defect that shipped, and the
        # difference is worth stating.** `roads._reassign` applies the deck
        # after the publishers, so a publisher's off-grade width is overridden
        # wherever the deck measured that edge — which today is all five of
        # them. What was unguarded is the intersection nothing keeps empty: an
        # off-grade edge a publisher licenses and the deck **cannot** measure
        # (`deck_edges_unmeasured`, 9 today) would have shipped the publisher's.
        # Gating here rather than trusting the override also stops
        # `report.measured` counting five edges it never published.
        off_grade = edge.elevation_level != 0
        walk_deck = deck is not None and off_grade
        heights = polyline[:, 1] if walk_deck else None
        along_edge = plan_lengths_2d(plan) if walk_deck else None
        deck_spans: list[float] = []
        deck_offsets: list[float] = []
        deck_rims: list[tuple[float, float, float]] = []
        spans: list[float] = []
        nears: list[float] = []
        answered: set[str] = set()
        for point, normal in _stations(plan, STATION_M):
            report.stations_walked += 1
            if len(nodes) and float(np.hypot(*(nodes - point).T).min()) < JUNCTION_M:
                # A station in a junction mouth has no far kerb to find and
                # reads as a wide road. Dropped here rather than reported,
                # because this stage assigns rather than grades.
                #
                # ⚠️ **The deck walk is refused here too, and must stay below
                # this line.** At a junction mouth a deck runs into the ramp it
                # joins, so the contiguous run is the whole interchange rather
                # than this edge's deck — `tools/deck_margin.py` refuses for the
                # same reason and the two populations have to match to be
                # comparable. Walked above this guard, CANAL ROAD FLYOVER's
                # `e337` reads a 14.05 m deck against that tool's 11.95.
                continue
            if walk_deck:
                _walk_the_deck(
                    report,
                    deck,
                    flows,
                    edge.id,
                    point,
                    normal,
                    plan,
                    along_edge,
                    heights,
                    deck_spans,
                    deck_offsets,
                    deck_rims,
                )
            if off_grade:
                # No publisher ray off-grade at all — see `off_grade` above. An
                # edge the deck could not measure keeps its authored width,
                # which is the safe fallback; a publisher's is not.
                continue
            for name, segments in publishers:
                ahead = segments.first_hit(point, normal, MAX_RAY_M)
                behind = segments.first_hit(point, -normal, MAX_RAY_M)
                if ahead is None or behind is None:
                    continue
                spans.append(ahead + behind)
                nears.append(min(ahead, behind))
                answered.add(name)
                report.stations_spanned += 1
                break

        # ⚠️ Recorded before the publishers' `continue` below, because the deck
        # and the published lines are different truth sides — an edge no
        # publisher licensed can still have been measured against its own deck,
        # and that is most of the off-grade network.
        deck_span = _deck_width_or_none(deck_spans)
        if deck_span is not None:
            report.deck_span_m[edge.id] = deck_span
            report.deck_offset_m[edge.id] = float(np.median(deck_offsets))
            # ⚠️ **Gated on the same condition as the two medians**, so an edge
            # publishes all three or none. An edge whose deck was too sparse to
            # reduce to a width has no business publishing rims either, and a
            # consumer that found rims without a width would be reading a deck
            # this stage refused.
            report.deck_rim_m[edge.id] = _rims_at_vertices(deck_rims, along_edge)
            ceiling = _deck_lane_ceiling(deck_span, bounds, two_way=edge.direction == BOTH)
            if ceiling is not None:
                report.deck_lane_ceiling[edge.id] = ceiling
        elif walk_deck:
            report.deck_edges_unmeasured += 1

        walked_spans[edge.id] = spans
        span = _median_or_none(spans)
        if span is not None:
            _assign(report, edge, span, nears, answered, bounds)
        elif len(spans) == MIN_AGREEING_STATIONS:
            # Held for the pass below rather than refused here. Whether two
            # stations may stand for three is a question about *this region's*
            # scatter, and that is not answerable until every three-station edge
            # has been licensed — so the decision cannot be taken inside the loop
            # that produces the evidence for it.
            pending.append((edge, spans, nears, answered))

    # ⚠️ **The two-station licence is STRICTLY ADDITIVE, and that is structural
    # rather than measured (`Q128`).** Every edge that publishes under
    # `MIN_STATIONS` has already been assigned above, from the same stations and
    # the same median, before this pass runs — so no width can move and none can
    # be lost, whatever the tolerance turns out to be. A rule that re-reduced the
    # whole population at a lower bar would have to prove that each time.
    readable = {
        edge_id
        for edge_id, span in report.spans_m.items()
        if bounds.hard_min_m <= span <= bounds.max_m
    }
    agree_m = _agree_m(_station_scatter(walked_spans, readable))
    report.agree_m = agree_m
    for edge, spans, nears, answered in pending:
        if not _stations_agree(spans, agree_m):
            report.stations_two_disagreeing += 1
            continue
        report.stations_two_agreeing += 1
        _assign(report, edge, float(np.median(spans)), nears, answered, bounds)

    # ⚠️ **A second pass, after every bracket exists rather than inside the
    # station loop.** The width survey does not change and cannot be made to
    # depend on the arrows: keeping the two apart is what lets the row be tested
    # on its own, and what keeps a failure to read the arrows from moving a
    # width.
    # 🔴 **Level 0 only, and NOT the walked set (`Q103`).** The row's hosting
    # rule is written for the street — `_read_lane_rows` says the nearest
    # level-0 edge to a symbol on a deck *is* the street — so offering it
    # off-grade edges lets an arrow host to the flyover above the road it is
    # painted on. Measured: handed `walked`, it moved `e263`'s count 3 -> 2 and
    # `tools/ground_clearance.py` went 87 -> 89 level-0 edges, a level-0
    # regression out of an off-grade change.
    # ⚠️ Off-grade needs nothing from it: the deck licenses a *width*, and
    # `lanes` stays authored up there.
    at_grade = [edge for edge in walked if edge.elevation_level == 0]
    symbols, two_way = _read_lane_rows(city, region_id, transform, at_grade)

    # ── the confirmed HyD strip, where no ray reached (`Q128`) ──
    #
    # 🔴 **Third and last, after both ray licences, and offered only what they
    # left.** The strip is a weaker reading — |p90| 2.53 m alone against the
    # survey's 0.10 — so it is a fallback and never a competitor, and
    # `_confirmed` asserts the two are never asked about one edge.
    # ⚠️ **Before `_resolve_with_rows`**, so a strip-licensed edge gets a bracket
    # the arrows can then resolve, exactly as a ray-licensed one does.
    _measure_strips(report, city, region_id, transform, edges, symbols, at_grade, bounds)

    # ⚠️ **A second pass, after every bracket exists rather than inside the
    # station loop.** The width survey does not change and cannot be made to
    # depend on the arrows: keeping the two apart is what lets the row be tested
    # on its own, and what keeps a failure to read the arrows from moving a
    # width.
    # 🔴 **Level 0 only, and NOT the walked set (`Q103`).** The row's hosting
    # rule is written for the street — `_read_lane_rows` says the nearest
    # level-0 edge to a symbol on a deck *is* the street — so offering it
    # off-grade edges lets an arrow host to the flyover above the road it is
    # painted on. Measured: handed `walked`, it moved `e263`'s count 3 -> 2 and
    # `tools/ground_clearance.py` went 87 -> 89 level-0 edges, a level-0
    # regression out of an off-grade change.
    # ⚠️ Off-grade needs nothing from it: the deck licenses a *width*, and
    # `lanes` stays authored up there.
    rows = _widest_rows(symbols, two_way=two_way)
    _resolve_with_rows(report, rows, bounds)
    _raise_unmeasured_with_rows(report, rows, at_grade)
    return report


def _measure_strips(
    report: CarriagewayReport,
    city: Config,
    region_id: str,
    transform: GameTransform,
    edges: list,
    symbols: dict[int, list[_Symbol]],
    at_grade: list,
    bounds: WidthBounds,
) -> None:
    """Publish HyD's strip where an independent reading confirms it (`Q128`).

    ⚠️ **Silent unless the city declares `confirm_within_m`.** `Q127` swept that
    tolerance and found a trade curve rather than a plateau, so it is a value a
    city chooses; a region that has not chosen one publishes no strip at all and
    this stage is byte-identical without it.
    """
    survey = city.carriageway_survey
    if survey is None or survey.confirm_within_m is None:
        return
    area = carriageway_area.measure(
        city,
        region_id,
        transform,
        edges,
        max_ray_m=MAX_RAY_M,
        continuation_deg=bounds.pair_bearing_tolerance_deg,
    )
    report.strip_rings = area.rings
    report.strip_stations_unsurveyed = area.stations_unsurveyed
    report.strip_read = len(area.run_m)
    report.strip_under_covered = area.edges_under_covered
    report.strip_all_mouth = area.edges_all_mouth

    # Offered only the edges no ray licensed, and only those the bounds admit.
    # ⚠️ **The bounds check is this reading's whole refusal** — there is no span
    # to decompose and nothing to cross, so `_license` has no question to answer
    # and `_publish` is called directly.
    unlicensed = {
        edge_id: width for edge_id, width in area.run_m.items() if edge_id not in report.assigned_m
    }
    offered = {
        edge_id: width
        for edge_id, width in unlicensed.items()
        if bounds.hard_min_m <= width <= bounds.max_m
    }
    report.strip_outside_bounds = len(unlicensed) - len(offered)
    report.strip_agreement_m = [
        abs(width - report.assigned_m[edge_id])
        for edge_id, width in area.run_m.items()
        if edge_id in report.assigned_m
    ]
    # ⚠️ **Order is the attribution order**, so the stronger reading is asked
    # first and `width_confirmed_by` names the one that actually agreed.
    voters = {
        "arrows": _row_widths(symbols),
        "street": _street_widths(at_grade, report.assigned_m),
    }
    confirmed = _confirmed(offered, voters, survey.confirm_within_m, report.assigned_m)
    report.strip_unconfirmed = len(offered) - len(confirmed)
    by_edge = {edge.id: edge for edge in at_grade}
    for edge_id, (width, voter) in confirmed.items():
        edge = by_edge.get(edge_id)
        if edge is None:
            continue
        report.publishers[edge_id] = survey.area_publisher
        report.confirmed_by[edge_id] = voter
        _publish(report, edge, width, BASIS_STRIP, bounds)


def _resolve_with_rows(
    report: CarriagewayReport, rows: dict[int, LaneRow], bounds: WidthBounds
) -> None:
    """Let the arrow row resolve the brackets TD's own range leaves ambiguous.

    🔴 **A row of ONE arrow is not a row, and refusing it is the whole
    correctness of this function.** The row counts *painted* lanes, so it is a
    lower bound on the real count — a lane carrying no turn arrow is invisible
    to it. At two abreast that bound is a statement; at one it is a single
    marking, and a junction approach on an ordinary two-lane street carries one
    arrow far more often than not. Measured on the region: **81** edges state a
    row of one, and **26** of them sit on a bracket of `(1, 1)` and **22** on
    `(2, 2)` — reading those as "one lane" would publish a one-lane road from a
    marking that says nothing about width.
    ⚠️ **The first build of this rule floored them to the old `LANES_FLOOR`
    instead**, which published 28 edges whose basis said `arrows` and whose
    count the arrows had not chosen. `Q114` removed that floor from this module
    altogether, so the mistake is unreachable by construction as well as by
    rule.

    🔴 **Ambiguous brackets ONLY, and the restriction is the design.** The row is
    a tie-breaker between two readings of a *measured* width, never a standalone
    publisher — so a count is published here only where this stage already
    licensed a width and the bracket named more than one integer. That keeps
    `verify_road_graph.gd`'s invariant true by construction: a measured
    `lanes_source` implies a measured `width_source`, on every edge, without the
    engine having to be relaxed. `test_carriageway.py` pins it rather than
    trusting this paragraph.

    ⚠️ **So this does NOT reach STEWART ROAD `e505`**, the edge `Q94` was opened
    from. It carries arrows stating three lanes and an *authored* 6.4 m width, so
    there is no bracket to resolve here. `_raise_unmeasured_with_rows` is where
    that edge is answered, under its own `lanes_source`, since `Q130`.

    ⚠️ **The two disagreement counters range over resolved brackets as well as
    ambiguous ones**, which is deliberate: a row contradicting a bracket the
    width already resolved is the stronger finding of the two, and confining
    them to the ambiguous population would hide it.

    🔴 **On a two-way edge the row may also put back a count 3.4.2.7 struck
    out (`Q126`).** `_lane_bracket` removes the odd counts from an ambiguous
    two-way bracket, so WAN CHAI ROAD `e50` — 9.34 m, `(2, 3)` — published two
    lanes, and its two forward arrows abreast then shared one slot and drew one
    shaft wearing two heads. The clause's own exception is a lane added on one
    side, and two arrows abreast in one direction of a two-way street is
    exactly that, painted. So a row whose count falls inside the bracket TD's
    *widths* allow — `_lane_bracket` without the narrowing — is published even
    where the narrowed bracket refused it, and `lanes_row_odd_two_way` names
    every edge that took this branch. ⚠️ **Only a row that states its
    direction can do it** (`LaneRow.forward`): a row the reader could not split
    is graded against the narrowed bracket as before.
    """
    report.lane_rows.update(rows)
    for edge_id, (low, high) in report.lanes_bracket.items():
        row = rows.get(edge_id)
        if row is None:
            continue
        if row.painted < _ROW_MIN:
            report.lanes_row_single.append(edge_id)
            continue
        stated = row.lanes
        if stated == report.lanes.get(edge_id):
            # The width already published this count and the row lands on it —
            # two readings sharing no input agreeing on one integer, which is the
            # only free cross-check either has. Nothing to publish.
            #
            # 🔴 **Tested against the PUBLISHED count, not against the
            # bracket.** The two were 3 edges apart while a `(1, 1)` bracket
            # published two lanes: a row of two on one of those sat *above* its
            # bracket while agreeing exactly with what shipped. `Q114` removed
            # the floor, so a resolved bracket and the count it publishes now
            # coincide and that gap closes — ⚠️ **kept anyway, because the
            # distinction is about which reading a row contradicts and not about
            # the floor that made it visible.** Filed by bracket, an agreement
            # would read as the two instruments contradicting each other and
            # `lanes_row_over_bracket` would be two populations wearing one
            # name.
            report.lanes_row_agreeing.append(edge_id)
            continue
        if low <= stated <= high:
            if high == low:
                # Inside a bracket the width resolved, but not on the count it
                # published — unreachable while `_lanes` publishes `low` for
                # every resolved bracket at or above the floor, and kept so that
                # a change there cannot silently start overwriting a resolved
                # count.
                continue
            report.lanes[edge_id] = stated
            report.lanes_basis[edge_id] = "arrows"
            continue
        if stated < low:
            report.lanes_row_below_bracket.append(edge_id)
            continue
        if row.forward is not None:
            # A two-way row that states its split, above the narrowed bracket.
            # `two_way=False` is the bracket TD's widths allow before 3.4.2.7
            # strikes the odd counts out of it — the clause the row is evidence
            # against. ⚠️ **Above only, never below**: the row is a lower bound,
            # so a row of three under a narrowed `(4, 4)` is an unpainted lane
            # exactly as it was, while a row of three over a narrowed `(2, 2)`
            # is a count the width allows and the row requires.
            allowed = _lane_bracket(report.assigned_m[edge_id], bounds, two_way=False)[1]
            if stated <= allowed:
                report.lanes[edge_id] = stated
                report.lanes_basis[edge_id] = "arrows"
                report.lanes_row_odd_two_way.append(edge_id)
                continue
        report.lanes_row_over_bracket.append(edge_id)


def _raise_unmeasured_with_rows(
    report: CarriagewayReport, rows: dict[int, LaneRow], at_grade: list
) -> None:
    """Let a row of arrows RAISE the count where no width was licensed (`Q130`).

    🔴 **The one place a row publishes without a bracket, and the provenance is
    its own `lanes_source`, `arrows_unmeasured`.** `_resolve_with_rows` keeps
    the row a tie-breaker so that a measured count implies a measured width.
    Where the survey licensed no width at all there is nothing to break a tie
    between, and the authored count is the speed-limit table: EXPO DRIVE EAST
    `e657` is a 13.5 m kerb-to-kerb carriageway the ray survey left in its
    unresolved band, with three arrows abreast at every row, and it painted two
    6.7 m lanes. So here the row stands alone, and the width stays authored.

    🔴 **RAISE only, never lower.** A row counts painted lanes, so it is a lower
    bound — an unpainted lane is invisible to it — and a row under the authored
    count says nothing about the road. `lanes_row_unmeasured_not_above` names
    those.
    🔴 **`_ROW_MIN` still applies**, for `_resolve_with_rows`' reason: one arrow
    is a marking, not a count.
    ⚠️ **Level 0 only**, which `at_grade` already is: off-grade there are no
    arrows to read, and the deck is a ceiling on a count, never a source.
    ⚠️ **Not a width.** `width_m` stays authored and nothing drawn is sized from
    it at level 0 — the ribbon is the territory — so this moves the painted
    strips, the arrow slots and the driving line, and no rail.
    """
    for edge in at_grade:
        if edge.id in report.assigned_m:
            continue
        row = rows.get(edge.id)
        if row is None or row.painted < _ROW_MIN:
            continue
        if row.lanes <= edge.lanes:
            report.lanes_row_unmeasured_not_above.append(edge.id)
            continue
        report.lanes_unmeasured[edge.id] = row.lanes


def _license(edge, span: float, own: float, bounds: WidthBounds) -> tuple[float | None, str]:
    """Whether this edge's measurement may be read as a carriageway width.

    ⚠️ **The span ceiling refuses before anything else is asked.** Above
    `max_m` — a four-lane single carriageway plus a parking strip — the ray has
    crossed a median, a tram reserve or a junction mouth, and `beyond` cannot
    tell which. Below `hard_min_m` it landed on a hatched island or a bay line
    and is not a carriageway at all.
    """
    if not bounds.hard_min_m <= span <= bounds.max_m:
        return None, ""
    if edge.direction == BOTH:
        # Already a whole carriageway: there is no opposed half to have crossed
        # into, so the span is the width with nothing to classify.
        return span, "two_way_span"
    if edge.direction != FORWARD:
        # Unreachable while `roads.py` normalises `BACKWARD` away by reversing
        # the polyline, and refused rather than assumed: `carriageway_margin.py`
        # asks the same question as `!= BOTH`, so a third value would have the
        # two surveys disagree about which edges are one-way — and their
        # agreement is the only check on this stage. Pinned by
        # `test_a_backward_centreline_is_normalised_to_forward`.
        return None, ""
    if span - own < bounds.hard_min_m:
        return span, "one_way_uncrossed"
    return None, ""


# --------------------------------------------------------------------------
# The lane row (`Q94`)
# --------------------------------------------------------------------------
# 🔴 **A row of turn arrows ACROSS a carriageway is a lane count written down**,
# and it is the one lane reading in the bundle owing nothing to a width. That is
# what makes it able to resolve a bracket TD's own range leaves ambiguous: the
# bracket divides a measured width by 3.0-3.65 m, the row counts painted
# symbols, and the two share no input.
#
# 🔴 **This is a second implementation of `arrows._count_rows` and the
# duplication is FORCED, not chosen.** `arrows.py` imports `roads`, `roads`
# imports this module — so there is no import that could be written. It lands on
# the right side of the house rule anyway: `carriageway.py` is already a second
# implementation of `carriageway_margin.py`'s survey, kept because "they are
# expected to agree and a divergence is a finding".
#
# ⚠️ **The two are NOT expected to agree exactly, and the reason is structural.**
# `arrows.py` counts symbols that survived *registration* — after `max_offset_m`,
# `bearing_tolerance_deg`, the one-way test **and** the drawn ribbon. At this
# stage no ribbon exists yet, so the ribbon-dependent refusals cannot be applied
# here. Everything else is applied, which is why the residual is small and
# enumerable rather than a shrug. `CarriagewayReport.lane_rows` publishes this
# side of it so the gap can be read rather than assumed.

# ⚠️ **A private copy, and it cannot be the shared `railings.AT_GRADE`**:
# `railings` imports `roads`, and `roads` imports this module — the same wall as
# the clustering above, and the one `kerbside._plan_lengths` documents. Named so
# the next reader does not delete it as an oversight.
_AT_GRADE = ("", "none", "null", "<na>")


@dataclass(frozen=True)
class _Symbol:
    """One published turn arrow, reduced to what a lane row is counted from.

    Deliberately not `arrows.Symbol`: that carries a code and a heading because
    the arrows stage draws a glyph, and this stage only ever asks *how many
    abreast*, and since `Q126` *which way each one points*. Along and across
    the host edge, plus the glyph's own length, because the run bar is a
    fraction of it.
    """

    along_m: float
    offset_m: float
    length_m: float
    # Pointing against the host edge's own direction. Only a two-way edge can
    # carry one — `_read_lane_rows` refuses an arrow against a one-way street
    # before it is counted — and it is what splits a row into the two flows.
    backward: bool = False


class LaneRow(NamedTuple):
    """What one edge's widest row of turn arrows states (`Q94`, `Q126`).

    `painted` is how many arrows stand abreast in it, and is what `_ROW_MIN` is
    read against: one arrow is a marking, not a row. `lanes` is the count the
    row states. On a one-way edge the two are equal. 🔴 **On a two-way edge
    `lanes` is `max(forward, 1) + max(backward, 1)`**: two arrows abreast in one
    direction of a two-way street are two lanes *plus the one the other
    direction cannot be without* — WAN CHAI ROAD `e50` paints two forward
    arrows and no backward one, and is a three-lane road. Still a lower bound,
    for the reason every row is: an unpainted lane is invisible to it.

    `forward` is how many of those lanes carry the edge's own direction, or
    `None` where the row does not say — a one-way edge, whose every lane is
    forward and which publishes no split, or a run of arrows pointing both
    ways at once, which is a mis-clustering rather than a lane. ⚠️ **It is
    `max(forward, 1)`, so a row of backward arrows alone still hands the
    forward flow its one lane.** `roads.py` publishes it as `lanes_forward`
    only where `lanes` is the count that stands.
    """

    painted: int
    lanes: int
    forward: int | None


def _runs(symbols: list[_Symbol], key: Callable[[_Symbol], float]) -> Iterator[list[_Symbol]]:
    """Split symbols into runs, breaking wherever `key` jumps by half a glyph.

    ⚠️ **`arrows._runs`'s bar, restated rather than tuned.** `Q94` swept it
    28 / 30 / 30 / 30 / 24 / 0 over 1.0-4.0 m and found it flat across 1.50-2.50
    with the shipped 2.00 in the middle of that plateau — 2.00 being what
    `0.5 x min(length)` gives for the 4 m glyphs Wan Chai publishes. The plateau
    ends where the bar passes TPDM's 3.0 m through lane, because past that it
    merges two real lanes into one, so this is a published dimension rather than
    a tuning cliff. Derived from the glyph rather than authored as a constant,
    so the 4 m and 6 m variants scale together — the same reason `ArrowGlyph`
    carries a length per code.
    """
    ordered = sorted(symbols, key=key)
    if not ordered:
        return
    run = [ordered[0]]
    for previous, symbol in itertools.pairwise(ordered):
        if key(symbol) - key(previous) >= 0.5 * min(previous.length_m, symbol.length_m):
            yield run
            run = []
        run.append(symbol)
    yield run


def _read_lane_rows(
    city: Config,
    region_id: str,
    transform: GameTransform,
    edges: list,
) -> tuple[dict[int, list[_Symbol]], frozenset[int]]:
    """Every edge's turn arrows, keyed by edge id, with the two-way edges beside them.

    ⚠️ **Raw symbols, because `Q128` reduces them TWICE** — once to a lane count
    (`_widest_rows`) and once to a lane pitch (`_row_widths`) — and re-reading
    the sources for the second would double this stage's cost. Both reductions
    carry their own rules; this reader's job ends at the host join.

    🔴 **The count a row states is a LOWER BOUND on lanes, never an equality**,
    because a lane carrying no turn arrow is invisible to it. That is why
    `_resolve_with_rows` may only read a row *inside* a bracket and never below
    one: **7** edges in the region state fewer lanes than their own width
    brackets.
    """
    spec = city.arrows
    if spec is None:
        return {}, frozenset()

    hosts = Segments.of([{"id": edge.id, "polyline": edge.polyline} for edge in edges])
    one_way = {edge.id: edge.direction != BOTH for edge in edges}
    # ⚠️ **`Snap.t` is a fraction and the row bar is in metres**, so the length
    # has to come back in. Taken off the polyline with the same `plan_lengths`
    # every other stage measures along an edge with, rather than from the
    # ribbon: there is no ribbon at this stage, which is the whole reason this
    # reader exists separately from `arrows.py`.
    length_m = {
        edge.id: float(plan_lengths(np.asarray(edge.polyline, dtype=np.float64))[-1])
        for edge in edges
    }

    rows: dict[int, list[_Symbol]] = defaultdict(list)
    # Both frames widened together (`P5-7c`): a wide bbox over the narrow sheet
    # list would stop a tiled publisher at the sheets' own edge, ~85 m past the
    # shared line, and read as silence where the reach asked for 133 m.
    bbox = city.read_box(region_id).bbox
    reads = source_reads(city, spec, region_id, root=None, bounds=city.read_bounds(region_id))
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        codes = layer.column(spec.layer.field("code"))
        bearings = layer.column(spec.layer.field("bearing"))
        levels = layer.column(spec.layer.field("level"))
        owners, plan = gdb.points(layer)
        if len(owners) == 0:
            continue
        game_x, _, game_z = transform.to_game(plan[:, 0], plan[:, 1])

        for row, owner in enumerate(owners):
            code = str(codes[owner])
            glyph = spec.glyphs.get(code)
            if glyph is None:
                continue
            # On a flyover: `Q13` keeps the elevated network closed to driving,
            # and the nearest level-0 edge to a symbol on a deck is the street
            # underneath it. `arrows.read_symbols`' refusal, for its reason.
            if str(levels[owner]).strip().lower() not in _AT_GRADE:
                continue
            x, z, bearing = float(game_x[row]), float(game_z[row]), float(bearings[owner])
            if not (math.isfinite(x) and math.isfinite(z) and math.isfinite(bearing)):
                continue
            heading = game_heading_deg(bearing)

            snap = hosts.nearest(x, z)
            if snap.distance_m > spec.max_offset_m:
                continue
            if axis_residual_deg(heading, snap.heading_deg) > spec.bearing_tolerance_deg:
                # Matched a road it is not on. Refused, never rotated onto it.
                continue
            backward = directed_residual_deg(heading, snap.heading_deg) > 90.0
            if one_way[snap.edge] and backward:
                # An arrow pointing against a one-way street has either matched
                # the wrong edge or found a one-way the graph has backwards.
                # Either way it is not evidence about this edge's lane count.
                continue
            rows[snap.edge].append(
                _Symbol(
                    along_m=snap.t * length_m[snap.edge],
                    offset_m=snap.offset_m,
                    length_m=glyph.length_m,
                    backward=backward,
                )
            )

    two_way = frozenset(edge_id for edge_id, is_one_way in one_way.items() if not is_one_way)
    # ⚠️ **The raw symbols, not the reduced rows** — since `Q128` the caller
    # reduces them twice, once to a lane COUNT (`_widest_rows`) and once to a
    # lane PITCH (`_row_widths`), and re-reading the sources for the second
    # would double the stage's cost to save handing back a dict.
    return rows, two_way


def _widest_rows(
    rows: dict[int, list[_Symbol]], *, two_way: frozenset[int] = frozenset()
) -> dict[int, LaneRow]:
    """Each edge's widest row of arrows: along the edge first, then across it.

    ⚠️ **An edge's count is the widest row it carries, not its rows averaged** —
    `arrows._count_rows`' rule. A carriageway holding three arrows abreast has
    three lanes at that station whatever the rest of it is painted with, and a
    mean lets a long edge with one marked junction read as two. Since `Q126`
    "widest" is by the count *stated*, then by arrows painted, so on a two-way
    edge a row of two forward arrows (three lanes) outranks a row of one each
    way (two) at the same width.

    Lifted out of `_read_lane_rows` so it can be tested without a build: it and
    `_runs` are the half this module duplicates, so they are the half most able
    to drift from `arrows.py`, and they were the only part with no test of their
    own.
    """
    return {
        edge_id: max(
            (_row_reading(row, two_way=edge_id in two_way) for row in _runs(symbols, _along)),
            key=lambda reading: (reading.lanes, reading.painted),
        )
        for edge_id, symbols in rows.items()
    }


def _row_reading(row: list[_Symbol], *, two_way: bool) -> LaneRow:
    """What one row of arrows abreast states — see `LaneRow`.

    Each run across the road is a painted lane, and a lane's direction is its
    arrows'. ⚠️ **A run pointing both ways is refused as a split, not
    resolved**: two symbols within half a glyph of each other across the road
    and pointing opposite ways are one lane carrying both flows, which is not a
    lane, so the row keeps its painted count and states no split.
    """
    lanes = list(_runs(row, _across))
    painted = len(lanes)
    if not two_way:
        return LaneRow(painted, painted, None)
    forward = backward = 0
    for lane in lanes:
        against = [symbol.backward for symbol in lane]
        if not any(against):
            forward += 1
        elif all(against):
            backward += 1
    if forward + backward != painted:
        return LaneRow(painted, painted, None)
    return LaneRow(painted, max(forward, 1) + max(backward, 1), max(forward, 1))


def _along(symbol: _Symbol) -> float:
    return symbol.along_m


def _across(symbol: _Symbol) -> float:
    return symbol.offset_m


def _lane_bracket(width_m: float, bounds: WidthBounds, *, two_way: bool) -> tuple[int, int]:
    """How many through lanes a measured carriageway could hold, as a range.

    🔴 **Never `width / lane_width_m`.** 3.2 m is the authored constant this
    whole question is about, and dividing by it would make the answer agree with
    the value under test by construction — `Q72`'s tautology. The divisor is
    TPDM 4.3.9.8's published through-lane range, so the answer is a bracket and
    its ambiguity is published rather than resolved by fiat.

    ⚠️ **A second implementation of `carriageway_margin.py`'s `lane_bracket`,
    and deliberately not an import.** The rule `Q95` set for this module holds:
    the tool "shares no code with what it grades". The arithmetic here is three
    lines and the duplication looks gratuitous — but the two run over
    independently *measured* widths, and it is that agreement which means
    something. Importing either into the other retires the only check there is.

    ✅ **Validated against the manual it is read from, which costs nothing to
    check** — the six shared-endpoint pairs' precedent. Over the nine carriageway
    figures in Table 3.4.2.1 this bracket contains TD's own stated lane count on
    **9 of 9**. A tighter reading requiring the width to partition exactly into
    lanes (`3.0 <= w/n <= 3.65`) excludes it on two: it calls TD's 10.3 m
    *two-lane* single carriageway three lanes, and returns nothing at all for
    the 11 m dual three-lane. So the permissive reading is the correct one and
    must not be "sharpened".

    ⚠️ **There is no empty state.** `lane_m` is ascending, so `w // 3.0` is never
    below `w // 3.65`, and `config.py` refuses a `lane_m` floor above
    `hard_min_m` so that a kept width always brackets to at least one lane.

    On a two-way edge 3.4.2.7 removes the odd counts — a two-way single
    carriageway may not be divided into three lanes other than as a climbing
    lane on a gradient. ⚠️ That narrows an *ambiguous* bracket only. An
    unambiguously odd one is left standing and reported as
    `lanes_odd_two_way`, because it is then a finding about the measurement or
    the `direction` field rather than a reading to correct into agreement.
    """
    low = int(width_m // bounds.lane_m[1])
    high = int(width_m // bounds.lane_m[0])
    if two_way and high > low:
        allowed = [n for n in range(low, high + 1) if not (n >= 3 and n % 2)]
        if allowed:
            return min(allowed), max(allowed)
    return low, high


# 🔴 **There is NO floor on a published lane count, and there was one until
# `Q114`.** The bracket reads a 5-7 m one-way street as one lane, which is true
# of the street; a floor of two was applied here because a one-lane road puts
# `RoadGraph.lane_offset` at **0** — the lane centre on the centreline, which
# `road_graph.gd` calls the one place on the network a wheel must not go and
# where `P0-5`'s car crept at 0.8 m/s on three of four wheels.
#
# ⚠️ **That reason is ONE CONSUMER'S and it is now enforced in that consumer.**
# The floor lives in `RoadGraph.lane_offset` as `LANE_FLOOR`, so the driving
# line is unchanged and nothing here edits a measurement to suit a drawing —
# which is what the constant's own comment claimed it was not doing while doing
# it. What made that visible is the SECOND consumer:
# `road_markings.gdshader` cuts the **drawn** ribbon into `lanes` equal strips,
# so a floored count paints a lane that is not there — 105 vertices under
# 2.50 m across the region (`Q113` B, `tools/lane_paint.py`).

# 🔴 **The narrowest row of arrows that STATES a lane count.**
# Two abreast is the narrowest painted row that states one; one arrow states a
# marking, and an ordinary two-lane approach carries one far more often than
# not — measured at 81 edges in this region, 26 of them on a `(1, 1)` bracket.
#
# ⚠️ **It read `_ROW_MIN = LANES_FLOOR` on the argument that the two "answer the
# same question from opposite sides", and `Q114` is that argument expiring**:
# the publishing floor moved for a reason about `lane_offset`, which has nothing
# to say about what a row of arrows is evidence of. Following it down to 1 would
# make a single arrow a lane count and republish the 28-edge defect
# `_resolve_with_rows` records. The value is unchanged and the reason is now its
# own; `test_a_row_of_one_arrow_is_refused_rather_than_floored` is what holds it
# rather than this paragraph.
_ROW_MIN = 2


def _deck_lane_ceiling(span_m: float, bounds: WidthBounds, *, two_way: bool) -> int | None:
    """The most lanes an off-grade edge's own deck could hold (`Q114`).

    ⚠️ **`high` and not the whole bracket**: this is a ceiling, so the question
    is the most the deck could hold and the ambiguity below it is somebody
    else's. ⚠️ **The two-way narrowing can only lower it** — 3.4.2.7 strikes odd
    counts out of an *ambiguous* bracket — which is the conservative direction
    for a cap.

    🔴 **A deck under one through lane licenses NOTHING, and it is refused
    rather than floored.** A span below `lane_m[0]` brackets to `(0, 0)`, and a
    ceiling of zero would cut an edge to no lanes at all — which
    `surface.MarkingCode` refuses outright and `road_markings.gdshader` divides
    by. ⚠️ **The first build clamped it to one instead, and that was silent**: a
    sliver deck would then have capped a real road to a single lane wearing
    `lanes_source: deck_capped`, indistinguishable in the output from a genuine
    one-lane bracket, and `Q113`'s own defect was a 0.100 m sliver surviving
    into the ribbon. `None` is `_license`'s and `_lanes`' own shape — the deck
    path never passes through `_license`, so this is the only place that
    refusal can be made. ✅ Inert on this region, whose narrowest deck is
    5.60 m, and that is why it must be a refusal rather than a clamp: nothing
    would report the clamp firing.
    """
    ceiling = _lane_bracket(span_m, bounds, two_way=two_way)[1]
    return ceiling if ceiling >= 1 else None


def _lanes(bracket: tuple[int, int]) -> tuple[int | None, str]:
    """The lane count a bracket may be read as, and why (`Q94`).

    Two states, the second publishing nothing — `_license`'s shape, for
    `_license`'s reason. An ambiguous bracket is the honest answer for a width
    TD's own range does not resolve, and resolving it by fiat would author a
    count with better provenance, which is the move `Q95` was opened about.

    🔴 **There were three states and a `floored` basis until `Q114`.** A
    resolved bracket of one published two lanes instead, so 57 of this region's
    edges said two where the measurement said one. The floor is now
    `RoadGraph.lane_offset`'s, which is the only consumer that ever needed it;
    the constant above says why. ⚠️ A resolved bracket of **zero** is unreachable
    rather than guarded — `_license` refuses a span under `hard_min_m` and
    `config.py` refuses a `lane_m` floor above it — and
    `test_no_licensed_width_can_bracket_to_no_lanes_at_all` is what says so.
    """
    low, high = bracket
    if high > low:
        return None, ""
    return low, "measured"
