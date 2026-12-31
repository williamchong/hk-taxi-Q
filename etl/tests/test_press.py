"""`press`: ground standing above the drawn road is cut along its outline and
lowered under it (`Q350`)."""

from __future__ import annotations

import numpy as np
import pytest

from pipeline import press
from pipeline.config import SurfaceClass
from pipeline.gltf import MeshData

SINK = 0.2
WALL = 0.3


def _road(height: float = 0.0) -> press.Road:
    """A 10 m square of road at one height, x and z in 0..10."""
    corners = [(0, 0), (10, 0), (10, 10), (0, 10)]
    square = np.array(
        [
            [(x, height, z) for x, z in (corners[0], corners[1], corners[2])],
            [(x, height, z) for x, z in (corners[0], corners[2], corners[3])],
        ],
        dtype=np.float64,
    )
    return press.Road.of(square, close_gap_m=0.1)


def _frame(ring: list[tuple[float, float]], hole: list[tuple[float, float]]) -> np.ndarray:
    """Road triangles at height 0 over `ring` less `hole`, both squares."""
    faces = []
    for index in range(4):
        a, b = ring[index], ring[(index + 1) % 4]
        c, d = hole[index], hole[(index + 1) % 4]
        faces += [[a, b, d], [a, d, c]]
    return np.array([[(x, 0.0, z) for x, z in face] for face in faces], dtype=np.float64)


def _ground(
    points: list[tuple[float, float, float]], surface_class: SurfaceClass = SurfaceClass.GROUND
) -> MeshData:
    positions = np.array(points, dtype=np.float64)
    count = len(positions)
    return MeshData(
        name="tile",
        positions=positions,
        normals=np.tile(np.array([0.0, 1.0, 0.0], dtype=np.float32), (count, 1)),
        triangles=np.arange(count).reshape(-1, 3),
        colours=np.full((count, 4), 255, dtype=np.uint8),
        uvs=np.zeros((count, 2), dtype=np.float32),
        uv2=np.tile(np.array([float(surface_class), 0.0], dtype=np.float32), (count, 1)),
    )


def _inside(mesh: MeshData) -> np.ndarray:
    plan = mesh.positions[:, [0, 2]]
    return (plan > 0.01).all(axis=1) & (plan < 9.99).all(axis=1)


class TestGroundStandingProudIsPressed:
    def test_ground_wholly_inside_goes_under_the_road_by_the_sink(self) -> None:
        mesh = _ground([(2, 1.5, 2), (8, 1.5, 2), (5, 1.5, 8)])
        report = press.PressReport()
        pressed = press.press_split(mesh, _road(), SINK, WALL, report)
        assert pressed is not None
        assert pressed.positions[:, 1] == pytest.approx(-SINK)
        assert report.triangles_pressed == 1
        assert report.deepest_m == pytest.approx(1.5 + SINK)
        assert report.wall_m == 0.0

    def test_ground_already_under_the_road_is_left_as_it_was(self) -> None:
        """Not pressed to the sink: it is `buildings`' own, and most of the estate."""
        mesh = _ground([(2, -0.05, 2), (8, -0.05, 2), (5, -0.05, 8)])
        assert press.press_split(mesh, _road(), SINK, WALL) is None

    def test_ground_beside_the_road_is_left(self) -> None:
        mesh = _ground([(12, 1.5, 2), (18, 1.5, 2), (15, 1.5, 8)])
        assert press.press_split(mesh, _road(), SINK, WALL) is None

    def test_structure_is_not_the_grounds_to_press(self) -> None:
        mesh = _ground([(2, 1.5, 2), (8, 1.5, 2), (5, 1.5, 8)], SurfaceClass.STRUCTURE)
        assert press.press_split(mesh, _road(), SINK, WALL) is None
        assert press.press_vertices(mesh, _road(), SINK) is None

    def test_a_triangle_across_the_kerb_is_cut_there(self) -> None:
        """Pressed inside, untouched outside, and a wall on the cut between."""
        mesh = _ground([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)])
        report = press.PressReport()
        pressed = press.press_split(mesh, _road(), SINK, WALL, report)
        assert pressed is not None
        heights = pressed.positions[:, 1]
        assert heights[_inside(pressed)] == pytest.approx(-SINK)
        assert heights[pressed.positions[:, 0] > 10.01] == pytest.approx(1.5)
        # Plan area is kept: nothing is dropped and nothing overlaps.
        plan = pressed.positions[pressed.triangles][:, :, [0, 2]]
        areas = np.abs(press._cross(plan[:, 1] - plan[:, 0], plan[:, 2] - plan[:, 0])) / 2
        assert areas.sum() == pytest.approx(30.0, abs=1e-3)
        # The cut runs x = 10 from z = 2 to z = 5.
        assert report.wall_m == pytest.approx(3.0, abs=1e-3)
        on_cut = np.isclose(pressed.positions[:, 0], 10.0, atol=1e-3)
        assert set(np.round(heights[on_cut], 3)) == {-SINK, 1.5}

    def test_the_wall_faces_the_road(self) -> None:
        mesh = _ground([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)])
        pressed = press.press_split(mesh, _road(), SINK, WALL)
        assert pressed is not None
        corners = pressed.positions[pressed.triangles]
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        upright = np.abs(normal[:, 1]) < 1e-9
        assert upright.sum() == 2
        # The road is at x < 10, so the wall on x = 10 looks down -x.
        assert (normal[upright, 0] < 0).all()

    def test_a_step_the_kerb_hides_gets_no_wall(self) -> None:
        mesh = _ground([(5, 0.05, 2), (15, 0.05, 2), (5, 0.05, 8)])
        report = press.PressReport()
        pressed = press.press_split(mesh, _road(), SINK, WALL, report)
        assert pressed is not None
        assert report.wall_m == 0.0
        assert pressed.positions[_inside(pressed), 1] == pytest.approx(-SINK)

    @pytest.mark.parametrize(
        ("points", "up"),
        [
            ([(5, 1.5, 2), (5, 1.5, 8), (15, 1.5, 2)], True),
            ([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)], False),
        ],
    )
    def test_the_face_keeps_its_winding(self, points: list, up: bool) -> None:
        """Whichever way the cut's own triangles come out wound."""
        pressed = press.press_split(_ground(points), _road(), SINK, WALL)
        assert pressed is not None
        corners = pressed.positions[pressed.triangles]
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        level = np.abs(normal[:, 1]) > 1e-9
        assert ((normal[level, 1] > 0) == up).all()

    def test_a_cut_vertex_takes_its_nearest_corners_object_row(self) -> None:
        """A triangle welded across two objects carries two rows (`verify_tiles`)."""
        mesh = _ground([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)])
        mesh.uv2[1, 1] = 7.0
        pressed = press.press_split(mesh, _road(), SINK, WALL)
        assert pressed is not None
        rows = pressed.uv2[:, 1]
        assert set(rows) == {0.0, 7.0}
        assert (rows[pressed.positions[:, 0] > 10.01] == 7.0).all()
        assert (rows[pressed.positions[:, 0] < 9.99] == 0.0).all()

    def test_a_second_pass_finds_nothing(self) -> None:
        mesh = _ground([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)])
        pressed = press.press_split(mesh, _road(), SINK, WALL)
        assert pressed is not None
        assert press.press_split(pressed, _road(), SINK, WALL) is None

    def test_a_second_pass_finds_nothing_on_skewed_ground(self) -> None:
        """A cut snapped to the grid leaves slivers inside the outline, which a
        second pass must not take for proud ground."""
        rng = np.random.default_rng(350)
        turn = np.array([[0.8, -0.6], [0.6, 0.8]])
        square = np.array([(0, 0), (10, 0), (10, 10), (0, 10)], dtype=np.float64) @ turn.T
        faces = [[square[0], square[1], square[2]], [square[0], square[2], square[3]]]
        road = press.Road.of(
            np.array([[(x, 0.0, z) for x, z in face] for face in faces]), close_gap_m=0.1
        )
        cut = 0
        for _ in range(300):
            mesh = _ground([(x, 1.5, z) for x, z in rng.uniform(-12.0, 16.0, (3, 2))])
            pressed = press.press_split(mesh, road, SINK, WALL)
            if pressed is not None:
                cut += 1
                assert press.press_split(pressed, road, SINK, WALL) is None
        assert cut > 100

    def test_ground_over_a_gap_the_outline_closed_goes_down_with_the_road(self) -> None:
        """Two ribbons a hairline apart: the outline is one, and a corner over
        the gap between them is over no road triangle."""
        strips = [[(0, 0), (4.6, 0), (4.6, 10), (0, 10)], [(5.4, 0), (10, 0), (10, 10), (5.4, 10)]]
        faces = [[q[0], q[1], q[2]] for q in strips] + [[q[0], q[2], q[3]] for q in strips]
        road = press.Road.of(
            np.array([[(x, 0.0, z) for x, z in face] for face in faces]), close_gap_m=0.5
        )
        pressed = press.press_split(
            _ground([(5, 1.5, 2), (8, 1.5, 2), (5, 1.5, 8)]), road, SINK, WALL
        )
        assert pressed is not None
        assert pressed.positions[:, 1].max() == pytest.approx(-SINK)

    def test_an_island_in_the_road_is_walled_all_round(self) -> None:
        """The road's outline has a hole where an island stands: its ground
        keeps its height, and the cut round it is a wall as any other."""
        ring = [(0, 0), (10, 0), (10, 10), (0, 10)]
        hole = [(4, 4), (6, 4), (6, 6), (4, 6)]
        road = press.Road.of(_frame(ring, hole), close_gap_m=0.1)
        report = press.PressReport()
        mesh = _ground([(1, 1.5, 1), (9, 1.5, 1), (5, 1.5, 9)])
        pressed = press.press_split(mesh, road, SINK, WALL, report)
        assert pressed is not None
        assert report.wall_m == pytest.approx(8.0, abs=0.05)


def _cutting() -> press.Road:
    """A ramp at 0 m, 10 m wide, between two roads at 2 m: one outline."""
    strips = [(0, 10, 2.0), (10, 20, 0.0), (20, 30, 2.0)]
    faces = []
    for low, high, height in strips:
        quad = [(low, 0), (high, 0), (high, 30), (low, 30)]
        faces += [
            [(x, height, z) for x, z in (quad[0], quad[1], quad[2])],
            [(x, height, z) for x, z in (quad[0], quad[2], quad[3])],
        ]
    return press.Road.of(np.array(faces, dtype=np.float64), close_gap_m=0.1)


class TestGroundOverAStepInsideTheOutline:
    """`Q360`: the Bypass's exit ramp in `central`, in a cutting between
    higher roads, kept wedges of ground on its lanes."""

    SPAN = ((2, 1.7, 2), (28, 1.7, 2), (2, 1.7, 28))

    def test_ground_resting_on_the_higher_roads_is_left_without_a_cell(self) -> None:
        assert press.press_split(_ground(list(self.SPAN)), _cutting(), SINK, WALL) is None

    def test_cut_finer_it_goes_under_the_ramp_it_spans(self) -> None:
        pressed = press.press_split(_ground(list(self.SPAN)), _cutting(), SINK, WALL, cell_m=2.0)
        assert pressed is not None
        corners = pressed.positions[pressed.triangles]
        centres = corners.mean(axis=1)
        over_ramp = (centres[:, 0] > 10.0) & (centres[:, 0] < 20.0)
        assert over_ramp.any()
        assert corners[over_ramp][:, :, 1].max() == pytest.approx(-SINK)

    def test_a_piece_over_the_step_goes_under_the_lower_road(self) -> None:
        pressed = press.press_split(_ground(list(self.SPAN)), _cutting(), SINK, WALL, cell_m=2.0)
        assert pressed is not None
        plan = pressed.positions[:, 0]
        on_ramp = (plan > 10.01) & (plan < 19.99)
        assert pressed.positions[on_ramp, 1].max() == pytest.approx(-SINK)

    def test_ground_over_one_flat_road_is_cut_no_finer(self) -> None:
        mesh = _ground([(1, 1.5, 1), (9, 1.5, 1), (5, 1.5, 9)])
        coarse = press.press_split(mesh, _road(), SINK, WALL)
        fine = press.press_split(mesh, _road(), SINK, WALL, cell_m=2.0)
        assert coarse is not None and fine is not None
        assert len(fine.positions) == len(coarse.positions)

    def test_a_street_long_piece_on_a_slope_keeps_to_its_road(self) -> None:
        """A slope is no step: the piece lies the sink under the road along it."""
        quad = [(0, 0.0, 0), (40, 2.0, 0), (40, 2.0, 10), (0, 0.0, 10)]
        road = press.Road.of(
            np.array([[quad[0], quad[1], quad[2]], [quad[0], quad[2], quad[3]]], dtype=np.float64),
            close_gap_m=0.1,
        )
        mesh = _ground([(1, 0.3, 1), (39, 2.2, 1), (20, 1.25, 9)])
        pressed = press.press_split(mesh, road, SINK, WALL, cell_m=3.0)
        assert pressed is not None
        under = pressed.positions[:, 0] * 0.05 - pressed.positions[:, 1]
        # The road is asked a little toward the piece's centre, down the slope.
        assert SINK - 0.01 < under.max() < SINK + 0.1


class TestACoarserTierIsPressedByVertex:
    def test_a_proud_vertex_inside_is_lowered_and_no_triangle_is_cut(self) -> None:
        mesh = _ground([(5, 1.5, 2), (15, 1.5, 2), (5, 1.5, 8)])
        report = press.PressReport()
        pressed = press.press_vertices(mesh, _road(), SINK, report)
        assert pressed is not None
        assert len(pressed.triangles) == 1
        assert pressed.positions[:, 1] == pytest.approx([-SINK, 1.5, -SINK])
        assert report.vertices_pressed == 2

    def test_ground_under_the_road_is_left(self) -> None:
        mesh = _ground([(2, -0.05, 2), (8, -0.05, 2), (5, -0.05, 8)])
        assert press.press_vertices(mesh, _road(), SINK) is None


class TestTheRoadsHeight:
    def test_the_lowest_road_over_a_point_and_none_beside_it(self) -> None:
        high = np.array([[(0, 3.0, 0), (10, 3.0, 0), (10, 3.0, 10)]], dtype=np.float64)
        low = np.array([[(0, 1.0, 0), (10, 1.0, 0), (10, 1.0, 10)]], dtype=np.float64)
        road = press.Road.of(np.concatenate([high, low]), close_gap_m=0.1)
        heights = road.height(np.array([(8.0, 2.0), (20.0, 2.0)]))
        assert heights[0] == pytest.approx(1.0)
        assert np.isnan(heights[1])

    def test_a_hairline_between_two_ribbons_is_closed(self) -> None:
        """Left open, the ground is cut and walled along every one of them."""
        west = (
            [(0, 0.0, 0), (4.99, 0.0, 0), (4.99, 0.0, 10)],
            [(0, 0.0, 0), (4.99, 0.0, 10), (0, 0.0, 10)],
        )
        east = (
            [(5.01, 0.0, 0), (10, 0.0, 0), (10, 0.0, 10)],
            [(5.01, 0.0, 0), (10, 0.0, 10), (5.01, 0.0, 10)],
        )
        triangles = np.array([*west, *east], dtype=np.float64)
        assert press.Road.of(triangles, close_gap_m=0.1).outline.area == pytest.approx(
            100.0, abs=1e-3
        )
        assert press.Road.of(triangles, close_gap_m=0.001).outline.area < 99.9
