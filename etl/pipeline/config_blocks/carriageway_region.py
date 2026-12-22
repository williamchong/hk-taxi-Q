"""`carriageway_region:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import _thresholds


@dataclass(frozen=True)
class CarriagewayRegion:
    """The resolutions `pipeline/region.py` builds R at (`Q129`, `P3-33b`), and
    what `surface.py` makes of it.

    🔴 **The first three are RESOLUTIONS and none is a bound.** What the rails refuse and
    how far they cast are `carriageway_survey.width_bounds`' `hard_min_m` and
    `max_m`, read from that block and never restated here, so the region and the
    ray survey cannot drift onto two bars.
    """

    # Pitch of the Voronoi sites along each centreline. A boundary between two
    # territories is resolved to about half of it.
    sample_m: float
    # Station pitch of the rails cast to the kerb lines where HyD is silent.
    rail_m: float
    # Pitch of the stations a territory's left and right extents are published
    # at, between the published vertices. `surface.py` inserts a ribbon station
    # at each, so this is also the along-road resolution of the drawn kerb.
    station_m: float
    # How far a territory's rail may sit from the straight line between two kept
    # stations before `surface.py` keeps the station between them. The one value
    # here that is NOT a resolution: it trades triangles for kerb fidelity.
    rail_tolerance_m: float
    # The shortest outward bump a ribbon's rail still follows. Anything shorter —
    # a lay-by, a bus bay, the mouth of a road with no centreline — is let go of
    # and drawn as area, so a straight road's lane lines stay straight. AUTHORED:
    # no publisher says how long a bay is.
    rail_opening_m: float
    # The widest gap between two of HyD's Pavement Polygons that is still their
    # SEAM and not a kerb. The publisher tiles the carriageway and its tiles do
    # not always meet; the union is closed by this much before anything reads it.
    seam_m: float
    # An area triangle both steeper than the grade and taller than the rise is
    # laid flat at its lowest corner: it joins a road on a structure to the
    # ground beside it, which is a drop and not a slope (`Q338`).
    area_max_grade_pct: float
    area_max_rise_m: float


def _carriageway_region(body: Any, where: str) -> CarriagewayRegion | None:
    """The optional region block (`Q129`)."""
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    return CarriagewayRegion(
        **_thresholds(
            body,
            where,
            positive=(
                "sample_m",
                "rail_m",
                "station_m",
                "rail_tolerance_m",
                "rail_opening_m",
                "seam_m",
                "area_max_grade_pct",
                "area_max_rise_m",
            ),
            signed=(),
        )
    )
