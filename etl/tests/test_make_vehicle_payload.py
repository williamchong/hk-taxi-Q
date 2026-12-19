"""The `P3-11` vehicle generator's payload and detail (`tools/make_vehicle.py`).

The pressed relief in `COLOR_0.a`, the payload as a material name bound to
the import hook's table, and the player's lettering and boot seam.
`test_make_vehicle.py` holds the built taxi and its contract.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import make_vehicle
import numpy as np
import pytest
from make_vehicle import (
    GLYPHS,
    RED,
    RELIEF_COURSES,
    RELIEF_UNIT_M,
    SILVER,
    Chassis,
    Proportions,
    build_taxi,
    embossed,
    player_detail,
    taxi_body,
    taxi_parts,
)
from primitives import box

from pipeline.gltf import MeshData


class TestRelief:
    """`embossed`: a pitch per face in `COLOR_0.a`, 255 the flat panel."""

    @staticmethod
    def _box() -> MeshData:
        return box((-1.0, 0.0, -2.0), (1.0, 1.0, 2.0), RED, name="box")

    def test_an_unstamped_part_is_flat(self) -> None:
        assert np.all(self._box().colours[:, 3] == 255)

    def test_joints_take_the_flanks_and_the_roof_and_leave_the_ends(self) -> None:
        part = embossed(self._box(), joints_m=1.0)
        code = 255 - part.colours[:, 3].astype(int)
        ends = np.abs(part.normals[:, 2]) > 0.5
        assert np.all(code[ends] == 0)
        assert np.all(code[~ends] == round(1.0 / RELIEF_UNIT_M))

    def test_a_crease_takes_the_flanks_alone(self) -> None:
        part = embossed(self._box(), crease_y_m=0.5)
        code = 255 - part.colours[:, 3].astype(int)
        flanks = np.abs(part.normals[:, 0]) > 0.5
        assert np.all(code[flanks] == RELIEF_COURSES + round(0.5 / RELIEF_UNIT_M))
        assert np.all(code[~flanks] == 0)

    def test_only_the_named_colours_are_pressed(self) -> None:
        with pytest.raises(ValueError, match="no face"):
            embossed(self._box(), joints_m=1.0, colours=[SILVER])

    def test_a_pitch_the_byte_cannot_hold_is_refused(self) -> None:
        for pitch in (0.0, RELIEF_UNIT_M * (RELIEF_COURSES + 1)):
            with pytest.raises(ValueError, match="pitch"):
                embossed(self._box(), joints_m=pitch)
        with pytest.raises(ValueError, match="one of them"):
            embossed(self._box(), joints_m=1.0, crease_y_m=0.5)

    def test_the_players_taxi_carries_none(self) -> None:
        body = taxi_body(Chassis(), Proportions())
        assert np.all(body.colours[:, 3] == 255)


class TestTheMaterialDoor:
    """`material_parts` — the payload as a material name (`P5-23`, `Q124`).

    What ships is one primitive per name and no UVs; the import hook stamps the
    payload back. So the Python table and the GDScript table must agree, and
    the split must be exact, or a lens ships dark with every counter green.
    """

    HOOK = Path(__file__).resolve().parents[2] / "game" / "tools" / "generated_scene_import.gd"

    @pytest.fixture(scope="class")
    def body(self) -> MeshData:
        return build_taxi(make_vehicle.Chassis(), make_vehicle.Proportions())[0]

    @pytest.fixture(scope="class")
    def hook_names(self) -> set[str]:
        text = self.HOOK.read_text()
        start = text.index("const VEHICLE")
        end = text.index("\n}\n", start)
        return set(re.findall(r'"(vehicle_[a-z_]+)"', text[start:end]))

    def test_every_name_the_generator_emits_is_in_the_hook_table(
        self, hook_names: set[str]
    ) -> None:
        emitted = set(make_vehicle.MATERIAL_OF_PAYLOAD.values())
        assert emitted <= hook_names, (
            f"names the hook does not know: {sorted(emitted - hook_names)}"
        )

    def test_the_hook_table_names_nothing_the_generator_cannot_emit(
        self, hook_names: set[str]
    ) -> None:
        emitted = set(make_vehicle.MATERIAL_OF_PAYLOAD.values())
        assert hook_names <= emitted, f"names with no payload here: {sorted(hook_names - emitted)}"

    def test_every_payload_the_body_stamps_has_a_name(self, body: MeshData) -> None:
        assert body.uvs is not None
        stamped = {(float(uv[0]), float(uv[1])) for uv in body.uvs}
        assert stamped <= set(make_vehicle.MATERIAL_OF_PAYLOAD), stamped - set(
            make_vehicle.MATERIAL_OF_PAYLOAD
        )

    def test_the_split_keeps_every_triangle_and_carries_no_payload(self, body: MeshData) -> None:
        group = make_vehicle.material_parts(body)
        before = {tuple(sorted(map(tuple, body.positions[tri]))) for tri in body.triangles}
        after: set = set()
        for part in group.parts:
            assert part.uvs is None, part.material
            assert part.material in make_vehicle.MATERIAL_OF_PAYLOAD.values()
            after |= {tuple(sorted(map(tuple, part.positions[tri]))) for tri in part.triangles}
        assert after == before
        assert len(group.parts) == len({part.material for part in group.parts})

    def test_a_triangle_with_two_payloads_is_refused(self, body: MeshData) -> None:
        assert body.uvs is not None
        uvs = body.uvs.copy()
        first = body.triangles[0]
        uvs[first[0]] = (make_vehicle.CIRCUIT_BRAKE, make_vehicle.MARKER_LAMP)
        uvs[first[1]] = (make_vehicle.CIRCUIT_NONE, make_vehicle.MARKER_PAINT)
        with pytest.raises(ValueError, match="more than one payload"):
            make_vehicle.material_parts(replace(body, uvs=uvs))


class TestPlayerDetail:
    """`Q202`: the plates' characters, the roof sign's lettering and the boot
    lid's seam, on the player's car alone."""

    @pytest.fixture(scope="class")
    def parts(self) -> dict[str, MeshData]:
        return {p.name: p for p in taxi_parts(Chassis(), Proportions())}

    @pytest.fixture(scope="class")
    def detail(self, parts: dict[str, MeshData]) -> list[MeshData]:
        return player_detail(list(parts.values()), Proportions())

    def test_every_character_has_a_glyph(self) -> None:
        shape = Proportions()
        assert set(shape.plate_text + shape.sign_text) - {" "} <= GLYPHS.keys()

    def test_the_roster_s_parts_carry_none_of_it(
        self, parts: dict[str, MeshData], detail: list[MeshData]
    ) -> None:
        """`make_parked` builds every roster taxi from `taxi_parts`, and each
        would wear the player's mark."""
        assert detail
        assert not parts.keys() & {part.name for part in detail}

    @pytest.mark.parametrize(
        ("prefix", "host"),
        [
            ("plate_front_text", "plate_front"),
            ("plate_rear_text", "plate_rear"),
            ("roof_text_front", "sign"),
            ("roof_text_rear", "sign"),
        ],
    )
    def test_the_strokes_lie_on_their_face_and_inside_it(
        self, parts: dict[str, MeshData], detail: list[MeshData], prefix: str, host: str
    ) -> None:
        strokes = np.concatenate([p.positions for p in detail if p.name.startswith(prefix)])
        face = parts[host].positions
        rear = prefix.endswith("rear") or prefix.startswith("plate_rear")
        face_z = face[:, 2].max() if rear else face[:, 2].min()
        proud = (strokes[:, 2] - face_z) * (1.0 if rear else -1.0)
        assert np.allclose(proud, Proportions().glyph_proud_m, atol=1e-9)
        # Inside the face's narrowest width: the sign is raked across its top.
        top = face[np.isclose(face[:, 1], face[:, 1].max())]
        assert np.abs(strokes[:, 0]).max() < np.abs(top[:, 0]).max()
        assert face[:, 1].min() < strokes[:, 1].min()
        assert strokes[:, 1].max() < face[:, 1].max()

    def test_the_text_reads_left_to_right_from_outside(self, detail: list[MeshData]) -> None:
        """The first glyph's strokes are on the reader's left: the car's left
        from behind (-x), its right from the front (+x)."""
        for end, sign in (("front", 1.0), ("rear", -1.0)):
            first = next(p for p in detail if p.name == f"plate_{end}_text_0")
            assert sign * first.positions[:, 0].mean() > 0.0, end
            assert first.normals[0][2] * sign < 0.0, f"the {end} plate's text faces into the car"

    def test_the_seam_is_on_the_deck_above_the_lamps(self, detail: list[MeshData]) -> None:
        shape = Proportions()
        seam = np.concatenate([p.positions for p in detail if p.name.startswith("boot_seam")])
        assert np.abs(seam[:, 0]).max() <= shape.boot_seam_x_m + shape.shut_line_half_width_m + 1e-9
        # The lid's seam comes down inside the cluster's outer edge.
        assert shape.boot_seam_x_m < shape.tail_lamp_x_m + shape.tail_lamp_half_width_m
        assert seam[:, 2].min() > shape.cabin_rear_z_m
        assert seam[:, 2].max() < shape.rear_z_m + shape.shut_line_proud_m + 1e-9
        assert seam[:, 1].max() == pytest.approx(shape.belt_y_m + shape.shut_line_proud_m)
        assert seam[:, 1].min() > shape.tail_lamp_y_m[1]
