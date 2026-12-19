"""The `P3-11` vehicle generator's seated fixtures (`tools/make_vehicle.py`).

Every lamp, plate and grille against the bodywork it sits on: sunk into it,
proud of it by one margin, and inside its outline. `test_make_vehicle.py`
holds the built taxi and its contract.
"""

from __future__ import annotations

from typing import NamedTuple

from make_vehicle import (
    FIXTURE_PROUD_M,
    Proportions,
    _bar_depth_m,
    _front_end,
    _rear_end,
)

from pipeline.gltf import MeshData


class Seated(NamedTuple):
    """One fixture `_seated_depth` placed, and what is expected of it."""

    mesh: MeshData
    rear: bool
    on_bumper: bool


class TestFixturesSeatedInTheBodywork:
    """Lamps, plates and badges sit *in* the nose and tail or *on* the bumper
    bar, and never hang off either.

    The lower body is lofted through rings that draw in towards the sill, so
    the panel a fixture sits on is at a different z at every height; a
    hand-copied z floats at one edge and sinks at the other. Since `Q190` the
    bumper is a bar again (`_bumpers`), standing proud of the panel across its
    own band, and three fixtures are mounted on its face: the front plate and
    both badges. Everything else is seated in the bodywork, above the bar or in
    the red valance under it.

    Read off `_front_end` and `_rear_end`, the parts the body actually draws —
    this class used to build its own plates and fog lamps, and went on passing
    against positions the car no longer used.
    """

    BAR_MOUNTED = frozenset({"plate_front", "badge_front", "badge_rear"})

    @staticmethod
    def _face_z(shape: Proportions, y: float, *, rear: bool) -> float:
        inset = shape.face_inset_m(y)
        return shape.rear_z_m - inset if rear else shape.front_z_m + inset

    @classmethod
    def _fixtures(cls, shape: Proportions) -> list[Seated]:
        """Every fixture on the nose and tail, with where it is mounted.

        The wipers are absent: they lie at the foot of the windscreen, not on
        either end's face."""
        ends = [(part, False) for part in _front_end(shape)]
        ends += [(part, True) for part in _rear_end(shape)]
        return [
            Seated(part, rear=rear, on_bumper=part.name in cls.BAR_MOUNTED)
            for part, rear in ends
            if not part.name.startswith("wiper_")
        ]

    def test_every_bar_mounted_fixture_is_built(self) -> None:
        """A renamed plate or badge would drop out of every test below."""
        names = {seat.mesh.name for seat in self._fixtures(Proportions())}
        assert names >= self.BAR_MOUNTED

    def test_each_one_is_proud_of_the_panel_along_its_whole_height(self) -> None:
        """Visible at the top edge and at the bottom edge, not just the middle.

        ⚠️ And at every profile knot between them. `face_inset_m` is not
        monotonic — the body is furthest out at `belt_y_m - bevel_m * 1.4`, in
        the middle of the range — so sampling only the edges passed a top
        tail-lamp lens that stood 8.5 mm proud where 15 mm was promised. A
        fixture on the bar is measured from the bar's face instead, which is
        flat."""
        shape = Proportions()
        for seat in self._fixtures(shape):
            low, high = seat.mesh.aabb()
            outer = high[2] if seat.rear else low[2]
            if seat.on_bumper:
                faces = [_bar_depth_m(shape, rear=seat.rear)[1]]
            else:
                knots = [y for _, y, _ in shape.lower_profile if low[1] < y < high[1]]
                faces = [self._face_z(shape, y, rear=seat.rear) for y in (low[1], high[1], *knots)]
            for face in faces:
                clear = (outer - face) if seat.rear else (face - outer)
                assert clear >= FIXTURE_PROUD_M - 1e-9, (
                    f"{seat.mesh.name} stands only {clear * 1000:.1f} mm proud"
                )

    def test_none_of_them_leaves_a_gap_behind_it(self) -> None:
        """The other failure: a fixture bridging a slope hangs off the paint,
        and one on the bar hangs off the bar's face."""
        shape = Proportions()
        for seat in self._fixtures(shape):
            low, high = seat.mesh.aabb()
            inner = low[2] if seat.rear else high[2]
            if seat.on_bumper:
                faces = [_bar_depth_m(shape, rear=seat.rear)[1]]
            else:
                faces = [self._face_z(shape, y, rear=seat.rear) for y in (low[1], high[1])]
            for face in faces:
                buried = (face - inner) if seat.rear else (inner - face)
                # Flush is the intended answer at the deepest edge, so the bound
                # has to tolerate the rounding that reaches it, not just floats.
                assert buried >= -1e-9, f"{seat.mesh.name} floats clear of what it sits on"

    def test_the_bar_mounted_ones_stay_on_the_bar(self) -> None:
        """⚠️ A plate or badge crossing the bar's edge is a light shape half on
        the dark bar and half on the red below or above it — and, since the
        bar stands proud, half of it in the air. This used to be stated
        against `bumper_bottom_y_m`, the sill tuck, when the bumper was a band
        of paint ending there; the bar ends at `bar_bottom_y_m`."""
        shape = Proportions()
        for seat in self._fixtures(shape):
            if not seat.on_bumper:
                continue
            low, high = seat.mesh.aabb()
            assert shape.bar_bottom_y_m <= low[1] and high[1] <= shape.bumper_top_y_m, (
                f"{seat.mesh.name} reaches off the bumper bar"
            )

    def test_the_rest_keep_off_the_bar(self) -> None:
        """A fixture seated in the bodywork is drawn at the panel, behind the
        bar's face: one reaching into the bar's band is half hidden inside it.
        Above the bar (lamps, grille, the rear plate on the boot) or below it
        in the valance (the fog lamps), never across."""
        shape = Proportions()
        for seat in self._fixtures(shape):
            if seat.on_bumper:
                continue
            low, high = seat.mesh.aabb()
            above = low[1] >= shape.bumper_top_y_m
            below = high[1] <= shape.bar_bottom_y_m
            assert above or below, (
                f"{seat.mesh.name} spans y {low[1]:+.3f}..{high[1]:+.3f}, into the bar"
            )
