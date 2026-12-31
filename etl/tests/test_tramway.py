"""The tramway stage (`P3-14`, `Q58`).

Weighted towards the join rather than the drawing, because the join is where
this stage can be confidently wrong: a bed drawn between two rails that are not
a track renders perfectly and is a lane wide in the wrong place. Two of the
tests below are regressions on defects that shipped into a built region during
`P3-14` and were caught by `drawn_gauge_m` rather than by a frame.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest
import yaml

from pipeline.config import load_config
from pipeline.gltf import MeshData
from pipeline.surface import downward_facing
from pipeline.tramway import (
    TRAMWAY_CLASS_BED,
    TRAMWAY_CLASS_RAIL,
    TRAMWAY_MATERIAL,
    TramwayReport,
    _Builder,
    _draw,
    _Faces,
    _follow,
    _pair_rails,
    _project,
    _snap_heights,
    _stations,
    _track_centres,
    cut_cells,
)
from tests.helpers import CITY_YAML

GAUGE_M = 1.067
TOLERANCE_M = 0.35

# The block as `hong_kong.yaml` declares it, with `testville`'s own materials.
# Held here rather than in `helpers.py`'s `CITY_YAML` because the tramway is
# optional by contract, and the fixture city's job is to prove that a city
# without one still builds — see `test_the_block_is_optional`.
BLOCK: dict[str, Any] = {
    "source": "stands",
    "layer": "CartoTransLine",
    "fields": {"line_type": "TYPE"},
    "codes": ["TW"],
    "gauge_m": GAUGE_M,
    "pair_tolerance_m": TOLERANCE_M,
    "rail_width_m": 0.14,
    "bed_width_m": 2.2,
    "bed_lift_m": 0.02,
    "rail_lift_m": 0.01,
    "max_snap_m": 25.0,
    "height_step_m": 4.0,
    "surface_within_m": 1.0,
    "ease_pct": 2.0,
    "street_pct": 10.0,
    "cell_m": 300.0,
    "rail_material": "kerb",
    "bed_material": "asphalt",
    "lines": {
        "separation_min_m": 1.8,
        "separation_max_m": 3.6,
        "flow_reach_m": 12.0,
        "min_flow_m": 30.0,
        "touch_m": 6.0,
        "join_m": 25.0,
        "join_heading_deg": 40.0,
        "open_end_m": 25.0,
        "stop_max_track_m": 12.0,
        "signal_reach_m": 15.0,
        "signal_heading_deg": 30.0,
        "tram_path_m": 1.3,
    },
}


def city_with(tmp_path, block: dict[str, Any] | None):
    """`testville` carrying the given tramway block, loaded through the real
    loader — the same argument `conftest.py`'s `rewrite` makes for mutating
    the shipped document rather than hand-writing a stub."""
    document = yaml.safe_load(CITY_YAML)
    if block is not None:
        document["tramway"] = block
    cities = tmp_path / "cities"
    cities.mkdir(exist_ok=True)
    (cities / "testville.yaml").write_text(yaml.safe_dump(document), encoding="utf-8")
    return load_config(cities / "testville.yaml")


def rail(x0: float, x1: float, z: float, *, step: float = 5.0) -> np.ndarray:
    """A straight rail along +X at offset `z`, in game space with y = 0."""
    xs = np.arange(x0, x1 + step * 0.5, step)
    return np.column_stack([xs, np.zeros(len(xs)), np.full(len(xs), z)])


@pytest.fixture
def spec(tmp_path):
    """`testville` with a tramway block bolted on.

    Built by rewriting the fixture document rather than by constructing a
    `Tramway` directly, so the block's own parsing and its material lookup are
    exercised by every geometry test rather than only by the config tests.
    """
    return city_with(tmp_path, BLOCK).tramway


class TestPairing:
    """Which rails are the two sides of one track."""

    def test_two_rails_a_gauge_apart_are_one_track(self, spec) -> None:
        parts = [rail(0.0, 100.0, 0.0), rail(0.0, 100.0, GAUGE_M)]
        report = TramwayReport()

        pairs = _pair_rails(parts, spec, report)

        assert pairs == [(0, 1)]
        assert report.paired == 2
        assert report.unpaired == 0

    def test_a_mutual_pair_is_one_track_and_not_two(self, spec) -> None:
        """Both rails vote for each other; the bed must still be drawn once.

        Drawn twice it is two coplanar strips in the same place, which z-fights
        rather than failing.
        """
        parts = [rail(0.0, 100.0, 0.0), rail(0.0, 100.0, GAUGE_M)]

        assert len(_pair_rails(parts, spec, TramwayReport())) == 1

    def test_rails_a_track_apart_do_not_pair(self, spec) -> None:
        """2.6 m is the measured separation between two *tracks* (`Q58`), which
        is well outside the tolerance and must not read as a gauge."""
        parts = [rail(0.0, 100.0, 0.0), rail(0.0, 100.0, 2.6)]
        report = TramwayReport()

        assert _pair_rails(parts, spec, report) == []
        assert report.unpaired == 2

    def test_a_rail_split_across_sheets_still_pairs(self, spec) -> None:
        """⚠️ **The regression that cost a fifth of the region's tramway.**

        iB1000 is published per sheet, so a rail crossing a boundary arrives as
        two parts while the rail beside it arrives as one. The long rail's
        stations then split their ballot between the two halves and clear no
        threshold; requiring the vote to be *mutual* dropped all three, 38 of
        132 parts. Both halves must be drawn against their own stretch.
        """
        parts = [
            rail(0.0, 100.0, 0.0),  # one long rail
            rail(0.0, 48.0, GAUGE_M),  # its opposite number, sheet-split
            rail(52.0, 100.0, GAUGE_M),
        ]
        report = TramwayReport()

        pairs = _pair_rails(parts, spec, report)

        assert {partner for _, partner in pairs} | {v for v, _ in pairs} == {0, 1, 2}
        assert report.unpaired == 0

    def test_a_rail_alone_is_reported_rather_than_raised(self, spec) -> None:
        parts = [rail(0.0, 100.0, 0.0)]
        report = TramwayReport()

        assert _pair_rails(parts, spec, report) == []
        assert report.unpaired == 1


class TestTrackCentres:
    """Where the bed goes, and how far along it is drawn."""

    def test_the_centreline_sits_half_a_gauge_from_each_rail(self, spec) -> None:
        left, right = rail(0.0, 100.0, 0.0), rail(0.0, 100.0, GAUGE_M)

        runs, rejected, tested = _track_centres(left, right, spec)

        assert len(runs) == 1
        assert rejected == 0
        assert tested == len(left)
        spine, gauges = runs[0]
        assert np.allclose(spine[:, 2], GAUGE_M * 0.5)
        # The gauge comes back per station, from the half-offset the trim
        # already computed rather than measured again afterwards.
        assert np.allclose(gauges, GAUGE_M)

    def test_a_track_is_trimmed_to_where_both_rails_run(self, spec) -> None:
        """⚠️ **The defect `drawn_gauge_m` caught, and a frame would not.**

        `_project` clamps to the partner's nearest end, so a rail running on
        past its partner keeps generating a "centre" that walks steadily out
        towards it. The bed then flares out of the four-foot at every sheet
        boundary. Untrimmed this read p90 **1.92 m** against a 1.067 m gauge.
        """
        left, right = rail(0.0, 100.0, 0.0), rail(0.0, 40.0, GAUGE_M)

        runs, rejected, _ = _track_centres(left, right, spec)

        assert len(runs) == 1
        spine, _ = runs[0]
        assert spine[:, 0].max() <= 45.0
        assert np.allclose(spine[:, 2], GAUGE_M * 0.5)
        # ⚠️ The rejected count is what the manifest publishes as the join's
        # detector — `drawn_gauge_m` cannot see this, because every station it
        # reports is one the trim already accepted.
        assert rejected > 0

    def test_a_pair_that_parts_and_rejoins_is_two_runs(self, spec) -> None:
        """A crossover swings away from the gauge and comes back.

        Modelled as a rail that *diverges* rather than as two disjoint parts,
        because a single published part is one polyline and cannot have a hole
        in it. Bridging it would draw a bed straight across the junction.
        """
        left = rail(0.0, 100.0, 0.0, step=2.0)
        right = rail(0.0, 100.0, GAUGE_M, step=2.0)
        swung = (right[:, 0] >= 40.0) & (right[:, 0] <= 60.0)
        right[swung, 2] = 4.0

        runs, rejected, _ = _track_centres(left, right, spec)

        assert len(runs) == 2
        assert rejected > 0

    def test_rails_with_different_station_counts_still_join(self, spec) -> None:
        """The two rails of a track are digitised independently — 28 stations
        against 26 on the first pair this region draws — so anything zipping
        them vertex-for-vertex shears across the four-foot."""
        left, right = rail(0.0, 100.0, 0.0, step=4.0), rail(0.0, 100.0, GAUGE_M, step=7.0)

        runs, _, _ = _track_centres(left, right, spec)

        assert len(runs) == 1
        spine, gauges = runs[0]
        # Sampled on `left`, so the two agree by construction. One station short
        # of the whole rail: `right`'s coarser step ends at 98, so `left`'s
        # station at 100 has no partner abreast of it and is correctly trimmed.
        assert len(spine) == len(gauges) == len(left) - 1
        assert np.allclose(spine[:, 2], GAUGE_M * 0.5, atol=1e-6)


class TestGaugeMetric:
    """⚠️ **What `drawn_gauge_m` can and cannot see**, pinned because the record
    got this wrong once: the metric was published as the detector for a
    mis-paired join, and the trim had already made that impossible."""

    def test_a_cross_track_pairing_yields_no_run_rather_than_a_wide_gauge(self, spec) -> None:
        """2.597 m is the measured separation between two *tracks* (`Q58`). Every
        station is outside the tolerance, so the trim rejects all of them —
        which surfaces as zero runs and as `off_gauge_stations`, never as a
        gauge reading 2.6 m, because a rejected station never reaches the gauge.
        """
        left, right = rail(0.0, 100.0, 0.0), rail(0.0, 100.0, 2.597)

        runs, rejected, tested = _track_centres(left, right, spec)

        assert runs == []
        assert rejected == tested > 0

    def test_every_reported_gauge_is_inside_the_tolerance_by_construction(self, spec) -> None:
        """Not a quality bar — an identity. It is here so the next person to
        read a healthy `drawn_gauge_m` knows it could not have read otherwise."""
        left, right = rail(0.0, 100.0, 0.0), rail(0.0, 100.0, GAUGE_M + 0.2)

        runs, _, _ = _track_centres(left, right, spec)

        for _, gauges in runs:
            assert np.all(np.abs(gauges - GAUGE_M) <= TOLERANCE_M)


class TestProjection:
    def test_a_point_past_the_end_clamps_to_it(self) -> None:
        """Clamping is what makes the trim above necessary, so it is pinned
        here rather than left as an implementation detail."""
        onto = rail(0.0, 10.0, 0.0)

        feet = _project(np.array([[20.0, 0.0, 0.0]]), onto)

        assert feet is not None
        assert feet[0][0] == pytest.approx(10.0)

    def test_a_degenerate_polyline_has_no_projection(self) -> None:
        onto = np.zeros((3, 3))

        assert _project(np.array([[1.0, 0.0, 1.0]]), onto) is None


class TestHeights:
    """Rails take the deck height of the road beside them, or are not drawn."""

    class _Segments:
        """The narrowest stand-in for `fares.Segments` this stage uses: a road
        whose deck height and distance from a station are each a number, or a
        function of the station's `x`."""

        def __init__(self, y, distance_m) -> None:
            self._y, self._distance_m = y, distance_m

        def nearest(self, x: float, z: float):
            y = self._y(x) if callable(self._y) else self._y
            distance_m = self._distance_m(x) if callable(self._distance_m) else self._distance_m
            return type("Snap", (), {"y": y, "distance_m": distance_m})()

    def test_stations_land_on_the_deck_plus_the_lift(self) -> None:
        points = rail(0.0, 20.0, 0.0)

        (lifted,) = _snap_heights(points, self._Segments(4.5, 3.0), 25.0, 0.02)

        assert np.allclose(lifted[:, 1], 4.52)
        assert np.allclose(lifted[:, [0, 2]], points[:, [0, 2]])

    def test_a_rail_with_no_road_near_it_is_not_drawn(self) -> None:
        points = rail(0.0, 20.0, 0.0)

        assert _snap_heights(points, self._Segments(4.5, 99.0), 25.0, 0.02) == []

    def test_a_rail_running_on_past_the_road_is_trimmed_and_not_dropped(self) -> None:
        """The regression: one station out of reach used to cost the whole rail,
        and a rail crossing the region's edge always has one."""
        points = rail(0.0, 40.0, 0.0)

        road = self._Segments(4.5, lambda x: 3.0 if x <= 20.0 else 99.0)

        (kept,) = _snap_heights(points, road, 25.0, 0.02)

        assert kept[0, 0] == 0.0
        assert kept[-1, 0] == 20.0

    def test_a_rail_is_never_drawn_across_a_station_with_no_road(self) -> None:
        """Two runs, not one bridged: the height in between would be a guess."""
        points = rail(0.0, 40.0, 0.0)
        road = self._Segments(4.5, lambda x: 99.0 if x == 20.0 else 3.0)

        runs = _snap_heights(points, road, 25.0, 0.02)

        assert [(run[0, 0], run[-1, 0]) for run in runs] == [(0.0, 15.0), (25.0, 40.0)]

    def test_a_long_segment_gains_stations_and_keeps_its_own(self) -> None:
        points = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [13.0, 0.0, 0.0]])

        stations = _stations(points, 4.0)

        assert np.diff(stations[:, 0]).max() <= 4.0
        assert all((stations == point).all(axis=1).any() for point in points)
        assert len(_stations(points, 50.0)) == len(points)

    def test_a_two_point_rail_follows_a_road_that_climbs_and_falls(self) -> None:
        """The regression: heights taken only at the source's own vertices put
        the chord under any road that rises between them."""
        points = np.array([[0.0, 0.0, 0.0], [100.0, 0.0, 0.0]])

        crest = self._Segments(lambda x: 1.0 - abs(x - 50.0) / 50.0, 3.0)

        (lifted,) = _snap_heights(_stations(points, 4.0), crest, 25.0, 0.02)

        # The chord between the two source vertices alone would sit at 0.02.
        assert lifted[:, 1].max() > 0.95


def slab(x0: float, x1: float, y: float, *, z0: float = -5.0, z1: float = 5.0) -> np.ndarray:
    """A level rectangle as two triangles, `(2, 3, 3)`."""
    a, b, c, d = (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)
    return np.array([[a, c, b], [a, d, c]], dtype=np.float64)


class TestDrawnSurface:
    """A strip lies on what the region draws, not on the centreline's height."""

    def test_the_highest_face_at_a_point_answers(self) -> None:
        faces = _Faces(np.concatenate([slab(0.0, 10.0, 4.0), slab(4.0, 6.0, 4.15)]))

        assert faces.top(5.0, 0.0, 4.0, 1.0) == pytest.approx(4.15)
        assert faces.top(2.0, 0.0, 4.0, 1.0) == pytest.approx(4.0)
        assert faces.top(50.0, 0.0, 4.0, 1.0) is None

    def test_ground_west_of_the_origin_is_found_in_its_own_cell(self) -> None:
        faces = _Faces(slab(-30.0, -20.0, 4.0))

        assert faces.top(-25.0, -1.0, 4.0, 1.0) == pytest.approx(4.0)
        assert faces.top(-25.0, -1.0, 4.0, 1.0, 0.07) == pytest.approx(4.0)

    def test_nothing_shipped_answers_nothing(self) -> None:
        assert _Faces(np.zeros((0, 3, 3))).top(5.0, 0.0, 4.0, 1.0, 0.07) is None

    def test_a_deck_overhead_is_outside_the_window(self) -> None:
        faces = _Faces(np.concatenate([slab(0.0, 10.0, 4.0), slab(0.0, 10.0, 9.5)]))

        assert faces.top(5.0, 0.0, 4.0, 1.0) == pytest.approx(4.0)

    def test_a_wall_is_not_something_to_lie_on(self) -> None:
        wall = np.array([[[5.0, 4.0, -5.0], [5.0, 4.0, 5.0], [5.01, 4.9, 0.0]]])
        faces = _Faces(np.concatenate([slab(0.0, 10.0, 4.0), wall]))

        assert faces.top(5.005, 0.0, 4.0, 1.0) == pytest.approx(4.0)

    def test_a_strip_beside_a_kerb_edge_is_reached_by_its_width(self) -> None:
        """The regression: a spine just clear of a lip has half its rail under it."""
        faces = _Faces(np.concatenate([slab(0.0, 10.0, 4.0), slab(0.0, 10.0, 4.15, z0=0.05)]))

        assert faces.top(5.0, 0.0, 4.0, 1.0) == pytest.approx(4.0)
        assert faces.top(5.0, 0.0, 4.0, 1.0, 0.07) == pytest.approx(4.15)

    def _road(self):
        return TestHeights._Segments(4.0, 3.0)

    def test_a_rail_crossing_a_kerb_clears_its_corner(self) -> None:
        """The regression: stations either side of a step drew the chord
        through it. Every point of the followed rail stands on or above what
        is under it, and the lift stays within a short span of the kerb."""
        faces = _Faces(np.concatenate([slab(-5.0, 45.0, 4.0), slab(17.3, 17.8, 4.15)]))

        def under(x: float, z: float, road_y: float) -> float:
            return faces.top(x, z, road_y, 1.0)

        followed = _follow(rail(0.0, 40.0, 0.0, step=4.0), self._road(), under)

        xs = np.arange(0.0, 40.0, 0.05)
        drawn = np.interp(xs, followed[:, 0], followed[:, 1])
        assert (drawn >= [under(x, 0.0, 4.0) for x in xs]).all()
        assert (drawn[(xs < 15.0) | (xs > 20.0)] == 4.0).all()

    def test_an_eased_rail_does_not_step_off_a_kerb(self) -> None:
        """The regression (`Q362`): a rail climbed a lip under it and dropped
        off its end. Eased, it is nowhere under what it rests on and nowhere
        falls faster than the ease."""
        faces = _Faces(np.concatenate([slab(-5.0, 45.0, 4.0), slab(17.0, 23.0, 4.3)]))

        def under(x: float, z: float, road_y: float) -> float:
            return faces.top(x, z, road_y, 1.0)

        stepped = _follow(rail(0.0, 40.0, 0.0, step=4.0), self._road(), under)
        eased = _follow(rail(0.0, 40.0, 0.0, step=4.0), self._road(), under, 2.0, 10.0)

        def steepest(run: np.ndarray) -> float:
            return float(np.abs(np.diff(run[:, 1]) / np.diff(run[:, 0])).max())

        assert steepest(stepped) > 0.25
        assert steepest(eased) == pytest.approx(0.02)
        xs = np.arange(0.0, 40.0, 0.05)
        assert (np.interp(xs, eased[:, 0], eased[:, 1]) >= [under(x, 0.0, 4.0) for x in xs]).all()
        assert eased[0, 1] == 4.0

    def test_an_ease_follows_the_street_not_the_datum(self) -> None:
        """A street steeper than the ease is the rail's own gradient."""
        hill = TestHeights._Segments(lambda x: 4.0 + 0.05 * x, 3.0)

        eased = _follow(
            rail(0.0, 40.0, 0.0, step=4.0), hill, lambda x, z, road_y: road_y, 2.0, 10.0
        )

        assert np.allclose(eased[:, 1], 4.0 + 0.05 * eased[:, 0])

    def test_a_plane_gains_no_station(self) -> None:
        """A gradient is not a step: the mesh grows only where the ground moves."""
        points = rail(0.0, 40.0, 0.0, step=4.0)

        followed = _follow(points, self._road(), lambda x, z, road_y: 4.0 + 0.05 * x)

        assert len(followed) == len(points)
        assert np.allclose(followed[:, 1], 4.0 + 0.05 * points[:, 0])

    def test_a_followed_run_keeps_its_ends_and_takes_its_lift(self) -> None:
        points = rail(0.0, 40.0, 0.0, step=4.0)

        (run,) = _snap_heights(points, self._road(), 25.0, 0.02, lambda x, z, road_y: road_y)

        assert run[0, 0] == 0.0
        assert run[-1, 0] == 40.0
        assert np.allclose(run[:, 1], 4.02)


class TestBuilder:
    def test_a_strip_carries_the_contract_material(self) -> None:
        builder = _Builder()
        left, right = rail(0.0, 10.0, 0.0), rail(0.0, 10.0, 1.0)

        builder.strip(
            left,
            right,
            colour=(1, 2, 3),
            along_m=np.arange(len(left), dtype=float),
            surface_class=TRAMWAY_CLASS_RAIL,
        )
        mesh = builder.build("tramway")

        assert mesh is not None
        assert mesh.material == TRAMWAY_MATERIAL
        assert mesh.triangle_count == 2 * (len(left) - 1)
        # U is a fraction across rather than the lane coordinate the carriageway
        # uses — a rail has no lanes.
        assert set(np.unique(mesh.uvs[:, 0])) == {0.0, 1.0}

    def test_every_triangle_faces_up(self) -> None:
        """⚠️ **The defect that made a correct tramway invisible.**

        `tramway.gdshader` is `cull_back`, so winding — not the normal
        attribute — decides whether anything is drawn. `mitres` offsets to the
        *left* of travel, and feeding the strip left-then-right winds every
        triangle to face the ground: the first build of this module put
        **5,111 of 5,112** triangles face-down. The geometry was right, the
        position was right, the material was right, and the city simply had no
        tramway in it. No check saw it and no frame said why.
        """
        builder = _Builder()
        spine = rail(0.0, 20.0, 0.0)
        _draw(builder, spine, 2.2, (1, 2, 3), TRAMWAY_CLASS_BED)
        mesh = builder.build("tramway")

        assert mesh is not None
        inverted, area = downward_facing(mesh)
        assert inverted == 0, f"{inverted} of {mesh.triangle_count} triangles face the ground"
        assert area == 0.0

    def test_the_class_channel_rides_in_uv2(self) -> None:
        """The shader cannot tell a rail from a bed any other way, and getting
        it from strip width would invert the day the two widths converged."""
        builder = _Builder()
        spine = rail(0.0, 20.0, 0.0)
        _draw(builder, spine, 2.2, (1, 2, 3), TRAMWAY_CLASS_BED)
        _draw(builder, spine, 0.14, (4, 5, 6), TRAMWAY_CLASS_RAIL)
        mesh = builder.build("tramway")

        assert mesh is not None
        assert set(np.unique(mesh.uv2[:, 0])) == {TRAMWAY_CLASS_BED, TRAMWAY_CLASS_RAIL}
        # ⚠️ Metres along ride in `TEXCOORD_1.y`, **not** `TEXCOORD_0.y`: Godot
        # compresses UV0 and leaves UV2 alone, and a contract read off the
        # compressed copy reported this tramway starting at -0.009 m.
        assert mesh.uv2[:, 1].max() == pytest.approx(20.0)

    def test_nothing_drawn_is_no_mesh_rather_than_an_empty_one(self) -> None:
        """A city whose estate publishes no tramway ships none, and `export.py`
        writes a null asset. An empty mesh would ship a file and a draw call."""
        assert _Builder().build("tramway") is None


class TestCells:
    """`tram.glb` is cut into plan cells so the engine can cull it (`Q284`)."""

    @staticmethod
    def _long_bed() -> MeshData:
        builder = _Builder()
        _draw(builder, rail(-50.0, 650.0, 10.0), 2.2, (1, 2, 3), TRAMWAY_CLASS_BED)
        mesh = builder.build("tramway")
        assert mesh is not None
        return mesh

    @staticmethod
    def _triangles(mesh: MeshData) -> set[tuple[tuple[float, ...], ...]]:
        corners = mesh.positions[mesh.triangles].round(6)
        return {tuple(tuple(corner) for corner in triangle) for triangle in corners.tolist()}

    def test_the_cells_are_the_uncut_mesh_triangle_for_triangle(self) -> None:
        """No triangle cut and no vertex moved: the inertness proof."""
        mesh = self._long_bed()
        cells = cut_cells(mesh, 300.0)

        assert [cell.name for cell in cells] == [
            "tramway_c-1_r0",
            "tramway_c0_r0",
            "tramway_c1_r0",
            "tramway_c2_r0",
        ]
        assert sum(cell.triangle_count for cell in cells) == mesh.triangle_count
        union = set().union(*(self._triangles(cell) for cell in cells))
        assert union == self._triangles(mesh)
        assert all(cell.material == TRAMWAY_MATERIAL for cell in cells)

    def test_a_triangle_goes_to_the_cell_of_its_centroid(self) -> None:
        for cell in cut_cells(self._long_bed(), 300.0):
            column = int(cell.name.split("_c")[1].split("_r")[0])
            centres = cell.triangle_centroids()[:, 0]
            assert np.all(np.floor(centres / 300.0) == column)


class TestConfig:
    """The block's own refusals, which are measurements rather than taste."""

    def test_a_tolerance_as_wide_as_the_gauge_is_refused(self, tmp_path) -> None:
        # At this width a rail pairs with the other *track's* near rail as
        # readily as with its own, and the bed is drawn across the four-foot of
        # neither.
        with pytest.raises(ValueError, match="pair_tolerance_m"):
            city_with(tmp_path, {**BLOCK, "pair_tolerance_m": GAUGE_M})

    def test_a_station_step_of_nothing_is_refused(self, tmp_path) -> None:
        with pytest.raises(ValueError, match="height_step_m"):
            city_with(tmp_path, {**BLOCK, "height_step_m": 0.0})

    def test_a_cell_of_no_size_is_refused(self, tmp_path) -> None:
        with pytest.raises(ValueError, match="cell_m"):
            city_with(tmp_path, {**BLOCK, "cell_m": 0.0})

    def test_a_rail_wider_than_its_bed_is_refused(self, tmp_path) -> None:
        with pytest.raises(ValueError, match="rail_width_m"):
            city_with(tmp_path, {**BLOCK, "rail_width_m": 3.0})

    def test_both_materials_are_resolved_through_the_table(self, tmp_path) -> None:
        """Names, not colours — hard rule 4, and the route by which
        `_check_every_material_is_used` counts them as referenced."""
        spec = city_with(tmp_path, BLOCK).tramway

        assert spec.rail_material.name == "kerb"
        assert spec.bed_material.name == "asphalt"

    def test_the_block_is_optional(self, tmp_path) -> None:
        """A city with no tramway in its estate declares none and builds as
        before — the same defaulted-is-the-contract rule as `podiums`."""
        assert city_with(tmp_path, None).tramway is None


class TestABedIsTestedAtStations:
    def test_a_long_span_past_its_partner_keeps_the_stretch_beside_it(self) -> None:
        """🔴 The source digitises a straight rail as two vertices. One end past its
        partner rejected the whole span at those vertices: Johnston Road lost 150 m
        of bed with both rails drawn (`P3-4`)."""
        city_spec = type("Spec", (), {"gauge_m": GAUGE_M, "pair_tolerance_m": TOLERANCE_M})()
        voter = np.array([[0.0, 0.0, 0.0], [100.0, 0.0, 0.0]])
        partner = np.array([[0.0, 0.0, GAUGE_M], [60.0, 0.0, GAUGE_M]])
        assert _track_centres(voter, partner, city_spec)[0] == []
        runs, rejected, _ = _track_centres(_stations(voter, 4.0), partner, city_spec)
        assert len(runs) == 1
        assert runs[0][0][-1, 0] == pytest.approx(60.0)
        assert rejected > 0
