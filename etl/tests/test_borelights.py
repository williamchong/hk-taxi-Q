"""The row of lights under a bore's roof (`Q352`)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from pipeline.borelights import BORE_LIGHTS_KEY, bore_lights
from pipeline.config_blocks.lamps import BoreLights

GRAPH = {
    "edges": [
        {"id": 0, "elevation_level": 0, "from": 0, "to": 1},
        {"id": 1, "elevation_level": -1, "from": 1, "to": 2},
        {"id": 2, "elevation_level": 0, "from": 2, "to": 3},
        # Shut at its far end: no light (`Q21`).
        {"id": 3, "elevation_level": -1, "from": 3, "to": 4},
    ]
}
SURFACE = {
    "ribbons": [
        {"edge": 1, "level": -1, "rails": [[(x, -2.0, z) for x in (0.0, 60.0)] for z in (-3, 3)]},
        {"edge": 3, "level": -1, "rails": [[(x, -2.0, z) for x in (80.0, 140.0)] for z in (-3, 3)]},
        {"edge": 0, "level": 0, "rails": [[(x, 0.0, z) for x in (-20.0, 0.0)] for z in (-3, 3)]},
    ]
}


def _city(rule: BoreLights | None, headroom_m: float | None = 4.8) -> SimpleNamespace:
    press = SimpleNamespace(bore_headroom_m=headroom_m)
    return SimpleNamespace(
        lamps=SimpleNamespace(bore_lights=rule),
        buildings=SimpleNamespace(ground_press=press),
    )


def test_a_row_hangs_under_the_roof_centred_in_whole_bays() -> None:
    lights = bore_lights(_city(BoreLights(spacing_m=25.0, below_roof_m=0.15)), GRAPH, SURFACE)
    # 60 m at 25 m is two bays of 30: half a bay in from each mouth.
    assert lights == {
        BORE_LIGHTS_KEY: [[15.0, pytest.approx(2.65), 0.0], [45.0, pytest.approx(2.65), 0.0]]
    }


def test_a_bore_shorter_than_a_bay_takes_one_light() -> None:
    rule = BoreLights(spacing_m=500.0, below_roof_m=0.15)
    assert [at[0] for at in bore_lights(_city(rule), GRAPH, SURFACE)[BORE_LIGHTS_KEY]] == [30.0]


def test_no_key_without_the_block_a_roof_or_a_bore() -> None:
    rule = BoreLights(spacing_m=25.0, below_roof_m=0.15)
    assert bore_lights(_city(None), GRAPH, SURFACE) == {}
    assert bore_lights(_city(rule, headroom_m=None), GRAPH, SURFACE) == {}
    shut = {"edges": GRAPH["edges"][:2]}
    assert bore_lights(_city(rule), shut, SURFACE) == {}
