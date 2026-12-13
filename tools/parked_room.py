"""How much road the parked roster leaves to drive past, measured off the asphalt.

    .venv/bin/python tools/parked_room.py --region causeway_bay
    .venv/bin/python tools/parked_room.py --region causeway_bay --sweep

`Q296`. `pipeline/parked.py` refuses a vehicle it invents where the road keeps
too little room beside it, and until `Q296` it took that room from the rows the
candidate planned for itself: a fill car across from a published bay walled a
6.1 m one-way street to 2.0 m (Causeway Bay's e130, e131, e197; Wan Chai's
e707) and every car on it waited the whole drive. This is the second
implementation of that room, as an instrument, and it imports nothing of the
stage's (`test_grader_copies.py`).

**The room at a station** is the widest stretch of drawn asphalt across the
road there, clear of every parked footprint within `merge_m` along the road.
The asphalt is the region's level-0 carriageway with its islands out, never an
edge's own kerb stations: those are a SHARE of a junction (`Q57`) and read a
seam with the road beside as a kerb. `merge_m` is why two vehicles on opposite
kerbs a few metres apart read as one wall: nothing as long as a car slaloms
between them.

**Who stands at the pinch.** `invented` is a station whose room clears the bar
with the fill, the frontages and the taxi queues taken away: the stage's own
doing. A stop's own vehicle is as found (`Q297`, built and withdrawn).
`published` is one the bays alone pinch, which the stage does not refuse.

**A bend widens what is passed** (`Q299`): a car's box keeps its heading while
the lanes turn under it, so each parked vehicle is passed half the passing
vehicle's length times the sine of the road's turn about it wider, as
`TrafficSystem._measure_parked` reads `bend`. So the room is a vehicle's own:
the summary measures it for the traffic's kind and `ROUTED_KINDS` in turn, and the table is the
traffic's own kind's.

Hours are read: two vehicles that never stand in the same hour pinch nothing
together. A `chance` under 1 is read as standing.

⚠️ **This grades rather than checks and exits 0 whatever it finds.**
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))

from pipeline.busroutes import (  # noqa: E402
    BUS_ROUTES_SCHEMA,
    BUSROUTES_MANIFEST_NAME,
    BUSROUTES_MANIFEST_SCHEMA,
)
from pipeline.config import (  # noqa: E402
    SOURCE_FILL,
    SOURCE_FRONTAGE,
    SOURCE_STAND,
    Config,
    load_config,
)
from pipeline.documents import read_document, read_published  # noqa: E402
from pipeline.drawnroad import drawn_carriageway, ribbons  # noqa: E402
from pipeline.polyline import (  # noqa: E402
    frame,
    plan_lengths_2d,
    plan_projections,
    plan_steps_2d,
)
from pipeline.roads import ROADGRAPH_NAME, read_graph  # noqa: E402
from pipeline.surface import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA  # noqa: E402

log = logging.getLogger(__name__)

PLACEMENTS_NAME = "parked_placements.json"
# The sources the stage invents a vehicle for and may refuse on this bar.
INVENTED = frozenset({SOURCE_FILL, SOURCE_FRONTAGE, SOURCE_STAND})
# Metres between the stations a road is read at.
STATION_M = 0.5
# How far each way across the road a station looks for asphalt.
REACH_M = 30.0
# A station this far off the asphalt is not on the road.
ON_ROAD_M = 0.5
# Whose room is measured: the wandering traffic's kind is `parked.clearances.
# traffic_kind`, and these are the routed fleet's, the wider and longer two.
ROUTED_KINDS = ("minibus", "bus")
SWEEP_M = (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0)
NAMED_LIMIT = 25


@dataclass(frozen=True)
class Vehicle:
    """One parked vehicle in its own edge's frame: metres along the centreline
    and metres across it, nearside positive."""

    along: tuple[float, float]
    across: tuple[float, float]
    source: str
    hours: tuple[float, float] | None
    # The sine of the most the road turns within `bend_reach_m` of it.
    bend: float = 0.0

    def passed(self, passing_m: float) -> tuple[float, float]:
        """Its span across the road as a vehicle `passing_m` long passes it."""
        swing = passing_m / 2.0 * self.bend
        return self.across[0] - swing, self.across[1] + swing


@dataclass(frozen=True)
class Pinch:
    """The tightest station of one edge."""

    edge: int
    room_m: float
    # The room with every `INVENTED` vehicle taken away.
    published_room_m: float
    along_m: float
    hour: float | None
    sources: tuple[str, ...]
    one_way: bool
    stop_road: bool

    def invented(self, bar_m: float) -> bool:
        """Whether the stage's own vehicles are what takes it under `bar_m`."""
        return self.room_m < bar_m <= self.published_room_m


def _standing(vehicle: Vehicle, hour: float | None) -> bool:
    if vehicle.hours is None or hour is None:
        return True
    low, high = vehicle.hours
    return low <= hour < high if low < high else hour >= low or hour < high


class Centreline:
    """One edge's plan polyline, as the frame its road is measured in. A bend
    carries the frame round with it: across a straight chord, a car 6 m on
    round a corner reads as standing in the middle of the road."""

    def __init__(self, plan: np.ndarray) -> None:
        self.plan = plan
        self.steps = np.diff(plan, axis=0)
        self.lengths = plan_steps_2d(plan)
        self.starts = plan_lengths_2d(plan)
        self.length_m = float(self.starts[-1])

    def at(self, along_m: float) -> tuple[np.ndarray, np.ndarray] | None:
        """The point `along_m` down the line and the unit normal there, nearside
        positive; nothing on a segment of no length."""
        last = len(self.steps) - 1
        index = int(np.clip(np.searchsorted(self.starts, along_m, side="right") - 1, 0, last))
        if self.lengths[index] <= 0.0:
            return None
        along = self.steps[index] / self.lengths[index]
        point = self.plan[index] + along * (along_m - self.starts[index])
        return point, np.array([along[1], -along[0]])

    def bend(self, along: tuple[float, float], reach_m: float) -> float:
        """The sine of the most the line turns between `reach_m` short of
        `along`, its middle and `reach_m` past it, never past a right angle."""
        frames = [
            self.at(float(np.clip(at, 0.0, self.length_m)))
            for at in (along[0] - reach_m, (along[0] + along[1]) / 2.0, along[1] + reach_m)
        ]
        normals = [found[1] for found in frames if found is not None]
        turned = max(
            (
                float(np.arccos(np.clip(a @ b, -1.0, 1.0)))
                for index, a in enumerate(normals)
                for b in normals[index + 1 :]
            ),
            default=0.0,
        )
        return float(np.sin(min(turned, np.pi / 2.0)))

    def locate(self, point: np.ndarray) -> tuple[float, float]:
        """`point` as metres along and across, by its nearest segment."""
        fraction, gap = plan_projections(point, self.plan[:-1], self.steps)
        index = int(np.argmin(np.where(self.lengths > 0.0, gap, np.inf)))
        along = self.steps[index] / self.lengths[index]
        reach = float(np.clip(fraction[index], 0.0, 1.0)) * self.lengths[index]
        across = float((point - self.plan[index]) @ np.array([along[1], -along[0]]))
        return float(self.starts[index]) + reach, across


def _corners(entry: dict, city: Config) -> np.ndarray:
    spec = city.parked
    assert spec is not None
    vehicle = spec.vehicle(entry["kind"])
    x, _, z = entry["transform"]["pos"]
    along, across = frame(float(entry["transform"]["rot_y_deg"]))
    half_l, half_w = vehicle.length_m / 2.0, vehicle.width_m / 2.0
    centre = np.array([float(x), float(z)])
    return np.array(
        [
            centre + along * half_l + across * half_w,
            centre + along * half_l - across * half_w,
            centre - along * half_l - across * half_w,
            centre - along * half_l + across * half_w,
        ]
    )


def _widest(low: float, high: float, taken: list[tuple[float, float]]) -> float:
    """The widest stretch of `[low, high]` outside every interval in `taken`."""
    widest, at = 0.0, low
    for start, end in sorted(taken):
        widest = max(widest, min(start, high) - at)
        at = max(at, end)
    return max(widest, high - at, 0.0)


def _chord(
    asphalt: shapely.Geometry, point: np.ndarray, normal: np.ndarray
) -> tuple[float, float] | None:
    """The asphalt across the road through `point`, as offsets along `normal`."""
    line = shapely.LineString([point - REACH_M * normal, point + REACH_M * normal])
    here = shapely.Point(point)
    for part in shapely.get_parts(shapely.intersection(line, asphalt)):
        if part.geom_type == "LineString" and part.distance(here) <= ON_ROAD_M:
            ends = (np.asarray(part.coords) - point) @ normal
            return float(ends.min()), float(ends.max())
    return None


def _hours_to_ask(near: list[Vehicle]) -> list[float | None]:
    """The hours at which the most of `near` can stand at once: each window's
    opening. Room only shrinks as more stand, so no other hour is tighter."""
    opens = sorted({vehicle.hours[0] for vehicle in near if vehicle.hours is not None})
    return [*opens] if opens else [None]


def _tightest(
    edge: int,
    line: Centreline,
    vehicles: list[Vehicle],
    asphalt: shapely.Geometry,
    merge_m: float,
    passing_m: float,
    one_way: bool,
    stop_road: bool,
) -> Pinch | None:
    """The station of `line` with the least room beside `vehicles`."""
    worst: Pinch | None = None
    for along_m in np.arange(0.0, line.length_m, STATION_M):
        near = [
            vehicle
            for vehicle in vehicles
            if vehicle.along[0] - merge_m <= along_m <= vehicle.along[1] + merge_m
        ]
        if not near:
            continue
        frame_here = line.at(float(along_m))
        if frame_here is None:
            continue
        chord = _chord(asphalt, *frame_here)
        if chord is None:
            continue
        for hour in _hours_to_ask(near):
            stood = [vehicle for vehicle in near if _standing(vehicle, hour)]
            room_m = _widest(*chord, [vehicle.passed(passing_m) for vehicle in stood])
            if worst is not None and room_m >= worst.room_m:
                continue
            found = [
                vehicle.passed(passing_m) for vehicle in stood if vehicle.source not in INVENTED
            ]
            worst = Pinch(
                edge,
                room_m,
                _widest(*chord, found),
                float(along_m),
                hour,
                tuple(sorted({vehicle.source for vehicle in stood})),
                one_way,
                stop_road,
            )
    return worst


def measure(
    city: Config, region_id: str, out_root: Path | None, merge_m: float, passing_m: float
) -> tuple[list[Pinch], int]:
    """Each parked edge's tightest station for a vehicle `passing_m` long, and
    how many edges carry parking."""
    out_dir = city.out_dir(region_id, out_root)
    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    surface = read_document(
        out_dir / SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA, "python -m pipeline.surface"
    )
    asphalt = drawn_carriageway(city, out_dir, region_id)
    if asphalt is None:
        raise SystemExit(f"{region_id}: no carriageway region to measure room on")
    routes = read_published(
        out_dir, BUSROUTES_MANIFEST_NAME, BUSROUTES_MANIFEST_SCHEMA, BUS_ROUTES_SCHEMA, "busroutes"
    )
    stop_roads = {
        int(stop["edge"]) for route in routes.get("routes", ()) for stop in route["stops"]
    }
    lines = {
        edge: Centreline(np.asarray(ribbon.plan, dtype=np.float64))
        for edge, ribbon in ribbons(graph, surface).items()
    }
    spec = city.parked
    assert spec is not None
    # As far each way as the traffic reads a bend: its longest vehicle's half.
    bend_reach_m = max(vehicle.length_m for vehicle in spec.vehicles.values()) / 2.0
    by_edge: dict[int, list[Vehicle]] = {}
    for entry in json.loads((out_dir / PLACEMENTS_NAME).read_text())["placements"]:
        line = lines.get(int(entry["edge"]))
        if line is None:
            continue
        located = np.array([line.locate(corner) for corner in _corners(entry, city)])
        along = (float(located[:, 0].min()), float(located[:, 0].max()))
        hours = entry["hours"]
        by_edge.setdefault(int(entry["edge"]), []).append(
            Vehicle(
                along,
                (float(located[:, 1].min()), float(located[:, 1].max())),
                str(entry["source"]),
                None if hours is None else (float(hours[0]), float(hours[1])),
                line.bend(along, bend_reach_m),
            )
        )
    edges = {int(edge["id"]): edge for edge in graph["edges"]}
    pinches: list[Pinch] = []
    for edge_id, vehicles in sorted(by_edge.items()):
        worst = _tightest(
            edge_id,
            lines[edge_id],
            vehicles,
            asphalt,
            merge_m,
            passing_m,
            str(edges[edge_id]["direction"]) != "both",
            edge_id in stop_roads,
        )
        if worst is not None:
            pinches.append(worst)
    return pinches, len(by_edge)


def _under(pinches: list[Pinch], bar_m: float) -> str:
    under = [pinch for pinch in pinches if pinch.room_m < bar_m]
    return f"{len(under)} ({sum(pinch.invented(bar_m) for pinch in under)} invented)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--region", required=True)
    parser.add_argument("--out-root", type=Path, default=None)
    parser.add_argument("--merge-m", type=float, default=None)
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="the traffic kind's count at each of SWEEP_M's merge distances; --merge-m is not read",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    city = load_config()
    spec = city.parked
    if spec is None:
        log.info("parked_room: the city declares no parked block")
        return 0
    clear = spec.clearances
    # Each kind's bar: its width and the traffic's side clearance each side.
    kinds = {
        kind: (spec.vehicle(kind).width_m + 2.0 * clear.route_side_m, spec.vehicle(kind).length_m)
        for kind in (clear.traffic_kind, *ROUTED_KINDS)
    }
    bar_m, passing_m = kinds[clear.traffic_kind]
    if args.sweep:
        log.info(
            "parked_room %s: edges under a %s's %.1f m by merge distance",
            args.region,
            clear.traffic_kind,
            bar_m,
        )
        for swept in SWEEP_M:
            pinches, _ = measure(city, args.region, args.out_root, swept, passing_m)
            log.info("  merge %4.1f m: %s", swept, _under(pinches, bar_m))
        return 0
    merge_m = clear.room_merge_m if args.merge_m is None else args.merge_m
    measured = {
        kind: measure(city, args.region, args.out_root, merge_m, kind_m)
        for kind, (_, kind_m) in kinds.items()
    }
    cells = [
        f"{kind} <{kinds[kind][0]:g} m: {_under(found, kinds[kind][0])}"
        for kind, (found, _) in measured.items()
    ]
    pinches, parked_edges = measured[clear.traffic_kind]
    log.info(
        "parked_room %s: %d edges carry parking, merge %.1f m; %s",
        args.region,
        parked_edges,
        merge_m,
        ", ".join(cells),
    )
    under = sorted((p for p in pinches if p.room_m < bar_m), key=lambda p: (p.room_m, p.edge))
    for pinch in under[:NAMED_LIMIT]:
        log.info(
            "  e%-4d %s %s room %.2f m (%.2f published alone) at %.1f m%s: %s — %s",
            pinch.edge,
            "one-way" if pinch.one_way else "two-way",
            "stop road" if pinch.stop_road else "         ",
            pinch.room_m,
            pinch.published_room_m,
            pinch.along_m,
            "" if pinch.hour is None else f", {pinch.hour:g} h",
            "+".join(pinch.sources),
            "invented" if pinch.invented(bar_m) else "published",
        )
    if len(under) > NAMED_LIMIT:
        log.info("  … and %d more", len(under) - NAMED_LIMIT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
