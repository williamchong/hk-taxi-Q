"""`footing`: a structure wall whose open foot hangs over the drawn road is
stood on it (`Q358`)."""

from __future__ import annotations

import numpy as np
import pytest

from pipeline import footing, press
from pipeline.config import SurfaceClass
from pipeline.gltf import MeshData
from pipeline.mesh import merge

SINK = 0.2
WALL = 0.3
REACH = 1.5


def _road(height: float = 0.0) -> press.Road:
    """A 10 m square of road at one height, x and z in 0..10."""
    square = np.array(
        [
            [(0, height, 0), (10, height, 0), (10, height, 10)],
            [(0, height, 0), (10, height, 10), (0, height, 10)],
        ],
        dtype=np.float64,
    )
    return press.Road.of(square, close_gap_m=0.1)


def _mesh(
    triangles: list[list[tuple[float, float, float]]],
    surface_class: SurfaceClass = SurfaceClass.STRUCTURE,
) -> MeshData:
    positions = np.array(triangles, dtype=np.float32).reshape(-1, 3)
    count = len(positions)
    corners = positions.reshape(-1, 3, 3).astype(np.float64)
    face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    face /= np.linalg.norm(face, axis=1, keepdims=True)
    return MeshData(
        name="tile",
        positions=positions,
        normals=np.repeat(face, 3, axis=0).astype(np.float32),
        triangles=np.arange(count).reshape(-1, 3),
        colours=np.full((count, 4), 200, dtype=np.uint8),
        uvs=np.zeros((count, 2), dtype=np.float32),
        uv2=np.tile(np.array([float(surface_class), 7.0], dtype=np.float32), (count, 1)),
    )


def _wall(foot: float, top: float = 3.0, x: float = 5.0) -> list[list[tuple[float, float, float]]]:
    """A wall along z = 2..8 at `x`, its foot at one height, as two triangles."""
    return [
        [(x, foot, 2), (x, foot, 8), (x, top, 8)],
        [(x, foot, 2), (x, top, 8), (x, top, 2)],
    ]


def _stand(mesh: MeshData, report: footing.FootingReport | None = None) -> MeshData | None:
    return footing.stand(mesh, _road(), SINK, WALL, REACH, report)


class TestAHangingFootIsStoodOnTheRoad:
    def test_the_skirt_reaches_the_road_less_the_sink(self) -> None:
        report = footing.FootingReport()
        stood = _stand(_mesh(_wall(0.8)), report)
        assert stood is not None
        assert stood.triangle_count == 4
        assert stood.positions[:, 1].min() == pytest.approx(-SINK)
        assert report.footing_m == pytest.approx(6.0)
        assert report.tallest_m == pytest.approx(0.8 + SINK)

    def test_the_wall_above_is_not_moved(self) -> None:
        mesh = _mesh(_wall(0.8))
        stood = _stand(mesh)
        assert stood is not None
        assert np.array_equal(stood.positions[: len(mesh.positions)], mesh.positions)
        assert np.array_equal(stood.triangles[:2], mesh.triangles)

    def test_the_skirt_faces_as_its_wall_does(self) -> None:
        for wall in (_wall(0.8), [triangle[::-1] for triangle in _wall(0.8)]):
            stood = _stand(_mesh(wall))
            assert stood is not None
            corners = stood.positions[stood.triangles].astype(np.float64)
            face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            assert np.sign(face[2:, 0]) == pytest.approx(np.sign(face[0, 0]))
            assert stood.normals[6:, 0] == pytest.approx(np.sign(face[0, 0]))

    def test_the_skirt_keeps_its_walls_class_row_and_colour(self) -> None:
        stood = _stand(_mesh(_wall(0.8)))
        assert stood is not None
        assert (stood.uv2 == [float(SurfaceClass.STRUCTURE), 7.0]).all()
        assert (stood.colours == 200).all()

    def test_a_second_run_finds_nothing(self) -> None:
        stood = _stand(_mesh(_wall(0.8)))
        assert stood is not None
        assert _stand(stood) is None

    def test_a_sloping_foot_is_stood_end_by_end(self) -> None:
        wall = [
            [(5, 0.6, 2), (5, 1.0, 8), (5, 3, 8)],
            [(5, 0.6, 2), (5, 3, 8), (5, 3, 2)],
        ]
        stood = _stand(_mesh(wall))
        assert stood is not None
        assert sorted(stood.positions[6:, 1].tolist()) == pytest.approx([-0.2, -0.2, 0.6, 1.0])


class TestWhatIsLeftHanging:
    def test_a_foot_the_kerb_hides(self) -> None:
        assert _stand(_mesh(_wall(WALL - 0.05))) is None

    def test_a_deck_high_enough_to_pass_under(self) -> None:
        assert _stand(_mesh(_wall(REACH + 0.05))) is None

    def test_a_foot_beside_the_road(self) -> None:
        assert _stand(_mesh(_wall(0.8, x=12.0))) is None

    def test_a_building_and_the_ground(self) -> None:
        for other in (SurfaceClass.FACADE, SurfaceClass.GROUND):
            assert _stand(_mesh(_wall(0.8), other)) is None

    def test_a_foot_with_a_soffit_joined_to_it(self) -> None:
        """Not open: the shell is closed there, and what closes it is its own."""
        soffit = [[(5, 0.8, 2), (7, 0.8, 5), (5, 0.8, 8)]]
        stood = _stand(_mesh(_wall(0.8) + soffit))
        assert stood is None

    def test_a_walls_upright_end(self) -> None:
        """The side that climbs is the wall's end, and only its foot is stood."""
        report = footing.FootingReport()
        assert _stand(_mesh(_wall(0.8)), report) is not None
        assert report.footing_m == pytest.approx(6.0)

    def test_a_deck_lying_flat(self) -> None:
        deck = [[(2, 0.8, 2), (8, 0.8, 2), (5, 0.8, 8)]]
        assert _stand(_mesh(deck)) is None


def _pavement(height: float) -> list[list[tuple[float, float, float]]]:
    """A 10 m square of ground beside the road, x in 20..30."""
    return [
        [(20, height, 0), (30, height, 10), (30, height, 0)],
        [(20, height, 0), (20, height, 10), (30, height, 10)],
    ]


def _beside(
    foot: float, ground: tuple[float, ...] = (0.0,), reach: float | None = REACH
) -> MeshData | None:
    layers = [_mesh(_pavement(height), SurfaceClass.GROUND) for height in ground]
    mesh = merge([_mesh(_wall(foot, x=25.0)), *layers], name="tile")
    report = footing.FootingReport()
    stood = footing.stand(mesh, _road(), SINK, WALL, REACH, report, reach)
    assert report.ground_m == pytest.approx(report.footing_m)
    return stood


def test_a_foot_over_the_pavement_is_stood_on_it() -> None:
    stood = _beside(1.0)
    assert stood is not None
    assert stood.positions[:, 1].min() == pytest.approx(-SINK)
    assert footing.stand(stood, _road(), SINK, WALL, REACH, None, REACH) is None


def test_a_foot_over_the_pavement_is_left_without_the_key() -> None:
    assert _beside(1.0, reach=None) is None


def test_a_deck_over_the_pavement_is_left_open() -> None:
    assert _beside(REACH + 0.5) is None


def test_ground_over_a_foot_is_not_what_it_stands_on() -> None:
    # A terrace over the foot and the pavement under it: read highest, the
    # terrace would refuse the foot.
    stood = _beside(1.0, ground=(0.0, 2.0))
    assert stood is not None
    assert stood.positions[stood.positions[:, 0] == 25.0, 1].min() == pytest.approx(-SINK)


def test_a_foot_reaches_the_ground_under_its_downhill_end() -> None:
    slope = [
        [(20, 0.0, 0), (30, -1.0, 10), (30, 0.0, 0)],
        [(20, 0.0, 0), (20, -1.0, 10), (30, -1.0, 10)],
    ]
    mesh = merge([_mesh(_wall(1.0, x=25.0)), _mesh(slope, SurfaceClass.GROUND)], name="tile")
    stood = footing.stand(mesh, _road(), SINK, WALL, REACH, None, REACH)
    assert stood is not None
    # The wall runs z = 2..8 over ground at -0.2 to -0.8.
    assert stood.positions[stood.positions[:, 0] == 25.0, 1].min() == pytest.approx(-0.8 - SINK)


def test_an_end_past_the_grounds_edge_does_not_reach_what_is_below() -> None:
    # The pavement ends at z = 5 under the wall's middle; a bed lies 6 m down.
    quay = [
        [(20, 0.0, 0), (30, 0.0, 5.5), (30, 0.0, 0)],
        [(20, 0.0, 0), (20, 0.0, 5.5), (30, 0.0, 5.5)],
    ]
    mesh = merge(
        [
            _mesh(_wall(1.0, x=25.0)),
            _mesh(quay, SurfaceClass.GROUND),
            _mesh(_pavement(-6.0), SurfaceClass.GROUND),
        ],
        name="tile",
    )
    stood = footing.stand(mesh, _road(), SINK, WALL, REACH, None, REACH)
    assert stood is not None
    assert stood.positions[stood.positions[:, 0] == 25.0, 1].min() == pytest.approx(-SINK)


def _rim(x: float) -> list[list[tuple[float, float, float]]]:
    """A slab's rim along z = 2..8 at `x`, 1.0 to 1.2 m up, and the soffit it
    closes on, facing down."""
    return [
        *_wall(1.0, top=1.2, x=x),
        [(x, 1.0, 2), (x + 3, 1.0, 8), (x, 1.0, 8)],
    ]


def test_a_slabs_rim_is_stood_beside_the_road_and_left_over_it() -> None:
    beside = merge([_mesh(_rim(25.0)), _mesh(_pavement(0.0), SurfaceClass.GROUND)], name="tile")
    stood = footing.stand(beside, _road(), SINK, WALL, REACH, None, REACH)
    assert stood is not None
    assert stood.positions[:, 1].min() == pytest.approx(-SINK)
    assert footing.stand(stood, _road(), SINK, WALL, REACH, None, REACH) is None
    assert footing.stand(_mesh(_rim(5.0)), _road(), SINK, WALL, REACH, None, REACH) is None


def test_a_knife_edged_slab_is_stood_beside_the_road() -> None:
    # A top sloping up from its edge at x = 25 and the soffit under it.
    slab = [
        [(25, 1.0, 2), (25, 1.0, 8), (28, 1.5, 8)],
        [(25, 1.0, 2), (28, 1.0, 8), (25, 1.0, 8)],
    ]
    mesh = merge([_mesh(slab), _mesh(_pavement(0.0), SurfaceClass.GROUND)], name="tile")
    stood = footing.stand(mesh, _road(), SINK, WALL, REACH, None, REACH)
    assert stood is not None
    skirt = stood.normals[len(mesh.positions) :]
    assert np.allclose(skirt, (-1.0, 0.0, 0.0), atol=1e-3)


FACADE_MIN = 0.6


def _building(
    foot: float, x: float = 25.0, least: float | None = FACADE_MIN
) -> tuple[MeshData | None, footing.FootingReport]:
    """A building's wall with its foot at one height, over ground at 0 beside
    the road (x = 25) or over the road itself (x = 5)."""
    mesh = merge(
        [
            _mesh(_wall(foot, x=x), SurfaceClass.FACADE),
            _mesh(_pavement(0.0), SurfaceClass.GROUND),
        ],
        name="tile",
    )
    report = footing.FootingReport()
    return footing.stand(mesh, _road(), SINK, WALL, REACH, report, REACH, least), report


def test_a_buildings_foot_over_the_pavement_is_stood_on_it() -> None:
    stood, report = _building(1.2)
    assert stood is not None
    assert stood.positions[:, 1].min() == pytest.approx(-SINK)
    assert report.facade_m == pytest.approx(6.0)
    assert report.ground_m == pytest.approx(6.0)
    # The skirt is the building's: class and object row with the wall's.
    assert footing._facade(stood).sum() == 4
    assert footing.stand(stood, _road(), SINK, WALL, REACH, None, REACH, FACADE_MIN) is None


def test_a_building_under_its_own_minimum_is_left() -> None:
    # Over `wall_min_m`, where a structure's foot is stood, and under the
    # building's own: Causeway Bay's 0.40 m class.
    assert WALL < 0.4 < FACADE_MIN
    stood, report = _building(0.4)
    assert stood is None
    assert report.facade_m == 0.0


def test_a_building_past_the_reach_is_left() -> None:
    assert _building(REACH + 0.5)[0] is None


def test_a_building_is_left_without_its_key() -> None:
    assert _building(1.2, least=None)[0] is None


def test_a_buildings_foot_over_the_road_is_left() -> None:
    assert _building(1.2, x=5.0)[0] is None


def test_a_structure_foot_is_stood_under_the_buildings_minimum() -> None:
    # The building's minimum is the building's alone.
    mesh = merge(
        [_mesh(_wall(0.4, x=25.0)), _mesh(_pavement(0.0), SurfaceClass.GROUND)], name="tile"
    )
    report = footing.FootingReport()
    assert footing.stand(mesh, _road(), SINK, WALL, REACH, report, REACH, FACADE_MIN) is not None
    assert report.facade_m == 0.0
