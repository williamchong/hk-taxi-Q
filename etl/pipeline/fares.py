"""Published taxi points to fare nodes (`P1-5`).

Reads the taxi-stand and pick-up/drop-off datasets a previous fetch cached,
keeps the ones inside the region, attaches each to the road edge it belongs to,
and writes `fares.json` per the contract in `docs/ARCHITECTURE.md`.

Four measurements off the two sources decide the shape of this — see
`docs/DATA_SOURCES.md`:

- **Snapping is never ambiguous — for the two taxi datasets it was measured
  on.** Every one of the region's 29 points sits 1.18-8.37 m from a road
  centreline, and the runner-up edge is at least 4.28 m further away. These are
  kerbside positions against a centreline graph, so the distance is about half a
  carriageway and the nearest edge is the road the point is on. No tie-breaking
  rule was needed, and inventing one would be guessing.
  ⚠️ **That margin is a fact about those two sources, not about this stage.**
  `P3-14` added 19 tram stops, and one of them — `f_032`, on Hennessy Road under
  the Canal Road Flyover — was won by the deck overhead by 0.80 m and took its
  height, 12.562 m against 3.947 m for the road it is on. Candidates are
  restricted to `elevation_level == 0` in `build_region` for that reason, the
  same restriction `kerbside.py`, `tramway.py` and `arrows.py` make, and
  `FareReport.off_grade_nearer` counts the points it changes the answer for.
- **The source positions are quantised to whole metres.** Published as lon/lat
  to ten decimal places, but every one round-trips to an exact metre on the
  HK1980 grid. So a fare node's position carries about half a metre of its own
  uncertainty, which is why nothing here tries to be more precise than that —
  and why the 4.28 m margin above is comfortable rather than marginal.
- **The source's own prose confirms it.** 28 of the 29 snap to an edge with an
  English name, and in 28 of those 28 that street name appears in the point's
  free-text `Location_EN`. The geometry pipeline never reads that text, so the
  agreement is independent evidence rather than a tautology.
- **The category field is free text, not an enum.** Sixteen distinct spellings
  territory-wide, several carrying an operating-time note after a newline. The
  city file collapses them with ordered substring rules; `Q14` records what is
  lost.
- **A quarter of the pick-up/drop-off points are drop-off only.** 66 of 275,
  and 4 of the region's 15. Carried as `pickup`/`dropoff` rather than flattened.

Nothing here knows a Hong Kong fact: dataset URLs, property names, category
spellings and the snap limit all arrive from `config/hong_kong.yaml`.
"""

from __future__ import annotations

import argparse
import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import shapely

from pipeline import gdb
from pipeline.config import (
    STATION_EXIT,
    TAXI_STAND,
    Config,
    FareCategory,
    FareGroup,
    Places,
    Station,
    Stations,
    StreetSpots,
    load_config,
)
from pipeline.crs import GameTransform, transformer
from pipeline.documents import round_position, write_document
from pipeline.fetch import cached_source, read_feature_collection, source_reads
from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.polyline import Segments, Snap, plan_lengths
from pipeline.roads import JUNCTION, ROADGRAPH_NAME, clean_text, read_graph

log = logging.getLogger(__name__)

FARES_NAME = "fares.json"
# The `kind` a street spot carries, so a consumer that holds one beside a
# published node can tell them apart without knowing which list it came from.
STREET = "street"
FARES_SCHEMA = 1

# Node ids in the data contract are `f_001`. Zero-padded to three so a listing
# sorts in the order the nodes were written; wider ids simply grow past it.
_ID_FORMAT = "f_{:03d}"
# Street spots (`StreetSpots`) are numbered apart, so adding or losing one
# never renumbers a published point.
_STREET_ID_FORMAT = "s_{:04d}"


@dataclass(frozen=True)
class FareNode:
    id: str
    # The *source* position — the kerbside, not the carriageway. Deliberate:
    # 11 of the region's 29 points lie outside even the widened road surface,
    # and this is where the passenger stands. Where the taxi stops is
    # `nearest_edge` at `edge_t`, which is recoverable; this is not.
    pos: tuple[float, float, float]
    kind: str
    stand_category: str | None
    name: dict[str, str | None]
    nearest_edge: int
    # How far along that edge, as a fraction of its plan length. Without it
    # `nearest_edge` names a road that can be 200 m long and leaves the game to
    # redo the projection this stage just did.
    edge_t: float
    pickup: bool
    dropoff: bool
    # The named building the passenger stands at (`P3-5a`, `Q142`): the nearest
    # current name in the city's building-name table within
    # `places.max_distance_m` of `pos`, or None. What a passenger says —
    # "新鴻基中心" — where `name` is what the publisher wrote about the kerb.
    place: dict[str, str | None] | None
    # A station exit's own station (its `en` in `fares.stations.table`) and
    # letter (`P3-107`): what `stops.py` letters its sign from. Written only on
    # a `station_exit` node, so every other node's bytes are unchanged.
    exit: dict[str, str | None] | None = None


@dataclass(frozen=True)
class Place:
    """One named footprint, in game plan metres."""

    name_en: str | None
    name_zh: str | None
    footprint: shapely.Polygon

    def distance_m(self, x: float, z: float) -> float:
        """Plan distance from the point to the footprint: 0 inside it."""
        return float(self.footprint.distance(shapely.Point(x, z)))


@dataclass(frozen=True)
class StreetSpot:
    """One kerb a passenger may flag a cab at, off any published point."""

    id: str
    # Where the passenger stands: the kerb, half the road's width off the
    # centreline on `side`. Like a `FareNode`'s, the stop is `nearest_edge` at
    # `edge_t`, and this is what the building was looked up from.
    pos: tuple[float, float, float]
    nearest_edge: int
    edge_t: float
    side: str
    place: dict[str, str | None]


@dataclass
class StreetReport:
    """Every station considered, by what refused it."""

    spots: list[StreetSpot] = field(default_factory=list)
    stations: int = 0
    restricted: int = 0
    unnamed: int = 0
    outside: int = 0
    # Edges refused whole, before any station.
    bus_lane_edges: int = 0
    fast_edges: int = 0


@dataclass
class FareReport:
    nodes: list[FareNode] = field(default_factory=list)
    # Features in the fetched datasets, before any filtering. These are
    # whole-territory files, so most of this is other districts.
    read: int = 0
    outside: int = 0
    # Dropped for having no road edge within the configured limit. The one
    # count that should stay at zero: a fare node whose `nearest_edge` did not
    # resolve is the acceptance criterion for this task.
    unsnapped: int = 0
    worst_snap_m: float = 0.0
    # Points with an off-grade edge nearer than the level-0 one they were
    # measured against — the population the restriction in `build_region`
    # changed the answer for. One in Wan Chai (`f_032`, under the Canal Road
    # Flyover), and it is the only number here that can see `Q15`:
    # `worst_snap_m` reads 10.04 m with the restriction and 10.04 m without it,
    # so nothing else this stage publishes moves when the snap is wrong. A city
    # where this is large is the signal to give a group its own rule rather than
    # adding a per-group config boolean speculatively.
    #
    # ⚠️ **Off-grade, not elevated.** The restriction excludes every non-zero
    # level, so this counts a point over a *tunnel* as well as one under a deck —
    # 15 of this region's 797 edges are level -1 — and it should, because a
    # kerbside point taking a tunnel's height is the same defect upside down.
    # ⚠️ **It counts points the snap limit then refuses**, which is why it is
    # incremented above that guard; those points reach no node and no `pos`.
    off_grade_nearer: int = 0
    worst_off_grade_margin_m: float = 0.0
    # Counted rather than derived from `nodes`, because a `pudo` node does not
    # carry its category into the contract — only what it permits.
    by_category: dict[str, int] = field(default_factory=dict)
    # The building-name join (`Q142`): named footprints read, and the furthest
    # any node reached for its name — not stored on the node, so kept here.
    places_read: int = 0
    worst_place_m: float = 0.0
    street: StreetReport = field(default_factory=StreetReport)
    # Station exits (`Q268`): read in the region, refused for a code outside
    # `stations.kinds`, and kept per station. The furthest exit from the station
    # that named it, against `stations.reach_m`.
    exits_read: int = 0
    exits_not_a_station: int = 0
    exits_by_station: dict[str, int] = field(default_factory=dict)
    worst_exit_m: float = 0.0

    @property
    def placed(self) -> int:
        """Nodes that took a named footprint; a station exit's place is its own name."""
        return sum(1 for node in self.nodes if node.place is not None and node.kind != STATION_EXIT)

    @property
    def unnamed(self) -> int:
        """Nodes kept but missing a name in at least one language."""
        return sum(1 for node in self.nodes if not all(node.name.values()))

    def add(self, node: FareNode, category: FareCategory, snap_m: float) -> None:
        self.nodes.append(node)
        self.by_category[category.id] = self.by_category.get(category.id, 0) + 1
        self.worst_snap_m = max(self.worst_snap_m, snap_m)

    def next_id(self) -> str:
        return _ID_FORMAT.format(len(self.nodes) + 1)


def build_region(
    city: Config,
    region_id: str,
    *,
    sources_root: Path | None = None,
    out_root: Path | None = None,
) -> FareReport:
    """Read the region's taxi points and write its `fares.json`."""
    out_dir = city.out_dir(region_id, out_root)
    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    # Level 0 only, the same restriction `kerbside.py`, `tramway.py` and
    # `arrows.py` all make: the nearest edge of *any* level to a point under a
    # flyover is the flyover. Measured on this region it moves exactly one of 48
    # nodes — `f_032` off the Canal Road Flyover deck and back onto Hennessy
    # Road, 8.6 m down — and leaves the other 47 on the edge they already had,
    # the largest margin difference among them being 0.80 m. `Q15`.
    segments = Segments.of(
        [
            edge
            for edge in graph["edges"]
            if int(edge["elevation_level"]) == 0 and not edge.get("closed")
        ]
    )
    # Every level the restriction above excludes, which is tunnels as well as
    # decks. This index is never snapped to — it exists so that restriction can
    # be counted, because without it a region where the rule never fires and one
    # where it fires on every node write the same `fares.json`.
    #
    # ⚠️ **The polyline test is `Segments.of`'s refusal, restated because this
    # caller has to survive it.** `of` skips edges under two points and *then*
    # raises if nothing usable is left, so filtering on emptiness alone would
    # pass a list of one-point polylines straight into that raise — out of a
    # stage that has decided it does not need this index at all. Same predicate
    # `roads.py` folds into the list it hands `kerbside.py`.
    off_grade_edges = [
        edge
        for edge in graph["edges"]
        if int(edge["elevation_level"]) != 0 and len(edge["polyline"]) > 1
    ]
    off_grade = Segments.of(off_grade_edges) if off_grade_edges else None

    style = city.fares
    transform = city.game_transform(region_id)
    far_x, far_z = city.region_high(region_id)

    report = FareReport()
    places: list[Place] = []
    if style.places is not None:
        places = read_places(city, style.places, region_id, transform, sources_root=sources_root)
        report.places_read = len(places)
    for group in style.groups:
        features = read_feature_collection(
            cached_source(city, group.source, root=sources_root),
            f"fare group '{group.kind}'",
        )["features"]
        report.read += len(features)

        to_projected = transformer(group.crs, city.projected_crs)
        for feature in features:
            position = _point(feature.get("geometry"))
            if position is None:
                continue
            easting, northing = to_projected.transform(*position)
            x, _, z = transform.to_game(easting, northing)
            if not (0.0 <= x <= far_x and 0.0 <= z <= far_z):
                report.outside += 1
                continue

            snap = _snapped(x, z, segments, off_grade, style.max_snap_m, report)
            if snap is None:
                continue

            properties = feature.get("properties") or {}
            name = {
                "en": _text(properties, group.optional_field("name_en"), style.null_values),
                "zh": _text(properties, group.optional_field("name_zh"), style.null_values),
            }
            place: Place | None = None
            if style.places is not None:
                place = nearest_place(
                    x,
                    z,
                    places,
                    style.places.max_distance_m,
                    [text or "" for text in name.values()],
                    block_suffix=style.places.block_suffix,
                )
                if place is not None:
                    report.worst_place_m = max(report.worst_place_m, place.distance_m(x, z))
            node, category = _node(
                properties, group, name, style.null_values, (x, snap.y, z), snap, report, place
            )
            report.add(node, category, snap.distance_m)

    if style.stations is not None:
        exits = read_station_exits(
            city, style.stations, region_id, transform, report, sources_root=sources_root
        )
        _add_station_exits(exits, style.stations, city, transform, segments, off_grade, report)

    if style.street is not None and places:
        level0 = [
            edge
            for edge in graph["edges"]
            if int(edge["elevation_level"]) == 0 and not edge.get("closed")
        ]
        report.street = street_spots(
            level0,
            style.street,
            places,
            style.places.max_distance_m,
            (far_x, far_z),
            # `roads`' own label: three or more edge ends on any level, the
            # neighbour's edges at a seam counted too (`Q203`).
            frozenset(int(node["id"]) for node in graph["nodes"] if node["kind"] == JUNCTION),
        )

    _write(out_dir, city, region_id, report)
    return report


def _snapped(
    x: float,
    z: float,
    segments: Segments,
    off_grade: Segments | None,
    max_snap_m: float,
    report: FareReport,
) -> Snap | None:
    """The level-0 snap of a published point, or None past `max_snap_m`."""
    snap = segments.nearest(x, z)
    if off_grade is not None:
        margin = snap.distance_m - off_grade.nearest(x, z).distance_m
        if margin > 0.0:
            # ⚠️ **Recorded before the refusal below, not after** —
            # `Q58`'s `drawn_gauge_m` trap. Measured under the guard,
            # this margin would be bounded by `max_snap_m` by
            # construction and could never report the point the limit
            # threw away. Pinned by the `max_snap_m` test, whose adrift
            # point reads a 2 m margin and is then refused.
            report.off_grade_nearer += 1
            report.worst_off_grade_margin_m = max(report.worst_off_grade_margin_m, margin)
    if snap.distance_m > max_snap_m:
        # Reported rather than raised: a point in a car park is the
        # publisher's business, and one bad row should not cost the
        # region its other fare nodes.
        report.unsnapped += 1
        return None
    return snap


@dataclass(frozen=True)
class StationExit:
    """One published station exit, in game plan metres."""

    x: float
    z: float
    # The publisher's letter — `A1` — or None where it published none.
    letter: str | None


def read_station_exits(
    city: Config,
    spec: Stations,
    region_id: str,
    transform: GameTransform,
    report: FareReport,
    *,
    sources_root: Path | None,
) -> list[StationExit]:
    """Every exit of the region's sheets whose code `spec.kinds` admits.

    Sheets overlap at their edges, so an exit read twice at one position is
    one exit.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)
    bbox = city.projected_bounds(region_id).bbox
    exits: list[StationExit] = []
    seen: set[tuple[float, float]] = set()
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        kinds = layer.column(spec.layer.field("kind"))
        letters = layer.column(spec.layer.field("exit"))
        owners, plan = gdb.points(layer)
        if len(owners) == 0:
            continue
        game_x, _, game_z = transform.to_game(plan[:, 0], plan[:, 1])
        for row, owner in enumerate(owners):
            x, z = float(game_x[row]), float(game_z[row])
            key = (round(x, 3), round(z, 3))
            if key in seen or not (math.isfinite(x) and math.isfinite(z)):
                continue
            seen.add(key)
            report.exits_read += 1
            if str(kinds[owner]) not in spec.kinds:
                report.exits_not_a_station += 1
                continue
            exits.append(StationExit(x, z, clean_text(letters[owner], _TABLE_NULLS)))
    return exits


def station_of(
    x: float, z: float, stations: Sequence[tuple[Station, float, float]], reach_m: float
) -> tuple[Station, float]:
    """The one station within `reach_m` of `(x, z)`, and how far it is.

    Raises where none is (the table is missing a station) or more than one is
    (the reach cannot say which): either would name an exit after the wrong
    station, so neither is guessed.
    """
    apart = [(station, math.hypot(sx - x, sz - z)) for station, sx, sz in stations]
    near = [(station, metres) for station, metres in apart if metres <= reach_m]
    if len(near) != 1:
        found = ", ".join(f"{station.en} at {metres:.0f} m" for station, metres in near) or "none"
        raise ValueError(
            f"a station exit at ({x:.1f}, {z:.1f}) has {len(near)} stations within "
            f"fares.stations.reach_m {reach_m:g} m ({found}); expected exactly one"
        )
    return near[0]


def _add_station_exits(
    exits: Sequence[StationExit],
    spec: Stations,
    city: Config,
    transform: GameTransform,
    segments: Segments,
    off_grade: Segments | None,
    report: FareReport,
) -> None:
    to_projected = transformer(city.geodetic_crs, city.projected_crs)
    anchored = []
    for station in spec.table:
        x, _, z = transform.to_game(*to_projected.transform(station.lon, station.lat))
        anchored.append((station, float(x), float(z)))
    category = FareCategory(match="", id=STATION_EXIT, pickup=spec.pickup, dropoff=spec.dropoff)
    for found in exits:
        station, apart = station_of(found.x, found.z, anchored, spec.reach_m)
        snap = _snapped(found.x, found.z, segments, off_grade, spec.max_snap_m, report)
        if snap is None:
            continue
        report.worst_exit_m = max(report.worst_exit_m, apart)
        report.exits_by_station[station.en] = report.exits_by_station.get(station.en, 0) + 1
        name = spec.name(station, found.letter)
        node = FareNode(
            id=report.next_id(),
            pos=(found.x, snap.y, found.z),
            kind=STATION_EXIT,
            stand_category=None,
            name=dict(name),
            nearest_edge=snap.edge,
            edge_t=round(snap.t, 6),
            pickup=category.pickup,
            dropoff=category.dropoff,
            # A passenger names the exit, not the building over it (`Q268`).
            place=dict(name),
            exit={"station": station.en, "letter": found.letter},
        )
        report.add(node, category, snap.distance_m)


def street_spots(
    edges: Sequence[dict[str, Any]],
    spec: StreetSpots,
    places: Sequence[Place],
    max_place_m: float,
    region_high: tuple[float, float],
    junction_nodes: frozenset[int],
) -> StreetReport:
    """Every kerb station a cab may stop at for a passenger beside a building.

    Stations run every `spacing_m` along each edge, `junction_clear_m` in from
    each end in `junction_nodes` and centred in what that leaves — a street
    split in two, a dead end or the clip is no mouth (`Q203`) — on each side
    traffic keeps to:
    the nearside of a one-way edge, both of a two-way one. A station is refused
    when any `kerbside` run on its side reaches within half `stop_length_m`,
    and when no named footprint lies within `max_place_m` of its kerb.
    """
    report = StreetReport()
    tree = shapely.STRtree([place.footprint for place in places])
    for edge in edges:
        polyline = np.asarray(edge["polyline"], dtype=np.float64)
        if len(polyline) < 2:
            continue
        if edge.get("bus_lane"):
            report.bus_lane_edges += 1
            continue
        if float(edge.get("speed_limit_kph") or 0.0) > spec.max_speed_limit_kph:
            report.fast_edges += 1
            continue
        cumulative = plan_lengths(polyline)
        length = float(cumulative[-1])
        clear_from = spec.junction_clear_m if int(edge["from"]) in junction_nodes else 0.0
        clear_to = spec.junction_clear_m if int(edge["to"]) in junction_nodes else 0.0
        usable = length - clear_from - clear_to
        if usable < 0.0:
            continue
        count = int(usable // spec.spacing_m) + 1
        first = clear_from + (usable - (count - 1) * spec.spacing_m) / 2.0
        sides = [NEARSIDE] if edge.get("direction") != "both" else [NEARSIDE, OFFSIDE]
        half_width = float(edge.get("width_m") or 0.0) / 2.0
        half_stop = spec.stop_length_m / 2.0
        for station in range(count):
            along = first + station * spec.spacing_m
            centre, left = _station(polyline, cumulative, along)
            for side in sides:
                report.stations += 1
                if any(
                    run["side"] == side
                    and run["from_m"] < along + half_stop
                    and run["to_m"] > along - half_stop
                    for run in edge.get("kerbside", ())
                ):
                    report.restricted += 1
                    continue
                kerb = centre + left * (half_width if side == NEARSIDE else -half_width)
                x, z = float(kerb[0]), float(kerb[2])
                if not (0.0 <= x <= region_high[0] and 0.0 <= z <= region_high[1]):
                    report.outside += 1
                    continue
                place = _nearest_in(tree, places, x, z, max_place_m)
                if place is None:
                    report.unnamed += 1
                    continue
                report.spots.append(
                    StreetSpot(
                        id=_STREET_ID_FORMAT.format(len(report.spots) + 1),
                        pos=(x, float(kerb[1]), z),
                        nearest_edge=int(edge["id"]),
                        edge_t=round(along / length, 6),
                        side=side,
                        place={"en": place.name_en, "zh": place.name_zh},
                    )
                )
    return report


def _station(
    polyline: np.ndarray, cumulative: np.ndarray, along: float
) -> tuple[np.ndarray, np.ndarray]:
    """The centreline point `along` plan metres in, and the unit left of travel
    there — `Snap.offset_m`'s normal, `(step_z, -step_x)`."""
    index = int(np.clip(np.searchsorted(cumulative, along, side="right") - 1, 0, len(polyline) - 2))
    start, end = polyline[index], polyline[index + 1]
    span = float(cumulative[index + 1] - cumulative[index])
    fraction = 0.0 if span <= 0.0 else (along - float(cumulative[index])) / span
    step = end - start
    norm = float(np.hypot(step[0], step[2])) or 1.0
    left = np.array([step[2] / norm, 0.0, -step[0] / norm])
    return start + step * fraction, left


def _nearest_in(
    tree: shapely.STRtree, places: Sequence[Place], x: float, z: float, max_distance_m: float
) -> Place | None:
    """`nearest_place` with no text to name one, through an index: a region has
    a thousand footprints and a thousand stations."""
    point = shapely.Point(x, z)
    found = tree.query(point, predicate="dwithin", distance=max_distance_m)
    if len(found) == 0:
        return None
    candidates = [places[int(index)] for index in sorted(found)]
    return nearest_place(x, z, candidates, max_distance_m)


def _node(
    properties: dict[str, Any],
    group: FareGroup,
    name: dict[str, str | None],
    null_values: Sequence[str],
    pos: tuple[float, float, float],
    snap: Snap,
    report: FareReport,
    place: Place | None,
) -> tuple[FareNode, FareCategory]:
    """One fare node, and the category rule it matched.

    The category comes back rather than being counted here: what a node is
    filed under is the report's bookkeeping, not this function's, and `pudo`
    nodes drop theirs before it reaches the contract.
    """
    category = group.categorise(_text(properties, group.field("category"), null_values) or "")
    return (
        FareNode(
            id=report.next_id(),
            # `pos.y` is the road's height, not the terrain's: the fare node
            # belongs to its edge, and sampling the ground eight metres away
            # could land on a podium. It also keeps this stage free of the
            # height field, which costs six 46 MB sheet reads.
            pos=pos,
            kind=group.kind,
            # Null unless the node is a stand, per the data contract. A pick-up
            # point's category says what may happen there, and that is carried
            # by `pickup`/`dropoff` instead.
            stand_category=category.id if group.kind == TAXI_STAND else None,
            # ⚠️ Optional roles: a publisher may give positions and no names.
            # TD's tram stops do exactly that — 117 features carrying an
            # `OBJECTID`, a `STOP_ID` and a date — and a null name is what the
            # contract should then carry. `FareReport.unnamed` counts them.
            name=name,
            nearest_edge=snap.edge,
            edge_t=round(snap.t, 6),
            pickup=category.pickup,
            dropoff=category.dropoff,
            place=None if place is None else {"en": place.name_en, "zh": place.name_zh},
        ),
        category,
    )


def nearest_place(
    x: float,
    z: float,
    places: Sequence[Place],
    max_distance_m: float,
    mentioned: Sequence[str] = (),
    *,
    block_suffix: str = "",
) -> Place | None:
    """The named footprint at `(x, z)`: within `max_distance_m`, the one the
    publisher's own text names if any, else the nearest. None beyond the radius.

    Distance to the footprint, not to its centroid: a passenger at the kerb of
    a podium a block long is at that building, and its centroid can be 60 m
    away across the roof. `mentioned` is the point's published description in
    each language — "Jaffe Road outside Elizabeth House" — and a building it
    names inside the radius beats a nearer one it does not: measured on Wan
    Chai, the nearest footprint to that point is Tak Fai Building, across the
    footway from where TD says the passenger stands. Both readings are the
    publisher's; the text is the more specific one. `block_suffix` is stripped
    off a footprint's name first, because the text names the house and iB1000
    names the tower: "Elizabeth House Tower C". Ties break to the first read —
    sheet order then row order — which is deterministic.
    """
    folded = [text.casefold() for text in mentioned if text]
    best: Place | None = None
    best_m = max_distance_m
    named: Place | None = None
    named_m = max_distance_m
    for place in places:
        apart = place.distance_m(x, z)
        if apart > max_distance_m:
            continue
        if apart <= best_m:
            best_m = apart
            best = place
        if apart <= named_m and _mentions(folded, place, block_suffix):
            named_m = apart
            named = place
    return named if named is not None else best


def _mentions(folded_texts: Sequence[str], place: Place, block_suffix: str) -> bool:
    for name in (place.name_en, place.name_zh):
        if name is None:
            continue
        if block_suffix:
            name = re.sub(block_suffix, "", name).strip()
        if len(name) < 2:
            continue
        needle = name.casefold()
        if any(needle in text for text in folded_texts):
            return True
    return False


def read_places(
    city: Config,
    spec: Places,
    region_id: str,
    transform: GameTransform,
    *,
    sources_root: Path | None,
) -> list[Place]:
    """Every named footprint the region's sheets hold, in game plan metres.

    Three tables joined in Python rather than in OGR: the names and the relate
    table are non-spatial, and a name can live in a different sheet from the
    footprint it names — 11-SW-10C relates footprints to name ids its own name
    table does not carry — so every sheet's names are pooled before any
    footprint is resolved. A footprint with more than one current name takes
    the lowest name id, so the choice is stable across rebuilds.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)
    bbox = city.projected_bounds(region_id).bbox
    keep = set(spec.keep_status)

    names: dict[str, tuple[str | None, str | None]] = {}
    relate: dict[str, list[str]] = {}
    footprints: list[tuple[str, shapely.Polygon]] = []
    for path, member in reads:
        table = gdb.read_table(
            path, spec.names.layer, columns=spec.names.columns, zip_member=member
        )
        name_ids = table.column(spec.names.field("name_id"))
        english = table.column(spec.names.field("name_en"))
        chinese = table.column(spec.names.field("name_zh"))
        status = table.column(spec.names.field("status"))
        for row in range(len(name_ids)):
            if str(status[row]) not in keep:
                continue
            names[str(name_ids[row])] = (
                clean_text(english[row], _TABLE_NULLS),
                clean_text(chinese[row], _TABLE_NULLS),
            )

        pairs = gdb.read_table(
            path, spec.relate.layer, columns=spec.relate.columns, zip_member=member
        )
        pair_names = pairs.column(spec.relate.field("name_id"))
        pair_blocks = pairs.column(spec.relate.field("block_id"))
        for row in range(len(pair_names)):
            relate.setdefault(str(pair_blocks[row]), []).append(str(pair_names[row]))

        blocks = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        block_ids = blocks.column(spec.layer.field("block_id"))
        owners, parts = gdb.polygons(blocks)
        for owner, rings in zip(owners, parts, strict=True):
            outer = np.asarray(rings[0], dtype=np.float64)
            if len(outer) < 3:
                continue
            game_x, _, game_z = transform.to_game(outer[:, 0], outer[:, 1])
            footprints.append(
                (str(block_ids[owner]), shapely.Polygon(np.column_stack([game_x, game_z])))
            )

    places: list[Place] = []
    for block_id, footprint in footprints:
        current = sorted(name_id for name_id in relate.get(block_id, ()) if name_id in names)
        if not current:
            continue
        english, chinese = names[current[0]]
        if english is None and chinese is None:
            continue
        places.append(Place(name_en=english, name_zh=chinese, footprint=footprint))
    return places


# How an empty cell in a non-spatial geodatabase table reads back through OGR:
# a Python None, or the string form of a missing float.
_TABLE_NULLS = ("None", "nan")


def _point(geometry: Any) -> tuple[float, float] | None:
    """The lon/lat of a GeoJSON Point, or None for anything else.

    Both datasets are points throughout. Anything else is skipped rather than
    rejected: a publisher adding a stand drawn as a footprint should not fail
    the build, and `read` minus what was kept makes it visible.
    """
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        return None
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        return None
    return float(coordinates[0]), float(coordinates[1])


def _text(properties: dict[str, Any], name: str | None, null_values: Sequence[str]) -> str | None:
    """One text field, or None where the publisher has no such column at all.

    The two cases collapse on purpose: a column that is absent and a column
    whose value is the source's null sentinel both mean "this node has no name",
    and the contract spells both as `null`.
    """
    if name is None:
        return None
    return clean_text(properties.get(name), null_values)


def _write(out_dir: Path, city: Config, region_id: str, report: FareReport) -> int:
    document = {
        "schema_version": FARES_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        "nodes": [
            {
                "id": node.id,
                "pos": round_position(node.pos),
                "kind": node.kind,
                "stand_category": node.stand_category,
                "name": node.name,
                "nearest_edge": node.nearest_edge,
                "edge_t": node.edge_t,
                "pickup": node.pickup,
                "dropoff": node.dropoff,
                "place": node.place,
                **({} if node.exit is None else {"exit": node.exit}),
            }
            for node in report.nodes
        ],
        "street": [
            {
                "id": spot.id,
                "pos": round_position(spot.pos),
                "kind": STREET,
                "nearest_edge": spot.nearest_edge,
                "edge_t": spot.edge_t,
                "side": spot.side,
                "pickup": True,
                "dropoff": True,
                "place": spot.place,
            }
            for spot in report.street.spots
        ],
    }
    return write_document(out_dir / FARES_NAME, document)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    city = load_config()
    region = city.region(args.region)
    log.info("%s / %s", city.name, region.name)

    report = build_region(city, args.region)
    log.info(
        "%d points read, %d outside the region, %d fare nodes kept",
        report.read,
        report.outside,
        len(report.nodes),
    )
    log.info(
        "  furthest from its road: %.2f m (limit %.1f m)",
        report.worst_snap_m,
        city.fares.max_snap_m,
    )
    for category, count in sorted(report.by_category.items()):
        log.info("  %-16s %d", category, count)
    if report.unsnapped:
        log.warning("  %d points had no road edge within the snap limit", report.unsnapped)
    if report.off_grade_nearer:
        log.warning(
            "  %d points had an off-grade edge nearer than the level-0 one they were measured"
            " against, by up to %.2f m — snap limit refusals included (`Q15`)",
            report.off_grade_nearer,
            report.worst_off_grade_margin_m,
        )
    if report.unnamed:
        log.warning("  %d fare nodes are missing a name in at least one language", report.unnamed)
    if city.fares.places is not None:
        log.info(
            "  %d of %d nodes at a named building (%d read; furthest %.1f m)",
            report.placed,
            len(report.nodes),
            report.places_read,
            report.worst_place_m,
        )
    if city.fares.stations is not None:
        log.info(
            "  station exits: %d read, %d not a station's; by station %s; furthest %.0f m"
            " from its station (reach %.0f m)",
            report.exits_read,
            report.exits_not_a_station,
            dict(sorted(report.exits_by_station.items())),
            report.worst_exit_m,
            city.fares.stations.reach_m,
        )
    street = report.street
    if city.fares.street is not None:
        log.info(
            "  street: %d spots of %d stations (%d restricted, %d with no building, %d outside);"
            " edges refused: %d bus lane, %d over the speed bar",
            len(street.spots),
            street.stations,
            street.restricted,
            street.unnamed,
            street.outside,
            street.bus_lane_edges,
            street.fast_edges,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
