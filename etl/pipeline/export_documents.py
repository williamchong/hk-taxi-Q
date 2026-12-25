"""The two blocks `export.build_region` assembles from other stages' output.

`_carriageway` folds the drawn and the clear widths into `city.json`'s
`carriageway`, and `_landmarks_document` writes `landmarks.json` from the city
config. `Box` is the bounding box both sides of the assembly grow.
"""

from __future__ import annotations

from collections.abc import Sequence

from pipeline.clearance import CLEARANCE_NAME, NOT_MEASURED
from pipeline.config import Config
from pipeline.config_blocks.landmarks import landmark_in_region
from pipeline.crs import GameTransform
from pipeline.documents import round_position
from pipeline.export_shipped import LANDMARKS_SCHEMA
from pipeline.gltf import Bounds
from pipeline.surface import SURFACE_MANIFEST_NAME


class Box:
    """A growing axis-aligned bounding box.

    Starts empty rather than at the origin: a box seeded with `Vector3.ZERO`
    would report a region reaching back to (0, 0, 0) whatever its contents do,
    which is the same trap `road_preview.gd` sidesteps with its `measured` flag.
    """

    def __init__(self) -> None:
        self.low: list[float] | None = None
        self.high: list[float] | None = None

    def add(self, point: Sequence[float]) -> None:
        if self.low is None or self.high is None:
            self.low = [float(value) for value in point]
            self.high = list(self.low)
            return
        for axis in range(3):
            self.low[axis] = min(self.low[axis], float(point[axis]))
            self.high[axis] = max(self.high[axis], float(point[axis]))

    def add_box(self, aabb: Sequence[Sequence[float]]) -> None:
        self.add(aabb[0])
        self.add(aabb[1])

    def corners(self) -> Bounds:
        if self.low is None or self.high is None:
            raise ValueError("nothing was added to this box")
        low, high = self.low, self.high
        return ((low[0], low[1], low[2]), (high[0], high[1], high[2]))


def _carriageway(surface: dict, clearance: dict, graph: dict) -> list[dict]:
    """The per-station carriageway table the game reads.

    Two stages measured this and neither could have measured both — `surface.py`
    knows how wide it drew the ribbon, `clearance.py` knows what stands in it —
    so the join happens here, where every other reconciliation of the stage
    outputs already does.

    `trim_m` travels since `P3-3c` (city schema 41): where each end's ribbon met
    its junction cap, which is where a moving car's turn begins and ends — the
    traffic asked it after the user watched cars drive into a crossroad's middle
    before turning (2026-10-29). And `stub`, true on an edge whose two ends lie
    in one of `surface.py`'s junction clusters: road INSIDE a junction, which a
    turn crosses rather than a car drives along. The cluster is the surface's
    measurement (`junctions`); nothing here decides one.

    Refused rather than padded when the two disagree about an edge. `P2-2` warns
    and falls back on a short half-width array because a lane centre off the
    tarmac is survivable; a short *clearance* array is not the same kind of
    mistake, because the station it fails to describe is the one a router would
    then believe is clear.
    """
    measured = {int(entry["edge"]): entry["clear_width_m"] for entry in clearance["clearance"]}
    cluster_of = {
        int(node): index
        for index, junction in enumerate(surface["junctions"])
        for node in junction["nodes"]
    }
    ends = {int(edge["id"]): (int(edge["from"]), int(edge["to"])) for edge in graph["edges"]}
    table = []
    for entry in surface["carriageway"]:
        edge_id = int(entry["edge"])
        halves = entry["half_width_m"]
        clear = measured.get(edge_id)
        if clear is None or len(clear) != len(halves):
            raise ValueError(
                f"edge {edge_id} has {len(halves)} drawn half-widths and "
                f"{'no' if clear is None else len(clear)} clearances; "
                f"{SURFACE_MANIFEST_NAME} and {CLEARANCE_NAME} are from different runs"
            )
        if any(width < 0.0 and width != NOT_MEASURED for width in clear):
            raise ValueError(f"edge {edge_id} publishes a negative clearance that is not a refusal")
        table.append(
            {
                "edge": edge_id,
                "half_width_m": halves,
                # 🔴 **Where each station's ribbon is CENTRED (`Q107`).** The
                # two rails are cut to their deck independently, so the ribbon
                # is not symmetric about the published centreline and a
                # half-width alone does not say where it is. `Q106` is what
                # dropping it costs: four instruments rebuilt the road from
                # `half_width_m` about a centreline the paint had left, and all
                # four were wrong about the whole off-grade network.
                "offset_m": entry["offset_m"],
                "clear_width_m": clear,
                "trim_m": entry["trim_m"],
                "stub": _is_stub(ends.get(edge_id), cluster_of),
                # Present on a level-0 territory edge only (`Q129`, `P3-33c`): the
                # lane count the ribbon is PAINTED with, which a share narrower
                # than its graph count cuts. Additive — `RoadGraph`'s driving line
                # and the arrow slots read the graph's `lanes` and are not wrong to.
                # And the corridor `clear_width_m` was measured across — kerb to
                # kerb, through every share. Absent off-grade and wherever no
                # region is built, where the corridor IS the ribbon. One guard: the
                # surface publishes the pair together or not at all.
                # 🔴 **`corridor_offset_m` travels with it (`P3-33e`)**, for the
                # reason `offset_m` does above: the corridor is not centred on the
                # centreline — 0.91 m off at p50 on Wan Chai, 7.71 m at worst — and
                # a grader handed the half-width alone walks the wrong window.
                # Additive: the game compares widths and never places the corridor.
                **(
                    {
                        "lanes_painted": entry["lanes_painted"],
                        "corridor_half_width_m": entry["corridor_half_width_m"],
                        "corridor_offset_m": entry["corridor_offset_m"],
                    }
                    if "corridor_half_width_m" in entry
                    else {}
                ),
            }
        )
    return table


def _is_stub(ends: tuple[int, int] | None, cluster_of: dict[int, int]) -> bool:
    """Whether both ends of an edge lie in one junction cluster."""
    if ends is None:
        return False
    start, end = (cluster_of.get(node) for node in ends)
    return start is not None and start == end


def _landmarks_document(
    city: Config, region_id: str, buildings: dict, transform: GameTransform
) -> dict:
    """The hero-placement document (`P3-6`), from config plus what the
    building stage actually dropped.

    Only landmarks inside this region's rectangle ship with it — `config.py`
    guarantees each lies in *some* region, and a hero belongs to the region
    that contains it. Positions arrive in the projected CRS and leave in game
    space; this is the one conversion, so nothing downstream ever sees an
    easting.

    `excluded_bounds` is the game-space union, over the entry's stems, of the
    AABBs `buildings.json` recorded at exclusion time — the geometry the
    in-engine verifier probes the tiles against. `None` when no stem matched
    anything; written rather than omitted so `validate` reports the mismatch
    instead of this function hiding it — and honestly `None` for an authored
    asset that claims no stems (`P5-10`), which `validate` lets stand.
    """
    high_x, high_z = city.region_high(region_id)
    excluded = buildings.get("excluded", {})
    entries = []
    for landmark in city.landmarks:
        # The shared predicate, deliberately: the landmarks stage builds the
        # models this document places, and two spellings of "in this region"
        # is how a model ends up built with no entry, or placed with no model.
        if not landmark_in_region(landmark, transform, high_x, high_z):
            continue
        x, y, z = transform.to_game(landmark.easting, landmark.northing, landmark.elevation)
        bounds = None
        recorded = [excluded[stem] for stem in landmark.replaces_source_ids if stem in excluded]
        if recorded:
            union = Box()
            for aabb in recorded:
                union.add_box(aabb)
            low, high = union.corners()
            bounds = [round_position(low), round_position(high)]
        entries.append(
            {
                "id": landmark.id,
                "asset": landmark.asset,
                "transform": {
                    "pos": round_position((x, y, z)),
                    # A compass bearing — 0 at north, rising eastward, the
                    # `CityManifest.bearing_deg` convention. The game converts.
                    "rot_y_deg": landmark.rot_y_deg,
                },
                "name": {"en": landmark.name_en, "zh": landmark.name_zh},
                "replaces_source_ids": list(landmark.replaces_source_ids),
                "excluded_bounds": bounds,
                # What `verify_landmarks.gd` holds the placed model to —
                # config data, carried so the ceiling lives with the entry it
                # grades rather than as an in-engine constant.
                "triangle_budget": landmark.triangle_budget,
                # Rocked by the runtime on `tuning/moored.tres` (`Q254`);
                # `pos.y` is then the basemap's water level, the hull at rest.
                "afloat": landmark.afloat,
            }
        )
    return {
        "schema_version": LANDMARKS_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        "landmarks": entries,
    }
