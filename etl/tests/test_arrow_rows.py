"""Arrow tests: what was laid, read back — stacking, rows abreast and the lane snap.

Split from `test_arrows.py`, which keeps the glyph, the drawing and the decks.
None of these takes that file's `spec` fixture; `edge` is its plain helper.
"""

from __future__ import annotations

import numpy as np
import pytest

from pipeline.arrows import (
    ArrowReport,
    Ribbon,
    _count_overlapping,
    _count_rows,
    _count_stacked,
    _grade_against_the_graph,
    _Laid,
    _lane_of,
    _placed_offset,
    _slot_offset,
)


class TestStackedArrows:
    """`Q94`: drawn arrows that landed on top of one another.

    🔴 **The counter that would have caught what shipped**, and the one this
    stage did not have — `ArrowReport.stacked_pairs` records why. What these
    pin is the two things a wrong bar would quietly change: which pairs count,
    and whether a 0 is reachable.
    """

    @staticmethod
    def _laid(x, z, *, edge=0, lane=0, movements=("ahead",), length_m=4.0):
        return _Laid(np.array([x, z], dtype=float), edge, lane, movements, length_m, x, z)

    def test_two_arrows_sharing_a_slot_but_drawn_apart_stack_and_do_not_overlap(self):
        """`P3-36`: the slot frame and the drawn frame are counted apart.

        STEWART ROAD's left and right arrows still share an invented slot —
        that is the finding about `lanes` and it stays — but they stand 3.3 m
        apart on the road, so nothing overlaps in a frame.
        """
        slot = np.array([0.0, 0.0])
        laid = [
            _Laid(slot, 0, 0, ("left",), 4.0, 0.0, 1.6, False, np.array([1.6, 0.0])),
            _Laid(slot, 0, 0, ("right",), 4.0, 0.0, -1.7, False, np.array([-1.7, 0.0])),
        ]
        report = ArrowReport()
        _count_stacked(laid, report)
        _count_overlapping(laid, report)
        assert (report.stacked_disagreeing, report.overlapping_drawn) == (1, 0)

    def test_a_fallback_landing_on_a_surveyed_neighbour_overlaps(self):
        laid = [
            _Laid(
                np.array([0.0, 0.0]), 0, 0, ("ahead",), 4.0, 0.0, 0.0, False, np.array([1.0, 0.0])
            ),
            _Laid(
                np.array([9.0, 0.0]), 0, 1, ("left",), 4.0, 0.0, 0.0, False, np.array([1.5, 0.5])
            ),
        ]
        report = ArrowReport()
        _count_stacked(laid, report)
        _count_overlapping(laid, report)
        assert (report.stacked_pairs, report.overlapping_drawn) == (0, 1)

    def test_two_instructions_in_one_lane_are_counted_and_named_a_disagreement(self):
        report = ArrowReport()
        _count_stacked(
            [
                self._laid(0.0, 0.0, movements=("ahead", "left")),
                self._laid(0.0, 1.0, movements=("ahead", "right")),
            ],
            report,
        )
        assert (report.stacked_pairs, report.stacked_disagreeing) == (1, 1)

    def test_the_same_instruction_twice_is_a_duplicate_and_not_a_disagreement(self):
        """⚠️ Pooling the two would hide a contradiction inside a duplicate."""
        report = ArrowReport()
        _count_stacked([self._laid(0.0, 0.0), self._laid(0.0, 1.0)], report)
        assert (report.stacked_pairs, report.stacked_disagreeing) == (1, 0)

    def test_arrows_in_adjacent_lanes_do_not_stack(self):
        report = ArrowReport()
        _count_stacked([self._laid(0.0, 0.0, lane=0), self._laid(0.0, 1.0, lane=1)], report)
        assert report.stacked_pairs == 0

    def test_arrows_repeated_along_a_lane_do_not_stack(self):
        """A lane legitimately carries the same arrow every few tens of metres;
        only symbols at one station are on top of each other."""
        report = ArrowReport()
        _count_stacked([self._laid(0.0, 0.0), self._laid(0.0, 14.0)], report)
        assert report.stacked_pairs == 0

    def test_the_bar_is_half_the_shorter_glyph(self):
        """⚠️ Derived rather than authored — two arrows whose centres are closer
        than half the shorter one's length overlap for certain, whatever their
        headings. Pinned so a 6 m glyph is not judged by a 4 m bar."""
        report = ArrowReport()
        _count_stacked(
            [self._laid(0.0, 0.0, length_m=6.0), self._laid(0.0, 1.9, length_m=4.0)], report
        )
        assert report.stacked_pairs == 1
        clear = ArrowReport()
        _count_stacked(
            [self._laid(0.0, 0.0, length_m=6.0), self._laid(0.0, 2.1, length_m=4.0)], clear
        )
        assert clear.stacked_pairs == 0

    def test_a_region_whose_lanes_hold_its_arrows_scores_zero(self):
        """🔴 **Reachable at zero, which is the test of a counter** (`Q72`). A
        graph whose lane counts match the carriageway TD painted puts every
        symbol in its own slot, and this reads 0 — so a 0 here is evidence, not
        a tautology."""
        report = ArrowReport()
        _count_stacked(
            [
                self._laid(0.0, 0.0, lane=0, movements=("left",)),
                self._laid(0.0, 0.5, lane=1, movements=("ahead",)),
                self._laid(0.0, 1.0, lane=2, movements=("right",)),
            ],
            report,
        )
        assert (report.stacked_pairs, report.stacked_disagreeing) == (0, 0)


class TestArrowRows:
    """`Q94`: the lane count the publisher's own arrows state.

    🔴 **The grader for a width-derived lane count, and it must not be able to
    agree by construction.** These pin the two things that would make it
    worthless: that it reads the *published* offset rather than the lane it was
    snapped into, and that its verdict is reachable in both directions.
    """

    @staticmethod
    def _laid(
        along_m, offset_m, *, edge=0, lane=0, movements=("ahead",), length_m=4.0, backward=False
    ):
        """One arrow, with its drawn position deliberately decoupled from its published one."""
        return _Laid(
            np.array([0.0, 0.0], dtype=float),
            edge,
            lane,
            movements,
            length_m,
            along_m,
            offset_m,
            backward,
        )

    @staticmethod
    def _ribbon(lanes, carriageway_m=13.7, one_way=True):
        # ⚠️ **In neither frame on purpose.** `_count_rows` clusters on the
        # published offset and must not be able to read a width at all (`Q94`),
        # so this is `lanes x lane_width_m` for no `lanes` — and it is also not
        # `2 x half_width_m`, which 10.24 was: that is the one value where the
        # surveyed and drawn frames coincide, i.e. the conflation `Q96` exists
        # to break.
        return Ribbon(
            lanes=lanes,
            carriageway_m=carriageway_m,
            one_way=one_way,
            at=np.array([0.0, 1.0]),
            half_width_m=np.array([5.12, 5.12]),
            offset_m=np.zeros(2),
            plan=np.zeros((2, 2)),
            height_m=np.zeros(2),
            trim_start_m=0.0,
            trim_end_m=0.0,
            length_m=100.0,
        )

    def test_a_row_of_three_across_a_carriageway_is_three_lanes(self):
        """`e505` STEWART ROAD's left | left-or-right | right, at one station."""
        report = ArrowReport()
        _count_rows(
            [
                self._laid(10.0, 2.96, movements=("left",)),
                self._laid(10.0, -0.32, movements=("left", "right")),
                self._laid(10.0, -3.59, movements=("right",)),
            ],
            {0: self._ribbon(3)},
            report,
        )
        assert report.implied_lanes == {0: 3}

    def test_arrows_repeated_along_a_lane_are_one_lane(self):
        report = ArrowReport()
        _count_rows(
            [self._laid(0.0, 0.0), self._laid(14.0, 0.0), self._laid(28.0, 0.0)],
            {0: self._ribbon(2)},
            report,
        )
        assert report.implied_lanes == {0: 1}

    def test_the_widest_row_wins_rather_than_the_rows_averaged(self):
        """A carriageway holding three abreast has three lanes there, whatever the rest carries."""
        report = ArrowReport()
        _count_rows(
            [
                self._laid(0.0, 3.0),
                self._laid(0.0, 0.0),
                self._laid(0.0, -3.0),
                self._laid(40.0, 0.0),
            ],
            {0: self._ribbon(3)},
            report,
        )
        assert report.implied_lanes == {0: 3}

    def test_it_reads_the_published_offset_and_not_the_lane_it_was_snapped_into(self):
        """🔴 The anti-tautology pin.

        All three arrows are drawn at the same point in lane 0 — which is
        exactly the defect `Q94` reported — and the row still reads 3. Grouping
        on the placed position or on `lane` would return `ribbon.lanes` to
        itself and report agreement with the count under test.
        """
        report = ArrowReport()
        _count_rows(
            [
                self._laid(10.0, 3.0, lane=0),
                self._laid(10.0, 0.0, lane=0),
                self._laid(10.0, -3.0, lane=0),
            ],
            {0: self._ribbon(2)},
            report,
        )
        assert report.implied_lanes == {0: 3}

    def test_a_graph_whose_lanes_hold_its_arrows_implies_nothing_more(self):
        """Reachable at zero (`Q72`), so a 0 here is evidence rather than construction."""
        report = ArrowReport()
        _count_rows(
            [self._laid(10.0, 3.0), self._laid(10.0, -3.0)],
            {0: self._ribbon(2)},
            report,
        )
        assert (report.implied_lanes, report.edges_implying_more_lanes) == ({0: 2}, 0)

    def test_and_the_same_arrows_against_a_narrower_graph_are_counted(self):
        """The other half of the mutation check: one row, two verdicts, one edit."""
        report = ArrowReport()
        _count_rows(
            [self._laid(10.0, 3.0), self._laid(10.0, -3.0)],
            {0: self._ribbon(1)},
            report,
        )
        assert (report.implied_lanes, report.edges_implying_more_lanes) == ({0: 2}, 1)

    def test_an_edge_the_ribbons_do_not_cover_is_read_but_not_judged(self):
        """`no_lane` refuses before `laid`, so this is defensive rather than reachable today."""
        report = ArrowReport()
        _count_rows([self._laid(10.0, 3.0), self._laid(10.0, -3.0)], {}, report)
        assert (report.implied_lanes, report.edges_implying_more_lanes) == ({0: 2}, 0)
        assert report.implied_lanes_forward == {}, "no ribbon, so read as one-way"

    def test_two_forward_arrows_on_a_two_way_edge_are_three_lanes_two_forward(self):
        """🔴 `Q126`, `carriageway._row_reading`'s rule read a second time —
        WAN CHAI ROAD `e50`'s `right | ahead`, both with the edge."""
        report = ArrowReport()
        _count_rows(
            [self._laid(22.0, 0.23), self._laid(22.0, 3.13)],
            {0: self._ribbon(2, one_way=False)},
            report,
        )
        assert (report.implied_lanes, report.implied_lanes_forward) == ({0: 3}, {0: 2})
        assert report.edges_implying_more_lanes == 1

    def test_the_same_two_arrows_on_a_one_way_edge_are_two_and_no_split(self):
        report = ArrowReport()
        _count_rows([self._laid(22.0, 0.23), self._laid(22.0, 3.13)], {0: self._ribbon(2)}, report)
        assert (report.implied_lanes, report.implied_lanes_forward) == ({0: 2}, {})

    def test_two_backward_arrows_leave_the_forward_flow_one_lane(self):
        report = ArrowReport()
        _count_rows(
            [self._laid(5.0, -3.35, backward=True), self._laid(5.0, -0.1, backward=True)],
            {0: self._ribbon(2, one_way=False)},
            report,
        )
        assert (report.implied_lanes, report.implied_lanes_forward) == ({0: 3}, {0: 1})

    def test_a_run_pointing_both_ways_states_no_split(self):
        report = ArrowReport()
        _count_rows(
            [self._laid(10.0, 0.0), self._laid(10.0, 0.5, backward=True), self._laid(10.0, 3.2)],
            {0: self._ribbon(2, one_way=False)},
            report,
        )
        assert (report.implied_lanes, report.implied_lanes_forward) == ({0: 2}, {})

    def test_widest_is_by_the_count_stated_and_then_by_arrows_painted(self):
        """Two rows stating two lanes: one forward arrow alone (two on a two-way
        edge, split 1) and two lanes of which one is a run pointing both ways
        (two, no split). The row with more arrows painted wins the tie, so the
        edge publishes no split — the rule `carriageway._widest_rows` keys on."""
        report = ArrowReport()
        _count_rows(
            [
                self._laid(10.0, 2.0),
                self._laid(60.0, 0.0),
                self._laid(60.0, 0.5, backward=True),
                self._laid(60.0, 3.2),
            ],
            {0: self._ribbon(2, one_way=False)},
            report,
        )
        assert (report.implied_lanes, report.implied_lanes_forward) == ({0: 2}, {})

    def test_the_split_is_graded_against_the_graph_where_the_count_agrees(self):
        """`lanes_split_disagreement` is reachable in both directions, and it
        is only asked where the two clusterings agree on the count — on any
        other edge the graph's split is not this row's to grade."""
        report = ArrowReport()
        report.implied_lanes = {50: 3, 71: 3, 9: 3}
        report.implied_lanes_forward = {50: 2, 71: 2, 9: 2}
        graph = {
            "edges": [
                {"id": 50, "lanes": 3, "lanes_forward": 2, "lanes_source": "arrows"},
                {"id": 71, "lanes": 3, "lanes_forward": 1, "lanes_source": "arrows"},
                {"id": 9, "lanes": 4, "lanes_forward": 2, "lanes_source": "measured"},
            ]
        }
        _grade_against_the_graph(graph, report)
        assert (report.lanes_split_published, report.lanes_split_disagreement) == (2, 1)


class TestLaneOf:
    """`Q96`: the offset is read against the carriageway the publishers measured.

    🔴 **The denominator is the whole of this defect.** `roadgraph.json`'s
    `width_m` was `lanes x lane_width_m` until `Q95` measured it, and this stage
    went on rebuilding that identity for itself — so these pin the denominator
    against the mutation, rather than reading a number back.
    """

    def test_the_denominator_is_the_measured_carriageway_and_not_lanes_x_lane_width(self):
        """`e381` GLOUCESTER ROAD: 15.35 m measured, read as 9.6 m for a release.

        An arrow 2 m off the centreline of a three-lane carriageway is in the
        **middle** lane. Against `lanes x lane_width_m` the fraction inflates
        from 0.26 to 0.42 and it draws in the outer lane instead — which is the
        centre lane going under-populated on every arterial in the region.
        """
        assert _lane_of(2.0, 15.35, 3) == (1, False)
        # 🔴 The mutation, pinned rather than described: this is what shipped.
        assert _lane_of(2.0, 3 * 3.2, 3) == (0, False)

    def test_a_two_lane_edge_is_insensitive_to_the_carriageway_width(self):
        """⚠️ **A finding pinned as behaviour, not an accident** (`Q96`).

        `int(0.5 * 2 * (1 - fraction))` is `int(1 - fraction)`, which is a test
        of `sign(offset_m)` and nothing else. The graph calls **670 of 737**
        level-0 edges two-lane, so the measured width cannot reach 91% of the
        network however right it is. Anything that changes this arithmetic has
        to face that here rather than discover it in a frame.
        """
        for carriageway_m in (2 * 3.2, 16.11):
            assert _lane_of(2.0, carriageway_m, 2) == (0, False)
            assert _lane_of(-2.0, carriageway_m, 2) == (1, False)

    def test_an_offset_past_the_surveyed_carriageway_is_clamped_and_says_so(self):
        """`e309`: 6.52 m measured, three lanes authored — TPDM brackets it at two.

        The clamp is not the finding; the *silence* was. Two published
        quantities disagree here, and returning it lets `outside_carriageway`
        name the edge instead of the lane arriving from the bar unremarked.
        """
        assert _lane_of(5.0, 6.52, 3) == (0, True)
        assert _lane_of(1.0, 6.52, 3) == (1, False)

    def test_a_slot_is_drawn_about_the_ribbons_middle_not_the_centreline(self):
        """`e657` EXPO DRIVE EAST: a 12.3 m ribbon drawn 1.5 m to the nearside.

        🔴 **The shader cuts the ribbon it is handed, so a slot centred on the
        centreline is off the painted lane by the whole offset** (`Q106`). Here
        the ribbon is `[-4.0, +8.0]`, three 4 m lanes centred on +6, +2 and -2.
        Mutation-check it by dropping `offset_at` from `_slot_offset`: every
        slot moves 2 m and the middle one lands on a lane line.
        """
        drawn = Ribbon(
            lanes=3,
            carriageway_m=6.4,
            one_way=True,
            at=np.array([0.0, 1.0]),
            half_width_m=np.array([6.0, 6.0]),
            offset_m=np.array([2.0, 2.0]),
            plan=np.zeros((2, 2)),
            height_m=np.zeros(2),
            trim_start_m=0.0,
            trim_end_m=0.0,
            length_m=100.0,
        )
        slots = [_slot_offset(drawn, 0.5, lane) for lane in range(3)]
        assert slots == pytest.approx([6.0, 2.0, -2.0])

    @staticmethod
    def _share(half_width_m, offset_m, lanes=2, carriageway_m=7.0):
        return Ribbon(
            lanes=lanes,
            carriageway_m=carriageway_m,
            one_way=True,
            at=np.array([0.0, 1.0]),
            half_width_m=np.array([half_width_m, half_width_m]),
            offset_m=np.array([offset_m, offset_m]),
            plan=np.zeros((2, 2)),
            height_m=np.zeros(2),
            trim_start_m=0.0,
            trim_end_m=0.0,
            length_m=100.0,
        )

    def test_an_arrow_inside_the_drawn_ribbon_stands_where_td_surveyed_it(self):
        """FLEMING ROAD's row of three, 3.3 m apart, across two converging hosts (`P3-36`).

        🔴 **The white lines are TD's survey since `Q132`, so the slot centre is
        the position that reads as a fault**: `e531`'s two arrows were drawn
        0.82 and 0.08 m off and would have stood 2.58 m apart. Mutation-check
        it by returning `_slot_offset` unconditionally from `_placed_offset`.
        """
        host = self._share(half_width_m=2.58, offset_m=0.36, carriageway_m=6.73)
        surveyed = (2.47, -0.85)
        placed = [
            _placed_offset(host, 0.5, offset_m, _lane_of(offset_m, 6.73, 2)[0], on_drawn_road=False)
            for offset_m in surveyed
        ]
        assert placed == [(2.47, False), (-0.85, False)]
        assert placed[0][0] - placed[1][0] == pytest.approx(3.32)

    def test_an_arrow_over_no_drawn_road_keeps_its_slot(self):
        """A 4.18 m share of a 7.00 m width, middle 1.05 m nearside, footway beyond.

        ⚠️ **The fallback**: the surveyed -2.06 m is 3.11 m from the share's
        middle against a 2.09 m half and nothing is drawn under it, so standing
        it there paints a footway. Mutation-check it by dropping the branch:
        the offset comes back -2.06.
        """
        host = self._share(half_width_m=2.09, offset_m=1.05)
        lane, _ = _lane_of(-2.06, 7.0, 2)
        assert lane == 1
        offset_m, by_slot = _placed_offset(host, 0.5, -2.06, lane, on_drawn_road=False)
        assert by_slot
        assert offset_m == pytest.approx(1.05 - 0.5 * 2.09)

    def test_an_arrow_on_a_neighbours_share_stands_where_td_surveyed_it(self):
        """🔴 `e446` FLEMING ROAD itself, and the arrow `P3-36` was opened over.

        The same host and the same offset as the case above, but the point has
        `e531`'s tarmac under it: a territory is a share of the carriageway,
        never the carriageway (`Q57`), so the host's rail is not where the road
        ends. Mutation-check it by dropping `on_drawn_road` from the rule — the
        arrow goes back to 0.01 m, astride the lane line.
        """
        host = self._share(half_width_m=2.09, offset_m=1.05)
        assert _placed_offset(host, 0.5, -2.06, 1, on_drawn_road=True) == (-2.06, False)

    def test_an_offset_that_is_not_a_number_takes_the_slot(self):
        host = self._share(half_width_m=3.0, offset_m=0.0)
        offset_m, by_slot = _placed_offset(host, 0.5, float("nan"), 0, on_drawn_road=True)
        assert by_slot and offset_m == pytest.approx(1.5)

    def test_a_width_that_is_not_a_positive_number_never_returns_a_confident_lane(self):
        """🔴 **NaN is the case the arithmetic form of this guard lets through.**

        `nan <= 0.0` is False, and `min(1.0, nan)` returns 1.0 — so a NaN width
        divided through to a *confident* lane 0 with the flag clear, drawing the
        arrow neatly at the nearside kerb with nothing counted. That is the
        silent-agreement class every counter in this stage exists to prevent.
        `not x > 0.0` and `x != x` are the NaN-safe spellings.

        ⚠️ Unreachable from `build_region` — `ribbons()` refuses the edge first,
        so it lands in `no_lane` rather than `outside_carriageway`. Pinned here
        so the function stays honest for a direct caller.
        """
        nan = float("nan")
        for carriageway_m in (0.0, -1.0, nan):
            assert _lane_of(1.0, carriageway_m, 3) == (0, True)
        assert _lane_of(nan, 10.0, 3) == (0, True)

    def test_the_nearside_lane_is_zero_because_u_runs_from_the_nearside_kerb(self):
        """⚠️ The sign convention `surface.mitres` sets, and the one thing here
        that a mirrored city would render perfectly (`Q59`'s class)."""
        assert _lane_of(7.0, 15.35, 3)[0] == 0
        assert _lane_of(-7.0, 15.35, 3)[0] == 2
