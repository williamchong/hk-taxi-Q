"""The railing join and the fence it draws (`P3-19`, opens `Q60`).

⚠️ **Every failure mode this stage has renders as a perfectly good fence**, so
none of these tests can be replaced by looking at the city. A railing moved to
the other kerb is a fence. A railing drawn across merged tarmac is a fence, and
it is the one the player crashes into. A railing whose registration quietly
doubled is a fence 3 m further out than the street it belongs to.

Four of them carry the weight:

- **the side**, asserted against `surface.mitres` itself rather than against a
  comment, for `test_kerbside.py`'s stated reason — the convention decides which
  kerb *every* fence in the city stands on, and mirrored it still renders;
- **the shift bar**, which is the whole price of `Q60`'s registration and the
  only thing standing between a plaza balustrade and a carriageway edge;
- **the buried kerb**, which is the guard that keeps a fence out of the middle
  of a merged dual carriageway;
- **the winding**, because under `cull_disabled` a flipped quad still draws.
"""

from __future__ import annotations

import numpy as np
import pytest

from pipeline.config import RailingClass, Railings, SourceLayer
from pipeline.drawnroad import Ribbon as Road
from pipeline.kerbside import NEARSIDE, OFFSIDE, merge_runs
from pipeline.placements import Placement, expanded
from pipeline.polyline import plan_lengths
from pipeline.railings import (
    ClassReport,
    RailingReport,
    Ribbon,
    _assign,
    _draw_run,
    _facing,
    _sides,
    _unit,
    _visible,
    facing_away,
    ribbons,
)
from pipeline.surface import mitres

# Far enough from the origin that nothing here clips on the region bounds, and
# far enough from them that a kerb is never outside the region.
WHOLE_WORLD = (10_000.0, 10_000.0)


# The class every fixture here draws. `Q61` splits the layer into three, and
# these tests are about the join and the geometry, which are the same code for
# all three — so one class is exercised and its `id` is the fence's, because
# that is the one whose published figures the docstrings quote.
CLASS_ID = "railings"


def klass(**overrides) -> RailingClass:
    """The Hong Kong fence class, which is what every published figure was measured at."""
    values = {
        "id": CLASS_ID,
        "line_types": ("CRAIL1",),
        "bridge_gap_m": 4.0,
        "min_run_m": 4.0,
        "station_m": 2.0,
        "height_m": 1.1,
        "base_sink_m": 0.25,
        "outset_m": 0.6,
        "thickness_m": 0.05,
        "panel_m": 2.0,
    }
    return RailingClass(**{**values, **overrides})


def spec(**overrides) -> Railings:
    """The Hong Kong tuning, with one class.

    Overrides naming a `RailingClass` field are routed to the class, so a test
    written before `Q61` split the block reads the same as it always did.
    """
    on_class = {
        name: overrides.pop(name)
        for name in list(overrides)
        if name in RailingClass.__dataclass_fields__
    }
    values = {
        "source": "traffic_aids",
        "member": None,
        "layer": SourceLayer(
            layer="DTAD_RAILING_LINE", fields={"line_type": "LINETYPE", "level": "ELEVATION"}
        ),
        "sample_m": 1.0,
        "max_offset_m": 12.0,
        "max_shift_m": 3.0,
        "min_station_gap_m": 0.01,
        "fold_tolerance_deg": 45.0,
        "bend_report_deg": 10.0,
        "classes": (klass(**on_class),),
    }
    return Railings(**{**values, **overrides})


def draw_run(*args, **overrides) -> None:
    """`_draw_run` with the block's shared bars filled in from `spec`.

    The floats below the class are the block's, so a call site states only
    what it varies — and a test that wants a different `min_station_gap_m` or
    `fold_tolerance_deg` passes one rather than restating them all.
    """
    bars = spec()
    overrides.setdefault("min_station_gap_m", bars.min_station_gap_m)
    overrides.setdefault("fold_tolerance_deg", bars.fold_tolerance_deg)
    overrides.setdefault("bend_report_deg", bars.bend_report_deg)
    _draw_run(*args, **overrides)


def panelled(stands: list[Placement], fence: RailingClass | None = None):
    """The fence as the engine draws it: the class's panel under every stand.

    `P5-5` made a run a list of stands rather than a strip, so a test that
    measures the geometry measures the expansion — which is exactly the mesh a
    merged build of the same panels would have been, and the only thing a
    frame shows.
    """
    fence = fence or klass()
    unit = _unit(fence)
    assert unit is not None
    return expanded({fence.id: unit}, stands, fence.id)


def drew(report: RailingReport) -> ClassReport:
    """The counters for the one class these fixtures draw."""
    return report.klass(CLASS_ID)


class _City:
    """The one thing `_assign` asks a `Config` for."""

    def region_high(self, region_id: str) -> tuple[float, float]:
        del region_id
        return WHOLE_WORLD


def straight(x0: float, x1: float, z: float = 100.0, half: float = 5.0) -> np.ndarray:
    """An edge polyline in game space, as `roads.py` publishes one: x, y, z."""
    return np.array([[x0, 0.0, z], [x1, 0.0, z]], dtype=np.float64)


def ribbon(edge: np.ndarray, classes=(), half: float = 5.0, **overrides) -> Ribbon:
    """One edge's drawn ribbon, built the way `railings.ribbons` builds it.

    Through `mitres` and the stage's own `_sides` rather than by writing the
    offset out here: those are what `surface.py` draws the carriageway edge with,
    and a fixture that computed its own would agree with a wrong stage.

    `classes` defaults to the one fence class; pass several and each gets its own
    standing line at its own `outset_m`, which is what `ribbons` does.
    """
    shaped = np.column_stack([edge, np.full(len(edge), half), np.full(len(edge), -half)])
    offsets = mitres(shaped)
    values = {
        "points": shaped,
        "middle": shaped[:, [0, 2]],
        "fence": {
            entry.id: _sides(shaped, offsets, entry.outset_m) for entry in (classes or (klass(),))
        },
        # `plan_lengths`, because that is what `railings.ribbons` uses — the
        # hand-written two-point version this fixture used to carry only
        # described a straight edge, and `TestFenceCoordinate` needs a bend.
        "along": plan_lengths(shaped),
        "hidden": {},
        "trim_start_m": 0.0,
    }
    return Ribbon(**{**values, **overrides})


def beside(x0: float, x1: float, z: float) -> np.ndarray:
    """A railing line in game plan coordinates: x, z."""
    return np.array([[x0, z], [x1, z]], dtype=np.float64)


def assign(lines, edges, drawn, **overrides) -> tuple[dict, RailingReport]:
    report = RailingReport()
    graph = {
        "edges": [
            {"id": edge_id, "polyline": polyline, "elevation_level": 0}
            for edge_id, polyline in edges
        ]
    }
    cells = _assign(lines, graph, drawn, spec(**overrides), _City(), "middle", report)
    return cells, report


def road(edge: np.ndarray, *, offset: float = 0.0, half: float = 5.0, kerbs=None) -> Road:
    """`drawnroad`'s reading of one edge. `kerbs` is `(at_t, left_m, right_m)`, the
    region's running kerb line; without it the road is the ribbon, `offset ± half`."""
    along = plan_lengths(edge)
    at_t, left, right = kerbs or (None, None, None)
    return Road(
        lanes=2,
        carriageway_m=2.0 * half,
        one_way=False,
        at=along / along[-1],
        half_width_m=np.full(len(edge), half),
        offset_m=np.full(len(edge), offset),
        plan=edge[:, [0, 2]],
        height_m=edge[:, 1],
        trim_start_m=0.0,
        trim_end_m=0.0,
        length_m=float(along[-1]),
        kerb_at_t=None if at_t is None else np.asarray(at_t, dtype=np.float64),
        kerb_left_m=None if left is None else np.asarray(left, dtype=np.float64),
        kerb_right_m=None if right is None else np.asarray(right, dtype=np.float64),
    )


def on_road(edge: np.ndarray, drawn_road: Road) -> Ribbon:
    """`railings.ribbons` itself, over one level-0 edge."""
    graph = {"edges": [{"id": 7, "polyline": edge.tolist(), "elevation_level": 0}]}
    surface = {"carriageway": [{"edge": 7, "trim_m": [0.0, 0.0]}]}
    return ribbons(graph, surface, spec(), {7: drawn_road})[7]


def across(edge: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Signed distance of plan points from a straight edge, nearside positive —
    against `surface.mitres` itself, as `TestSide` is."""
    return (points - edge[0, [0, 2]]) @ mitres(edge)[0]


class TestRoad:
    """The fence stands on the ROAD's kerb line, not `±half` about the centreline
    (`P3-35d`, `Q133`)."""

    def test_the_fence_stands_an_outset_past_the_roads_own_kerbs(self) -> None:
        edge = straight(0.0, 100.0)
        drawn = on_road(edge, road(edge, kerbs=([0.0, 1.0], [9.0, 9.0], [7.0, 7.0])))
        outset = klass().outset_m
        assert across(edge, drawn.fence[CLASS_ID][NEARSIDE]) == pytest.approx(9.0 + outset)
        assert across(edge, drawn.fence[CLASS_ID][OFFSIDE]) == pytest.approx(-7.0 - outset)

    def test_the_kerb_is_read_at_the_regions_dense_stations(self) -> None:
        """A straight street is two vertices, both in junction mouths: a walk
        stationed on them alone draws the line between two mouths."""
        edge = straight(0.0, 100.0)
        drawn = on_road(edge, road(edge, kerbs=([0.0, 0.5, 1.0], [9.0, 5.0, 9.0], [7.0, 7.0, 7.0])))
        assert len(drawn.points) == 3
        assert across(edge, drawn.fence[CLASS_ID][NEARSIDE])[1] == pytest.approx(
            5.0 + klass().outset_m
        )

    def test_a_kerb_station_at_a_published_vertex_is_not_a_second_station(self) -> None:
        """The same place and not the same float (`P3-35d5`): the step between
        them is too short to have a direction, and `boundary`'s backward test
        across one held 8.6 m of Causeway Bay `e10`'s fence on a point."""
        edge = np.array([[0.0, 0.0, 100.0], [50.0, 0.0, 100.0], [100.0, 0.0, 100.0]])
        beside_it = 0.5 + 0.0002 / 100.0
        kerbs = ([0.0, 0.25, beside_it, 1.0], [9.0] * 4, [7.0] * 4)
        drawn = on_road(edge, road(edge, kerbs=kerbs))
        assert drawn.along.tolist() == pytest.approx([0.0, 25.0, 50.0, 100.0])
        assert np.diff(drawn.along).min() >= spec().min_station_gap_m

    def test_two_kerb_stations_at_one_place_are_one(self) -> None:
        edge = straight(0.0, 100.0)
        kerbs = ([0.0, 0.5, 0.5 + 0.0002 / 100.0, 1.0], [9.0] * 4, [7.0] * 4)
        assert len(on_road(edge, road(edge, kerbs=kerbs)).points) == 3

    def test_the_fence_line_is_not_held_still_inside_a_tight_corner(self) -> None:
        """A right angle with 9 m of road inside it. `surface.boundary` pins the
        inside rail for a kerb's width past the corner, which a polygon needs
        and a fence does not: every station stands at its own offset."""
        edge = np.array([[0.0, 0.0, 100.0], [50.0, 0.0, 100.0], [50.0, 0.0, 50.0]])
        at_t = np.linspace(0.0, 1.0, 51)
        turns_left = mitres(edge)[1] @ (edge[0, [0, 2]] - edge[1, [0, 2]]) > 0.0
        near, off = (9.0, 1.0) if turns_left else (1.0, 9.0)
        drawn = on_road(edge, road(edge, kerbs=(at_t, [near] * 51, [off] * 51)))
        inside = drawn.fence[CLASS_ID][NEARSIDE if turns_left else OFFSIDE]
        assert (np.linalg.norm(np.diff(inside, axis=0), axis=1) > 0.0).all()
        reach = (9.0 if turns_left else -9.0) + (1 if turns_left else -1) * klass().outset_m
        expected = drawn.points[:, [0, 2]] + mitres(drawn.points) * reach
        assert inside == pytest.approx(expected)

    def test_with_no_kerb_line_the_road_is_the_drawn_ribbon(self) -> None:
        """`offset ± half`, never `±half` (`Q106`)."""
        edge = straight(0.0, 100.0)
        drawn = on_road(edge, road(edge, offset=2.0))
        outset = klass().outset_m
        assert across(edge, drawn.fence[CLASS_ID][NEARSIDE]) == pytest.approx(7.0 + outset)
        assert across(edge, drawn.fence[CLASS_ID][OFFSIDE]) == pytest.approx(-3.0 - outset)

    def test_a_fence_between_the_centreline_and_the_middle_takes_the_kerb_behind_it(self) -> None:
        """A road lying 4 m to 12 m nearside of its centreline: a fence surveyed
        5 m out is on the centreline's nearside and at the road's OFF kerb."""
        edge = straight(0.0, 100.0)
        drawn = on_road(edge, road(edge, kerbs=([0.0, 1.0], [12.0, 12.0], [-4.0, -4.0])))
        surveyed = edge[:, [0, 2]] + mitres(edge) * 5.0
        line = beside(10.0, 90.0, float(surveyed[0, 1]))

        cells, report = assign([(line, "CRAIL1")], [(7, edge)], {7: drawn})
        assert {side for _, _, side in cells} == {OFFSIDE}
        # From 5.0 to an outset inside the off kerb at 4.0.
        assert max(drew(report).shift_m) == pytest.approx(1.0 + klass().outset_m)

    def test_a_fence_faces_the_road_and_not_the_centreline(self) -> None:
        """On that road the off fence stands between the centreline and the
        traffic, so "toward the centreline" is away from the road."""
        edge = straight(0.0, 100.0)
        drawn = on_road(edge, road(edge, kerbs=([0.0, 1.0], [12.0, 12.0], [-4.0, -4.0])))
        plan = drawn.fence[CLASS_ID][OFFSIDE]
        facing = _facing(plan, drawn, drawn.along)
        assert (facing[:, [0, 2]] @ mitres(edge)[0] > 0.99).all()


class TestSide:
    def test_the_nearside_is_the_side_mitres_puts_u_zero_on(self) -> None:
        """The assertion that cannot drift.

        `surface.mitres` offsets one half-width to the left of travel and
        `_draw_edge` gives that rail `U = 0`. A railing beyond that rail must
        come back as the nearside — checked against that *code*, so a flipped
        offset fails here on the same day rather than mirroring every fence in
        the city.
        """
        edge = straight(0.0, 100.0)
        rail = edge[:, [0, 2]] + mitres(edge) * 5.0
        kerb_z = 100.0 + (float(rail[0, 1]) - 100.0) * 1.1

        cells, _ = assign(
            [(beside(10.0, 90.0, kerb_z), "CRAIL1")],
            [(7, edge)],
            {7: ribbon(edge)},
        )
        assert {side for _, _, side in cells} == {NEARSIDE}

    def test_a_railing_on_the_other_kerb_is_the_offside(self) -> None:
        edge = straight(0.0, 100.0)
        rail = edge[:, [0, 2]] - mitres(edge) * 5.0
        kerb_z = 100.0 + (float(rail[0, 1]) - 100.0) * 1.1

        cells, _ = assign(
            [(beside(10.0, 90.0, kerb_z), "CRAIL1")],
            [(7, edge)],
            {7: ribbon(edge)},
        )
        assert {side for _, _, side in cells} == {OFFSIDE}


class TestShiftBar:
    """`Q60`'s price, and the guard on it.

    The published railing sits at the *real* kerb; the drawn one sits at the
    widened one. The difference is what `max_shift_m` bounds, and a railing far
    enough out to be a plaza balustrade is refused rather than dragged onto a
    carriageway edge it was never near.
    """

    def test_a_railing_near_the_drawn_kerb_is_kept(self) -> None:
        edge = straight(0.0, 100.0)
        # The fence line stands at half-width plus outset — 5.6 m. A railing at
        # 4.0 m moves 1.6 m, inside the 3.0 m bar.
        cells, report = assign(
            [(beside(10.0, 90.0, 104.0), "CRAIL1")],
            [(7, edge)],
            {7: ribbon(edge)},
        )
        assert drew(report).samples_over_shift == 0
        assert cells

    def test_a_railing_too_far_from_the_drawn_kerb_is_refused(self) -> None:
        edge = straight(0.0, 100.0)
        # 11.0 m off the centreline is inside `max_offset_m` and 5.4 m from the
        # fence line — a railing this stage must not claim is a kerb railing.
        cells, report = assign(
            [(beside(10.0, 90.0, 111.0), "CRAIL1")],
            [(7, edge)],
            {7: ribbon(edge)},
        )
        assert drew(report).samples_over_shift == 80
        assert cells == {}

    def test_the_shift_is_recorded_over_the_samples_it_then_refuses(self) -> None:
        """`Q58`'s tell: a distribution confined to its own filter says nothing.

        `shift_m` is appended before `max_shift_m` is applied, so its `n`
        exceeds what was drawn. Move that append below the guard and every
        percentile is bounded by the bar by construction — which is exactly the
        defect review caught in `arrows.py`'s `axis_residual_deg`.
        """
        edge = straight(0.0, 100.0)
        _, report = assign(
            [(beside(10.0, 90.0, 111.0), "CRAIL1")],
            [(7, edge)],
            {7: ribbon(edge)},
        )
        assert len(drew(report).shift_m) == 80
        assert max(drew(report).shift_m) > spec().max_shift_m


class TestBuriedKerb:
    """The guard that keeps a fence off the middle of the road.

    A 1.6x-widened opposed pair merges into one surface and `surface.py` stops
    drawing the swallowed kerbs. A railing joined to one of those is a fence
    standing in traffic, and it is 11.1% of the region's railing metres.
    """

    def test_a_range_clear_of_every_buried_stretch_survives_whole(self) -> None:
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, hidden={NEARSIDE: [[60.0, 80.0]]})
        assert _visible(drawn, NEARSIDE, 10.0, 50.0) == [(10.0, 50.0)]

    def test_a_range_across_a_buried_stretch_is_cut_in_two(self) -> None:
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, hidden={NEARSIDE: [[40.0, 60.0]]})
        assert _visible(drawn, NEARSIDE, 10.0, 90.0) == [(10.0, 40.0), (60.0, 90.0)]

    def test_a_range_wholly_inside_a_buried_stretch_draws_nothing(self) -> None:
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, hidden={NEARSIDE: [[0.0, 100.0]]})
        assert _visible(drawn, NEARSIDE, 10.0, 90.0) == []

    def test_the_other_side_of_the_same_edge_is_untouched(self) -> None:
        """The mask is per side, and reading it per edge would bury both kerbs.

        An opposed pair buries the kerbs that face each other and leaves the two
        outer ones standing — which is exactly where the railings a driver sees
        actually are.
        """
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, hidden={NEARSIDE: [[0.0, 100.0]]})
        assert _visible(drawn, OFFSIDE, 10.0, 90.0) == [(10.0, 90.0)]

    def test_a_buried_stretch_is_reported_in_metres_not_silently_dropped(self) -> None:
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, hidden={NEARSIDE: [[40.0, 60.0]]})
        report = RailingReport()
        draw_run([], drawn, klass(), NEARSIDE, 10, 89, "CRAIL1", spec().sample_m, report)
        assert drew(report).metres_on_buried_kerb == pytest.approx(20.0)
        assert drew(report).drawn_m == pytest.approx(60.0)


class TestWinding:
    """Under `cull_disabled` a flipped quad still draws — lit from behind.

    So the winding is checked against the normal each vertex was given, which is
    the direction that looks at the carriageway. `railings.json` publishes this
    as `facing_away` and it must be 0 (`Q58`).
    """

    @pytest.mark.parametrize("side", [NEARSIDE, OFFSIDE])
    def test_every_quad_is_wound_toward_the_road(self, side: str) -> None:
        edge = straight(0.0, 100.0)
        stands: list[Placement] = []
        draw_run(
            stands, ribbon(edge), klass(), side, 10, 89, "CRAIL1", spec().sample_m, RailingReport()
        )
        mesh = panelled(stands)
        assert mesh is not None
        assert facing_away(mesh) == 0
        # The panel itself, which is where the stage asks the question: a stand
        # turns winding and normal together, so the unit's answer is the city's.
        assert facing_away(_unit(klass())) == 0

    @pytest.mark.parametrize("side", [NEARSIDE, OFFSIDE])
    def test_the_normal_points_across_the_fence_at_the_centreline(self, side: str) -> None:
        """Not merely consistent — pointing the right way.

        `facing_away` compares winding against the normal, so a mesh built with
        *both* reversed would pass it. This is the second half: the road-side
        face's normal is the direction from the fence back to the road, and on a
        street running east that is `+Z` for the nearside fence and `-Z` for the
        offside one.

        ⚠️ **Three faces since `Q112`, and the test names all three** — road
        side, far side and cap. A slab whose far face also looked at the road
        would pass `facing_away` on half its triangles and be a fence with two
        fronts.
        """
        edge = straight(0.0, 100.0)
        stands: list[Placement] = []
        draw_run(
            stands, ribbon(edge), klass(), side, 10, 89, "CRAIL1", spec().sample_m, RailingReport()
        )
        mesh = panelled(stands)
        assert mesh is not None
        road = 1.0 if side == NEARSIDE else -1.0
        cap = np.isclose(mesh.normals[:, 1], 1.0, atol=1e-6)
        panel = ~cap
        assert np.allclose(mesh.normals[cap][:, [0, 2]], 0.0, atol=1e-6)
        assert np.allclose(mesh.normals[panel][:, 1], 0.0, atol=1e-6)
        assert np.allclose(np.abs(mesh.normals[panel][:, 2]), 1.0, atol=1e-6)
        # Both senses are present and neither is empty: a slab that lost its far
        # face, or drew it facing the road, fails here rather than in a frame.
        looking = mesh.normals[panel][:, 2]
        assert np.isclose(looking, road).sum() > 0
        assert np.isclose(looking, -road).sum() > 0
        assert cap.sum() > 0


class TestFence:
    def test_the_fence_stands_outside_the_drawn_carriageway_edge(self) -> None:
        """`outset_m` puts it behind the kerb strip, not on the lane.

        A fence *on* the carriageway edge is one the player's wheel clips while
        driving in lane, and the kerb `surface.py` draws is 0.5 m wide.
        """
        edge = straight(0.0, 100.0)
        stands: list[Placement] = []
        draw_run(
            stands,
            ribbon(edge),
            klass(),
            NEARSIDE,
            10,
            89,
            "CRAIL1",
            spec().sample_m,
            RailingReport(),
        )
        mesh = panelled(stands)
        assert mesh is not None
        across = np.abs(mesh.positions[:, 2] - 100.0)
        # 🔴 **`Q112`'s outward-only rule, and this is what pins it.** The
        # road-side face is still exactly where `_station` registered it, and
        # the thickness went the other way — so `outset_m` still means what it
        # says and nothing on this layer can creep toward the traffic
        # (`Q78`'s one-way correction). An inward or centred extrusion puts
        # steel at 5.575 or 5.55 and fails here.
        assert across.min() == pytest.approx(5.6, abs=1e-6)
        assert across.max() == pytest.approx(5.6 + klass().thickness_m, abs=1e-6)
        assert np.isin(np.round(across, 6), [5.6, round(5.6 + klass().thickness_m, 6)]).all()

    def test_a_survey_on_both_sides_of_the_fence_line_draws_one_straight_fence(self) -> None:
        """Every sample is pushed to `outset_m` past the kerb, never only the
        ones inside it (`Q78`).

        The signs and lamps clamp a post outward only and leave one already
        outside where it stands, because a post is a point. A fence is a run:
        the same rule here would follow every sample past the line and zigzag a
        straight street's fence. This survey zigzags between 4.0 m and 7.0 m
        about the 5.6 m line, all inside `max_shift_m`, and the fence is straight.
        """
        edge = straight(0.0, 100.0)
        survey = np.array(
            [[x, 104.0 if i % 2 == 0 else 107.0] for i, x in enumerate(range(10, 91, 10))]
        )
        drawn = {7: ribbon(edge)}
        cells, report = assign([(survey, "CRAIL1")], [(7, edge)], drawn)
        assert drew(report).samples_over_shift == 0
        stands: list[Placement] = []
        for (_edge, _klass, side), found in cells.items():
            for start, stop, code in merge_runs(found, spec().sample_m, klass().bridge_gap_m):
                draw_run(
                    stands, drawn[7], klass(), side, start, stop, code, spec().sample_m, report
                )
        mesh = panelled(stands)
        assert mesh is not None
        across = np.round(np.abs(mesh.positions[:, 2] - 100.0), 6)
        assert np.isin(across, [5.6, round(5.6 + klass().thickness_m, 6)]).all()

    def test_the_fence_is_as_tall_as_it_was_authored_and_sinks_below_the_road(self) -> None:
        edge = straight(0.0, 100.0)
        stands: list[Placement] = []
        draw_run(
            stands,
            ribbon(edge),
            klass(),
            NEARSIDE,
            10,
            89,
            "CRAIL1",
            spec().sample_m,
            RailingReport(),
        )
        mesh = panelled(stands)
        assert mesh is not None
        assert mesh.positions[:, 1].min() == pytest.approx(-0.25)
        assert mesh.positions[:, 1].max() == pytest.approx(1.1)

    def test_a_run_past_the_ribbons_end_is_clipped_rather_than_drawn(self) -> None:
        """The ribbon stops short of the junction; the cap fills the middle.

        A fence drawn past that point crosses the junction mouth, standing on
        tarmac that has no kerb at all.
        """
        edge = straight(0.0, 100.0)
        report = RailingReport()
        draw_run([], ribbon(edge), klass(), NEARSIDE, 80, 139, "CRAIL1", spec().sample_m, report)
        assert drew(report).metres_outside_ribbon == pytest.approx(40.0)
        assert drew(report).drawn_m == pytest.approx(20.0)

    def test_metres_bridged_counts_the_fence_the_source_never_published(self) -> None:
        """The one part of `drawn_m` this stage invents.

        `merge_runs` bridges gaps up to `bridge_gap_m`, so a fence crosses them
        with nothing underneath it in the source. Right — a break shorter than a
        car is a digitising artefact — but it is invention, and until it was
        counted the region's numbers were out by 400 m with nothing saying why.
        """
        edge = straight(0.0, 100.0)
        occupied = {cell: {"CRAIL1": 1} for cell in list(range(10, 20)) + list(range(23, 40))}
        report = RailingReport()
        draw_run(
            [],
            ribbon(edge),
            klass(),
            NEARSIDE,
            10,
            39,
            "CRAIL1",
            spec().sample_m,
            report,
            occupied,
        )
        # Cells 20, 21 and 22 carried no sample and were bridged.
        assert drew(report).metres_bridged == pytest.approx(3.0)
        assert drew(report).drawn_m == pytest.approx(30.0)

    def test_nothing_is_bridged_when_every_cell_carried_a_sample(self) -> None:
        edge = straight(0.0, 100.0)
        occupied = {cell: {"CRAIL1": 1} for cell in range(10, 40)}
        report = RailingReport()
        draw_run(
            [],
            ribbon(edge),
            klass(),
            NEARSIDE,
            10,
            39,
            "CRAIL1",
            spec().sample_m,
            report,
            occupied,
        )
        assert drew(report).metres_bridged == 0.0

    def test_a_run_shorter_than_a_car_is_a_post_and_is_dropped(self) -> None:
        edge = straight(0.0, 100.0)
        report = RailingReport()
        draw_run([], ribbon(edge), klass(), NEARSIDE, 10, 11, "CRAIL1", spec().sample_m, report)
        assert drew(report).runs_dropped == 1
        assert drew(report).metres_dropped_short == pytest.approx(2.0)
        assert drew(report).drawn_m == 0.0


class TestTrims:
    def test_a_run_is_measured_along_the_published_polyline_and_drawn_along_the_ribbon(
        self,
    ) -> None:
        """The frame shift that would be silent.

        `SideIndex` measures `along_m` in `roadgraph.json`'s frame; the ribbon
        starts `trim_m[0]` further on. Forget the conversion and every fence in
        the city slides by a junction trim — a median 3.3 m in this region — and
        still looks like a fence.
        """
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge, trim_start_m=10.0)
        report = RailingReport()
        draw_run([], drawn, klass(), NEARSIDE, 20, 39, "CRAIL1", spec().sample_m, report)
        # Cells 20..39 are 20-40 m along the published polyline, so 10-30 m
        # along a ribbon trimmed by 10.
        assert drew(report).drawn_m == pytest.approx(20.0)
        assert drew(report).metres_outside_ribbon == pytest.approx(0.0)


class TestFenceCoordinate:
    """`TEXCOORD_0` is `(metres along the fence, metres above the deck)` (`Q61`).

    ⚠️ **Nothing downstream can check this and everything downstream depends on
    it.** `railings.gdshader` cuts every baluster, post and rail out of these two
    numbers, so a `v` measured from the wrong datum puts the top rail underground
    and a `u` measured along the wrong line gives the fence a limp around every
    corner — and both render as a fence.
    """

    def test_v_is_the_authored_height_and_sink_measured_from_the_deck(self) -> None:
        """Exactly two planes, and they are the authored figures rather than a fraction."""
        stands: list[Placement] = []
        draw_run(
            stands,
            ribbon(straight(0.0, 100.0)),
            klass(),
            NEARSIDE,
            10,
            89,
            "CRAIL1",
            spec().sample_m,
            RailingReport(),
        )
        mesh = panelled(stands)
        assert mesh is not None
        assert sorted(set(np.round(mesh.uvs[:, 1], 6))) == [-0.25, 1.1]

    def test_v_follows_the_class_rather_than_the_fence(self) -> None:
        """A shorter class is shorter in the coordinate too, not just in the mesh."""
        stands: list[Placement] = []
        low = klass(height_m=0.85, base_sink_m=0.1)
        draw_run(
            stands,
            ribbon(straight(0.0, 100.0)),
            low,
            NEARSIDE,
            10,
            89,
            "CRAIL1",
            spec().sample_m,
            RailingReport(),
        )
        mesh = panelled(stands, low)
        assert mesh is not None
        assert sorted(set(np.round(mesh.uvs[:, 1], 6))) == [-0.1, 0.85]

    def test_u_runs_the_width_of_each_panel_and_the_panels_count_the_fence_line(self) -> None:
        """The assertion that catches the limp, in its `P5-5` form.

        On a bend the fence line and the centreline differ by the ratio of their
        radii. A run is tiled along the *fence line*, so a nearside fence round
        the outside of this corner lays more panels than the centreline's own
        length would — and `u` runs `0 .. panel_m` inside every panel, which is
        what puts a post on each joint. Tiled by centreline distance instead,
        the pickets would stretch round the corner and the joints would miss
        their posts, and both would render as a fence.
        """
        edge = np.array(
            [[0.0, 0.0, 100.0], [100.0, 0.0, 100.0], [100.0, 0.0, 200.0]], dtype=np.float64
        )
        stands: list[Placement] = []
        report = RailingReport()
        draw_run(stands, ribbon(edge), klass(), NEARSIDE, 0, 199, "CRAIL1", spec().sample_m, report)
        mesh = panelled(stands)
        assert mesh is not None
        assert sorted(set(np.round(mesh.uvs[:, 0], 6))) == [0.0, klass().panel_m]
        # The fence line round the outside of the bend is longer than the 200 m
        # centreline by more than a panel, and the panel count says so.
        assert drew(report).drawn_m > 200.0 + klass().panel_m
        assert drew(report).panels == len(stands) == drew(report).drawn_m / klass().panel_m


class TestClasses:
    """The layer draws more than one kind of thing, and they must not merge (`Q61`)."""

    def test_two_classes_on_one_kerb_stay_two_runs(self) -> None:
        """⚠️ Pooled into one cell they would be drawn once, at one height.

        A bollard row and a railing are published along the same kerb often
        enough that this is the ordinary case, not a corner. Keyed apart they
        stay two runs; keyed together the second silently becomes the first.
        """
        edge = straight(0.0, 100.0)
        fence = klass()
        posts = klass(id="bollards", line_types=("bollard0",), min_run_m=1.0, height_m=0.85)
        report = RailingReport()
        cells = _assign(
            [(beside(10.0, 90.0, 104.0), "CRAIL1"), (beside(10.0, 90.0, 104.0), "bollard0")],
            {"edges": [{"id": 7, "polyline": edge, "elevation_level": 0}]},
            {7: ribbon(edge, classes=(fence, posts))},
            spec(classes=(fence, posts)),
            _City(),
            "middle",
            report,
        )

        assert {class_id for _, class_id, _ in cells} == {"railings", "bollards"}
        assert report.klass("railings").metres_deduped == pytest.approx(80.0)
        assert report.klass("bollards").metres_deduped == pytest.approx(80.0)

    def test_each_class_is_priced_against_its_own_outset(self) -> None:
        """The shift is per class, because the classes stand in different places."""
        edge = straight(0.0, 100.0)
        fence = klass()
        far = klass(id="bollards", line_types=("bollard0",), outset_m=2.6)
        report = RailingReport()
        _assign(
            [(beside(10.0, 90.0, 104.0), "CRAIL1"), (beside(10.0, 90.0, 104.0), "bollard0")],
            {"edges": [{"id": 7, "polyline": edge, "elevation_level": 0}]},
            {7: ribbon(edge, classes=(fence, far))},
            spec(classes=(fence, far)),
            _City(),
            "middle",
            report,
        )
        # The railing stands at 5.6 m and the bollard at 7.6 m, so a line at
        # 4.0 m moves 1.6 m for one and 3.6 m for the other.
        assert max(report.klass("railings").shift_m) == pytest.approx(1.6)
        assert max(report.klass("bollards").shift_m) == pytest.approx(3.6)
