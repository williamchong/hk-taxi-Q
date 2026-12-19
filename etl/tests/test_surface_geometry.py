"""Road-surface tests: the geometry helpers on their own.

Polylines, mitres, boundaries, the hull, the drawn surface and the half
widths, each without a region. `test_surface.py` builds one.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from pipeline.drawnsurface import DrawnSurface, _fans_thin
from pipeline.polyline import plan_lengths
from pipeline.surface import (
    MARKING_CLASS_CAP,
    MARKING_CLASS_CARRIAGEWAY,
    _Builder,
    _half_widths,
    _Marking,
    _on_structure_length_m,
    boundary,
    dedupe,
    hull,
    mitres,
    trim,
)
from tests.helpers import ribbon_of
from tests.test_surface import _edge


def _line(*points: tuple[float, float, float]) -> np.ndarray:
    return np.array(points, dtype=np.float64)


class TestPolyline:
    def test_plan_length_ignores_height(self) -> None:
        """A ramp is offset by its footprint, not by its travel: a 3-4-5 climb
        is three metres of road to lay kerbs along."""
        line = _line((0.0, 0.0, 0.0), (3.0, 4.0, 0.0))
        assert plan_lengths(line)[-1] == pytest.approx(3.0)

    def test_repeated_vertices_are_dropped(self) -> None:
        line = _line((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (10.0, 0.0, 0.0))
        assert len(dedupe(line)) == 2

    def test_trimming_cuts_from_both_ends(self) -> None:
        line = _line((0.0, 0.0, 0.0), (100.0, 0.0, 0.0))
        cut = trim(line, 10.0, 25.0)

        assert cut[0][0] == pytest.approx(10.0)
        assert cut[-1][0] == pytest.approx(75.0)

    def test_a_trimmed_ramp_keeps_its_gradient(self) -> None:
        """The cut point is interpolated in Y as well as in plan, so trimming a
        junction off a slope does not flatten what is left."""
        line = _line((0.0, 0.0, 0.0), (100.0, 10.0, 0.0))
        assert trim(line, 20.0, 0.0)[0][1] == pytest.approx(2.0)

    def test_trims_that_meet_leave_nothing(self) -> None:
        line = _line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0))
        assert len(trim(line, 6.0, 6.0)) == 0


class TestMitres:
    def test_a_straight_line_offsets_by_one(self) -> None:
        offsets = mitres(_line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (20.0, 0.0, 0.0)))
        np.testing.assert_allclose(np.hypot(*offsets.T), 1.0)

    def test_the_offset_points_left_of_travel(self) -> None:
        """Not a free convention. `TEXCOORD_0` is a lane coordinate measured
        from the nearside kerb and Hong Kong drives on the left, so a flipped
        sign here mirrors every asymmetric marking the shader will draw.

        Left of travel in a Y-up right-handed frame is `up x forward`.
        """
        forward = np.array([1.0, 0.0, 0.0])
        expected = np.cross([0.0, 1.0, 0.0], forward)[[0, 2]]

        offsets = mitres(_line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0)))
        np.testing.assert_allclose(offsets[0], expected)

    def test_a_right_angle_lengthens_the_corner(self) -> None:
        """The mitre is longer than the half-width by `1 / cos(half the turn)`,
        which for a square corner is the diagonal of a unit square."""
        offsets = mitres(_line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 0.0, 10.0)))
        assert np.hypot(*offsets[1]) == pytest.approx(np.sqrt(2.0))

    def test_the_joint_closes(self) -> None:
        """The property the whole mitre exists for: the two quads meeting at a
        bend share their edge exactly, so the ribbon has no notch outside it."""
        line = _line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (20.0, 0.0, 10.0))
        offsets = mitres(line)
        corner = line[1][[0, 2]] + offsets[1] * 4.0

        for start, end in ((line[0], line[1]), (line[1], line[2])):
            span = (end - start)[[0, 2]]
            side = np.array([span[1], -span[0]]) / np.hypot(*span)
            # The corner sits on both segments' offset lines at once.
            assert np.dot(corner - start[[0, 2]], side) == pytest.approx(4.0)

    def test_a_hairpin_is_clamped_rather_than_sent_to_infinity(self) -> None:
        line = _line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 0.0, 0.01))
        assert np.hypot(*mitres(line)[1]) < 5.0


class TestBoundary:
    def test_a_straight_road_offsets_exactly(self) -> None:
        """A positive offset is the nearside boundary, so travel along +X puts
        it at -Z."""
        line = _line((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (20.0, 0.0, 0.0))
        edge = boundary(line, mitres(line), 3.0)

        np.testing.assert_allclose(edge[:, 1], -3.0)
        np.testing.assert_allclose(edge[:, 0], [0.0, 10.0, 20.0])

    def test_a_corner_tighter_than_the_road_never_runs_backwards(self) -> None:
        """A slip road off Hung Hing Road loops at a 5 m radius while the
        widened carriageway is 10.2 m across. The naive inner offset crosses
        itself there, which renders as an inverted sliver and leaves a notch in
        the collider."""
        angles = np.linspace(0.0, np.pi, 24)
        line = np.column_stack([5.0 * np.cos(angles), np.zeros(24), 5.0 * np.sin(angles)])
        step = np.diff(line[:, [0, 2]], axis=0)

        for across in (5.12, -5.12):
            edge = boundary(line, mitres(line), across)
            assert ((np.diff(edge, axis=0) * step).sum(axis=1) >= 0.0).all()

    def test_the_outer_side_of_that_corner_is_untouched(self) -> None:
        """Only the inside of a tight bend has no offset curve. Clamping both
        sides would narrow a road that has done nothing wrong."""
        angles = np.linspace(0.0, np.pi, 24)
        line = np.column_stack([5.0 * np.cos(angles), np.zeros(24), 5.0 * np.sin(angles)])

        outer = boundary(line, mitres(line), -4.0)
        # Every vertex keeps its full offset from the centreline — the mitre
        # pushes the corners slightly beyond it, and nothing is held back.
        assert (np.linalg.norm(outer - line[:, [0, 2]], axis=1) >= 4.0 - 1e-9).all()
        assert (np.linalg.norm(np.diff(outer, axis=0), axis=1) > 0.0).all()


class TestHull:
    def test_a_square_keeps_its_four_corners(self) -> None:
        points = np.array([[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [4.0, 0.0, 4.0], [0.0, 0.0, 4.0]])
        assert len(hull(points)) == 4

    def test_an_interior_point_is_dropped(self) -> None:
        points = np.array(
            [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [4.0, 0.0, 4.0], [0.0, 0.0, 4.0], [2.0, 0.0, 2.0]]
        )
        assert len(hull(points)) == 4

    def test_collinear_points_make_no_polygon(self) -> None:
        points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
        assert len(hull(points)) < 3

    def test_height_comes_along(self) -> None:
        """A cap on a slope follows it rather than flattening the junction."""
        points = np.array([[0.0, 1.0, 0.0], [4.0, 2.0, 0.0], [4.0, 3.0, 4.0], [0.0, 4.0, 4.0]])
        assert set(np.round(hull(points)[:, 1], 3)) == {1.0, 2.0, 3.0, 4.0}


def _plan_area(ring: np.ndarray) -> float:
    """Half the shoelace, unsigned, over `(n, 2)` plan corners."""
    return 0.5 * abs(
        float(
            np.dot(ring[:, 0], np.roll(ring[:, 1], -1))
            - np.dot(np.roll(ring[:, 0], -1), ring[:, 1])
        )
    )


class TestDrawnSurface:
    """`Q92`: the height of the road this stage drew, asked for at a point.

    🔴 **The tests that matter here are the two that would let the defect back
    in.** A query that disagrees with `_Builder.fan` puts markings under the
    asphalt again — that is what 23.2% of `boxjunctions.glb` was — and a query
    that steps where the builder is continuous rebuilds the near-vertical shards
    the old blend was written to prevent.
    """

    @staticmethod
    def _fan_of(ring: np.ndarray) -> np.ndarray:
        """The triangles `_Builder.fan` emits for this ring, as `(n, 3, 3)`."""
        builder = _Builder()
        builder.fan(
            ring,
            colour=(200, 200, 200),
            marking=_Marking(float(MARKING_CLASS_CAP), 0.0),
        )
        mesh = builder.build("cap")
        return mesh.positions[mesh.triangles]

    def test_the_query_reproduces_the_fan_the_builder_emits(self) -> None:
        """🔴 The one property that stops the reader drifting from the writer.

        `DrawnSurface` rebuilds `_Builder.fan`'s triangulation from the published
        ring rather than reading the mesh, so nothing but a test says the two
        agree. A tilted, irregular ring, because a flat one agrees under any
        interpolation at all and would pass while saying nothing.
        """
        ring = np.array(
            [
                [0.0, 1.0, 0.0],
                [10.0, 1.4, 1.0],
                [12.0, 2.2, 9.0],
                [3.0, 0.6, 11.0],
                [-2.0, 1.9, 5.0],
            ]
        )
        triangles = self._fan_of(ring)
        drawn = DrawnSurface.of(
            {"caps": [{"level": 0, "ring": [list(corner) for corner in ring]}]},
        )
        rng = np.random.default_rng(11)
        checked = 0
        for triangle in triangles:
            for _ in range(20):
                first, second = rng.random(2)
                if first + second > 1.0:
                    first, second = 1.0 - first, 1.0 - second
                point = (
                    triangle[0]
                    + first * (triangle[1] - triangle[0])
                    + second * (triangle[2] - triangle[0])
                )
                assert drawn.height_at(float(point[0]), float(point[2])) == pytest.approx(
                    float(point[1]), abs=1e-9
                )
                checked += 1
        assert checked == 20 * len(triangles)

    def test_the_cap_meets_the_ribbon_without_a_step(self) -> None:
        """⚠️ Why this needs no blend, where the model it replaced did.

        The old height model blended centrelines because a hard nearest-edge
        switch stepped by a measured 0.43 m at a junction seam and built **172
        near-vertical triangles**. Nothing here switches between arms: the cap
        ring passes through each arriving ribbon's own end corners and the
        carriageway is flat across, so the two cases carry the same height where
        they meet. Walked across the boundary rather than argued.
        """
        arm = {
            "id": 0,
            "polyline": [[0.0, 0.0, -20.0], [0.0, 0.0, -4.0]],
            "lanes": 2,
            "direction": "both",
            "elevation_level": 0,
        }
        # A cap whose near edge sits on that arm's end height and whose far edge
        # is 0.4 m up — the disagreement the old blend existed to smooth.
        cap = {
            "level": 0,
            "ring": [[-5.0, 0.0, -4.0], [5.0, 0.0, -4.0], [5.0, 0.4, 4.0], [-5.0, 0.4, 4.0]],
        }
        drawn = DrawnSurface.of({"caps": [cap], "ribbons": [ribbon_of(arm)]})
        transect = [drawn.height_at(0.0, float(z)) for z in np.arange(-10.0, 4.01, 0.1)]
        assert transect[0] == pytest.approx(0.0)
        assert transect[-1] == pytest.approx(0.4)
        assert np.abs(np.diff(np.asarray(transect))).max() < 0.05

    def test_the_higher_of_a_cap_and_the_ribbon_it_covers_wins(self) -> None:
        """A cap and the arm it overlaps are both drawn; the renderer shows the
        upper one, so a marking has to clear that one."""
        arm = {
            "id": 0,
            "polyline": [[-10.0, 3.0, 0.0], [10.0, 3.0, 0.0]],
            "lanes": 2,
            "direction": "both",
            "elevation_level": 0,
        }
        sunken = {
            "level": 0,
            "ring": [[-5.0, 1.0, -4.0], [5.0, 1.0, -4.0], [5.0, 1.0, 4.0], [-5.0, 1.0, 4.0]],
        }
        drawn = DrawnSurface.of({"caps": [sunken], "ribbons": [ribbon_of(arm)]})
        assert drawn.cap_height_at(0.0, 0.0) == pytest.approx(1.0)
        assert drawn.height_at(0.0, 0.0) == pytest.approx(3.0)

    def test_a_manifest_without_caps_reads_from_the_strips(self) -> None:
        """⚠️ The silent revert, pinned at the reader. A manifest that stops
        publishing caps must leave the query on the ribbon rather than raise —
        it is the *consumers'* counters that have to notice, and they can only do
        that if this returns."""
        arm = {
            "id": 0,
            "polyline": [[-10.0, 2.0, 0.0], [10.0, 2.0, 0.0]],
            "lanes": 2,
            "direction": "both",
            "elevation_level": 0,
        }
        drawn = DrawnSurface.of({"ribbons": [ribbon_of(arm)]})
        assert drawn.cap_height_at(0.0, 0.0) is None
        assert drawn.height_at(0.0, 0.0) == pytest.approx(2.0)

    def test_a_manifest_that_draws_nothing_is_refused(self) -> None:
        """No caps and no ribbons is not a surface with no height — it is
        `blended_height` again, and the schema bump exists so no reader sees it."""
        with pytest.raises(ValueError, match="draws nothing"):
            DrawnSurface.of({"caps": [], "ribbons": []})

    def test_the_query_reproduces_the_strip_the_builder_emits(self) -> None:
        """🔴 The rail half of the reader-drifts-from-writer property.

        `_strip_corners` rebuilds `_Builder.strip`'s quads from the published
        rails rather than reading the mesh. A bent, graded, unevenly stationed
        pair of rails whose two rails are *not* parallel and *not* level with
        each other, because on a straight flat strip either diagonal agrees and
        the test would pass while saying nothing about the diagonal.
        """
        first = np.array([[0.0, 0.0, 0.0], [10.0, 0.3, 1.0], [14.0, 0.9, 6.0], [15.0, 1.4, 12.0]])
        second = np.array([[0.0, 0.2, 8.0], [9.0, 0.7, 9.5], [12.0, 1.1, 13.0], [11.0, 1.3, 17.0]])
        builder = _Builder()
        builder.strip(
            first,
            second,
            colour=(200, 200, 200),
            along=plan_lengths(first),
            across=(2.0, 0.0),
            marking=_Marking(float(MARKING_CLASS_CARRIAGEWAY), 10.0),
        )
        mesh = builder.build("strip")
        triangles = mesh.positions[mesh.triangles]
        drawn = DrawnSurface.of(
            {"ribbons": [{"edge": 0, "level": 0, "rails": [first.tolist(), second.tolist()]}]}
        )
        rng = np.random.default_rng(7)
        checked = 0
        for triangle in triangles:
            for _ in range(20):
                a, b = rng.random(2)
                if a + b > 1.0:
                    a, b = 1.0 - a, 1.0 - b
                point = (
                    triangle[0] + a * (triangle[1] - triangle[0]) + b * (triangle[2] - triangle[0])
                )
                assert drawn.height_at(float(point[0]), float(point[2])) == pytest.approx(
                    float(point[1]), abs=1e-9
                )
                checked += 1
        assert checked == 20 * len(triangles)
        # ⚠️ And the other diagonal is a different surface: swapping the rails
        # flips every quad's diagonal, and a point off the diagonal reads a
        # different plane. Without this the test above cannot tell a
        # `_strip_corners` written to the wrong triple from the right one.
        swapped = DrawnSurface.of(
            {"ribbons": [{"edge": 0, "level": 0, "rails": [second.tolist(), first.tolist()]}]}
        )
        assert swapped.height_at(11.5, 5.0) != pytest.approx(drawn.height_at(11.5, 5.0), abs=1e-6)

    def test_the_ribbon_that_covers_the_point_answers_not_the_nearer_centreline(self) -> None:
        """🔴 HKCEC's six buried triangles (`P3-32`'s residue).

        Two parallel ribbons: a narrow one whose centreline is nearer the point
        but whose rails stop short of it, and a wide one 0.3 m higher that
        actually covers it. The old reader took the nearest centreline and put
        the paint 2.6 cm under the wide ribbon.
        """
        narrow = {"id": 0, "polyline": [[-50.0, 0.0, 0.0], [50.0, 0.0, 0.0]], "elevation_level": 0}
        wide = {"id": 1, "polyline": [[-50.0, 0.3, 13.0], [50.0, 0.3, 13.0]], "elevation_level": 0}
        drawn = DrawnSurface.of(
            {"ribbons": [ribbon_of(narrow, half_width_m=5.0), ribbon_of(wide, half_width_m=7.5)]}
        )
        # z = 6.0: 6 m from the narrow centreline (rails stop at 5), 7 m from
        # the wide one (rails reach 5.5).
        here = drawn.sample(0.0, 6.0)
        assert here.ribbon_m == pytest.approx(0.3)
        assert here.height_m == pytest.approx(0.3)
        assert here.reach_m == 0.0

    def test_a_point_over_nothing_drawn_takes_the_nearest_drawn_edge(self) -> None:
        """🔴 HUNG HING ROAD's four (`P3-32`'s residue).

        A vertex in the gap beside a flank: 0.17 m from the flank's edge and
        7.8 m from another carriageway's centreline. The old reader took that
        centreline's height, 8.8 cm under the flank. Now the nearest drawn
        edge answers — the flank's — and the reach says how far it was.
        """
        far = {"id": 0, "polyline": [[-50.0, 4.30, 0.0], [50.0, 4.30, 0.0]], "elevation_level": 0}
        flank = {
            "level": 0,
            "ring": [[-1.0, 4.384, 8.0], [1.0, 4.384, 8.0], [1.0, 4.384, 9.0], [-1.0, 4.384, 9.0]],
        }
        drawn = DrawnSurface.of({"caps": [flank], "ribbons": [ribbon_of(far, half_width_m=5.0)]})
        here = drawn.sample(0.0, 7.83)
        assert here.over_void
        assert here.height_m == pytest.approx(4.384)
        assert here.reach_m == pytest.approx(0.17)
        # A point nearer the ribbon's rail than the flank takes the rail.
        assert drawn.sample(0.0, 5.2).height_m == pytest.approx(4.30)
        # And a point beyond a ribbon's END snaps to its end line, not to a
        # rail extended to infinity.
        beyond = drawn.sample(60.0, 0.0)
        assert beyond.over_void
        assert beyond.height_m == pytest.approx(4.30)
        assert beyond.reach_m == pytest.approx(10.0)

    def test_the_nearest_edge_search_widens_until_nothing_unseen_can_be_nearer(self) -> None:
        """The ring search stops on an exact bound, so a far edge is found
        across many empty cells and the answer is the true nearest edge."""
        arm = {"id": 0, "polyline": [[0.0, 1.0, 0.0], [10.0, 1.0, 0.0]], "elevation_level": 0}
        drawn = DrawnSurface.of({"ribbons": [ribbon_of(arm, half_width_m=2.0)]})
        here = drawn.sample(300.0, 200.0)
        assert here.over_void
        assert here.height_m == pytest.approx(1.0)
        assert here.reach_m == pytest.approx(np.hypot(290.0, 198.0))

    # `Q92`'s chord residue: BULLOCK LANE's cap ring as `roadsurface.json`
    # published it (box 1, Wan Chai), whose corners alternate 4.324 / 4.404 m
    # about an apex at 4.323 — so every spoke to a 4.404 corner is a ridge, and
    # a flat piece across two of them chords under the fan.
    _CREASED_RING = np.array(
        [
            [386.544, 4.242, 792.174],
            [396.698, 4.324, 791.248],
            [397.745, 4.404, 801.352],
            [397.672, 4.324, 801.442],
            [387.568, 4.404, 802.489],
            [387.43, 4.242, 802.376],
        ]
    )
    # A 0.1 m hatch stripe across that fan at the heading that chords deepest —
    # 4.3 cm — found by scanning headings through the apex.
    _CHORDING_STRIPE = np.array(
        [[388.278, 797.803], [395.796, 800.539], [395.761, 800.633], [388.244, 797.897]]
    )

    @staticmethod
    def _interior_points(polygon: np.ndarray, count: int, seed: int) -> np.ndarray:
        """Random points inside a convex plan polygon, by its fan."""
        rng = np.random.default_rng(seed)
        fan = np.stack(
            [np.broadcast_to(polygon[0], polygon[1:-1].shape), polygon[1:-1], polygon[2:]], axis=1
        )
        picks = rng.integers(0, len(fan), count)
        first, second = rng.random(count), rng.random(count)
        flip = first + second > 1.0
        first[flip], second[flip] = 1.0 - first[flip], 1.0 - second[flip]
        base = fan[picks]
        return (
            base[:, 0]
            + first[:, None] * (base[:, 1] - base[:, 0])
            + second[:, None] * (base[:, 2] - base[:, 0])
        )

    @staticmethod
    def _chord_gap(drawn: DrawnSurface, piece: np.ndarray, points: np.ndarray) -> np.ndarray:
        """Flat paint with its corners on the drawn road, minus the road, at
        each plan point of the piece: negative is paint under the asphalt."""
        heights = np.array([drawn.height_at(float(x), float(z)) for x, z in piece])
        # The plane through the fan's first triangle, which is the piece's plane
        # only if the piece is planar — every piece a split returns is judged
        # on the fan `FlatBuilder.polygon` will actually emit.
        gaps = []
        for x, z in points:
            fan = np.stack(
                [np.broadcast_to(piece[0], piece[1:-1].shape), piece[1:-1], piece[2:]], axis=1
            )
            fan_heights = np.stack(
                [np.broadcast_to(heights[0], heights[1:-1].shape), heights[1:-1], heights[2:]],
                axis=1,
            )
            for corners, tops in zip(fan, fan_heights, strict=True):
                a, b, c = corners
                det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                if abs(det) < 1e-12:
                    continue
                beta = ((x - a[0]) * (c[1] - a[1]) - (z - a[1]) * (c[0] - a[0])) / det
                gamma = ((b[0] - a[0]) * (z - a[1]) - (b[1] - a[1]) * (x - a[0])) / det
                if beta >= -1e-9 and gamma >= -1e-9 and beta + gamma <= 1.0 + 1e-9:
                    paint = tops[0] + beta * (tops[1] - tops[0]) + gamma * (tops[2] - tops[0])
                    gaps.append(paint - drawn.height_at(float(x), float(z)))
                    break
        return np.asarray(gaps)

    def test_a_split_piece_never_chords_under_the_fan_it_lies_on(self) -> None:
        """🔴 `Q92`'s chord residue, closed by construction rather than by a
        height.

        A hatch piece across BULLOCK LANE's creased cap read 10-12 mm under the
        road with every corner on it. Cut along the spokes it crosses, every
        piece lies within one fan triangle and is coplanar with it. The
        mutation is in the same test: the *uncut* piece must read under the
        fan somewhere, or the fixture proves nothing.
        """
        drawn = DrawnSurface.of(
            {"caps": [{"level": 0, "ring": [list(corner) for corner in self._CREASED_RING]}]}
        )
        stripe = self._CHORDING_STRIPE
        whole = self._chord_gap(drawn, stripe, self._interior_points(stripe, 400, 3))
        assert whole.min() < -0.01, "the fixture has no fold to chord under"

        pieces = drawn.split(stripe)
        assert len(pieces) > 1
        assert sum(_plan_area(piece) for piece in pieces) == pytest.approx(_plan_area(stripe))
        for piece in pieces:
            gaps = self._chord_gap(drawn, piece, self._interior_points(piece, 60, 5))
            assert gaps.min() > -1e-9

    def test_a_split_piece_never_chords_under_a_strip_diagonal(self) -> None:
        """The other fold: a strip quad on a bend and a grade is not planar, so
        `_Builder.strip`'s diagonal is a crease too, and a band quad astride it
        chords under one of the two triangles."""
        bend = {
            "id": 0,
            "polyline": [[0.0, 0.0, 0.0], [10.0, 0.6, 0.0], [16.0, 0.6, 6.0]],
            "elevation_level": 0,
        }
        drawn = DrawnSurface.of({"ribbons": [ribbon_of(bend, half_width_m=4.0)]})
        quad = np.array([[9.0, -3.0], [11.5, -3.0], [11.5, 3.0], [9.0, 3.0]])
        whole = self._chord_gap(drawn, quad, self._interior_points(quad, 400, 7))
        assert whole.min() < -1e-4, "the fixture has no fold to chord under"
        for piece in drawn.split(quad):
            gaps = self._chord_gap(drawn, piece, self._interior_points(piece, 60, 9))
            assert gaps.min() > -1e-9

    def test_a_polygon_no_crease_crosses_comes_back_as_itself(self) -> None:
        """The common case, and the one the counters read as 'not split'."""
        flat = {"id": 0, "polyline": [[0.0, 1.0, 0.0], [10.0, 1.0, 0.0]], "elevation_level": 0}
        drawn = DrawnSurface.of({"ribbons": [ribbon_of(flat, half_width_m=4.0)]})
        # Inside one strip triangle: the diagonal runs corner to corner and
        # this sits in the half below it.
        small = np.array([[1.0, -3.5], [3.0, -3.5], [3.0, -3.0]])
        pieces = drawn.split(small)
        assert len(pieces) == 1
        assert pieces[0] is small

    def test_a_cut_that_would_leave_a_sliver_is_not_made(self) -> None:
        """⚠️ Measured: cutting regardless lost 1.96% of the box paint's plan
        area, because a fold within the builder's sliver bar of a stripe's edge
        cut off a strip the builder then dropped. With the bar handed in, that
        cut is refused and the stripe is placed whole."""
        drawn = DrawnSurface.of(
            {"caps": [{"level": 0, "ring": [list(corner) for corner in self._CREASED_RING]}]}
        )
        # A stripe whose long edge runs 2 cm from one spoke and across the
        # others: the cut along that spoke would leave a 2 cm strip.
        apex = self._CREASED_RING[:, [0, 2]].mean(axis=0)
        spoke = self._CREASED_RING[2, [0, 2]] - apex
        along = spoke / np.hypot(*spoke)
        across = np.array([-along[1], along[0]])
        near = apex + 0.02 * across
        stripe = np.array(
            [
                near - along,
                near + 5.0 * along,
                near + 5.0 * along + 0.3 * across,
                near - along + 0.3 * across,
            ]
        )
        cut_regardless = drawn.split(stripe)
        assert any(_fans_thin(piece, 0.05) for piece in cut_regardless)
        guarded = drawn.split(stripe, thin_m=0.05)
        assert len(guarded) < len(cut_regardless)
        assert not any(_fans_thin(piece, 0.05) for piece in guarded)
        assert sum(_plan_area(piece) for piece in guarded) == pytest.approx(_plan_area(stripe))


class TestHalfWidths:
    """`Q23`: the width a station is drawn at, and the taper between two of them.

    Unit-level because the interesting cases are shapes the region has once
    each — a taper that runs off the end of an edge, a hard-step city, an edge
    the flag never fires on — and building a mesh to see them would test the
    mesh instead.
    """

    def _published(self, station_m: float, flags: list[bool], **overrides) -> dict:
        polyline = [[station_m * step, 0.0, 0.0] for step in range(len(flags))]
        return _edge(0, 0, 1, polyline, on_structure=flags, **overrides)

    def test_a_station_on_structure_takes_the_authored_half_width(self, testville_config) -> None:
        style = testville_config.roads.surface
        published = self._published(10.0, [True, True, False, False, False])

        widths = _half_widths(published, style)

        assert widths[0] == pytest.approx(6.4 / 2.0)
        assert widths[1] == pytest.approx(6.4 / 2.0)

    def test_the_taper_finishes_before_the_structure_rather_than_across_it(
        self, testville_config
    ) -> None:
        """The decision the user made. Every flagged station is already at the
        authored width, so the first metre of deck is never over-wide — the
        blend is spent entirely on the approach."""
        style = testville_config.roads.surface
        published = self._published(5.0, [True] + [False] * 6)

        widths = _half_widths(published, style)
        at_grade, on_deck = 6.4 * 1.5 / 2.0, 6.4 / 2.0

        assert widths[0] == pytest.approx(on_deck)
        assert on_deck < widths[1] < at_grade, "5 m into a 15 m taper"
        assert widths[-1] == pytest.approx(at_grade), "30 m out, well past it"
        assert list(widths) == sorted(widths)

    def test_a_zero_taper_steps_at_the_boundary(self, testville_config) -> None:
        """The literal reading stays reachable for a city that wants it, and it
        must not divide by zero on the way."""
        style = replace(testville_config.roads.surface, structure_taper_m=0.0)
        published = self._published(5.0, [True, False, False])

        widths = _half_widths(published, style)

        assert widths[0] == pytest.approx(6.4 / 2.0)
        assert widths[1] == pytest.approx(6.4 * 1.5 / 2.0), "no blend at all"

    def test_an_edge_with_no_flag_set_is_the_constant_it_always_was(self, testville_config) -> None:
        """769 of the region's 797 edges. The taper has to be arithmetically
        inert here or `Q23` becomes a change to the whole city."""
        style = testville_config.roads.surface
        published = self._published(10.0, [False] * 5)

        widths = _half_widths(published, style)
        assert list(widths) == pytest.approx([6.4 * 1.5 / 2.0] * 5)

    def test_an_off_grade_edge_is_untouched_by_the_station_rule(self, testville_config) -> None:
        """Levels 1 and -1 are decided by their own table, which is checked
        first. `P2-7` measured them and this must not move them."""
        style = testville_config.roads.surface
        published = self._published(10.0, [True, True, False], elevation_level=1)

        widths = _half_widths(published, style)
        assert list(widths) == pytest.approx([6.4 / 2.0] * 3), "authored width along all of it"


class TestOnStructureLength:
    def test_it_measures_only_level_zero(self, testville_config) -> None:
        """An off-grade edge is on structure along its whole length by
        definition; counting it would bury the number `Q23` reports."""
        polyline = [[10.0 * step, 0.0, 0.0] for step in range(4)]
        flags = [True, True, True, True]

        edge = _edge(0, 0, 1, polyline, on_structure=flags)
        assert _on_structure_length_m(edge, "on_structure") == 30.0
        lifted = _edge(0, 0, 1, polyline, on_structure=flags, elevation_level=1)
        assert _on_structure_length_m(lifted, "on_structure") == 0.0

    def test_a_run_ending_mid_edge_counts_half_its_last_segment(self) -> None:
        """The trapezoid rule, stated so a change to it is visible rather than
        arithmetic drift in a reported figure."""
        polyline = [[10.0 * step, 0.0, 0.0] for step in range(4)]
        published = _edge(0, 0, 1, polyline, on_structure=[True, True, False, False])

        assert _on_structure_length_m(published, "on_structure") == pytest.approx(15.0)

    def test_an_edge_never_on_structure_measures_nothing(self) -> None:
        polyline = [[10.0 * step, 0.0, 0.0] for step in range(4)]
        assert _on_structure_length_m(_edge(0, 0, 1, polyline), "on_structure") == 0.0

    def test_the_same_rule_measures_Q19s_flag_and_the_two_are_independent(self) -> None:
        """One function, two flags (`Q19`). The point of the shared reduction is
        that the two lengths stay comparable; the point of this case is that
        they are read off *different* keys, so an edge walled along its whole
        length while resting on structure nowhere reports 30 m under one and
        0 m under the other. That pairing is the whole finding — `Q23`'s flag
        cannot see a ramp sampled off the terrain."""
        polyline = [[10.0 * step, 0.0, 0.0] for step in range(4)]
        walled = _edge(0, 0, 1, polyline, structure_bounded=[True] * 4)

        assert _on_structure_length_m(walled, "structure_bounded") == 30.0
        assert _on_structure_length_m(walled, "on_structure") == 0.0

    def test_a_flag_absent_from_an_older_bundle_measures_nothing(self) -> None:
        """Schema 7 and earlier published no `structure_bounded`, and the
        reduction is asked for it unconditionally. Absent must read as "nothing
        known" rather than raising, because the alternative is a stage that
        cannot open a bundle one version old."""
        polyline = [[10.0 * step, 0.0, 0.0] for step in range(4)]
        older = _edge(0, 0, 1, polyline)
        del older["structure_bounded"]

        assert _on_structure_length_m(older, "structure_bounded") == 0.0
