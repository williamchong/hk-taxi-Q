"""A tunnel's open approach is cut off its bore and drawn as a street (`Q359`)."""

from __future__ import annotations

import numpy as np
import pytest

from pipeline import approach
from pipeline.config_blocks.roads import Approach
from pipeline.road_model import Edge, _Pending

SPEC = Approach(resample_m=4.0, roof_rise_m=3.0, barrier_room_m=8.0, min_open_m=20.0)

# A road running out along +x from a street at x = 0.
LINE = np.array([[0.0, 0.0], [200.0, 0.0]])


class _Cutting:
    """Ground falling from 5 m at the mouth to -2 m at `foot_m`, where a
    headwall stands it back up to 5 m over `wall_m`."""

    def __init__(self, foot_m: float = 100.0, wall_m: float = 6.0, hole_at: float = -1.0) -> None:
        self.foot_m, self.wall_m, self.hole_at = foot_m, wall_m, hole_at

    def sample(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64)
        floor = 5.0 - 7.0 * np.clip(x / max(self.foot_m, 1e-9), 0.0, 1.0)
        wall = np.clip((x - self.foot_m) / self.wall_m, 0.0, 1.0)
        y = floor + 7.0 * wall
        return np.where(np.abs(x - self.hole_at) < 1.0, np.nan, y)


class _Flat:
    def sample(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        return np.full(len(np.asarray(x)), 5.0)


class _RoofedAtTheMouth:
    """CROSS HARBOUR TUNNEL's: the ramp's foot at the mouth, the roof one
    station in."""

    def sample(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        return np.where(np.asarray(x) < 2.0, -0.9, 4.4)


class TestWhereTheRoofBegins:
    def test_the_reach_is_the_foot_of_the_headwall(self) -> None:
        assert approach.open_reach(LINE, _Cutting(), SPEC) == pytest.approx(100.0)

    def test_a_station_on_the_walls_face_is_not_the_foot(self) -> None:
        """The wall is climbed over two stations, and the first stands 2.3 m
        up it: under the rise on its own, and no part of the floor."""
        assert approach.open_reach(LINE, _Cutting(foot_m=98.0), SPEC) == pytest.approx(96.0)

    def test_ground_with_no_headwall_has_no_reach(self) -> None:
        assert approach.open_reach(LINE, _Flat(), SPEC) is None

    def test_a_hole_in_the_survey_before_the_wall_has_no_reach(self) -> None:
        assert approach.open_reach(LINE, _Cutting(hole_at=40.0), SPEC) is None

    def test_a_hole_at_the_mouth_has_no_reach(self) -> None:
        assert approach.open_reach(LINE, _Cutting(hole_at=0.0), SPEC) is None

    def test_the_lines_own_vertices_do_not_shorten_the_look_back(self) -> None:
        """Vertices 2 m apart up the wall's face: no one step is the rise, and
        it is still read from the floor two stations' length back."""
        line = np.array([[0.0, 0.0], [100.0, 0.0], [102.0, 0.0], [104.0, 0.0], [200.0, 0.0]])
        assert approach.open_reach(line, _Cutting(), SPEC) == pytest.approx(100.0)

    def test_a_roof_at_the_mouth_is_an_approach_of_no_length(self) -> None:
        assert approach.open_reach(LINE, _RoofedAtTheMouth(), SPEC) == 0.0
        assert approach.cut(LINE, _RoofedAtTheMouth(), SPEC) is None


class TestTheCut:
    def test_the_street_ends_the_barriers_room_short_of_the_foot(self) -> None:
        found = approach.cut(LINE, _Cutting(), SPEC)
        assert found is not None
        assert found.street.tolist() == [[0.0, 0.0], [92.0, 0.0]]
        assert found.bore.tolist() == [[92.0, 0.0], [100.0, 0.0], [200.0, 0.0]]
        assert found.open_m == 8.0

    def test_a_vertex_at_the_foot_is_not_doubled(self) -> None:
        line = np.array([[0.0, 0.0], [92.0, 0.0], [100.0, 0.0], [200.0, 0.0]])
        found = approach.cut(line, _Cutting(), SPEC)
        assert found is not None
        assert found.street.tolist() == [[0.0, 0.0], [92.0, 0.0]]
        assert found.bore.tolist() == [[92.0, 0.0], [100.0, 0.0], [200.0, 0.0]]

    def test_an_approach_too_short_is_left_with_its_bore(self) -> None:
        assert approach.cut(LINE, _Cutting(foot_m=24.0), SPEC) is None
        assert approach.cut(LINE, _Cutting(foot_m=28.0), SPEC) is not None


def _pending(index: int, level: int, plan: list[list[float]], nodes: tuple[int, int]) -> _Pending:
    edge = Edge(
        id=index,
        source_id=70 + index,
        run=0,
        foreign=None,
        from_node=nodes[0],
        to_node=nodes[1],
        polyline=[],
        on_structure=[],
        structure_bounded=[],
        direction="forward",
        lanes=2,
        width_m=6.4,
        speed_limit_kph=50,
        bus_lane=False,
        tram_tracks=False,
        elevation_level=level,
        road_name={"en": "A TUNNEL", "zh": None},
        street_class=None,
    )
    return _Pending(edge=edge, plan=np.asarray(plan, dtype=np.float64))


def _cut_off(pending: list[_Pending], streets_end_at: set[float]) -> approach.Opened:
    return approach.cut_off(
        pending,
        _Cutting(),
        SPEC,
        at_grade=lambda point: float(point[0]) in streets_end_at,
        node_for=lambda point: 900,
        foreign_of=lambda point: None if point[0] < 150.0 else "there",
        runs_of={70: 1, 71: 3},
    )


class TestCutOffTheBore:
    def test_the_bore_keeps_its_id_and_the_street_is_appended(self) -> None:
        pending = [
            _pending(0, 0, [[-50.0, 0.0], [0.0, 0.0]], (1, 2)),
            _pending(1, -1, LINE.tolist(), (2, 3)),
        ]
        opened = _cut_off(pending, {-50.0, 0.0})

        bore, street = pending[1].edge, pending[2].edge
        assert opened.streets == [2]
        assert opened.bores == {1: (True, 8.0)}
        assert (bore.id, bore.run, bore.elevation_level) == (1, 0, -1)
        assert (bore.from_node, bore.to_node) == (900, 3)
        assert (street.id, street.elevation_level) == (2, 0)
        assert street.closed and not bore.closed
        assert (street.from_node, street.to_node) == (2, 900)
        assert pending[1].plan[0].tolist() == pending[2].plan[-1].tolist() == [92.0, 0.0]

    def test_the_street_is_a_run_past_the_ones_the_clip_made(self) -> None:
        pending = [_pending(1, -1, LINE.tolist(), (2, 3))]
        pending.insert(0, _pending(0, 0, [[-50.0, 0.0], [0.0, 0.0]], (1, 2)))
        _cut_off(pending, {0.0})
        assert (pending[2].edge.source_id, pending[2].edge.run) == (71, 3)

    def test_a_mouth_at_the_far_end_is_cut_from_that_end(self) -> None:
        pending = [
            _pending(0, 0, [[-50.0, 0.0], [0.0, 0.0]], (1, 2)),
            _pending(1, -1, LINE[::-1].tolist(), (3, 2)),
        ]
        opened = _cut_off(pending, {0.0})

        assert opened.bores == {1: (False, 8.0)}
        assert (pending[1].edge.from_node, pending[1].edge.to_node) == (3, 900)
        assert (pending[2].edge.from_node, pending[2].edge.to_node) == (900, 2)
        assert pending[1].plan.tolist() == [[200.0, 0.0], [100.0, 0.0], [92.0, 0.0]]
        assert pending[2].plan.tolist() == [[92.0, 0.0], [0.0, 0.0]]

    def test_each_part_goes_to_the_region_its_first_vertex_is_in(self) -> None:
        pending = [
            _pending(0, 0, [[-50.0, 0.0], [0.0, 0.0]], (1, 2)),
            _pending(1, -1, LINE[::-1].tolist(), (3, 2)),
        ]
        _cut_off(pending, {0.0})
        assert pending[1].edge.foreign == "there"
        assert pending[2].edge.foreign is None

    def test_a_bore_with_a_street_at_both_ends_is_left_whole(self) -> None:
        pending = [_pending(0, -1, LINE.tolist(), (2, 3))]
        assert _cut_off(pending, {0.0, 200.0}).streets == []
        assert len(pending) == 1

    def test_a_bore_no_street_reaches_is_left_whole(self) -> None:
        pending = [_pending(0, -1, LINE.tolist(), (2, 3))]
        assert _cut_off(pending, set()).streets == []

    def test_a_road_at_grade_is_never_cut(self) -> None:
        pending = [_pending(0, 0, LINE.tolist(), (2, 3)), _pending(1, 1, LINE.tolist(), (2, 3))]
        assert _cut_off(pending, {0.0}).streets == []


BORE = [(92.0, -9.5, 0.0), (100.0, -10.0, 0.0), (200.0, -3.0, 0.0)]


class TestTheBoresOpenStart:
    def test_the_stations_before_the_wall_follow_the_floor(self) -> None:
        out = approach.follow_floor(BORE, _Cutting(), at_start=True, open_m=8.0, lift_m=0.0)
        assert [y for _, y, _ in out] == pytest.approx([-1.44, -2.0, -3.0])
        assert [(x, z) for x, _, z in out] == [(x, z) for x, _, z in BORE]

    def test_a_cut_at_the_end_is_followed_from_the_end(self) -> None:
        out = approach.follow_floor(BORE[::-1], _Cutting(), at_start=False, open_m=8.0, lift_m=0.5)
        assert [y for _, y, _ in out] == pytest.approx([-3.0, -1.5, -0.94])

    def test_a_station_over_a_hole_keeps_its_offset(self) -> None:
        out = approach.follow_floor(
            BORE, _Cutting(hole_at=92.0), at_start=True, open_m=8.0, lift_m=0.0
        )
        assert [y for _, y, _ in out] == pytest.approx([-9.5, -2.0, -3.0])
