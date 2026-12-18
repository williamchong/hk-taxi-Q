"""The pipeline's own carriageway survey (`pipeline/carriageway.py`, `Q95`).

⚠️ **This is a second implementation of a survey `tools/carriageway_margin.py`
also performs, and these tests do not exist to prove the two identical.** They
are deliberately independent — `CLAUDE.md` records that the tool "shares no code
with what it grades" — so what is pinned here is that this one is *correct*, and
the agreement between them is measured on the region instead, where it currently
runs to a 5 mm median over 259 shared edges.

The failures worth pinning are the quiet ones:

- **The ray takes the wrong hit.** Candidates come out of a grid bucket in
  insertion order, so returning the first crossing found makes the measured
  width depend on which sheet was read first. It has to be the nearest.
- **A degenerate segment.** A repeated vertex has no direction, and dividing by
  its vanishing determinant yields a silent zero-distance "hit" rather than a
  miss — a kerb apparently on top of the centreline.
- **A span that crossed a median read as a width.** This is the one that draws
  both halves of Hennessy Road on each half of Hennessy Road, and it renders as
  an ordinary, slightly generous street.
"""

from __future__ import annotations

import inspect
import math
from dataclasses import replace
from types import SimpleNamespace
from typing import ClassVar

import numpy as np
import pytest

from pipeline.carriageway import (
    _ROW_MIN,
    DECK_ACROSS_M,
    DECK_BRIDGE_M,
    DECK_MAX_LATERAL_M,
    DECK_MIN_STATIONS,
    DECK_TOLERANCE_M,
    DECK_WIDTH_PERCENTILE,
    MIN_AGREEING_STATIONS,
    MIN_STATIONS,
    CarriagewayReport,
    LaneRow,
    _agree_m,
    _along_at,
    _assign,
    _confirmed,
    _deck_lane_ceiling,
    _deck_reach,
    _deck_width_or_none,
    _DeckFlows,
    _lane_bracket,
    _lanes,
    _license,
    _raise_unmeasured_with_rows,
    _read_lane_rows,
    _resolve_with_rows,
    _rims_at_vertices,
    _row_reading,
    _row_widths,
    _Segments,
    _station_scatter,
    _stations,
    _stations_agree,
    _street_widths,
    _Symbol,
    _union_boundary,
    _walk_the_deck,
    _widest_rows,
)
from pipeline.config import BOTH, FORWARD, WidthBounds


def _bounds(**overrides: object) -> WidthBounds:
    """TD's transcribed figures, as `hong_kong.yaml` carries them."""
    defaults = {
        "max_m": 16.5,
        "min_m": 7.3,
        "hard_min_m": 3.0,
        "lane_m": (3.0, 3.65),
        "dual_max_m": 14.6,
        "dual_min_m": 6.75,
        "median_max_m": 5.5,
        "pair_bearing_tolerance_deg": 30.0,
    }
    return WidthBounds(**{**defaults, **overrides})  # type: ignore[arg-type]


def _kerbs(*lines: list[tuple[float, float]]) -> _Segments:
    starts, ends = [], []
    for line in lines:
        points = np.asarray(line, dtype=np.float64)
        starts.append(points[:-1])
        ends.append(points[1:])
    return _Segments.build(np.vstack(starts), np.vstack(ends))


class _Edge:
    """The fields `_license` and `_street_widths` read off a graph edge."""

    def __init__(self, direction: str, *, edge_id: int = 0, name: str | None = None) -> None:
        self.direction = direction
        self.id = edge_id
        self.road_name = {"en": name, "zh": None}


def _symbol(along_m: float, offset_m: float, *, backward: bool = False) -> _Symbol:
    """One arrow on a 4 m glyph, which is what the run bar is a fraction of."""
    return _Symbol(along_m=along_m, offset_m=offset_m, length_m=4.0, backward=backward)


class TestRay:
    def test_a_ray_measures_the_distance_to_a_crossing_kerb(self) -> None:
        kerbs = _kerbs([(-50.0, 4.0), (50.0, 4.0)])

        hit = kerbs.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0)

        assert hit == pytest.approx(4.0)

    def test_it_takes_the_NEAREST_kerb_and_not_the_first_one_indexed(self) -> None:
        """🔴 The quiet one. Both kerbs land in the same 20 m bucket and the
        bucket holds them in insertion order, so a reader that stops at its
        first crossing measures 9 m of carriageway where there are 4 — and the
        answer would depend on which sheet was read first."""
        far_first = _kerbs([(-50.0, 9.0), (50.0, 9.0)], [(-50.0, 4.0), (50.0, 4.0)])

        hit = far_first.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0)

        assert hit == pytest.approx(4.0)

    def test_a_kerb_past_the_cap_is_not_found(self) -> None:
        """An uncapped perpendicular finds *something* eventually and calls it a
        kerb. Beyond the cap the station is unmeasurable, which is a different
        answer from a narrow road."""
        kerbs = _kerbs([(-50.0, 40.0), (50.0, 40.0)])

        assert kerbs.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0) is None

    def test_a_kerb_behind_the_station_is_not_a_hit_ahead_of_it(self) -> None:
        """The two rays are cast separately and summed, so a backward hit
        counted forwards would double one side and halve the other."""
        kerbs = _kerbs([(-50.0, -4.0), (50.0, -4.0)])

        assert kerbs.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0) is None
        assert kerbs.first_hit(np.zeros(2), np.array([0.0, -1.0]), 15.0) == pytest.approx(4.0)

    def test_a_degenerate_segment_is_a_miss_rather_than_a_zero(self) -> None:
        """A repeated vertex has no direction. Its determinant vanishes rather
        than the ray missing, so it must be excluded by the crossing test before
        any division — otherwise it reads as a kerb on the centreline."""
        kerbs = _kerbs([(1.0, 1.0), (1.0, 1.0)], [(-50.0, 4.0), (50.0, 4.0)])

        assert kerbs.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0) == pytest.approx(4.0)

    def test_a_kerb_the_ray_runs_along_is_not_a_crossing(self) -> None:
        """Collinear touching is not a crossing — `geometry.edges_cross` refuses
        it for the same reason, and a ray parallel to a kerb has not reached the
        far side of anything."""
        kerbs = _kerbs([(0.0, 2.0), (0.0, 12.0)])

        assert kerbs.first_hit(np.zeros(2), np.array([0.0, 1.0]), 15.0) is None


class TestStations:
    def test_stations_are_evenly_spaced_along_the_line(self) -> None:
        out = _stations(np.array([[0.0, 0.0], [20.0, 0.0]]), 4.0)

        assert [round(float(p[0]), 3) for p, _ in out] == [2.0, 6.0, 10.0, 14.0, 18.0]

    def test_the_normal_is_perpendicular_to_the_segment_it_sits_on(self) -> None:
        (_, normal), *_ = _stations(np.array([[0.0, 0.0], [20.0, 0.0]]), 4.0)

        assert normal == pytest.approx([0.0, 1.0])

    def test_a_line_shorter_than_one_step_still_yields_a_station(self) -> None:
        """The walk starts half a step in, so a 3 m stub is measured once rather
        than dropped silently."""
        assert len(_stations(np.array([[0.0, 0.0], [3.0, 0.0]]), 4.0)) == 1

    def test_a_zero_length_line_yields_nothing_rather_than_dividing(self) -> None:
        assert _stations(np.array([[5.0, 5.0], [5.0, 5.0]]), 4.0) == []


class TestLicence:
    """Which measurements may become a `width_m`, and which may not."""

    def test_a_two_way_edge_is_its_span(self) -> None:
        """There is no opposed half to have crossed into, so the span is the
        carriageway with nothing to classify."""
        width, basis = _license(_Edge(BOTH), 9.0, 8.0, _bounds())

        assert (width, basis) == (9.0, "two_way_span")

    def test_a_one_way_span_with_no_room_beside_it_is_that_edges_width(self) -> None:
        """`Q95`'s finding: 96 of 110 mutual pairs refuse their own split because
        the ray stopped at the far kerb and never crossed. A 7 m span over a 7 m
        carriageway leaves 0 m — nowhere for an opposed carriageway to be."""
        width, basis = _license(_Edge(FORWARD), 7.0, 7.0, _bounds())

        assert (width, basis) == (7.0, "one_way_uncrossed")

    def test_a_one_way_span_with_a_carriageway_beside_it_licenses_nothing(self) -> None:
        """🔴 The one that draws both halves of Hennessy Road on each half of
        it. 16 m of span over a 6 m carriageway leaves 10 m — room for an opposed
        one — so the number is a kerb-to-kerb span and not this edge's width."""
        assert _license(_Edge(FORWARD), 16.0, 6.0, _bounds()) == (None, "")

    def test_the_undecided_band_licenses_nothing_either(self) -> None:
        """Room for a lane but not a carriageway. `Q95` records TONNOCHY ROAD
        `e142` here — a 16.7 m span over an 11.78 m half — and a rule with only
        one threshold has to call that either a width or a span."""
        bounds = _bounds()
        beyond = 12.0 - 7.0
        assert bounds.hard_min_m < beyond < bounds.dual_min_m
        assert _license(_Edge(FORWARD), 12.0, 7.0, bounds) == (None, "")

    def test_a_span_past_the_manuals_ceiling_is_refused_before_anything_else(self) -> None:
        """Above a four-lane carriageway plus a parking strip the ray has crossed
        a median, a tram reserve or a junction mouth, and `beyond` cannot tell
        which — so the refusal comes first and applies to two-way edges too."""
        assert _license(_Edge(FORWARD), 20.0, 20.0, _bounds()) == (None, "")
        assert _license(_Edge(BOTH), 20.0, 20.0, _bounds()) == (None, "")

    def test_a_span_under_one_through_lane_is_not_a_carriageway(self) -> None:
        """It landed on a hatched island or a bay line rather than the far kerb."""
        assert _license(_Edge(BOTH), 2.0, 2.0, _bounds()) == (None, "")

    def test_the_bounds_come_from_the_city_and_move_the_answer(self) -> None:
        """⚠️ Hard rule 3: every figure here is the city file's, and none is a
        constant in this module. Driving them is how that is shown rather than
        asserted — the second city has its own design manual."""
        assert _license(_Edge(FORWARD), 12.0, 7.0, _bounds(dual_min_m=4.0)) == (None, "")
        assert _license(_Edge(FORWARD), 12.0, 7.0, _bounds(hard_min_m=6.0))[1] == (
            "one_way_uncrossed"
        )


class TestStationFloor:
    """What an edge may publish a width on (`Q128`).

    🔴 **Two stations that AGREE, never two stations.** `MIN_STATIONS`' own
    objection is that a median of two is a mean of two rays; the answer is that
    the two already say the same thing, and a plain `n >= 2` leaves the objection
    standing. The tolerance is this region's own scatter, so what these pin is
    that it is *derived*, *leave-one-out*, and read over *licensed* edges only —
    each of which reads plausibly wrong and publishes a clean table.
    """

    def test_the_minimum_station_count_is_what_stops_a_stub_publishing(self) -> None:
        """Documented rather than asserted elsewhere: three stations is what
        keeps a 6 m stub from carrying a width off one lucky ray — and two may
        stand in only by agreeing."""
        assert MIN_STATIONS == 3
        assert MIN_AGREEING_STATIONS == 2

    def test_the_scatter_is_leave_one_out(self) -> None:
        """⚠️ With the station inside its own median its error shrinks by
        construction — `Q58`'s trap in the one number the admission rests on.
        Stations at 6, 10 and 14: against the OTHERS' median the ends read 6 m
        out, against the edge's own they would read 4."""
        assert sorted(_station_scatter({1: [6.0, 10.0, 14.0]}, {1})) == pytest.approx(
            [0.0, 6.0, 6.0]
        )

    def test_the_scatter_reads_only_the_edges_whose_median_the_bounds_admit(self) -> None:
        """An edge whose rays escaped the road has a median outside the bounds,
        and its scatter is that failure rather than the instrument's noise.

        ⚠️ **Not the same set as the licensed edges, and the difference matters**:
        `_license` refuses a span whose *meaning* it cannot resolve, on an edge
        measured perfectly well. Reading the tolerance off the attributed set
        instead tightened it 2.77 → 2.13 m on Wan Chai, which is the licence's
        opinion leaking into the instrument's noise — and it would put the two
        surveys on different bars."""
        assert _station_scatter({1: [6.0, 10.0, 14.0]}, set()) == []

    def test_an_edge_under_the_floor_contributes_no_scatter(self) -> None:
        """A two-station edge's own leave-one-out is |a - b| against one value,
        which is the quantity being tested and not evidence about it."""
        assert _station_scatter({1: [6.0, 10.0]}, {1}) == []

    def test_a_region_with_no_scatter_licenses_nothing_extra(self) -> None:
        """Rather than falling back to a number: a region too small to say what
        its own rays do has not said it, and a default would be the unsourced bar
        `Q113` was caught by."""
        assert _agree_m([]) is None

    def test_the_tolerance_is_the_scatters_p90_and_not_its_median(self) -> None:
        assert _agree_m([1.0, 2.0]) == pytest.approx(1.9)

    def test_two_stations_that_agree_may_stand_for_three(self) -> None:
        assert _stations_agree([7.0, 7.4], 2.77) is True

    def test_two_stations_that_disagree_may_not(self) -> None:
        """The pair this licence exists to refuse: one ray found the far kerb and
        the other found a junction mouth, and their mean is neither."""
        assert _stations_agree([7.0, 13.0], 2.77) is False

    def test_no_tolerance_is_a_refusal_and_not_permission(self) -> None:
        assert _stations_agree([7.0, 7.0], None) is False

    def test_the_licence_cannot_reach_a_width_that_already_published(self) -> None:
        """🔴 The additive property, pinned at the signature. `_assign` takes no
        tolerance, so a three-station edge is licensed from the same stations and
        the same median whatever the two-station rule decides — "0 lost, 0 moved"
        is then structural rather than a measurement to repeat each build."""
        assert "agree_m" not in inspect.signature(_assign).parameters


class TestTheConfirmedStrip:
    """`Q128`: HyD's paint read as a strip, published only where something agrees.

    🔴 **The confirmation IS the licence.** `Q127` graded the strip alone at
    |p90| 2.53 m against the ray survey's own widths and 4.69 m on the short
    edges it exists for — no better than the invented `lanes x lane_width_m` it
    replaces. So what these pin is that the agreement cannot quietly stop
    happening, and that the survey can never end up confirming itself.
    """

    def test_a_strip_needs_an_independent_reading_within_tolerance(self) -> None:
        confirmed = _confirmed({1: 8.0, 2: 8.0}, {"arrows": {1: 8.9, 2: 10.0}}, 1.0, set())

        assert confirmed == {1: (8.0, "arrows")}

    def test_the_confirming_reading_is_named(self) -> None:
        """`width_confirmed_by` is the evidence, so the first voter to agree owns
        the row — and the caller's order is what decides which is asked first."""
        voters = {"arrows": {1: 20.0}, "street": {1: 8.2}}

        assert _confirmed({1: 8.0}, voters, 1.0, set())[1][1] == "street"

    def test_a_strip_is_never_offered_an_edge_a_ray_measured(self) -> None:
        """🔴 The other half of `Q127`'s rule that the ray survey is not a voter.
        It cannot confirm a strip, and it must never be asked to: on an edge it
        measured it IS the answer. The offer is filtered before this, so reaching
        here at all is the filter having come loose."""
        with pytest.raises(AssertionError, match="confirming itself"):
            _confirmed({1: 8.0}, {"arrows": {1: 8.0}}, 1.0, {1})


class TestTheLaneRowReader:
    def test_a_city_with_no_arrows_returns_the_pair_its_caller_unpacks(self) -> None:
        """⚠️ `Q128` made this reader return the raw symbols AND the two-way set,
        because the caller reduces them twice. The early exit kept returning a
        bare dict, which unpacks into two names with a `ValueError` — on a city
        that declares no `arrows:` block, which is the one configuration no
        region here exercises."""
        city = SimpleNamespace(arrows=None)

        assert _read_lane_rows(city, "nowhere", None, []) == ({}, frozenset())


class TestRowWidths:
    """`pitch x abreast` — the confirming reading that owes nothing to a kerb."""

    def test_two_arrows_abreast_state_a_lane_pitch(self) -> None:
        row = [_symbol(0.0, -1.6), _symbol(0.0, 1.6)]

        assert _row_widths({1: row})[1] == pytest.approx(6.4)

    def test_a_single_arrow_states_no_pitch(self) -> None:
        """`_ROW_MIN`'s rule at a second reading: one arrow is a marking, and
        there is no gap between it and anything to measure.

        ⚠️ **True by arithmetic as well as by the guard** — one lane centre has
        no gap to difference — so this documents the behaviour and is not a
        ratchet on `_ROW_MIN`. The row below is the one that tests a count.
        """
        assert _row_widths({1: [_symbol(0.0, 0.0)]}) == {}

    def test_the_pitch_multiplies_the_WIDEST_row_on_the_edge(self) -> None:
        """`_widest_rows`' rule at a second reading: a carriageway holding three
        abreast is three lanes wide at that station whatever the rest of it is
        painted with. The pitch is pooled over every row and the COUNT is the
        widest, so a two-arrow row 40 m away does not halve the answer."""
        # ⚠️ The WIDE row first, deliberately: with it last, "the widest row"
        # and "the last row read" give the same answer and the test cannot tell
        # a max from an assignment.
        rows = {
            1: [
                _symbol(0.0, -3.2),
                _symbol(0.0, 0.0),
                _symbol(0.0, 3.2),
                _symbol(40.0, -1.6),
                _symbol(40.0, 1.6),
            ]
        }

        assert _row_widths(rows)[1] == pytest.approx(9.6)


class TestStreetWidths:
    def test_an_edge_never_borrows_from_itself(self) -> None:
        """Leave-one-out even though nothing here is graded: this reading exists
        to be an INDEPENDENT second opinion, and a street with one measured edge
        would otherwise hand that edge back its own answer."""
        edges = [_Edge(FORWARD, edge_id=1, name="A"), _Edge(FORWARD, edge_id=2, name="A")]

        borrowed = _street_widths(edges, {1: 8.0, 2: 12.0})

        assert borrowed == {1: pytest.approx(12.0), 2: pytest.approx(8.0)}

    def test_a_two_way_street_never_lends_to_a_one_way_carriageway(self) -> None:
        edges = [_Edge(BOTH, edge_id=1, name="A"), _Edge(FORWARD, edge_id=2, name="A")]

        assert _street_widths(edges, {1: 8.0}) == {}


class TestTheDeckBarDidNotFollow:
    """🔴 `Q128` parted the two licences, and this is why it is not an oversight."""

    def test_a_deck_width_still_needs_three_stations(self) -> None:
        assert DECK_MIN_STATIONS == MIN_STATIONS
        assert _deck_width_or_none([8.0, 12.0]) is None
        assert _deck_width_or_none([8.0, 12.0, 10.0]) is not None

    def test_a_percentile_over_two_values_is_the_smaller_one(self) -> None:
        """The publishers reduce with a MEDIAN, which two agreeing rays estimate
        soundly. This reduces with a p10, and over two values that is the smaller
        nudged a tenth of the way toward the larger — so a two-station deck width
        *is* the one lucky ray `MIN_STATIONS` was written against, and no
        tolerance repairs a reduction that is not a median."""
        assert float(np.percentile([8.0, 12.0], DECK_WIDTH_PERCENTILE)) == pytest.approx(8.4)


class TestLaneBracket:
    """`Q94`: how many through lanes a measured carriageway may be read as.

    🔴 **The instrument must not agree with the value under test.** The divisor
    is TPDM 4.3.9.8's published range and never `roads.lane_width_m`, so what
    these pin first is that the answer is a *bracket* and that its ambiguity
    survives rather than being resolved by fiat.
    """

    # Table 3.4.2.1's own rows: (carriageway width, the lane count TD gives it).
    # ⚠️ **The truth side of the only validation this rule can have.** There is
    # no published per-edge lane count anywhere to check against, so the manual
    # the divisor came from is what is left — and it costs nothing to check,
    # which is the six shared-endpoint pairs' argument at a second layer.
    TABLE_3_4_2_1: ClassVar[list[tuple[float, int]]] = [
        (7.3, 2),
        (10.3, 2),
        (13.5, 4),
        (6.75, 2),
        (11.0, 3),
        (10.0, 3),
        (14.6, 4),
    ]

    def test_the_bracket_contains_TDs_own_count_on_every_row_of_its_own_table(self) -> None:
        for width_m, published in self.TABLE_3_4_2_1:
            low, high = _lane_bracket(width_m, _bounds(), two_way=False)
            assert low <= published <= high, (
                f"{width_m} m brackets ({low}, {high}), TD says {published}"
            )

    def test_and_a_tighter_reading_would_exclude_it_which_is_why_this_one_is_permissive(
        self,
    ) -> None:
        """🔴 The argument for the loose bracket, as a measurement rather than a preference.

        Requiring the width to partition exactly into legal lanes —
        `3.0 <= w / n <= 3.65` — is the obvious sharpening and it is wrong: it
        calls TD's 10.3 m *two-lane* single carriageway three lanes, and finds
        no legal reading at all for the 11 m dual three-lane. A rule that
        contradicts the document it is derived from is not a sharper rule.
        """
        excluded = [
            (width_m, published)
            for width_m, published in self.TABLE_3_4_2_1
            if not math.ceil(width_m / 3.65) <= published <= int(width_m // 3.0)
        ]
        assert [width_m for width_m, _ in excluded] == [10.3, 11.0]

    def test_a_resolved_bracket_publishes_its_count(self) -> None:
        assert _lanes(_lane_bracket(7.3, _bounds(), two_way=False)) == (2, "measured")

    def test_a_width_TDs_range_does_not_resolve_publishes_nothing(self) -> None:
        """The middle state, and it is most of the region — `_license`'s own shape."""
        assert _lane_bracket(7.29, _bounds(), two_way=False) == (1, 2)
        assert _lanes((1, 2)) == (None, "")

    def test_one_lane_is_published_as_one_lane(self) -> None:
        """🔴 **`Q114` — and it published `(2, "floored")` until then.**

        A 5 m one-way street holds one lane. What is drawn on it is 10.24 m
        wide, and that used to be the argument for publishing two: a one-lane
        road puts `RoadGraph.lane_offset` on the centreline. The floor moved
        into that consumer, so the reading ships as the reading — and the
        second consumer, `road_markings.gdshader`, stops painting a lane line
        down a road that has none.
        """
        assert _lane_bracket(3.65, _bounds(), two_way=False) == (1, 1)
        assert _lanes((1, 1)) == (1, "measured")

    def test_no_basis_says_floored_any_more(self) -> None:
        """The vocabulary contracted, which is why `ROADGRAPH_SCHEMA` bumped.

        Swept rather than asserted at one width: a floor reintroduced anywhere
        in the resolved range would be invisible to a single-point test.
        """
        bounds = _bounds()
        for step in range(300, 1651):
            count, basis = _lanes(_lane_bracket(step / 100.0, bounds, two_way=False))
            assert basis in ("", "measured")
            assert count is None or count >= 1

    def test_no_licensed_width_can_bracket_to_no_lanes_at_all(self) -> None:
        """🔴 The invariant `config.py` enforces, pinned where it is relied upon.

        Since `Q114` `_lanes` publishes a resolved bracket as it stands, so an
        unambiguous bracket of **zero** would publish a road with no lanes at
        all — which `surface.MarkingCode` refuses outright and which would
        divide by zero in `road_markings.gdshader`'s own arithmetic. It is
        unreachable because a licensed width is at least `hard_min_m` and
        `config.py` refuses a `lane_m` floor above that — but the refusal lives
        in another module, and this is the line that would break if it moved.
        ⚠️ **The floor used to make this survivable and no longer does**, so the
        assertion below is load-bearing where it was belt-and-braces.
        """
        bounds = _bounds()
        assert bounds.lane_m[0] <= bounds.hard_min_m
        for step in range(300, 1651):
            low, high = _lane_bracket(step / 100.0, bounds, two_way=False)
            assert high >= 1
            assert not (low == high == 0)

    def test_3_4_2_7_removes_the_odd_counts_from_an_AMBIGUOUS_two_way_bracket(self) -> None:
        """A two-way single carriageway may not be split into three lanes."""
        assert _lane_bracket(11.5, _bounds(), two_way=False) == (3, 3)
        assert _lane_bracket(12.5, _bounds(), two_way=True) == (4, 4)

    def test_but_an_unambiguously_odd_one_stands_and_is_reported_instead(self) -> None:
        """⚠️ Narrowing that would be correcting a reading into agreement (`Q54`).

        Three lanes on a two-way edge is a finding about the measurement or the
        `direction` field, and `measure` records it in `lanes_odd_two_way`. The
        bracket is not edited to make the finding go away.
        """
        assert _lane_bracket(11.5, _bounds(), two_way=True) == (3, 3)

    def test_the_divisor_is_the_manuals_and_never_the_authored_lane_width(self) -> None:
        """🔴 `Q72`'s tautology, one dimension over.

        `roads.lane_width_m` is 3.2 m and is the constant this whole question is
        about. Dividing by it makes the instrument agree with the graph by
        construction — and it gives a different answer, which is what says the
        two are not interchangeable.
        """
        assert _lane_bracket(14.67, _bounds(), two_way=False) == (4, 4)
        assert int(14.67 // 3.2) == 4
        assert _lane_bracket(10.3, _bounds(), two_way=False) == (2, 3)
        assert int(10.3 // 3.2) == 3


class TestUnionBoundary:
    """`Q94`: an area publisher's outline, with the seams between its parts gone.

    🔴 **The failure this prevents is a plausible number, not an error.** HyD
    tiles Wan Chai's carriageway into 552 polygons; a ray that stops at the
    boundary between two of them reports a width short by however far the
    nearest maintenance division happens to lie.
    """

    @staticmethod
    def _square(x: float, y: float, size: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
        """One closed square as (starts, ends), wound counter-clockwise."""
        ring = np.array(
            [[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]], dtype=float
        )
        return ring[:-1], ring[1:]

    def test_a_lone_polygon_keeps_every_edge(self) -> None:
        starts, ends = self._square(0.0, 0.0)
        kept_starts, kept_ends = _union_boundary([starts], [ends])
        assert len(kept_starts[0]) == 4
        assert len(kept_ends[0]) == 4

    def test_the_seam_between_two_abutting_polygons_is_dropped(self) -> None:
        """Two unit squares side by side: 8 edges drawn, 6 on the outline."""
        left, right = self._square(0.0, 0.0), self._square(1.0, 0.0)
        kept_starts, kept_ends = _union_boundary([left[0], right[0]], [left[1], right[1]])
        assert len(kept_starts[0]) == 6
        # The shared edge runs x = 1 from y = 0 to y = 1, and neither copy survives.
        survivors = np.hstack([kept_starts[0], kept_ends[0]])
        on_seam = np.all(np.isclose(survivors[:, [0, 2]], 1.0), axis=1)
        assert not on_seam.any()

    def test_a_seam_drawn_in_OPPOSITE_directions_still_matches_itself(self) -> None:
        """🔴 The usual case, and the reason the key is canonically ordered.

        Two polygons wound the same way traverse their shared edge in opposite
        directions, so a key built from `(start, end)` as drawn never matches
        and every seam survives — leaving the seams in place while every
        counter reads correctly.
        """
        starts = [np.array([[1.0, 0.0]]), np.array([[1.0, 1.0]])]
        ends = [np.array([[1.0, 1.0]]), np.array([[1.0, 0.0]])]
        kept_starts, _ = _union_boundary(starts, ends)
        assert len(kept_starts[0]) == 0

    def test_a_vertex_a_hair_apart_is_NOT_treated_as_shared(self) -> None:
        """The assumption this rests on is the publisher's, so it is pinned.

        Abutting polygons must share vertices *exactly* for a seam to cancel.
        Where they do not, the seam survives and a ray stops on it — which is
        why the agreement with point-in-union walking is measured rather than
        assumed.
        """
        starts = [np.array([[1.0, 0.0]]), np.array([[1.0, 1.0]])]
        ends = [np.array([[1.0, 1.0]]), np.array([[1.004, 0.0]])]
        kept_starts, _ = _union_boundary(starts, ends)
        assert len(kept_starts[0]) == 2

    def test_nothing_drawn_is_nothing_kept(self) -> None:
        assert _union_boundary([], []) == ([], [])


def _report(
    published: dict[int, int] | None = None,
    widths: dict[int, float] | None = None,
    **brackets: tuple[int, int],
) -> CarriagewayReport:
    """A report carrying the brackets, and optionally what the width published.

    ⚠️ **`published` matters**: `_resolve_with_rows` calls a row that lands on the
    already-published count agreement, so a fixture that leaves `lanes` empty is
    testing a state `measure` never hands it. `widths` is `assigned_m`, which
    only the two-way override reads — it re-brackets the width without 3.4.2.7.
    """
    report = CarriagewayReport()
    for name, bracket in brackets.items():
        report.lanes_bracket[int(name.lstrip("e"))] = bracket
    report.lanes.update(published or {})
    report.assigned_m.update(widths or {})
    return report


def _rows(**stated: int | tuple[int, int]) -> dict[int, LaneRow]:
    """Rows keyed `e<id>`: an int is a one-way row of that many arrows, a pair
    `(lanes, forward)` a two-way row that states its split."""
    rows: dict[int, LaneRow] = {}
    for name, value in stated.items():
        edge_id = int(name.lstrip("e"))
        if isinstance(value, tuple):
            lanes, forward = value
            rows[edge_id] = LaneRow(painted=2, lanes=lanes, forward=forward)
        else:
            rows[edge_id] = LaneRow(painted=value, lanes=value, forward=None)
    return rows


def _resolve(report: CarriagewayReport, rows: dict[int, LaneRow]) -> None:
    _resolve_with_rows(report, rows, _bounds())


class TestLaneRow:
    """`Q94`: what a row of turn arrows across a carriageway is allowed to say.

    🔴 **The row is a LOWER BOUND on lanes, never an equality**, because a lane
    carrying no turn arrow is invisible to it. Every rule here follows from
    that one fact, and the tests are written to fail if it is forgotten.
    """

    def test_a_row_of_one_arrow_is_refused_rather_than_floored(self) -> None:
        """🔴 **The correctness of the whole rule.** A single arrow is a marking,
        not a lane count — an ordinary two-lane approach carries one far more
        often than not. The first build floored these to `LANES_FLOOR`, which
        published 28 edges whose basis said `arrows` and whose count the arrows
        had not chosen.
        """
        report = _report(e1=(1, 2))
        _resolve(report, _rows(e1=1))
        assert report.lanes == {}, "a row of one published a lane count"
        assert report.lanes_row_single == [1]

    def test_the_row_bar_is_NOT_tied_to_a_publishing_floor(self) -> None:
        """🔴 **The decoupling `Q114` had to make deliberately.**

        This read `_ROW_MIN == LANES_FLOOR` on the argument that the two
        "answer the same question from opposite sides". They do not: the
        publishing floor was about `RoadGraph.lane_offset` putting a lane centre
        on the centreline, which says nothing about what a row of painted
        arrows is evidence of. When that floor moved into the runtime, a bar
        that followed it would have dropped to 1 and made a single arrow a lane
        count — republishing the 28-edge defect `_resolve_with_rows` records.

        So the bar keeps its value on its own evidence — two abreast is the
        narrowest painted row that states a count — and this is the line that
        fails if somebody re-derives it from a floor again.
        """
        assert _ROW_MIN == 2
        assert _lanes((1, 1)) == (1, "measured"), "no floor is left to tie it to"

    def test_a_row_inside_an_ambiguous_bracket_resolves_it(self) -> None:
        report = _report(e119=(4, 5))
        _resolve(report, _rows(e119=4))
        assert report.lanes == {119: 4}
        assert report.lanes_basis == {119: "arrows"}

    def test_a_row_below_its_bracket_is_reported_and_never_used(self) -> None:
        """An unpainted lane, not a narrower road. Publishing it would let a
        marking crew's omission overrule a measured width."""
        report = _report(e1=(4, 5))
        _resolve(report, _rows(e1=2))
        assert report.lanes == {}
        assert report.lanes_row_below_bracket == [1]

    def test_a_row_above_its_bracket_is_reported_and_never_used(self) -> None:
        """A finding about one of the two readings — the width may under-read
        where HyD carves islands out — and never a licence to overrule TPDM."""
        report = _report({403: 2}, e403=(2, 2))
        _resolve(report, _rows(e403=4))
        assert report.lanes == {403: 2}, "the width's count stands"
        assert report.lanes_basis == {}
        assert report.lanes_row_over_bracket == [403]

    def test_a_row_agreeing_with_a_resolved_bracket_publishes_nothing(self) -> None:
        """Two readings sharing no input landing on one integer. Counted,
        because it is the only free cross-check either has; not published,
        because the width already said it."""
        report = _report({1: 3}, e1=(3, 3))
        _resolve(report, _rows(e1=3))
        assert report.lanes_basis == {}, "the width had already published it"
        assert report.lanes_row_agreeing == [1]

    def test_a_row_of_two_over_a_single_lane_bracket_is_now_a_FINDING(self) -> None:
        """🔴 **The state `Q114` moved, recorded rather than deleted.**

        While a `(1, 1)` bracket published two lanes, a row of two on one agreed
        with what shipped and was filed as agreement — 3 edges, the floor
        confirmed by an independent reading. With the floor gone the bracket
        publishes one, so the same row now sits above the count as well as above
        the bracket, and it is what it always was underneath: two instruments
        disagreeing about a narrow street. Reported, never used.

        ⚠️ **The rule that filed it did not change** — agreement is still tested
        against the *published* count and not against the bracket — and
        `test_a_row_agreeing_with_a_resolved_bracket_publishes_nothing` is where
        that rule is still exercised.
        """
        report = _report({1: 1}, e1=(1, 1))
        _resolve(report, _rows(e1=2))
        assert report.lanes == {1: 1}, "the width's count stands"
        assert report.lanes_row_over_bracket == [1]
        assert report.lanes_row_agreeing == []

    def test_an_edge_with_no_bracket_is_never_given_a_count(self) -> None:
        """🔴 **`verify_road_graph.gd`'s invariant, pinned here rather than
        trusted.** A measured `lanes_source` must imply a measured
        `width_source`, so a row may only ever resolve a bracket this stage
        already licensed a width for. STEWART ROAD `e505` is the edge this
        keeps out: it states three lanes over an *authored* 6.4 m width.
        ⚠️ Since `Q130` that edge is answered, but by
        `_raise_unmeasured_with_rows` into `lanes_unmeasured` and never here.
        """
        report = _report()
        _resolve(report, _rows(e505=3))
        assert report.lanes == {}
        assert report.lane_rows == {505: LaneRow(3, 3, None)}, "recorded, only not used"

    def test_the_row_is_recorded_for_edges_it_cannot_resolve(self) -> None:
        """⚠️ `Q58`'s trap in its dict form. `lane_rows` confined to bracketed
        edges could not see the two implementations diverge on the rest, and
        that diff is the only check either of them has."""
        report = _report(e1=(2, 3))
        _resolve(report, _rows(e1=3, e2=2, e505=3))
        assert set(report.lane_rows) == {1, 2, 505}

    def test_a_two_way_row_puts_back_the_count_3_4_2_7_struck_out(self) -> None:
        """🔴 **`Q126`, WAN CHAI ROAD `e50`.** 9.34 m brackets to `(2, 3)`, the
        two-way narrowing published two, and two forward arrows abreast then
        shared one slot. The row states three — two forward plus the lane the
        other flow cannot be without — and three is inside the range TD's
        widths allow, so the row is the clause's own exception painted.
        """
        report = _report({50: 2}, {50: 9.343}, e50=(2, 2))
        _resolve(report, _rows(e50=(3, 2)))
        assert report.lanes == {50: 3}
        assert report.lanes_basis == {50: "arrows"}
        assert report.lanes_row_odd_two_way == [50]
        assert report.lanes_row_over_bracket == []

    def test_but_never_past_the_range_TDs_widths_allow(self) -> None:
        """8.5 m holds two lanes at any width in 3.0-3.65 m, narrowing or no
        narrowing. A row of three there is the same finding it always was."""
        report = _report({50: 2}, {50: 8.5}, e50=(2, 2))
        _resolve(report, _rows(e50=(3, 2)))
        assert report.lanes == {50: 2}
        assert report.lanes_row_over_bracket == [50]
        assert report.lanes_row_odd_two_way == []

    def test_and_only_by_a_row_that_states_its_direction(self) -> None:
        """🔴 The mutation this exists for: a row the reader could not split
        (a run pointing both ways, or a one-way edge) has no claim on 3.4.2.7
        and is graded against the narrowed bracket as before."""
        report = _report({50: 2}, {50: 9.343}, e50=(2, 2))
        _resolve(report, _rows(e50=3))
        assert report.lanes == {50: 2}
        assert report.lanes_row_over_bracket == [50]

    def test_a_split_row_BELOW_the_narrowed_bracket_is_still_an_unpainted_lane(self) -> None:
        """🔴 Above only. 12.0 m brackets to `(3, 4)` and narrows to four; a
        row of two forward arrows states three, which is a lower bound the
        width has already exceeded — a lane with no arrow on it, not a road
        that lost one. Reading the override both ways would let a lower bound
        overrule a resolved width."""
        report = _report({1: 4}, {1: 12.0}, e1=(4, 4))
        _resolve(report, _rows(e1=(3, 2)))
        assert report.lanes == {1: 4}
        assert report.lanes_row_below_bracket == [1]
        assert report.lanes_row_odd_two_way == []


class _Authored:
    """The two fields `_raise_unmeasured_with_rows` reads off a graph edge."""

    def __init__(self, edge_id: int, lanes: int) -> None:
        self.id = edge_id
        self.lanes = lanes


class TestUnmeasuredRaise:
    """`Q130`: a row of arrows raising the count where no width was licensed.

    EXPO DRIVE EAST `e657` is the case: 13.5 m kerb to kerb, left in the ray
    survey's unresolved band, three arrows abreast at every row — and it
    painted the speed-limit table's two lanes.
    """

    def test_a_row_raises_an_authored_count_on_an_unmeasured_edge(self) -> None:
        report = _report()
        _raise_unmeasured_with_rows(report, _rows(e657=3), [_Authored(657, 2)])
        assert report.lanes_unmeasured == {657: 3}
        assert report.lanes == {}, "kept apart from the bracket's counts"

    def test_a_row_never_lowers_one(self) -> None:
        """🔴 The row is a lower bound: two arrows over an authored three is a
        lane with no arrow on it. Mutation-check by dropping the `<=` guard."""
        report = _report()
        _raise_unmeasured_with_rows(report, _rows(e1=2, e2=3), [_Authored(1, 3), _Authored(2, 3)])
        assert report.lanes_unmeasured == {}
        assert report.lanes_row_unmeasured_not_above == [1, 2]

    def test_one_arrow_is_not_a_row(self) -> None:
        """`_ROW_MIN` holds here as in `_resolve_with_rows`: a two-way row can
        state two lanes off a single arrow, and that is a marking."""
        report = _report()
        rows = {1: LaneRow(painted=1, lanes=2, forward=1)}
        _raise_unmeasured_with_rows(report, rows, [_Authored(1, 1)])
        assert report.lanes_unmeasured == {}

    def test_a_licensed_width_keeps_the_brackets_count(self) -> None:
        """🔴 Disjoint from `assigned_m` by construction — the raise never runs
        over a width the survey measured, which is what lets
        `verify_road_graph.gd` require an authored width beside it."""
        report = _report({1: 2}, {1: 7.0}, e1=(2, 2))
        _raise_unmeasured_with_rows(report, _rows(e1=3), [_Authored(1, 2)])
        assert report.lanes_unmeasured == {}
        assert report.lanes == {1: 2}


class TestWidestRow:
    """The clustering half — the part duplicated from `arrows._count_rows`.

    ⚠️ **Tested here because it is the half most able to drift.** The snap is a
    shared primitive in `polyline.py`; this rule is written out twice on purpose,
    and until now only `arrows.py`'s copy had tests.
    """

    @staticmethod
    def _at(along: float, across: float) -> _Symbol:
        return _Symbol(along_m=along, offset_m=across, length_m=4.0)

    @staticmethod
    def _back(along: float, across: float) -> _Symbol:
        return _Symbol(along_m=along, offset_m=across, length_m=4.0, backward=True)

    def test_three_arrows_abreast_are_one_row_of_three(self) -> None:
        row = [self._at(10.0, -3.2), self._at(10.0, 0.0), self._at(10.0, 3.2)]
        assert _widest_rows({1: row}) == {1: LaneRow(3, 3, None)}

    def test_arrows_strung_along_the_edge_are_separate_rows_of_one(self) -> None:
        """The failure this guards is a whole street reading as one wide row."""
        strung = [self._at(0.0, 0.0), self._at(40.0, 0.0), self._at(80.0, 0.0)]
        assert _widest_rows({1: strung}) == {1: LaneRow(1, 1, None)}

    def test_two_forward_arrows_on_a_two_way_edge_state_three_lanes(self) -> None:
        """🔴 `Q126`, and the whole of it: the other flow cannot be without a
        lane, so two abreast one way is three, two of them forward."""
        row = [self._at(10.0, 0.2), self._at(10.0, 3.1)]
        assert _widest_rows({1: row}, two_way=frozenset({1})) == {1: LaneRow(2, 3, 2)}
        assert _widest_rows({1: row}) == {1: LaneRow(2, 2, None)}, "one-way: two is two"

    def test_two_backward_arrows_hand_the_forward_flow_its_one_lane(self) -> None:
        """CAROLINE HILL ROAD `e342`: `left | right` both against the edge."""
        row = [self._back(5.0, -3.35), self._back(5.0, -0.1)]
        assert _widest_rows({1: row}, two_way=frozenset({1})) == {1: LaneRow(2, 3, 1)}

    def test_one_arrow_each_way_is_the_ordinary_two_lane_street(self) -> None:
        row = [self._at(10.0, 2.0), self._back(10.0, -2.3)]
        assert _widest_rows({1: row}, two_way=frozenset({1})) == {1: LaneRow(2, 2, 1)}

    def test_a_run_pointing_both_ways_states_no_split(self) -> None:
        """Two arrows within half a glyph across the road, pointing opposite
        ways, are one lane carrying both flows — a mis-clustering, not a lane.
        The row keeps its painted count and the split is refused."""
        row = [self._at(10.0, 0.0), self._back(10.0, 0.5), self._at(10.0, 3.2)]
        assert _row_reading(row, two_way=True) == LaneRow(2, 2, None)

    def test_widest_is_by_the_count_stated_and_then_by_arrows_painted(self) -> None:
        """A row of two forward (three lanes) outranks a row of one each way
        (two lanes) on the same edge, though both paint two arrows."""
        symbols = [
            self._at(0.0, 2.0),
            self._back(0.0, -2.3),
            self._at(60.0, 0.2),
            self._at(60.0, 3.1),
        ]
        assert _widest_rows({1: symbols}, two_way=frozenset({1})) == {1: LaneRow(2, 3, 2)}

    def test_an_edge_takes_its_widest_row_and_not_its_mean(self) -> None:
        """A long edge with one marked junction must not average down to two."""
        symbols = [
            self._at(0.0, -3.2),
            self._at(0.0, 0.0),
            self._at(0.0, 3.2),
            self._at(60.0, 0.0),
        ]
        assert _widest_rows({1: symbols}) == {1: LaneRow(3, 3, None)}

    def test_the_bar_is_half_a_glyph_so_the_two_variants_scale_together(self) -> None:
        """`ArrowGlyph` carries a length per code — 4 m and 6 m variants of the
        same marking — so the bar is derived from the glyph rather than authored.
        1.9 m apart is one row at 4 m; the same pair is still one row at 6 m."""
        near = [self._at(0.0, 0.0), self._at(0.0, 1.9)]
        assert _widest_rows({1: near}) == {1: LaneRow(1, 1, None)}
        wide = [_Symbol(0.0, 0.0, 6.0), _Symbol(0.0, 2.9, 6.0)]
        assert _widest_rows({1: wide}) == {1: LaneRow(1, 1, None)}


class _FlatDeck:
    """A `HeightField` stand-in: one slab height over a plan window.

    A fake rather than a built field, because what these tests pin is the walk's
    *rules* — where a run stops, what bridges, which way positive points — and a
    real mesh would make each of those depend on geometry nobody reads here.
    """

    def __init__(self, spans: list[tuple[float, float, float]]) -> None:
        # (low_x, high_x, height); anything outside every span is NaN.
        self.spans = spans

    def sample_along(self, x: np.ndarray, z: np.ndarray, *, slab_gap_m: float) -> np.ndarray:
        out = np.full(len(np.asarray(x)), np.nan)
        for index, value in enumerate(np.asarray(x)):
            for low, high, height in self.spans:
                if low <= value <= high:
                    out[index] = height
                    break
        return out


def _reach(deck, point, normal, sign, deck_y: float = 10.0) -> float | None:
    """`_deck_reach`'s distance alone, dropping the saturation flag.

    The flag has its own test; unwrapping it at every call site would bury the
    rule each of these is actually pinning.
    """
    out = _deck_reach(deck, 0.5, point, normal, sign, deck_y)
    return None if out is None else out[0]


class TestDeckReach:
    """The lateral deck walk (`Q103`).

    ⚠️ **Every rule here fails silently in a frame.** A run that stops early
    reports a narrow deck and a run that leaks reports a wide one, and both
    render as a perfectly ordinary flyover.
    """

    # A station at the origin, walking along +x, so the normal is +x.
    POINT: ClassVar[np.ndarray] = np.array([0.0, 0.0])
    NORMAL: ClassVar[np.ndarray] = np.array([1.0, 0.0])

    def test_the_run_stops_at_the_deck_edge(self) -> None:
        deck = _FlatDeck([(-3.0, 4.0, 10.0)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) == pytest.approx(4.0, abs=DECK_ACROSS_M)
        assert _reach(deck, self.POINT, self.NORMAL, -1.0) == pytest.approx(3.0, abs=DECK_ACROSS_M)

    def test_a_centreline_off_the_deck_measures_nothing(self) -> None:
        """🔴 Refused, never scored as a zero-width deck. That station is the
        defect being sized, so folding it in would measure it away."""
        deck = _FlatDeck([(2.0, 6.0, 10.0)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) is None

    def test_a_slab_at_another_height_is_not_this_deck(self) -> None:
        """The interchange case: a deck overhead must not extend this one."""
        deck = _FlatDeck([(-3.0, 2.0, 10.0), (2.0, 9.0, 10.0 + 5.0)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) == pytest.approx(2.0, abs=DECK_ACROSS_M)

    def test_camber_inside_the_tolerance_stays_one_deck(self) -> None:
        deck = _FlatDeck([(-3.0, 2.0, 10.0), (2.0, 6.0, 10.0 + DECK_TOLERANCE_M * 0.5)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) == pytest.approx(6.0, abs=DECK_ACROSS_M)

    def test_a_hole_narrower_than_the_bridge_is_closed(self) -> None:
        """🔴 Without this the walk is a hole detector, not a deck measurement —
        `Q19`'s estate is not watertight. Measured: unbridged, this walk read
        p50 -3.65 m against `tools/deck_margin.py`."""
        gap = DECK_BRIDGE_M * 0.5
        deck = _FlatDeck([(-3.0, 2.0, 10.0), (2.0 + gap, 7.0, 10.0)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) == pytest.approx(7.0, abs=DECK_ACROSS_M)

    def test_a_void_wider_than_the_bridge_is_not_closed(self) -> None:
        """The other half of the same rule, and the one that keeps two decks two
        decks. Without it the bridge would span a real void and report a single
        carriageway across an interchange."""
        gap = DECK_BRIDGE_M * 2.0
        deck = _FlatDeck([(-3.0, 2.0, 10.0), (2.0 + gap, 7.0, 10.0)])
        assert _reach(deck, self.POINT, self.NORMAL, +1.0) == pytest.approx(2.0, abs=DECK_ACROSS_M)


class TestSharedDeck:
    """`Q306`: one slab under two opposed one-way roads is each road's to the middle."""

    # Edge 1 runs -z down x = 0, so its right normal is +x. Edge 2 stands 8 m right.
    LINE: ClassVar[list] = [(0.0, 10.0, 0.0), (0.0, 10.0, -40.0)]

    def _walk(self, other: list, *, deck=None, direction: str = FORWARD):
        mine = replace(_road_edge(1), polyline=self.LINE)
        theirs = replace(_road_edge(2), polyline=other, direction=direction)
        report = CarriagewayReport()
        plan = np.array([[0.0, 0.0], [0.0, -40.0]])
        (point, normal), *_ = _stations(plan, 20.0)
        assert normal == pytest.approx([1.0, 0.0])
        spans: list[float] = []
        offsets: list[float] = []
        rims: list[tuple[float, float, float]] = []
        _walk_the_deck(
            report,
            (deck or _FlatDeck([(-5.0, 13.0, 10.0)]), 0.5, 0.0),
            _DeckFlows.build([mine, theirs], _bounds()),
            1,
            point,
            normal,
            plan,
            np.array([0.0, 40.0]),
            np.array([10.0, 10.0]),
            spans,
            offsets,
            rims,
        )
        return report, rims[0][1:], offsets[0]

    def test_an_opposed_road_on_the_slab_halves_the_reach_toward_it(self) -> None:
        report, (left, right), offset = self._walk([(8.0, 10.0, -40.0), (8.0, 10.0, 0.0)])
        assert (left, right) == pytest.approx((5.0, 4.0), abs=DECK_ACROSS_M)
        assert offset == pytest.approx(-0.5, abs=DECK_ACROSS_M)
        assert report.deck_stations_shared == 1

    @pytest.mark.parametrize(
        "other",
        [
            # The same way, on another level, and 50 degrees across.
            [(8.0, 10.0, 0.0), (8.0, 10.0, -40.0)],
            [(8.0, 16.0, -40.0), (8.0, 16.0, 0.0)],
            [(2.0, 10.0, -25.0), (14.0, 10.0, -15.0)],
        ],
    )
    def test_any_other_road_leaves_the_slab_whole(self, other: list) -> None:
        report, (left, right), _ = self._walk(other)
        assert (left, right) == pytest.approx((5.0, 12.0), abs=DECK_ACROSS_M)
        assert report.deck_stations_shared == 0

    def test_a_share_under_one_lane_leaves_the_slab_whole(self) -> None:
        """`e208`'s tail: 0.1 m of deck on one side, 2.74 m to the middle on the other."""
        deck = _FlatDeck([(-0.5, 13.0, 10.0)])
        report, (left, right), _ = self._walk([(4.0, 10.0, -40.0), (4.0, 10.0, 0.0)], deck=deck)
        assert (left, right) == pytest.approx((0.5, 12.0), abs=DECK_ACROSS_M)
        assert (report.deck_stations_shared, report.deck_stations_unshared) == (0, 1)

    def test_a_two_way_road_is_no_opposed_half(self) -> None:
        report, _, _ = self._walk([(8.0, 10.0, -40.0), (8.0, 10.0, 0.0)], direction=BOTH)
        assert report.deck_stations_shared == 0

    def test_a_void_between_them_makes_two_decks(self) -> None:
        deck = _FlatDeck([(-5.0, 3.0, 10.0), (6.0, 13.0, 10.0)])
        report, (left, right), _ = self._walk([(8.0, 10.0, -40.0), (8.0, 10.0, 0.0)], deck=deck)
        assert (left, right) == pytest.approx((5.0, 3.0), abs=DECK_ACROSS_M)
        assert report.deck_stations_shared == 0


class TestDeckReachSaturation:
    """A deck wider than the walk is a LOWER BOUND, and it says so.

    ⚠️ Reported rather than refused: about a tenth of directions reach the cap
    on this region's widest interchanges, so refusing them would throw away the
    decks the walk exists to find. But a clamp that never says it clamped is a
    measurement reporting a constant, which is `Q58`'s trap.
    """

    def test_a_deck_wider_than_the_walk_is_flagged(self) -> None:
        deck = _FlatDeck([(-100.0, 100.0, 10.0)])
        reach, capped = _deck_reach(
            deck, 0.5, np.array([0.0, 0.0]), np.array([1.0, 0.0]), +1.0, 10.0
        )
        assert capped is True
        assert reach == pytest.approx(DECK_MAX_LATERAL_M, abs=DECK_ACROSS_M)

    def test_a_deck_inside_the_walk_is_not_flagged(self) -> None:
        deck = _FlatDeck([(-3.0, 4.0, 10.0)])
        _, capped = _deck_reach(deck, 0.5, np.array([0.0, 0.0]), np.array([1.0, 0.0]), +1.0, 10.0)
        assert capped is False


class TestTheDeckOffsetSign:
    """🔴 The one thing here that renders perfectly when it is backwards.

    `_stations` emits the **right** normal and `surface.mitres` the **left**
    one, and `CLAUDE.md` says the two are opposite on purpose. So the offset
    this stage records is right-of-travel, and whatever finally draws with it
    owes a *named* negation — pinned here rather than described in a comment,
    which is what `Q78` says a sign needs.
    """

    def test_positive_means_the_deck_lies_right_of_the_centreline(self) -> None:
        # Travel along +x in plan, so `_stations`' normal is (-0, 1) — +z, the
        # right hand. A deck hanging further to +z must read positive.
        (_, normal), *_ = _stations(np.array([[0.0, 0.0], [20.0, 0.0]]), 4.0)
        assert normal == pytest.approx([0.0, 1.0])

        deck = _FlatDeck([(-2.0, 8.0, 10.0)])
        # `_FlatDeck` keys on the first coordinate, so walk it in that frame:
        # +1.0 reaches 8 m and -1.0 reaches 2 m, a deck centred 3 m to the right.
        right = _reach(deck, np.array([0.0, 0.0]), np.array([1.0, 0.0]), +1.0)
        left = _reach(deck, np.array([0.0, 0.0]), np.array([1.0, 0.0]), -1.0)
        assert right is not None and left is not None
        assert 0.5 * (right - left) == pytest.approx(3.0, abs=DECK_ACROSS_M)


class TestAlongAt:
    def test_a_station_between_vertices_is_projected_not_snapped(self) -> None:
        """⚠️ Snapping would quantise every deck height to the source's own
        drawing density — coarsest on a long straight, which is exactly where a
        ramp's height changes fastest."""
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])
        along = np.array([0.0, 100.0])
        assert _along_at(plan, along, np.array([37.0, 0.0])) == pytest.approx(37.0)

    def test_it_walks_the_second_segment_too(self) -> None:
        plan = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]])
        along = np.array([0.0, 10.0, 20.0])
        assert _along_at(plan, along, np.array([10.0, 4.0])) == pytest.approx(14.0)


def _road_edge(edge_id: int, *, lanes: int = 2):
    """A minimal `roads.Edge` for the reassignment tests."""
    from pipeline.roads import Edge

    return Edge(
        id=edge_id,
        source_id=edge_id,
        from_node=0,
        to_node=1,
        polyline=[(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)],
        on_structure=[False, False],
        structure_bounded=[False, False],
        direction=FORWARD,
        lanes=lanes,
        width_m=6.4,
        speed_limit_kph=50,
        bus_lane=False,
        tram_tracks=False,
        elevation_level=1,
        road_name={"en": "TEST", "zh": ""},
    )


def _deck_report(edge_id: int, span_m: float, ceiling: int | None) -> CarriagewayReport:
    """A report carrying one measured deck, with all FOUR of its fields.

    ⚠️ **Four since `Q114`**, and the count matters: `_survey_edge` gates the
    rims and the lane ceiling on the same condition as the two aggregates, and
    `_reassign` *indexes* rather than defaulting, so a fixture that publishes
    three of them is describing a state the pipeline cannot produce.
    """
    found = CarriagewayReport()
    found.deck_span_m[edge_id] = span_m
    found.deck_offset_m[edge_id] = 0.0
    found.deck_rim_m[edge_id] = [(span_m / 2.0, span_m / 2.0), (span_m / 2.0, span_m / 2.0)]
    if ceiling is not None:
        found.deck_lane_ceiling[edge_id] = ceiling
    return found


class TestTheSplitFollowsTheCountThatStands:
    """`Q126`: `lanes_forward` is a row's split of the count that is published.

    A row is a lower bound on the count, so its split describes the road only
    where its count is the one that stands — whichever rule published it.
    """

    @staticmethod
    def _two_way(edge_id: int, lanes: int):
        from dataclasses import replace

        return replace(_road_edge(edge_id, lanes=lanes), direction=BOTH, elevation_level=0)

    def test_a_row_reaching_the_authored_count_splits_it(self) -> None:
        from pipeline.roads import _reassign

        found = CarriagewayReport()
        found.lane_rows[7] = LaneRow(painted=2, lanes=2, forward=1)
        assert _reassign(self._two_way(7, lanes=2), found).lanes_forward == 1

    def test_a_row_short_of_the_count_splits_nothing(self) -> None:
        """A row of two forward over a measured four says nothing about which
        of the four is the odd one."""
        from pipeline.roads import _reassign

        found = CarriagewayReport()
        found.lane_rows[7] = LaneRow(painted=2, lanes=3, forward=2)
        assert _reassign(self._two_way(7, lanes=4), found).lanes_forward is None

    def test_the_split_is_read_against_the_count_the_row_itself_published(self) -> None:
        from pipeline.roads import _reassign

        found = CarriagewayReport()
        found.assigned_m[7] = 9.343
        found.basis[7] = "two_way_span"
        found.publishers[7] = "ib1000"
        found.lanes[7] = 3
        found.lanes_basis[7] = "arrows"
        found.lane_rows[7] = LaneRow(painted=2, lanes=3, forward=2)
        out = _reassign(self._two_way(7, lanes=2), found)
        assert (out.lanes, out.lanes_source, out.lanes_forward) == (3, "arrows", 2)

    def test_a_row_with_no_split_publishes_none(self) -> None:
        from pipeline.roads import _reassign

        found = CarriagewayReport()
        found.lane_rows[7] = LaneRow(painted=2, lanes=2, forward=None)
        assert _reassign(self._two_way(7, lanes=2), found).lanes_forward is None


class TestThePublishedOffsetIsTheNegationOfTheSurvey:
    """🔴 The one place the two station normals in this repo have to be paid.

    `carriageway._stations` emits the **right** normal; `surface.mitres` emits
    the **left** one, and `CLAUDE.md` says they are opposite on purpose. So the
    survey measures the deck offset in one frame and `roads.Edge.offset_m`
    publishes it in the other, with `_reassign` negating once by name.

    ⚠️ **Asserted rather than commented, because a sign renders perfectly when
    it is backwards** — a ribbon shifted the wrong way is a ribbon, just further
    off its deck. This is `Q78`'s rule: a negation gets a test, not a paragraph.
    """

    def test_reassign_flips_the_sign_the_survey_measured(self) -> None:
        from pipeline.roads import _reassign

        found = _deck_report(7, 8.0, ceiling=2)
        found.deck_offset_m[7] = 1.25  # right of travel, the survey's frame
        # ⚠️ **All four or none.** `_survey_edge` gates the rims and the lane
        # ceiling on the same condition as the two aggregates, and `_reassign`
        # *indexes* rather than defaulting — a report carrying a deck width but
        # no rims is a state the pipeline cannot produce, and it should raise
        # rather than publish an edge whose deck fields disagree about whether a
        # deck was found.
        found.deck_rim_m[7] = [(5.25, 2.75), (5.25, 2.75)]

        out = _reassign(_road_edge(7), found)

        assert out.offset_m == -1.25, "published offset must be mitres' left-of-travel frame"
        assert out.offset_source == "deck"
        assert out.width_m == 8.0
        assert out.width_source == "deck"

    def test_an_edge_the_deck_never_answered_keeps_a_zero_offset(self) -> None:
        """`none` rather than a deck offset of 0.0 — the two are different
        claims, and every level-0 edge makes the first."""
        from pipeline.roads import _reassign

        out = _reassign(_road_edge(9), CarriagewayReport())
        assert out.offset_m == 0.0
        assert out.offset_source == "none"


class TestTheDeckIsACeilingOnLanesAndNeverASource:
    """`Q114`: what an off-grade deck is allowed to say about a lane count.

    🔴 **It may only ever REFUSE one.** No turn arrows are painted on a bridge
    deck in this region and the line publishers' 2D rays find the street
    underneath, so off-grade there is no lane-count evidence at all — `lanes` is
    `lanes_for(speed_limit)`. What licenses the cut is not a measurement of the
    lanes but the fact that paint cannot be wider than the structure it is
    painted on, which is the licence `Q107` already took for the ribbon.

    ⚠️ **So every test here is about the ASYMMETRY.** A rule that also raised a
    count would be assigning lanes from a deck span, which `Q113` refused and
    which would give `lanes` a provenance `width_source: deck` does not have.
    """

    def test_a_count_the_deck_cannot_hold_is_cut_to_it(self) -> None:
        from pipeline.roads import _reassign

        out = _reassign(_road_edge(7, lanes=3), _deck_report(7, 5.8, ceiling=1))

        assert out.lanes == 1
        assert out.lanes_source == "deck_capped"
        assert out.width_source == "deck"

    def test_a_count_the_deck_CAN_hold_is_left_exactly_as_authored(self) -> None:
        """🔴 **The one-sidedness, and it is 8 of this region's 36 deck edges.**

        `e726` HUNG HING ROAD FLYOVER is authored two lanes over a 12.17 m deck
        that brackets to three or four. Raising it would be the deck assigning a
        count, which is the thing this rule is not.
        """
        from pipeline.roads import _reassign

        out = _reassign(_road_edge(7, lanes=2), _deck_report(7, 12.17, ceiling=4))

        assert out.lanes == 2
        assert out.lanes_source == "authored", "the deck may not raise a count"

    def test_a_count_equal_to_the_ceiling_is_not_relabelled(self) -> None:
        """The boundary case, because `>` and `>=` are one character apart.

        Relabelling it would publish `deck_capped` on an edge nothing was cut
        on, and the counter behind it would then describe a population the code
        did not act on.
        """
        from pipeline.roads import _reassign

        out = _reassign(_road_edge(7, lanes=2), _deck_report(7, 7.3, ceiling=2))

        assert out.lanes == 2
        assert out.lanes_source == "authored"

    def test_the_ceiling_composes_with_a_count_a_RAY_published(self) -> None:
        """🔴 It caps what STANDS, not what was authored.

        An edge may carry a ray-licensed count from the publishers' pass before
        the deck pass overwrites its width. Capping `edge.lanes` instead would
        let the two rules disagree about which ran last, and publish a measured
        count over a deck that cannot hold it.

        ⚠️ **The authored count is deliberately UNDER the ceiling here**, so the
        two readings pull opposite ways: capping `edge.lanes` would leave the
        ray's three lanes standing over a deck that holds two. An authored count
        above the ceiling passes both rules and tests neither — which is what the
        first draft of this test did, and a mutation walked straight through it.
        """
        from pipeline.roads import _reassign

        # ⚠️ **A ray licence is a width AND a count**: `_reassign` only reads
        # `found.lanes` inside the `assigned_m` branch, so a fixture setting the
        # count alone exercises nothing. `Q103` measured 5 of 45 off-grade edges
        # licensed by a publisher, which is how an edge reaches the deck branch
        # already carrying one.
        found = _deck_report(7, 7.3, ceiling=2)
        found.assigned_m[7] = 11.0
        found.basis[7] = "one_way_uncrossed"
        found.publishers[7] = "ib1000"
        found.lanes[7] = 3
        found.lanes_basis[7] = "measured"

        out = _reassign(_road_edge(7, lanes=1), found)

        assert out.lanes == 2, "the ray's count was capped, not the authored one"
        assert out.lanes_source == "deck_capped"

    def test_a_deck_under_one_through_lane_licenses_NO_ceiling(self) -> None:
        """A deck narrower than TPDM's own through lane brackets to ZERO.

        A ceiling of zero would cut an edge to no lanes at all, which
        `surface.MarkingCode` refuses outright and `road_markings.gdshader`
        divides by. 🔴 **Refused, not clamped to one.** The first build clamped,
        and that was silent: a sliver deck would have capped a real road to a
        single lane wearing `deck_capped`, indistinguishable in the output from
        a genuine one-lane bracket — and `Q113`'s own defect was a 0.100 m
        sliver reaching the ribbon. `None` is `_license`'s and `_lanes`' shape,
        and the deck path never passes through `_license`, so this is the only
        place the refusal can be made.
        """
        assert _lane_bracket(2.9, _bounds(), two_way=False) == (0, 0)
        assert _deck_lane_ceiling(2.9, _bounds(), two_way=False) is None

    def test_an_edge_whose_deck_licenses_no_ceiling_keeps_its_count(self) -> None:
        """The refusal reaches `_reassign` — the deck fields are not all-or-none.

        Every other deck field is published together or not at all; this one is
        absent on its own, so `_reassign` reads it with `get` and a missing
        ceiling caps nothing rather than raising.
        """
        from pipeline.roads import _reassign

        found = _deck_report(7, 2.9, ceiling=None)
        out = _reassign(_road_edge(7, lanes=3), found)

        assert out.lanes == 3
        assert out.lanes_source == "authored"
        assert out.width_source == "deck", "the width is still the deck's"

    def test_the_ceiling_is_the_TOP_of_the_bracket(self) -> None:
        """An ambiguous deck refuses only what even its widest reading cannot hold.

        `(1, 2)` caps at two, not at one: the deck is a ceiling on the count and
        not a reading of it, so the ambiguity has to fall on the permissive side
        or the refusal starts assigning.
        """
        assert _lane_bracket(6.4, _bounds(), two_way=False) == (1, 2)
        assert _deck_lane_ceiling(6.4, _bounds(), two_way=False) == 2


class TestTheSingleLaneCounterIsRead:
    """`Q114`: `lanes_single` replaced a counter that nothing read.

    ⚠️ **The point is not the arithmetic, it is that the number has a
    consumer.** `lanes_floored` was defined on the report and read by nothing —
    the class of defect this repo's own rules say to go looking for — and what
    makes this one different is the log line in `roads.py`. The value is
    asserted here; that it is printed is asserted by the region build.
    """

    def test_it_counts_the_edges_published_as_one_lane(self) -> None:
        report = CarriagewayReport()
        report.lanes.update({1: 1, 2: 2, 3: 1, 4: 3})
        assert report.lanes_single == 2

    def test_it_reads_the_PUBLISHED_count_and_not_the_bracket(self) -> None:
        """A bracket of one that published nothing is not a single-lane edge.

        An ambiguous `(1, 2)` never reaches `lanes`, and counting brackets
        instead would report a population `RoadGraph.lane_offset`'s floor does
        not stand over.
        """
        report = CarriagewayReport()
        report.lanes_bracket.update({1: (1, 2), 2: (1, 1)})
        report.lanes[2] = 1
        assert report.lanes_single == 1


class TestTheDeckTolerancesAreBoundToTheirGrader:
    """🔴 `DECK_TOLERANCE_M`'s own comment says it is REQUIRED to agree with
    `tools/deck_margin.py`'s attribution, and nothing enforced it.

    `test_fence.py`'s precedent: `fence.unit_width_m` is bound to
    `make_barrier.UNIT_WIDTH_M` by a test, because two files holding one number
    drift silently. Here the cost of drift is worse than a drawing error — the
    two are separate implementations of one measurement, so a tolerance that
    stops matching makes every divergence between them unreadable: is it the
    reading, or is it the bar?

    ⚠️ The three walk constants need no test — `deck_margin.py` *imports* them,
    which is stronger. This one cannot be imported: it is an argparse default in
    a third tool.
    """

    def test_the_attribution_matches_deck_errors_default(self) -> None:
        import deck_error

        parser = deck_error.bundle_arguments()
        default = parser.get_default("attribute_within_m")
        assert default == DECK_TOLERANCE_M, (
            f"deck_error --attribute-within-m defaults to {default} and the deck walk "
            f"uses {DECK_TOLERANCE_M}; they grade the same question and must agree"
        )


class TestThePublishersAreKeptOffGrade:
    """🔴 `hong_kong.yaml` says level 1 reads its width from the deck and never
    from the publishers; this is what makes that true of the code.

    ⚠️ **A latent hole, not a defect that shipped.** `roads._reassign` applies
    the deck after the publishers, so a publisher's off-grade width was
    overridden wherever the deck measured that edge — all five of them, in this
    region. What nothing kept empty is the intersection: an off-grade edge a
    publisher licenses and the deck cannot measure. Pinned here because that
    intersection being empty is data, and data moves.
    """

    def test_no_off_grade_edge_is_licensed_by_a_publisher(self) -> None:
        import json
        from pathlib import Path

        out = Path(__file__).resolve().parents[1] / "out" / "wan_chai" / "roadgraph.json"
        if not out.exists():
            pytest.skip("region not built")
        graph = json.loads(out.read_text())
        leaked = [
            edge["id"]
            for edge in graph["edges"]
            if edge["elevation_level"] != 0 and edge["width_source"] not in ("authored", "deck")
        ]
        assert leaked == [], (
            f"edges {leaked} are off-grade and carry a line-publisher width; their 2D lines "
            "find the street under the deck"
        )


class TestTheDeckRimsDecomposeTheAggregates:
    """🔴 `width_m` and `offset_m` are the median sum and difference of these.

    `Q107`. The rims are the un-collapsed reading `Q103` published a median of,
    so the relationship between them is the only thing that says they are the
    same measurement — and every way it can break is silent. Rims mirrored
    against the aggregates draw a carriageway on the wrong side of its own deck
    and render as a city.
    """

    def test_the_rims_reconstruct_the_span_and_the_offset(self) -> None:
        """The span is their sum and the survey's offset is their difference.

        🔴 **Stated in `_stations`' own RIGHT-of-travel frame**, which is the
        frame `_walk_the_deck` appends `offsets` in — so this pins the pair
        against the two aggregates *before* `roads._reassign` negates one of
        them, and a negation wrongly added inside `_rims_at_vertices` fails here.
        """
        left, right = 5.25, 2.75
        rims = _rims_at_vertices([(0.0, left, right), (10.0, left, right)], np.array([0.0, 10.0]))
        assert rims == [(left, right), (left, right)]
        for at_left, at_right in rims:
            assert at_left + at_right == pytest.approx(left + right)
            assert 0.5 * (at_right - at_left) == pytest.approx(0.5 * (right - left))

    def test_the_pair_is_not_symmetric_so_a_swap_is_visible(self) -> None:
        """The control. Equal reaches would let a mirrored pair pass everything."""
        rims = _rims_at_vertices([(0.0, 5.25, 2.75)], np.array([0.0]))
        assert rims[0][0] != pytest.approx(rims[0][1])

    def test_it_interpolates_between_stations_rather_than_stepping(self) -> None:
        """A vertex between two stations takes the line, not the nearer station.

        Nearest-station would put a visible notch in the ribbon at every vertex
        that fell between two walked stations, and the polyline's vertices are
        wherever the publisher put them — as close as 0.45 m apart.
        """
        rims = _rims_at_vertices([(0.0, 4.0, 2.0), (10.0, 6.0, 4.0)], np.array([0.0, 2.5, 10.0]))
        assert rims[1] == (pytest.approx(4.5), pytest.approx(2.5))

    def test_stations_out_of_order_are_sorted_rather_than_folded(self) -> None:
        """A polyline that doubles back can walk two stations to one distance.

        `np.interp` requires ascending sample points and returns nonsense
        without complaining otherwise, so the sort is load-bearing rather than
        defensive.
        """
        rims = _rims_at_vertices([(10.0, 6.0, 4.0), (0.0, 4.0, 2.0)], np.array([2.5]))
        assert rims[0] == (pytest.approx(4.5), pytest.approx(2.5))

    def test_no_stations_publishes_no_rims(self) -> None:
        """An edge the walk never landed on must not publish a flat zero deck.

        A zero-width deck reads as a measured absence of structure; there is no
        measurement at all, and `_survey_edge` gates this on the same condition
        as the two aggregates so the three cannot disagree.
        """
        assert _rims_at_vertices([], np.array([0.0, 10.0])) == []
