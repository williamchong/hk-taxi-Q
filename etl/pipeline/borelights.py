"""The lights along the roof of a bore open at both ends (`Q352`).

No source publishes a tunnel's lighting: these are placed, a row down the
middle of each bore at an even spacing, under the roof the `press` stage
stands. `lamps.py` writes them into its placements document under
`BORE_LIGHTS_KEY`; the game hangs a fitting and a pool of light at each.
"""

from __future__ import annotations

import numpy as np

from pipeline import through_bores
from pipeline.config import Config
from pipeline.polyline import plan_lengths_2d

# The placements document's key: each light as `[x, y, z]`, the fitting's
# underside. `game/scripts/city/bore_lights.gd`'s `KEY` is the reader.
BORE_LIGHTS_KEY = "bore_lights"


def bore_lights(city: Config, graph: dict, surface: dict) -> dict[str, list[list[float]]]:
    """`{BORE_LIGHTS_KEY: [...]}`, or `{}` where the city lights no bore, stands
    no roof over one, or the region has none: the document then carries no key."""
    rule = city.lamps.bore_lights if city.lamps is not None else None
    press = city.buildings.ground_press
    if rule is None or press is None or press.bore_headroom_m is None:
        return {}
    wanted = through_bores.ids(graph)
    lights: list[list[float]] = []
    for ribbon in surface.get("ribbons", ()):
        if int(ribbon.get("edge", -1)) not in wanted:
            continue
        first, second = (np.asarray(rail, dtype=np.float64) for rail in ribbon["rails"])
        middle = 0.5 * (first + second)
        along = plan_lengths_2d(middle[:, [0, 2]])
        # A whole number of bays, the row centred: half a bay short of each mouth.
        count = max(1, round(float(along[-1]) / rule.spacing_m))
        at = (np.arange(count) + 0.5) * float(along[-1]) / count
        hang = press.bore_headroom_m - rule.below_roof_m
        for x, y, z in zip(
            *(np.interp(at, along, middle[:, axis]) for axis in range(3)), strict=True
        ):
            lights.append([round(float(x), 3), round(float(y + hang), 3), round(float(z), 3)])
    return {BORE_LIGHTS_KEY: lights} if lights else {}
