"""`clearance:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import _thresholds


@dataclass(frozen=True)
class Clearance:
    """The bar `P3-29`'s player fence is set at — the car's own width.

    🔴 **This number describes the taxi, not Hong Kong, and it is mirrored
    rather than shared.** It is `taxi.tscn`'s box collider, which the ETL cannot
    read; `tools/ground_clearance.py` documents the same mirror of
    `handling.tres` for the same reason. It lives in the city config because the
    pipeline is what has to measure against it (hard rule 4: a bar is data), and
    the duplication is the price of the ETL never importing the game.

    🔴 **A player fence and a routing bar are two bars.** `roads.lane_width_m`
    (3.20 m) is whether traffic should be *routed* down an edge, which is what
    `Q51` gates on; this is whether the **player** is stuck. Re-pointing
    `RoadGraph.is_passable` at this value would send traffic down `e207`'s
    1.95 m, which is why `Q19` ruled they may never be merged.

    ⚠️ **There is deliberately no vertical companion here, and that is a
    measured refusal rather than an omission.** `Q19` prescribed a step bar
    beside this one — a step over `handling.tres`' 0.18 m suspension travel
    inside the drawn carriageway — and `P3-29` built it, measured it and
    withdrew it: it fences three climbing edges whose ribbon merely disagrees
    with the deck it rests on by ~0.2 m, and it does not catch `e99` FLEMING
    ROAD, the edge it was prescribed for. The 0.18-0.30 m band is not an empty
    gap; it is the band `Q23`'s bumper floor exists to suppress. The
    measurement lives in `tools/ground_clearance.py` instead. See `Q19`.
    """

    # What a station has to keep clear for the player to get through at all.
    car_width_m: float


def _clearance(body: Any, where: str) -> Clearance | None:
    """The optional car-bar block (`P3-29`).

    Through `_thresholds` rather than `_measures`, so the closed-key-set check
    applies: `_carve` above skips it and would silently ignore a spare key,
    which on a block this small is most of the ways to get it wrong. It is also
    what refuses a `suspension_travel_m` re-added here without the argument
    above being re-opened.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    values = _thresholds(body, where, positive=("car_width_m",), signed=())
    return Clearance(**values)
