"""A bore open at both ends carries the lines its mouths end (`Q352`)."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from test_roadmarks import BLOCK, city_with, mark_named

from pipeline import roadmark_bores as bores
from pipeline.drawnsurface import DrawnSurface
from pipeline.roadmark_bands import Marking

RULE = {"reach_m": 12.0, "inside_m": 3.0, "match_m": 1.0}
FLOOR_M = -2.0


def _spec(tmp_path, rule: dict | None = RULE):
    block = copy.deepcopy(BLOCK)
    if rule is not None:
        block["through_bores"] = rule
    return city_with(tmp_path, block).road_marks


def _marking(spec, mark_id: str, *points: tuple[float, float]) -> Marking:
    mark = next(mark for mark in spec.marks if mark.id == mark_id)
    return Marking(code=mark.codes[0], mark=mark, line=np.asarray(points, dtype=np.float64))


def _ribbon(edge: int, level: int, xs: tuple[float, ...], zs: tuple[float, float]) -> dict:
    height = FLOOR_M if level else 0.0
    return {"edge": edge, "level": level, "rails": [[(x, height, z) for x in xs] for z in zs]}


def _underpass(z: float = 0.0, first: int = 0) -> tuple[list[dict], list[dict]]:
    """A ramp, a bore from x = 0 to 40 and a ramp, 6 m wide about `z`."""
    edges = [
        {"id": first, "elevation_level": 0, "from": first, "to": first + 1},
        {"id": first + 1, "elevation_level": -1, "from": first + 1, "to": first + 2},
        {"id": first + 2, "elevation_level": 0, "from": first + 2, "to": first + 3},
    ]
    sides = (z - 3.0, z + 3.0)
    ribbons = [
        _ribbon(first, 0, (-40.0, 0.0), sides),
        _ribbon(first + 1, -1, (0.0, 20.0, 40.0), sides),
        _ribbon(first + 2, 0, (40.0, 80.0), sides),
    ]
    return edges, ribbons


def _lines(spec, markings: list[Marking], *parts: tuple[list[dict], list[dict]]):
    graph = {"edges": [edge for edges, _ in parts for edge in edges]}
    surface = {"ribbons": [ribbon for _, ribbons in parts for ribbon in ribbons]}
    report = bores.BoreLineReport()
    return bores.carried_lines(graph, surface, markings, spec, report), report, graph, surface


def test_a_line_runs_from_one_mouths_end_to_the_others(tmp_path) -> None:
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 1.0), (-0.5, 1.0))
    east = _marking(spec, "double_white_lines", (41.0, 1.4), (70.0, 1.4))
    lines, _, _, _ = _lines(spec, [west, east], _underpass())
    assert [line.mark.id for line in lines] == ["double_white_lines"]
    # From the surveyed end, the offset run evenly across the bore, to the other.
    assert lines[0].line == pytest.approx(
        np.array([(-0.5, 1.0), (0.0, 1.0), (20.0, 1.2), (40.0, 1.4), (41.0, 1.4)])
    )


def test_a_line_ending_inside_the_bore_is_met_where_it_ends(tmp_path) -> None:
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 0.0), (1.0, 0.0))
    east = _marking(spec, "double_white_lines", (41.0, 0.0), (70.0, 0.0))
    lines, _, _, _ = _lines(spec, [west, east], _underpass())
    assert lines[0].line[:2] == pytest.approx(np.array([(1.0, 0.0), (20.0, 0.0)]))


def test_one_mouths_line_holds_its_offset_to_the_far_mouth(tmp_path) -> None:
    """`e378`: its west mouth ends no line."""
    spec = _spec(tmp_path)
    east = _marking(spec, "double_white_lines", (42.0, -1.1), (70.0, -1.1))
    lines, report, graph, surface = _lines(spec, [east], _underpass())
    assert lines[0].line == pytest.approx(
        np.array([(0.0, -1.1), (20.0, -1.1), (40.0, -1.1), (42.0, -1.1)])
    )
    street = DrawnSurface.of(surface, level=0)
    bores.draw_bores(graph, surface, street, [east], spec, report, 0.0)
    assert (report.lines, report.one_ended, report.mouths_with_line) == (1, 1, 1)


@pytest.mark.parametrize(
    "points",
    [
        pytest.param([(-30.0, 1.0), (-13.0, 1.0)], id="ends 13 m short of the mouth"),
        pytest.param([(-0.5, -20.0), (-0.5, 1.0)], id="runs across the bore"),
        pytest.param([(-30.0, 3.5), (-0.5, 3.5)], id="outside the rails"),
        pytest.param([(-0.5, 1.0), (30.0, 1.0)], id="leads into the bore, not away"),
    ],
)
def test_a_line_that_is_not_the_mouths_is_not_carried(tmp_path, points) -> None:
    spec = _spec(tmp_path)
    lines, _, _, _ = _lines(spec, [_marking(spec, "double_white_lines", *points)], _underpass())
    assert lines == []


def test_a_bar_across_the_mouth_is_not_carried(tmp_path) -> None:
    spec = _spec(tmp_path)
    assert mark_named("stop_line")["axis"] == "transverse"
    bar = _marking(spec, "stop_line", (-30.0, 1.0), (-0.5, 1.0))
    assert _lines(spec, [bar], _underpass())[0] == []


def test_of_two_ends_at_one_place_the_divider_is_carried(tmp_path) -> None:
    """LUNG WO ROAD: a lane line and a double white end at one point."""
    spec = _spec(tmp_path)
    lane = _marking(spec, "lane_line", (-30.0, 0.2), (-4.3, 0.2))
    double = _marking(spec, "double_white_lines", (-30.0, 0.25), (-4.3, 0.25))
    east = _marking(spec, "double_white_lines", (41.0, 0.2), (70.0, 0.2))
    for order in ([lane, double, east], [double, lane, east]):
        lines, _, _, _ = _lines(spec, order, _underpass())
        assert [line.mark.id for line in lines] == ["double_white_lines"]
        assert lines[0].ends[0].marking is double


def test_two_lines_a_mouth_are_each_paired_with_their_own(tmp_path) -> None:
    spec = _spec(tmp_path)
    ends = [
        _marking(spec, "double_white_lines", *points)
        for z in (-1.5, 1.5)
        for points in ([(-30.0, z), (-0.5, z)], [(40.5, z), (70.0, z)])
    ]
    lines, _, _, _ = _lines(spec, ends, _underpass())
    assert sorted(float(line.line[1, 1]) for line in lines) == [-1.5, 1.5]
    assert all(line.line[:, 1] == pytest.approx(line.line[0, 1]) for line in lines)


def test_a_line_finds_its_partner_among_two_at_the_far_mouth(tmp_path) -> None:
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 1.5), (-0.5, 1.5))
    east = [_marking(spec, "double_white_lines", (40.5, z), (70.0, z)) for z in (-1.5, 1.5)]
    lines, _, _, _ = _lines(spec, [west, *east], _underpass())
    assert sorted(float(line.line[-1, 1]) for line in lines) == [-1.5, 1.5]
    assert [None in line.ends for line in lines] == [False, True]


def test_two_bores_side_by_side_draw_the_line_between_them_once(tmp_path) -> None:
    """`e358` and `e360`: the divider lies in both ribbons."""
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 2.0), (-0.5, 2.0))
    east = _marking(spec, "double_white_lines", (41.0, 2.0), (70.0, 2.0))
    lines, report, _, _ = _lines(spec, [west, east], _underpass(0.0), _underpass(4.0, first=10))
    assert len(lines) == 1
    assert report.shared == 1
    # The bore it runs nearer the middle of: 2 m off the first's, as off the second's
    # here, so either; its offset is the survey's in both.
    assert lines[0].line[:, 1] == pytest.approx(2.0)


def test_the_line_stands_on_the_bores_floor_and_on_the_ramp_past_its_mouth(tmp_path) -> None:
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 1.0), (-5.0, 1.0))
    east = _marking(spec, "double_white_lines", (45.0, 1.0), (70.0, 1.0))
    _, _, graph, surface = _lines(spec, [west, east], _underpass())
    report = bores.BoreLineReport()
    street = DrawnSurface.of(surface, level=0)
    meshes = bores.draw_bores(graph, surface, street, [west, east], spec, report, 0.0)
    positions = np.concatenate([mesh.positions for mesh in meshes.values()])
    inside = (positions[:, 0] > 0.1) & (positions[:, 0] < 39.9)
    outside = (positions[:, 0] < -0.1) | (positions[:, 0] > 40.1)
    assert inside.any() and outside.any()
    assert positions[inside, 1] == pytest.approx(FLOOR_M + spec.lift_m, abs=1e-5)
    assert positions[outside, 1] == pytest.approx(spec.lift_m, abs=1e-5)
    assert report.pieces_in_bore and report.pieces_at_mouth and not report.pieces_refused
    assert report.drawn_m_by_id == {"double_white_lines": pytest.approx(50.0)}


def test_no_block_and_no_bore_each_draw_nothing(tmp_path) -> None:
    spec = _spec(tmp_path)
    west = _marking(spec, "double_white_lines", (-30.0, 1.0), (-0.5, 1.0))
    edges, ribbons = _underpass()
    # A bore shut at one end is not carried through (`Q21`).
    dead_end = (edges[:2], ribbons[:2])
    assert _lines(spec, [west], dead_end)[0] == []
    off = _spec(tmp_path, None)
    assert off.through_bores is None
    assert _lines(off, [west], _underpass())[0] == []
