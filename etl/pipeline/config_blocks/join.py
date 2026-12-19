"""`join:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import _thresholds


@dataclass(frozen=True)
class Join:
    """How far past its own bounds a region reads its sources (`Q116`, `P5-7c`).

    A road that crosses into a declared neighbour is owned whole by one region,
    which then measures a far half over sources its rectangle never selected —
    Wan Chai's sheets stop about 85 m past the shared line and the longest far
    half runs 133 m. `reach_m` widens sheet selection and every source-read bbox
    on the sides where a declared neighbour shares an edge, and nowhere else,
    so a region with no neighbour reads exactly what it read before.

    ⚠️ **`bounds` and the tile grid do not move** (`Q10`): this widens what is
    *read*, never where the region *is*. Whether a feature found in the margin
    is published at all is `roads.py`'s ownership rule, not this number.
    """

    reach_m: float


def _join(body: Any, where: str) -> Join | None:
    """The optional region-join block (`P5-7c`)."""
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    return Join(**_thresholds(body, where, positive=("reach_m",), signed=()))
