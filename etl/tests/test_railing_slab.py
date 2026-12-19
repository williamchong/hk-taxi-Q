"""Railing tests: the fence's thickness and the stations it is drawn at (`Q112`).

Split from `test_railings.py`, whose plain helpers these use.
"""

from __future__ import annotations

import numpy as np
import pytest

from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.placements import Placement
from pipeline.railings import (
    RailingReport,
    Ribbon,
    _distinct,
    _facing,
    _folded,
    _unfold,
    _unit,
)
from tests.test_railings import (
    CLASS_ID,
    draw_run,
    drew,
    klass,
    panelled,
    ribbon,
    spec,
    straight,
)


class TestSlab:
    """The fence has thickness, and the thickness goes one way (`Q112`).

    Reported from the driving seat: *"the side fence has no width so it is not
    visible in some angle."* A zero-thickness sheet seen along its own length
    covers less than a pixel and the coverage shader dissolves the balusters
    into a uniform alpha, so the fence is simply not there — `Q58`'s
    failure-to-nothing on the layer whose whole job is to be a visible edge.
    """

    # A right-angle bend, so the road-side line and the far line have different
    # radii and therefore different arc lengths. On a straight run they are the
    # same number and a `u` taken from the wrong face would agree by accident.
    BEND = np.array([[0.0, 0.0, 100.0], [100.0, 0.0, 100.0], [100.0, 0.0, 200.0]], dtype=np.float64)

    @staticmethod
    def _mesh(side: str = NEARSIDE, edge: np.ndarray | None = None, **overrides):
        stands: list[Placement] = []
        fence = klass(**overrides)
        draw_run(
            stands,
            ribbon(straight(0.0, 100.0) if edge is None else edge),
            fence,
            side,
            0 if edge is not None else 10,
            199 if edge is not None else 89,
            "CRAIL1",
            spec().sample_m,
            RailingReport(),
        )
        return panelled(stands, fence)

    def test_a_thicker_fence_moves_only_its_far_face(self) -> None:
        """The measurement `Q78`'s rule at this layer reduces to.

        Doubling the thickness must leave the road-side face where it was and
        move nothing but the far one. An extrusion that centred itself on the
        registered line, or ran inward, would move both — and a fence 25 mm into
        the lane is one the player's wheel clips.
        """
        thin = self._mesh(thickness_m=0.05)
        thick = self._mesh(thickness_m=0.20)
        assert thin is not None and thick is not None
        for mesh, thickness in ((thin, 0.05), (thick, 0.20)):
            across = np.abs(mesh.positions[:, 2] - 100.0)
            assert across.min() == pytest.approx(5.6, abs=1e-6)
            assert across.max() == pytest.approx(5.6 + thickness, abs=1e-6)

    def test_the_far_face_carries_the_road_side_face_s_own_u(self) -> None:
        """Or the two sheets of balusters fall out of phase.

        `u` is metres along the run, and the shader cuts the pickets out of it.
        Measured on the far face's own arc length the two would differ by the
        ratio of their radii at every bend, and a 50 mm fence would draw its
        picket twice, half a baluster apart.
        """
        unit = _unit(klass())
        assert unit is not None
        foot = unit.uvs[:, 1] < 0.0
        near = foot & (unit.normals[:, 0] > 0.0)
        far = foot & (unit.normals[:, 0] < 0.0)
        assert near.sum() == far.sum() > 0
        # Face by face: the far face's `u` is the near face's, vertex for
        # vertex, on the panel every run is tiled from.
        assert np.allclose(unit.uvs[near][:, 0], unit.uvs[far][:, 0])
        # And on a bend the panels round the inside still carry the same `u`
        # as their own near face — a joint on each face at every `panel_m`.
        mesh = self._mesh(edge=self.BEND)
        assert mesh is not None
        assert sorted(set(np.round(mesh.uvs[:, 0], 6))) == [0.0, klass().panel_m]

    def test_the_cap_is_the_top_of_the_fence_along_its_whole_width(self) -> None:
        """`v` is metres above the deck, so the cap is at the height, twice.

        A cap given the panel's own `(-sink, height)` pair would be a vertical
        strip lying on its side, and it would take the shader's buried-skirt
        coverage on one of its two edges.
        """
        mesh = self._mesh()
        assert mesh is not None
        cap = np.isclose(mesh.normals[:, 1], 1.0, atol=1e-6)
        assert cap.sum() > 0
        assert np.allclose(mesh.uvs[cap][:, 1], klass().height_m, atol=1e-6)
        assert np.allclose(mesh.positions[cap][:, 1], klass().height_m, atol=1e-6)


class TestStations:
    """`Q112`'s two repairs, and what makes each of them a rule rather than a fix.

    🚫 Neither is keyed on `facing_away`'s own predicate. Dropping the triangles
    that fail it, or winding each quad to whatever normal it was handed, drive
    that counter to 0 **by construction** — `Q58`'s trap in the one check that
    can see this layer built backwards, and the tramway shipped 5,111 of 5,112
    triangles facing the ground exactly that way.
    """

    def test_two_stations_at_one_place_are_one_station(self) -> None:
        """A duplicated ribbon vertex puts two stations on one point.

        Drawn as a sheet that quad had no area and the collapse bar deleted it
        silently; drawn as a slab the two different facings pull its far rail
        apart and it becomes a panel standing across the fence.
        """
        plan = np.array([[0.0, 0.0], [0.0, 0.0], [2.0, 0.0], [2.0005, 0.0], [4.0, 0.0]])
        assert list(_distinct(plan, 0.01)) == [True, False, True, False, True]

    def test_the_first_station_is_always_its_own_place(self) -> None:
        """The run keeps the point it starts at; the merge walks forward."""
        plan = np.array([[7.0, 3.0], [7.0, 3.0]])
        assert list(_distinct(plan, 0.01)) == [True, False]

    def test_a_piece_with_no_extent_on_the_rail_is_refused_in_its_own_frame(self) -> None:
        """A piece whose every station is one place has no line to be drawn on.

        ⚠️ Counted apart from the slivers rather than folded into them: a sliver
        is a short piece of real fence and this is a piece with none at all, and
        the two would want opposite fixes. Reached here with a rail whose two
        vertices coincide, which is what a fully collapsed mitre looks like from
        `_station`'s side — 0 in Wan Chai, so this test is the only thing that
        holds the counter honest.
        """
        edge = straight(0.0, 100.0)
        drawn = ribbon(edge)
        point = drawn.fence[CLASS_ID][NEARSIDE][0]
        collapsed = Ribbon(
            points=drawn.points,
            middle=drawn.middle,
            fence={
                CLASS_ID: {
                    NEARSIDE: np.vstack([point, point]),
                    OFFSIDE: np.vstack([point, point]),
                }
            },
            along=drawn.along,
            hidden={},
            trim_start_m=0.0,
        )
        report = RailingReport()
        draw_run([], collapsed, klass(), NEARSIDE, 10, 89, "CRAIL1", spec().sample_m, report)
        assert drew(report).metres_dropped_collapsed == pytest.approx(80.0)
        assert drew(report).metres_dropped_sliver == 0.0
        assert drew(report).drawn_m == 0.0

    def test_a_step_across_its_own_centreline_is_a_fold(self) -> None:
        """The measurement that answers `Q112`, on a street running east.

        A step along the road tracks its centreline; a step across it is the
        offset having doubled back, which is what happens on the inside of a
        tight bend — `e530`'s CRAIL2 steps 0.44 m along the rail while spanning
        1.97 m of centreline at 78 degrees to it.
        """
        drawn = ribbon(straight(0.0, 100.0))
        at = np.array([10.0, 20.0, 30.0])
        along = np.array([[10.0, 105.6], [20.0, 105.6], [30.0, 105.6]])
        assert list(_folded(along, drawn, at, 45.0)) == [False, False]
        # ⚠️ Per step and not per run: this rail jumps across the road and then
        # recovers, and only the first step is the fold.
        jogged = np.array([[10.0, 105.6], [10.2, 108.0], [30.0, 105.6]])
        assert list(_folded(jogged, drawn, at, 45.0)) == [True, False]

    def test_a_station_with_no_unfolded_step_takes_a_facing_from_the_run(self) -> None:
        """`Q112`'s answer: a fence has continuity, and the fold does not.

        The run opens on the folded step, so its first station has no direction
        of its own at all — `e530`'s station 0 exactly. It takes the facing of
        the nearest station that has one, which is a measured direction copied
        from a real neighbour and can still disagree with the quad it is given
        to. That is what keeps `facing_away` a measurement.
        """
        drawn = ribbon(straight(0.0, 100.0))
        at = np.array([10.0, 20.0, 30.0])
        plan = np.array([[10.0, 105.6], [10.2, 108.0], [20.2, 108.0]])
        facing, folded, repaired = _unfold(_facing(plan, drawn, at), plan, drawn, at, 45.0)
        assert (folded, repaired) == (1, 1)
        assert np.allclose(facing[0], facing[1])

    def test_a_station_that_still_has_an_unfolded_step_keeps_its_own_facing(self) -> None:
        """🔴 **"Every step", not "any step", and the difference is measured.**

        A station that also bounds an unfolded step has a run direction of its
        own, and its own facing is the one the good panel beside it needs.
        Marking both ends of a folded step instead repaired `e642` CRAIL1's
        station 18 — whose facing was serving its own panel perfectly — and
        drove that panel's far face to **-0.55**.
        """
        drawn = ribbon(straight(0.0, 100.0))
        at = np.array([10.0, 20.0, 30.0, 40.0])
        plan = np.array([[10.0, 105.6], [20.0, 105.6], [20.2, 108.0], [30.2, 108.0]])
        before = _facing(plan, drawn, at)
        facing, folded, repaired = _unfold(before, plan, drawn, at, 45.0)
        assert (folded, repaired) == (0, 0)
        assert np.allclose(facing, before)

    def test_a_run_that_folds_end_to_end_keeps_the_facings_it_has(self) -> None:
        """No donor, so nothing is invented — and the two counters say so.

        `stations_folded` above `stations_unfolded` is how a run with nothing to
        copy from shows up, rather than as a silent no-op.
        """
        drawn = ribbon(straight(0.0, 100.0))
        at = np.array([10.0, 20.0])
        plan = np.array([[10.0, 105.6], [10.2, 108.0]])
        before = _facing(plan, drawn, at)
        facing, folded, repaired = _unfold(before, plan, drawn, at, 45.0)
        assert (folded, repaired) == (2, 0)
        assert np.allclose(facing, before)
