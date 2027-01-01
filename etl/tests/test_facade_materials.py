"""The façade material list (`Q371`): its config, its codec and its candidate tool.

A listed tower that ships the wrong integer draws as flat colour, or as the
ground, with nothing in a build log to say so — so the wire format is pinned
here, and so is every reader of the marker it shares the float with.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pytest
from facade_materials import TOWER_SHARE, Plan, candidates, unmatched
from test_buildings import flat_mesh, style

from pipeline.buildings import BUILDINGS_MANIFEST_NAME, identity_uv2
from pipeline.config import FacadeClass, FacadeMaterial, SurfaceClass, load_config
from pipeline.facade import MATERIAL_BASE, material_code, surface_classes

GLASS = FacadeMaterial(material=FacadeClass.GLASS, whole=False, name="t", source="hand")


def _row(**keys: Any) -> dict[str, Any]:
    return {"material": "glass", "name": "A tower", "source": "hand"} | keys


class TestConfig:
    def test_the_shipped_list_loads(self, hong_kong) -> None:
        """Every row a class the shader knows, no stem a landmark replaces."""
        replaced = {s for mark in hong_kong.landmarks for s in mark.replaces_source_ids}
        assert hong_kong.facade_materials
        assert not replaced & set(hong_kong.facade_materials)
        assert {row.material for row in hong_kong.facade_materials.values()} <= {
            FacadeClass.GLASS,
            FacadeClass.METAL,
        }

    def test_no_list_is_a_city_drawn_as_it_was(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["facade_materials"]

        assert load_config(rewrite(drop)).facade_materials == {}

    @pytest.mark.parametrize(
        ("row", "message"),
        [
            (_row(material="marble"), "material must be one of"),
            (_row(material="none"), "material must be one of"),
            (_row(tint="gold"), "unknown keys"),
            (_row(whole="yes"), "whole must be true or false"),
            (_row(source="wikipedia"), "source must be one of"),
            ({"material": "glass", "source": "hand"}, "missing required key 'name'"),
        ],
    )
    def test_a_bad_row_is_refused(self, rewrite, row: dict[str, Any], message: str) -> None:
        def add(doc: dict[str, Any]) -> None:
            doc["facade_materials"] = {"B000000000000000": row}

        with pytest.raises(ValueError, match=message):
            load_config(rewrite(add))

    def test_a_stem_a_landmark_replaces_is_refused(self, rewrite) -> None:
        """The building stage drops it before it is coloured, so the row would
        mark nothing — Central Plaza, the first time the list was written."""

        def clash(doc: dict[str, Any]) -> None:
            doc["facade_materials"][doc["landmarks"][0]["replaces_source_ids"][0]] = _row()

        with pytest.raises(ValueError, match="replaced by landmark"):
            load_config(rewrite(clash))


class TestCodec:
    def test_the_wire_values(self) -> None:
        """`city_facade_clean.gdshaderinc` unpacks these by literal."""
        assert (int(FacadeClass.NONE), int(FacadeClass.GLASS), int(FacadeClass.METAL)) == (0, 1, 2)
        assert MATERIAL_BASE == 8
        assert material_code(None) == 0
        assert material_code(GLASS) == 1
        whole_metal = FacadeMaterial(FacadeClass.METAL, whole=True, name="t", source="hand")
        assert material_code(whole_metal) == 6

    def test_a_listed_wall_keeps_its_class_and_its_phase(self) -> None:
        """The material rides above the marker: the three low bits and the
        fraction are what an unlisted wall ships."""
        plain = identity_uv2(style(), "BUILDING", flat_mesh("B12345", 8.0), 3)
        listed = identity_uv2(
            style(), "BUILDING", flat_mesh("B12345", 8.0), 3, material_code(GLASS)
        )

        assert (np.floor(listed[:, 0]) == int(SurfaceClass.FACADE) + MATERIAL_BASE).all()
        assert (listed[:, 0] - plain[:, 0] == MATERIAL_BASE).all()
        assert (surface_classes(listed) == int(SurfaceClass.FACADE)).all()
        assert (listed[:, 1] == plain[:, 1]).all()

    def test_an_unlisted_wall_ships_what_it_shipped(self) -> None:
        """Material 0 is the integer every vertex carried before the list."""
        for class_id, surface in (("BUILDING", 0), ("TERRAIN", 1), ("INFRASTRUCTURE", 2)):
            uv2 = identity_uv2(style(), class_id, flat_mesh("m", 8.0), 0)
            assert (np.floor(uv2[:, 0]) == surface).all()
            assert (surface_classes(uv2) == surface).all()


def _square(x: float, y: float, side: float, height_m: float) -> Plan:
    a, b, c, d = (x, y), (x + side, y), (x + side, y + side), (x, y + side)
    return Plan(triangles=np.array([[a, b, c], [a, c, d]], dtype=np.float64), height_m=height_m)


def _element(lon: float, lat: float, **tags: str) -> dict[str, Any]:
    return {"tags": tags, "center": {"lon": lon, "lat": lat}}


class TestCandidates:
    """Plan coordinates stand in for degrees: `to_plan` is the identity."""

    def _found(self, *elements: dict[str, Any]):
        plans = {
            "TOWER": _square(0.0, 0.0, 10.0, 180.0),
            "PODIUM": _square(-5.0, -5.0, 20.0, 30.0),
            "ALONE": _square(100.0, 0.0, 10.0, 25.0),
        }
        return candidates(elements, plans, lambda lon, lat: (lon, lat))

    def test_a_tower_s_parts_collapse_onto_its_stem(self) -> None:
        found = self._found(
            *[_element(5.0, 5.0, **{"building:part": "yes", "building:material": "glass"})] * 3
        )
        assert found["TOWER"].classes == {"glass": 3}

    def test_the_podium_under_a_tower_is_dropped(self) -> None:
        """A centre point ignores height, so the tag lands on both."""
        assert TOWER_SHARE * 180.0 > 30.0
        found = self._found(_element(5.0, 5.0, building="yes", **{"building:material": "glass"}))
        assert set(found) == {"TOWER"}

    def test_a_low_building_on_its_own_is_kept(self) -> None:
        """Short is only a reason beside something taller on the same point."""
        found = self._found(_element(105.0, 5.0, building="yes", **{"building:material": "metal"}))
        assert found["ALONE"].classes == {"metal": 1}

    def test_a_name_comes_from_the_outline_on_the_same_stem(self) -> None:
        found = self._found(
            _element(5.0, 5.0, **{"building:part": "yes", "building:material": "glass"}),
            _element(6.0, 6.0, building="office", name="Example House"),
        )
        assert found["TOWER"].names == {"Example House"}

    def test_other_materials_and_untagged_buildings_propose_nothing(self) -> None:
        found = self._found(
            _element(5.0, 5.0, building="yes", **{"building:material": "concrete"}),
            _element(105.0, 5.0, building="yes"),
        )
        assert found == {}

    def test_a_site_under_construction_says_so(self) -> None:
        found = self._found(
            _element(105.0, 5.0, building="construction", **{"building:material": "glass"})
        )
        assert found["ALONE"].under_construction


class TestUnmatched:
    def test_a_stem_no_region_ships_is_named(self, hong_kong, tmp_path) -> None:
        """A region that does not hold a stem is no fault; a stem NO region
        holds is a typo, and a typo draws nothing."""
        stems = sorted(hong_kong.facade_materials)
        for region_id, shipped in (("wan_chai", stems[1:3]), ("central", stems[3:])):
            out = hong_kong.out_dir(region_id, tmp_path)
            out.mkdir(parents=True)
            (out / BUILDINGS_MANIFEST_NAME).write_text(
                json.dumps({"facade_materials": {"stems": shipped}}), encoding="utf-8"
            )

        assert unmatched(hong_kong, tmp_path) == stems[:1]
