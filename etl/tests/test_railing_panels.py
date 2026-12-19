"""Railing tests: the class table the loader refuses on, and a run stood as panels.

Split from `test_railings.py`, whose plain helpers these use. `TestPanels`
builds its cities through `TestClassTable`, so the two moved together.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from pipeline.config import load_config
from pipeline.placements import Placement, stood_positions
from pipeline.railings import (
    ClassReport,
    _Piece,
    _tile,
    _unit,
    facing_away,
)
from tests.helpers import CITY_YAML
from tests.test_railings import klass, panelled


class TestClassTable:
    """What the loader refuses, and why each refusal is not tidiness (`Q61`).

    Through the **real loader** on a mutated shipped document, which is
    `test_tramway.city_with`'s argument and `conftest.py`'s `rewrite`'s before
    it: *"a stub would drift out of step with the schema and keep passing while
    the real config broke."* A hand-written block dict is that stub.
    """

    @staticmethod
    def _class(**overrides) -> dict[str, Any]:
        return {
            "id": "railings",
            "line_types": ["CRAIL1"],
            "bridge_gap_m": 4.0,
            "min_run_m": 4.0,
            "station_m": 2.0,
            "height_m": 1.1,
            "base_sink_m": 0.25,
            "outset_m": 0.6,
            "thickness_m": 0.05,
            "panel_m": 2.0,
            **overrides,
        }

    @staticmethod
    def _city(tmp_path, classes: list[dict[str, Any]], **overrides):
        document = yaml.safe_load(CITY_YAML)
        document["railings"] = {
            "source": "stands",
            "layer": "DTAD_RAILING_LINE",
            "fields": {"line_type": "LINETYPE", "level": "ELEVATION"},
            "sample_m": 1.0,
            "max_offset_m": 12.0,
            "max_shift_m": 3.0,
            "min_station_gap_m": 0.01,
            "fold_tolerance_deg": 45.0,
            "bend_report_deg": 10.0,
            "classes": classes,
            **overrides,
        }
        cities = tmp_path / "cities"
        cities.mkdir(exist_ok=True)
        (cities / "testville.yaml").write_text(yaml.safe_dump(document), encoding="utf-8")
        return load_config(cities / "testville.yaml")

    def test_a_code_in_two_classes_is_refused(self, tmp_path) -> None:
        """⚠️ Not tidiness: it would be drawn twice, and both would look right."""
        with pytest.raises(ValueError, match="drawn twice"):
            self._city(
                tmp_path,
                [self._class(), self._class(id="bollards", line_types=["bollard0", "CRAIL1"])],
            )

    def test_two_classes_may_not_share_an_id(self, tmp_path) -> None:
        """An id is a mesh name and a material name; two would collide in one file."""
        with pytest.raises(ValueError, match="repeats an id"):
            self._city(tmp_path, [self._class(), self._class(line_types=["bollard0"])])

    def test_an_id_that_would_build_a_collider_is_refused(self, tmp_path) -> None:
        """The guard that used to be one string in `pipeline/railings.py`.

        Godot's importer turns a `-col` suffix into a static body, and
        `GAME_DESIGN.md` puts this whole layer under "omit or make breakable" —
        so a city config must not be able to hand the region 9 km of wall.
        """
        with pytest.raises(ValueError, match="-col"):
            self._city(tmp_path, [self._class(id="railings-col")])

    def test_a_min_run_under_the_sample_pitch_is_refused(self, tmp_path) -> None:
        """It could refuse nothing: the shortest run the sampler makes is one cell."""
        with pytest.raises(ValueError, match="would refuse nothing"):
            self._city(tmp_path, [self._class(min_run_m=0.5)])

    def test_a_fold_tolerance_of_ninety_degrees_is_refused(self, tmp_path) -> None:
        """At 90 the bar admits the fold it exists to catch (`Q112`).

        A step running square across its own centreline is the state the rule
        is named for, so a tolerance that lets it through is a rule that has
        been switched off in a way nothing else would show. `road_marks`'
        `bearing_tolerance_deg` refuses its own degenerate value for the same
        shape of reason.
        """
        with pytest.raises(ValueError, match="fold it must catch"):
            self._city(tmp_path, [self._class()], fold_tolerance_deg=90.0)

    def test_a_dimension_that_is_not_finite_is_refused(self, tmp_path) -> None:
        """⚠️ The value that never announces itself.

        YAML 1.1 resolves `.nan`, and a NaN passes every sign test — then makes
        false every comparison downstream and ships a mesh of NaN vertices.
        `config._measures` is what catches it, and this stage reached for it only
        after hand-rolling the sign check without the finiteness one.
        """
        with pytest.raises(ValueError, match="finite"):
            self._city(tmp_path, [self._class(height_m=float("nan"))])

    def test_the_drawn_line_types_are_the_union_of_the_classes(self, tmp_path) -> None:
        """Derived, so a code cannot be admitted and then belong to no class."""
        spec_ = self._city(
            tmp_path, [self._class(), self._class(id="bollards", line_types=["bollard0"])]
        ).railings
        assert spec_ is not None
        assert spec_.drawn_line_types == ("CRAIL1", "bollard0")
        assert spec_.class_of("CRAIL1").id == "railings"
        assert spec_.class_of("bollard0").id == "bollards"
        assert spec_.class_of("SOLID") is None


class TestPanels:
    """`P5-5`: a run is rigid panels stood along the fence line, and what that costs
    is published rather than absorbed (`Q115`).

    ⚠️ Every failure here renders as a fence. A panel yawed the wrong way is a
    fence; a panel whose road side is the pavement is a fence lit from behind;
    a run tiled by centreline distance is a fence with a limp; a wedge at a
    bend closed by stretching a panel is a fence the survey did not publish.
    """

    REPO_ROOT = Path(__file__).resolve().parents[2]

    def test_the_panel_runs_north_with_the_road_to_its_east(self) -> None:
        """The frame every stand undoes: `+v` along `-Z`, the road at `+X`."""
        unit = _unit(klass())
        assert unit is not None
        assert unit.positions[:, 2].min() == pytest.approx(-1.0)
        assert unit.positions[:, 2].max() == pytest.approx(1.0)
        # Near face on the fence line, far face one thickness west of it.
        assert unit.positions[:, 0].min() == pytest.approx(-klass().thickness_m)
        assert unit.positions[:, 0].max() == pytest.approx(0.0)
        near = unit.normals[:, 0] > 0.5
        assert near.sum() > 0 and np.allclose(unit.positions[near][:, 0], 0.0)
        assert facing_away(unit) == 0

    def test_a_straight_piece_is_a_whole_number_of_panels_on_the_fence_line(self) -> None:
        stands: list[Placement] = []
        report = ClassReport()
        plan = np.column_stack([np.linspace(10.0, 30.0, 11), np.full(11, 105.6)])
        deck = np.zeros(11)
        facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (11, 1))
        laid = _tile(stands, _Piece(plan, deck, facing), klass(), report, 10.0)
        assert laid == pytest.approx(20.0)
        assert report.panels == len(stands) == 10
        assert report.metres_snapped == pytest.approx(0.0)
        assert report.joints == 9 and report.bends == 0
        assert np.allclose(report.joint_gap_m, 0.0)
        centres = np.array([entry["transform"]["pos"] for entry in stands])
        assert np.allclose(centres[:, 0], np.arange(11.0, 31.0, 2.0))
        assert np.allclose(centres[:, 2], 105.6)
        assert np.allclose([entry["transform"]["pitch_deg"] for entry in stands], 0.0)
        # The road is north of this fence (`facing` points `-Z`), so the panels
        # run WEST: the unit's east is the road, and west of `-X` is north.
        assert np.allclose([entry["transform"]["rot_y_deg"] for entry in stands], 270.0)

    def test_a_piece_snaps_to_the_nearest_panel_and_publishes_the_residual(self) -> None:
        """Half up, never stretched: 20.9 m lays 10 panels and 0.9 m is the price;
        21.1 m lays 11 and 0.9 m is again the price, the other way."""
        for length, panels, snapped in ((20.9, 10, 0.9), (21.1, 11, 0.9), (0.9, 0, 0.9)):
            stands: list[Placement] = []
            report = ClassReport()
            plan = np.array([[0.0, 105.6], [length, 105.6]])
            facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (2, 1))
            laid = _tile(stands, _Piece(plan, np.zeros(2), facing), klass(), report, 10.0)
            assert laid == pytest.approx(panels * 2.0)
            assert report.panels == panels == len(stands)
            assert report.metres_snapped == pytest.approx(snapped)
        # And a panel is never resized: every stand is a bare transform.
        assert all("scale" not in entry for entry in stands)

    def test_the_residual_is_split_between_the_two_ends(self) -> None:
        stands: list[Placement] = []
        plan = np.array([[0.0, 105.6], [21.0, 105.6]])
        facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (2, 1))
        _tile(stands, _Piece(plan, np.zeros(2), facing), klass(), ClassReport(), 10.0)
        mesh = panelled(stands)
        assert mesh is not None
        # 21 m lays 11 panels = 22 m, overhanging 0.5 m at each end.
        assert mesh.positions[:, 0].min() == pytest.approx(-0.5)
        assert mesh.positions[:, 0].max() == pytest.approx(21.5)

    def test_a_panel_lies_along_its_grade_with_the_uphill_end_high(self) -> None:
        stands: list[Placement] = []
        plan = np.array([[0.0, 105.6], [2.0, 105.6]])
        facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (2, 1))
        _tile(stands, _Piece(plan, np.array([0.0, 0.2]), facing), klass(), ClassReport(), 10.0)
        assert len(stands) == 1
        mesh = panelled(stands)
        assert mesh is not None
        feet = mesh.positions[mesh.uvs[:, 1] < 0.0]
        east = feet[np.argmax(feet[:, 0])]
        west = feet[np.argmin(feet[:, 0])]
        assert east[1] > west[1]
        assert east[1] - west[1] == pytest.approx(0.2, abs=0.01)

    def test_a_bend_opens_a_wedge_that_is_counted_and_not_closed(self) -> None:
        """Two panels at a right angle: the far faces open `2 t tan 45` and the
        joint is a bend. The near-face corner stays where the fence line put it
        — nothing is stretched to hide the wedge."""
        stands: list[Placement] = []
        report = ClassReport()
        plan = np.array([[0.0, 100.0], [2.0, 100.0], [2.0, 98.0]])
        facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (3, 1))
        laid = _tile(stands, _Piece(plan, np.zeros(3), facing), klass(), report, 10.0)
        assert laid == pytest.approx(4.0)
        assert (report.panels, report.joints, report.bends) == (2, 1, 1)
        assert report.joint_gap_m[0] == pytest.approx(2.0 * klass().thickness_m)
        # A gentler joint under the bar is a joint, not a bend.
        stands.clear()
        report = ClassReport()
        gentle = np.array([[0.0, 100.0], [2.0, 100.0], [4.0, 100.1]])
        _tile(stands, _Piece(gentle, np.zeros(3), facing), klass(), report, 10.0)
        assert (report.joints, report.bends) == (1, 0)
        assert 0.0 < report.joint_gap_m[0] < 0.01

    def test_the_road_side_follows_the_run_not_the_chord(self) -> None:
        """The same fence line, faced the other way, stands its panels turned
        through 180 — the road is always at the panel's east."""
        for toward, bearing in (((0.0, 0.0, -1.0), 270.0), ((0.0, 0.0, 1.0), 90.0)):
            stands: list[Placement] = []
            plan = np.array([[0.0, 105.6], [4.0, 105.6]])
            facing = np.tile(np.array(toward, dtype=np.float32), (2, 1))
            _tile(stands, _Piece(plan, np.zeros(2), facing), klass(), ClassReport(), 10.0)
            assert np.allclose([entry["transform"]["rot_y_deg"] for entry in stands], bearing)
            mesh = panelled(stands)
            assert mesh is not None
            # The near face stands on the fence line; the far face is one
            # thickness behind it. The near face's normal points at the road.
            near = (mesh.normals[:, 1] < 0.5) & np.isclose(mesh.positions[:, 2], 105.6)
            assert near.sum() > 0
            assert np.allclose(np.sign(mesh.normals[near][:, 2]), np.sign(toward[2]))

    def test_the_stood_panel_is_the_strip_the_stage_used_to_draw(self) -> None:
        """A merged strip between two stations and the panel stood between the
        same two are one geometry, vertex for vertex — which is what makes a
        class's `triangles` and `aabb` the merged build's numbers."""
        fence = klass()
        stands: list[Placement] = []
        plan = np.array([[10.0, 105.6], [12.0, 105.6]])
        facing = np.tile(np.array([0.0, 0.0, -1.0], dtype=np.float32), (2, 1))
        _tile(stands, _Piece(plan, np.zeros(2), facing), fence, ClassReport(), 10.0)
        unit = _unit(fence)
        assert unit is not None
        from pipeline.railings import _Builder

        strip = _Builder()
        strip.strip(
            plan,
            np.zeros(2),
            height_m=fence.height_m,
            sink_m=fence.base_sink_m,
            thickness_m=fence.thickness_m,
            facing=facing,
            flip=True,
        )
        drawn = strip.build(fence.id)
        assert drawn is not None
        placed = stood_positions(unit, stands[0])
        # Same vertices as a set (the unit runs west here, so the row order is
        # reversed), to a placement's own rounding.
        assert np.allclose(
            np.sort(placed, axis=0), np.sort(drawn.positions, axis=0), atol=2.0 * 1e-4
        )

    def test_the_panel_is_the_post_pitch_in_every_class_tuning(self) -> None:
        """🔴 `panel_m` and the `.tres` `post_pitch_m` are one number in two
        files: the shader draws a post at `u = 0` and `u = panel_m`, so a joint
        that missed the pitch would stand between two posts and show as a seam
        in every picket in the region. `hong_kong.yaml` is the record."""
        city = load_config()
        assert city.railings is not None
        for entry in city.railings.classes:
            tres = (self.REPO_ROOT / "game" / "tuning" / f"{entry.id}.tres").read_text()
            found = re.search(r"^shader_parameter/post_pitch_m = ([0-9.]+)$", tres, re.M)
            assert found is not None, f"{entry.id}.tres publishes no post pitch"
            assert float(found.group(1)) == pytest.approx(entry.panel_m), entry.id

    def test_a_bend_bar_at_a_right_angle_is_refused(self, tmp_path) -> None:
        with pytest.raises(ValueError, match="bend_report_deg"):
            TestClassTable._city(tmp_path, [TestClassTable._class()], bend_report_deg=90.0)
