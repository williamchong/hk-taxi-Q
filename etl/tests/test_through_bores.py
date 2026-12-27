"""A bore open at both ends is drawn, cleared, roofed and opened (`Q351`)."""

from __future__ import annotations

import numpy as np
import pytest
import shapely

from pipeline import press, through_bores
from pipeline.clearance_corridor import NOT_MEASURED, walk
from pipeline.config import SurfaceClass
from pipeline.fence import touchdown_mouths
from pipeline.gltf import MeshData
from pipeline.road_heights import _grade_bores
from pipeline.road_model import Edge

HEADROOM = 4.0
SINK = 0.2


def _edge(edge_id: int, level: int, nodes: tuple[int, int], line: list[tuple]) -> Edge:
    return Edge(
        id=edge_id,
        source_id=edge_id,
        from_node=nodes[0],
        to_node=nodes[1],
        polyline=list(line),
        on_structure=[False] * len(line),
        structure_bounded=[False] * len(line),
        direction="forward",
        lanes=2,
        width_m=6.0,
        speed_limit_kph=50,
        bus_lane=False,
        tram_tracks=False,
        elevation_level=level,
        road_name={"en": None, "zh": None},
    )


def _underpass() -> list[Edge]:
    """A ramp down to -2 m, a 40 m bore on the level's offset, a ramp up from -1 m."""
    return [
        _edge(0, 0, (0, 1), [(-20.0, 3.0, 0.0), (-10.0, 0.0, 0.0), (0.0, -2.0, 0.0)]),
        _edge(1, -1, (1, 2), [(0.0, -9.0, 0.0), (10.0, -4.0, 0.0), (40.0, -9.0, 0.0)]),
        _edge(2, 0, (2, 3), [(40.0, -1.0, 0.0), (50.0, 1.0, 0.0), (60.0, 3.0, 0.0)]),
    ]


class TestTheRule:
    def test_a_bore_with_a_street_at_both_nodes_is_through(self) -> None:
        assert through_bores.through([(0, 0, 1), (-1, 1, 2), (0, 2, 3)]) == [1]

    def test_a_bore_open_at_one_end_is_not(self) -> None:
        """The Cross Harbour Tunnel: its far mouth is in another city's bundle."""
        assert through_bores.through([(0, 0, 1), (-1, 1, 2)]) == []

    def test_a_flyover_between_two_streets_is_not_a_bore(self) -> None:
        assert through_bores.through([(0, 0, 1), (1, 1, 2), (0, 2, 3)]) == []

    def test_a_bore_met_only_by_a_ramp_up_to_a_deck_is_not(self) -> None:
        assert through_bores.through([(0, 0, 1), (-1, 1, 2), (1, 2, 3)]) == []

    def test_a_neighbours_street_at_a_mouth_counts_and_its_bore_does_not(self) -> None:
        def row(edge_id: int, level: int, start: int, end: int) -> dict:
            return {"id": edge_id, "elevation_level": level, "from": start, "to": end}

        graph = {
            "edges": [row(0, 0, 0, 1), row(1, -1, 1, 2)],
            "foreign_edges": [row(7, 0, 2, 3), row(8, -1, 0, 3)],
        }
        assert through_bores.ids(graph) == {1}

    def test_a_graph_without_nodes_has_none(self) -> None:
        assert through_bores.ids({"edges": [{"id": 1, "elevation_level": -1}]}) == set()


class TestTheGrade:
    def test_the_floor_runs_straight_between_the_two_mouths(self) -> None:
        edges = _underpass()
        graded = _grade_bores(edges)
        assert graded.bores == [1]
        assert [y for _, y, _ in edges[1].polyline] == pytest.approx([-2.0, -1.75, -1.0])
        assert graded.moved_m == pytest.approx(8.0)

    def test_the_ramps_are_not_moved(self) -> None:
        edges = _underpass()
        before = [edge.polyline for edge in (edges[0], edges[2])]
        assert _grade_bores(edges).ends_lowered == 0
        assert [edge.polyline for edge in (edges[0], edges[2])] == before

    def test_a_ramp_end_under_the_roof_comes_down_to_its_next_station(self) -> None:
        """Node 367: the ramp's station at the node samples the street overhead."""
        edges = _underpass()
        edges[2] = _edge(2, 0, (2, 3), [(40.0, 4.5, 0.0), (47.0, -1.5, 0.0), (60.0, 3.0, 0.0)])
        assert _grade_bores(edges).ends_lowered == 1
        assert edges[2].polyline[0] == (40.0, -1.5, 0.0)
        assert edges[1].polyline[-1][1] == pytest.approx(-1.5)

    def test_a_bore_open_at_one_end_keeps_the_offset(self) -> None:
        edges = _underpass()[:2]
        before = edges[1].polyline
        assert _grade_bores(edges).bores == []
        assert edges[1].polyline == before


def _tube() -> press.Tube:
    """A bore 6 m wide along x from 0 to 40, its floor level at -2 m."""
    graph = {
        "edges": [
            {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
            {"id": 1, "elevation_level": -1, "from": 1, "to": 2},
            {"id": 2, "elevation_level": 0, "from": 2, "to": 3},
        ]
    }
    rails = [[(x, -2.0, z) for x in (0.0, 20.0, 40.0)] for z in (-3.0, 3.0)]
    tube = press.Tube.of(graph, {"ribbons": [{"edge": 1, "level": -1, "rails": rails}]}, HEADROOM)
    assert tube is not None
    return tube


def _mesh(triangles: list[list[tuple[float, float, float]]], surface: SurfaceClass) -> MeshData:
    positions = np.array([corner for triangle in triangles for corner in triangle], dtype=float)
    count = len(positions)
    return MeshData(
        name="tile",
        positions=positions,
        normals=np.tile(np.array([0.0, 1.0, 0.0], dtype=np.float32), (count, 1)),
        triangles=np.arange(count).reshape(-1, 3),
        colours=np.full((count, 4), 255, dtype=np.uint8),
        uvs=np.zeros((count, 2), dtype=np.float32),
        uv2=np.tile(np.array([float(surface), 0.0], dtype=np.float32), (count, 1)),
    )


def _sheet(height: float, low: tuple[float, float], high: tuple[float, float]) -> list:
    (x0, z0), (x1, z1) = low, high
    return [
        [(x0, height, z0), (x0, height, z1), (x1, height, z1)],
        [(x0, height, z0), (x1, height, z1), (x1, height, z0)],
    ]


class TestTheTube:
    def test_no_through_bore_is_no_tube(self) -> None:
        graph = {"edges": [{"id": 1, "elevation_level": -1, "from": 1, "to": 2}]}
        assert press.Tube.of(graph, {"ribbons": []}, HEADROOM) is None

    def test_the_tube_runs_over_the_cap_between_a_mouth_and_its_ramp(self) -> None:
        """Node 367: the ramp's ribbon starts 6 m short of the bore's, under the roof."""
        graph = {
            "edges": [
                {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
                {"id": 1, "elevation_level": -1, "from": 1, "to": 2},
                {"id": 2, "elevation_level": 0, "from": 2, "to": 3},
            ]
        }
        bore = [[(x, -2.0, z) for x in (0.0, 40.0)] for z in (-3.0, 3.0)]
        ramp = [[(x, -1.5, z) for x in (46.0, 60.0)] for z in (-3.0, 3.0)]
        # The way in is drawn a metre narrower than the bore, a metre from it.
        lane = [[(x, -2.0, z) for x in (-20.0, -1.0)] for z in (-2.0, 2.0)]
        ribbons = [
            {"edge": 1, "level": -1, "rails": bore},
            {"edge": 2, "level": 0, "rails": ramp},
            {"edge": 0, "level": 0, "rails": lane},
        ]
        tube = press.Tube.of(graph, {"ribbons": ribbons}, HEADROOM)
        assert tube is not None
        assert tube.reach.bounds == pytest.approx((-1.0, -3.0, 46.0, 3.0))
        assert tube.floor(np.array([[43.0, 0.0]]))[0] == pytest.approx(-1.75)
        # The ramp's own end is crossed; the cap's two sides are wall.
        street = _mesh(_sheet(5.0, (38.0, -8.0), (50.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        press.roof_bores(street, tube, SINK, report=report)
        assert report.bore_wall_m == pytest.approx(2 * 8.0)
        # And at the narrow end: its two splayed sides from x = -1, none across.
        street = _mesh(_sheet(5.0, (-6.0, -8.0), (2.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        press.roof_bores(street, tube, SINK, report=report)
        assert report.bore_wall_m == pytest.approx(2 * (2.0 + np.hypot(1.0, 1.0)))

    def test_the_tube_side_runs_in_to_a_narrower_way_in(self) -> None:
        """`e358`'s east mouth: the car following the wall met the bank's corner."""
        graph = {
            "edges": [
                {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
                {"id": 1, "elevation_level": -1, "from": 1, "to": 2},
                {"id": 2, "elevation_level": 0, "from": 2, "to": 3},
            ]
        }
        ribbons = [
            {
                "edge": 1,
                "level": -1,
                "rails": [[(x, -2.0, z) for x in (0.0, 40.0)] for z in (-3, 3)],
            },
            {
                "edge": 2,
                "level": 0,
                "rails": [[(x, -2.0, z) for x in (46.0, 60.0)] for z in (-3, 3)],
            },
            {
                "edge": 0,
                "level": 0,
                "rails": [[(x, -2.0, z) for x in (-20.0, -0.5)] for z in (-2, 2)],
            },
        ]
        square = press.Tube.of(graph, {"ribbons": ribbons}, HEADROOM)
        tapered = press.Tube.of(graph, {"ribbons": ribbons}, HEADROOM, taper_m=10.0)
        assert square is not None and tapered is not None
        beside_the_wall, in_the_lane, past_the_taper, wide_end = (
            shapely.Point(1.0, 2.8),
            shapely.Point(1.0, 2.0),
            shapely.Point(11.0, 2.9),
            shapely.Point(39.0, 2.9),
        )
        assert square.reach.contains(beside_the_wall)
        assert not tapered.reach.contains(beside_the_wall)
        assert not tapered.reach.contains(shapely.Point(1.0, -2.8))
        for kept in (in_the_lane, past_the_taper, wide_end):
            assert tapered.reach.contains(kept)
        # Two wedges, each a metre wide at the mouth and 10 m long.
        assert square.reach.area - tapered.reach.area == pytest.approx(2 * 5.0, abs=0.1)

    def test_no_taper_stands_between_two_bores_side_by_side(self) -> None:
        """`e358` beside `e360`, their east portal as drawn: a wedge off the rails
        between them was a pillar's edge in the open tube, and stopped the car
        12 m short of the mouth."""
        graph = {
            "edges": [
                {"id": 1, "elevation_level": -1, "from": 0, "to": 1},
                {"id": 2, "elevation_level": 0, "from": 1, "to": 2},
                {"id": 5, "elevation_level": -1, "from": 4, "to": 5},
                {"id": 6, "elevation_level": 0, "from": 5, "to": 6},
                {"id": 0, "elevation_level": 0, "from": 9, "to": 0},
                {"id": 4, "elevation_level": 0, "from": 8, "to": 4},
            ]
        }
        back, on = np.array((-27.6, -13.0)), np.array((18.0, 8.0))

        def rails(ends: list[tuple[float, float]], way: np.ndarray, flip: bool = False) -> list:
            pairs = [[(x + way[0], -2.0, z + way[1]), (x, -2.0, z)] for x, z in ends]
            return [pair[::-1] if flip else pair for pair in pairs]

        south, north = [(312.9, 150.7), (310.5, 156.6)], [(311.6, 155.1), (308.9, 160.9)]
        ribbons = [
            {"edge": 1, "level": -1, "rails": rails(south, back)},
            {"edge": 5, "level": -1, "rails": rails(north, back)},
            {"edge": 2, "level": 0, "rails": rails([(313.2, 150.6), (310.7, 155.7)], on, True)},
            {"edge": 6, "level": 0, "rails": rails([(311.2, 155.9), (309.7, 159.2)], on, True)},
        ]
        tube = press.Tube.of(graph, {"ribbons": ribbons}, HEADROOM, 0.4, taper_m=12.0)
        assert tube is not None
        # Between the bores, a metre short of the mouth: open.
        assert tube.reach.contains(shapely.Point(309.77, 155.84))
        # Against the north wall, where the ramp is 1.8 m the narrower: ground.
        assert not tube.reach.contains(shapely.Point(307.8, 160.1))

    def test_a_taper_runs_to_the_near_corner_of_the_way_in_alone(self) -> None:
        """LUNG WO ROAD: a sliver of cap joins a bore's corner to the ramp's far one,
        and a wedge to it took 40 m2 out of the tube."""
        rail = np.array([(0.0, -2.0, 3.0), (10.0, -2.0, 3.0)])
        opposite = np.array((0.0, -2.0, -3.0))
        assert press._inside(rail, opposite, np.array((-0.5, -2.0, 2.0)))
        assert not press._inside(rail, opposite, np.array((-0.5, -2.0, -2.9)))
        assert not press._inside(rail, opposite, np.array((-0.5, -2.0, 3.5)))

    def test_two_bores_at_one_portal_share_a_cap_and_no_wall_parts_their_lanes(self) -> None:
        """`e358` and `e360`: two nodes at one portal, a ramp from each."""
        graph = {
            "edges": [
                {"id": 1, "elevation_level": -1, "from": 1, "to": 2},
                {"id": 2, "elevation_level": 0, "from": 2, "to": 3},
                {"id": 4, "elevation_level": 0, "from": 0, "to": 1},
                {"id": 5, "elevation_level": -1, "from": 5, "to": 6},
                {"id": 6, "elevation_level": 0, "from": 6, "to": 7},
                {"id": 8, "elevation_level": 0, "from": 9, "to": 5},
            ]
        }

        def rails(xs: tuple[float, float], zs: tuple[float, float], y: float) -> list:
            return [[(x, y, z) for x in xs] for z in zs]

        ribbons = [
            {"edge": 1, "level": -1, "rails": rails((0.0, 40.0), (-3.0, 3.0), -2.0)},
            {"edge": 2, "level": 0, "rails": rails((46.0, 60.0), (-5.0, 1.0), -2.0)},
            {"edge": 5, "level": -1, "rails": rails((0.0, 40.0), (3.0, 9.0), -2.0)},
            {"edge": 6, "level": 0, "rails": rails((46.0, 60.0), (3.0, 9.0), -2.0)},
        ]
        tube = press.Tube.of(graph, {"ribbons": ribbons}, HEADROOM)
        assert tube is not None
        street = _mesh(_sheet(5.0, (38.0, -8.0), (50.0, 14.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        press.roof_bores(street, tube, SINK, report=report)
        # The two outer sides, 38 to 46, one of them splayed: nothing between
        # the ramps where they part.
        assert report.bore_wall_m == pytest.approx(2.0 + np.hypot(6.0, 2.0) + 2.0 + 6.0)

    def test_two_bores_overlapping_along_a_hairline_are_one_tube(self) -> None:
        """CONNAUGHT ROAD CENTRAL's `e358` and `e360`: a wall stood down each
        side of the slit between them, across the lanes."""
        graph = {
            "edges": [
                {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
                {"id": 1, "elevation_level": -1, "from": 0, "to": 1},
                {"id": 2, "elevation_level": -1, "from": 0, "to": 1},
            ]
        }

        def ribbon(edge: int, near: float, far: float) -> dict:
            rails = [[(x, -2.0, z) for x in (0.0, 40.0)] for z in (near, far)]
            return {"edge": edge, "level": -1, "rails": rails}

        surface = {"ribbons": [ribbon(1, -3.0, 0.0), ribbon(2, 0.001, 3.0)]}
        split = press.Tube.of(graph, surface, HEADROOM)
        closed = press.Tube.of(graph, surface, HEADROOM, close_gap_m=0.4)
        assert split is not None and closed is not None
        assert len(shapely.get_parts(split.outline)) == 2
        assert len(shapely.get_parts(closed.outline)) == 1
        assert closed.outline.area == pytest.approx(240.0, abs=0.1)

    def test_the_floor_is_read_past_each_mouth_and_nowhere_else(self) -> None:
        floor = _tube().floor(np.array([[20.0, 0.0], [-0.5, 0.0], [-2.0, 0.0], [20.0, 4.0]]))
        assert floor[:2] == pytest.approx([-2.0, -2.0])
        assert np.isnan(floor[2:]).all()

    def test_structure_in_the_clear_space_is_taken_out_whole(self) -> None:
        slab = _mesh(_sheet(-1.5, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.STRUCTURE)
        report = press.PressReport()
        assert press.clear_bores(slab, _tube(), report) is None
        assert report.bore_triangles_cleared == 2

    @pytest.mark.parametrize("height", [-2.5, 2.5])
    def test_structure_under_the_floor_or_over_the_roof_stays(self, height: float) -> None:
        slab = _mesh(_sheet(height, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.STRUCTURE)
        assert press.clear_bores(slab, _tube()) is None
        assert press.PressReport().bore_triangles_cleared == 0

    def test_structure_beside_the_bore_stays(self) -> None:
        slab = _mesh(_sheet(-1.0, (10.0, 3.5), (20.0, 8.0)), SurfaceClass.STRUCTURE)
        assert press.clear_bores(slab, _tube()) is None

    def test_ground_in_the_clear_space_is_not_structure(self) -> None:
        ground = _mesh(_sheet(-1.0, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        assert press.clear_bores(ground, _tube()) is None

    def test_the_street_over_a_bore_lends_it_a_roof_and_two_walls(self) -> None:
        street = _mesh(_sheet(5.0, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        roofed = press.roof_bores(street, _tube(), SINK, report=report)
        assert roofed is not None
        assert report.bore_roof_m2 == pytest.approx(60.0)
        assert report.bore_wall_m == pytest.approx(20.0)
        corners = roofed.positions[roofed.triangles]
        facing = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        level = np.ptp(corners[:, :, 1], axis=1) < 1e-6
        roof = level & (corners[:, 0, 1] < 4.0)
        # The street is where it was, and the roof under it faces down.
        assert (corners[level & ~roof][:, :, 1] == 5.0).all()
        assert corners[roof][:, :, 1] == pytest.approx(-2.0 + HEADROOM)
        assert (facing[roof][:, 1] < 0.0).all()
        # Each wall runs from the roof to the floor less the sink and faces in.
        walls = corners[~level]
        assert walls[:, :, 1].max() == pytest.approx(-2.0 + HEADROOM)
        assert walls[:, :, 1].min() == pytest.approx(-2.0 - SINK)
        assert set(np.abs(walls[:, :, 2]).round(3).ravel()) == {3.0}
        assert (facing[~level][:, 2] * walls[:, 0, 2] < 0.0).all()

    def test_under_a_park_the_tube_is_paving_and_the_park_stays_grass(self) -> None:
        graph = {
            "edges": [
                {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
                {"id": 1, "elevation_level": -1, "from": 0, "to": 1},
            ]
        }
        rails = [[(x, -2.0, z) for x in (0.0, 40.0)] for z in (-3.0, 3.0)]
        ribbons = {"ribbons": [{"edge": 1, "level": -1, "rails": rails}]}
        tube = press.Tube.of(graph, ribbons, HEADROOM, lining=(90, 91, 92))
        assert tube is not None
        park = _mesh(_sheet(5.0, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        park.colours[:, :3] = (10, 200, 10)
        roofed = press.roof_bores(park, tube, SINK)
        assert roofed is not None and roofed.colours is not None
        street = roofed.positions[:, 1] == 5.0
        assert (roofed.colours[street, :3] == (10, 200, 10)).all()
        assert (roofed.colours[~street, :3] == (90, 91, 92)).all()

    def test_no_wall_stands_across_a_mouth(self) -> None:
        street = _mesh(_sheet(5.0, (-10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        press.roof_bores(street, _tube(), SINK, report=report)
        # Two sides, each 20 m of bore and the metre the tube reaches past it.
        assert report.bore_wall_m == pytest.approx(42.0)

    def test_ground_at_the_floor_lends_nothing(self) -> None:
        """The end of a ramp, which the press has already opened to the sky."""
        low = _mesh(_sheet(-2.2, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        assert press.roof_bores(low, _tube(), SINK, report=report) is None
        assert report.bore_unroofed_m2 == pytest.approx(60.0)

    def test_ground_hanging_in_the_clear_space_is_lifted_to_the_roof(self) -> None:
        """LUNG WO ROAD's bank: the street draped down across the mouth."""
        bank = _mesh(_sheet(0.0, (10.0, -8.0), (20.0, 8.0)), SurfaceClass.GROUND)
        report = press.PressReport()
        roofed = press.roof_bores(bank, _tube(), SINK, report=report)
        assert roofed is not None
        assert report.bore_lifted_m2 == pytest.approx(60.0)
        corners = roofed.positions[roofed.triangles]
        level = np.ptp(corners[:, :, 1], axis=1) < 1e-6
        inside = (np.abs(corners[:, :, 2]) < 3.001).all(axis=1)
        # Nothing level is left between the floor and the roof, and the ground
        # beside the bore is where it was.
        assert corners[level & inside][:, :, 1] == pytest.approx(-2.0 + HEADROOM)
        assert (corners[level & ~inside][:, :, 1] == 0.0).all()

    def test_the_wall_across_a_mouth_is_left_as_a_lintel(self) -> None:
        tube = _tube()
        ends = np.array([[0.0, -2.0], [0.0, 2.0]])
        top, foot = np.array([5.0, 5.0]), np.array([-2.2, -2.2])
        assert tube.lintel(ends, top, foot) == pytest.approx([2.0, 2.0])

    def test_a_wall_beside_the_mouth_keeps_its_foot(self) -> None:
        ends = np.array([[0.0, 4.0], [0.0, 6.0]])
        top, foot = np.array([5.0, 5.0]), np.array([-2.2, -2.2])
        assert _tube().lintel(ends, top, foot) == pytest.approx(foot)

    def test_a_lintel_never_stands_above_its_own_top(self) -> None:
        ends = np.array([[0.0, -2.0], [0.0, 2.0]])
        top, foot = np.array([1.0, 1.0]), np.array([-2.2, -2.2])
        assert _tube().lintel(ends, top, foot) == pytest.approx(top)


def _graph() -> dict:
    def row(edge_id: int, level: int, nodes: tuple[int, int], xs: tuple[float, float]) -> dict:
        return {
            "id": edge_id,
            "elevation_level": level,
            "from": nodes[0],
            "to": nodes[1],
            "polyline": [[xs[0], 0.0, 0.0], [xs[1], 0.0, 0.0]],
        }

    return {
        "edges": [
            row(0, 0, (0, 1), (-40.0, 0.0)),
            row(1, -1, (1, 2), (0.0, 40.0)),
            row(2, 0, (2, 3), (40.0, 80.0)),
            # A bore that leaves the region: one mouth.
            row(3, -1, (3, 4), (80.0, 120.0)),
        ]
    }


class TestTheFenceAndTheWalk:
    def test_only_the_bore_that_leaves_has_a_mouth_to_close(self) -> None:
        assert touchdown_mouths(_graph(), (-1,)) == [(3, 3, True)]

    def test_the_walk_measures_a_through_bore_and_no_other(self) -> None:
        drawn = {
            edge: {"half_width_m": [3.0, 3.0], "offset_m": [0.0, 0.0], "trim_m": [0.0, 0.0]}
            for edge in range(4)
        }
        corridor, report = walk(_graph(), drawn)
        assert set(corridor.section_edge.tolist()) == {0, 1, 2}
        assert report.corridor_m[3] == [NOT_MEASURED, NOT_MEASURED]

    def test_a_tool_walking_the_street_alone_leaves_the_bore_out(self) -> None:
        drawn = {
            edge: {"half_width_m": [3.0, 3.0], "offset_m": [0.0, 0.0], "trim_m": [0.0, 0.0]}
            for edge in range(4)
        }
        corridor, _ = walk(_graph(), drawn, levels=(0,), bores=False)
        assert set(corridor.section_edge.tolist()) == {0, 2}
