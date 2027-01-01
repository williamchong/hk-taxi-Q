"""What `carve.py` cuts with: each edge's stations, frame and prisms, and the band plans.

`_plan_edge` and `_band_plans` turn a listed edge into an `EdgePlan`;
`carve_tiles.py` cuts the tiles against it, and `carve.py` picks the edges and
writes `carve.json`. The report rows (`EdgeCarve`, `CarveReport`) are here
because a plan carries its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

import numpy as np

from pipeline.config import Carve, SurfaceClass
from pipeline.facade import surface_classes
from pipeline.gltf import MeshData, normalise, read_render
from pipeline.mesh import select_triangles
from pipeline.polyline import plan_lengths, true_runs
from pipeline.surface import mitres
from pipeline.terrain import HeightField


class Population(StrEnum):
    """Which rule put a row in `carve.json`: `Q19`'s listed carriageway cut
    or `P3-51`'s parapet band. A `str`, so the row serialises as the word."""

    CARRIAGEWAY = "carriageway"
    PARAPET = "parapet"


# Cell for the structure height field the soffit query runs on. Matches
# `HeightField.from_meshes`' own default; a flyover deck is tens of metres
# across, so nothing here is resolved by a finer grid.
_FIELD_CELL_M = 8.0


@dataclass
class EdgeCarve:
    """What one configured edge cost, whether or not anything was cut.

    🔴 **Recorded over the refusals as well as the keeps** (`Q58`). An edge whose
    prism met no structure still appends a row, so `len(edges)` past the number
    that cut anything is how you tell the difference between "nothing was in the
    way" and "the join stopped working".
    """

    edge: int
    road_name: str
    width_m: float
    width_source: str
    stations: int
    soffit_bounded: int
    triangles_removed: int
    carved_area_m2: float
    carved_volume_m3: float
    wall_m: float
    # Tiles whose box the ribbon crosses — appended before any cut, so a row
    # can carry tiles alongside `triangles_removed: 0`. Not "tiles cut".
    tiles_considered: list[str] = field(default_factory=list)
    # `carriageway` (`Q19`'s listed cut) or `parapet` (`P3-51`'s band), schema 2.
    population: Population = Population.CARRIAGEWAY
    # Band rows only: LOD0 triangles the band's box met and KEPT as deck —
    # the counter a floor-at-the-ribbon mutation drives to 0 (`Q72`).
    deck_top_kept: int = 0


@dataclass
class CarveReport:
    edges: list[EdgeCarve] = field(default_factory=list)
    tiles_written: list[str] = field(default_factory=list)
    # 🔴 Must stay 0. A cut face wound away from the road is invisible from it
    # and solid from behind — the hole this stage exists to remove, wearing the
    # other sign. Derived from centreline positions rather than from the offset
    # the wall was built against, so it can actually fail. See `_facing_away`.
    facing_away: int = 0
    # The largest vertex count any re-emitted tier ended up with. `write_glb`
    # widens its index buffer past 65,535, so a tile crossing that silently
    # doubles its indices.
    widest_tier_vertices: int = 0

    @property
    def carved(self) -> list[EdgeCarve]:
        return [row for row in self.edges if row.triangles_removed]


def _stations(points: np.ndarray, spacing_m: float) -> np.ndarray:
    """Evenly spaced points along a polyline, carrying height.

    ⚠️ Its own walk rather than `carriageway._stations`, and the reason is the
    **signature, not the frame**: that one takes a 2-column plan and returns 2-D
    points, and the cut floor and the headroom are both measured from the
    ribbon's own `y`. The frame difference is real — it emits a normal right of
    travel where `surface.mitres` emits left, which `tools/centreline_error.py`
    calls the largest risk in that file — but it is not what forces a second
    walk, because this returns no normal at all and takes its offsets from
    `mitres` directly.
    """
    edges_at = plan_lengths(points)
    total = float(edges_at[-1])
    if total <= 0.0:
        return points[:1]

    count = max(2, int(np.ceil(total / spacing_m)) + 1)
    along = np.linspace(0.0, total, count)
    out = np.empty((count, 3))
    for axis in range(3):
        out[:, axis] = np.interp(along, edges_at, points[:, axis])
    return out


def _frame(offsets: np.ndarray, index: int) -> tuple[np.ndarray, np.ndarray]:
    """The mitre offset lifted to 3-D, and the unit travel direction at it.

    🔴 **One statement of the convention, because two would be the trap this
    module exists inside.** `surface.mitres` returns the offset as `(dz, -dx)` of
    travel, so travel is `(-o1, o0)` — written out in more than one place, that is
    a frame this file could get backwards in one of them and not the other, which
    is what `tools/centreline_error.py` calls the largest risk in its own file.

    ⚠️ The offset is **not** unit: `mitres` grows it by `1/cos(half turn)` at a
    bend so the rail stays parallel. It is returned raw, because a rail point
    wants the growth and a plane normal does not.
    """
    wide = np.array([offsets[index][0], 0.0, offsets[index][1]])
    return wide, normalise(np.array([[-wide[2], 0.0, wide[0]]]))[0]


def _prisms(
    points: np.ndarray,
    offsets: np.ndarray,
    half_m: float,
    floors: np.ndarray,
    ceilings: np.ndarray,
) -> list[list[tuple[np.ndarray, float]]]:
    """One convex prism per polyline segment, tiling the ribbon without gaps.

    The side planes pass through the **mitred** rails, so consecutive prisms
    meet exactly on the rail point they share and their union is the ribbon
    polygon itself. The end planes contain the mitre offset at each vertex,
    which is the same shared line from the other direction — a segment prism
    that used its own square end would leave a wedge uncut on the outside of
    every bend, and a ramp is nothing but bends.

    ⚠️ `mitres` is the offset **direction and length**: it grows past unit at a
    bend by `1/cos(half turn)` so the rail stays parallel. The plane normal is
    therefore taken from the normalised offset and the plane is placed through
    the rail point, never at `half_m` along the raw vector.
    """
    prisms = []
    for index in range(len(points) - 1):
        planes: list[tuple[np.ndarray, float]] = []
        for vertex, sign in ((index, -1.0), (index + 1, 1.0)):
            _, ahead = _frame(offsets, vertex)
            planes.append((ahead * sign, float(points[vertex] @ (ahead * sign))))
        wide, _ = _frame(offsets, index)
        for sign in (1.0, -1.0):
            rail = points[index] + wide * half_m * sign
            unit = normalise(wide[None, :])[0] * sign
            planes.append((unit, float(rail @ unit)))

        floor = float(min(floors[index], floors[index + 1]))
        ceiling = float(min(ceilings[index], ceilings[index + 1]))
        planes.append((np.array([0.0, -1.0, 0.0]), -floor))
        planes.append((np.array([0.0, 1.0, 0.0]), ceiling))
        prisms.append(planes)
    return prisms


# Elements of the `(chunk, targets, 3)` float64 difference `_nearest` forms at
# a time: 24 MB, whatever the two counts are.
_NEAREST_CHUNK_ELEMENTS = 1_000_000


def _nearest(positions: np.ndarray, removed: MeshData) -> np.ndarray:
    """Index of the removed vertex nearest each position.

    Brute force — the ETL carries no spatial index (`sign_sheets.py` records
    the refusal of scipy) — chunked by the *target* count, so the transient is
    bounded whatever a region's structure density does to `removed`.
    """
    out = np.empty(len(positions), dtype=np.int64)
    targets = removed.positions
    chunk = max(1, _NEAREST_CHUNK_ELEMENTS // max(1, len(targets)))
    for start in range(0, len(positions), chunk):
        block = positions[start : start + chunk]
        distance = ((block[:, None, :] - targets[None, :, :]) ** 2).sum(axis=2)
        out[start : start + chunk] = distance.argmin(axis=1)
    return out


@dataclass
class EdgePlan:
    """One edge's stations, prisms and the row they will be reported on.

    `band` is the parapet population: what its box meets is sorted by
    `_band_split` rather than removed whole, and it draws no wall.
    """

    row: EdgeCarve
    points: np.ndarray
    offsets: np.ndarray
    half_m: float
    floors: np.ndarray
    prisms: list[list[tuple[np.ndarray, float]]]
    band: bool = False
    wall_tolerance_m: float = 0.0
    wall_max_m: float = np.inf
    # Listed (carriageway) plans: how far above the ribbon the cut face may
    # stand, or None for the top of what was removed. `Q147`: a face drawn to
    # the removed flank's top was a 1.5-2.0 m wall along both rails of `e99`,
    # the one parapet the band could not reach because the face is built
    # after it runs.
    face_above_m: float | None = None
    # Band plans: the band's half-width at each station — the deck's rim, or
    # the drawn rail where that is wider, plus `reach_m`. `half_m` is its
    # maximum, for the plan box.
    half_at: np.ndarray | None = None

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """Plan box of the ribbon, widened by its own half-width."""
        reach = self.half_m * 2.0
        return self.points.min(axis=0) - reach, self.points.max(axis=0) + reach


def _structure_field(out_dir: Path, manifest: dict) -> HeightField:
    """A height field over every tile's `INFRASTRUCTURE`, for the soffit query.

    Built from the **shipped** tiles rather than the sheets, so the soffit a cut
    stops under is the one a driver will actually meet. LOD0 only: it is the
    tier that carries collision, and the coarser tier is the same structure
    decimated.
    """
    meshes = []
    for tile in manifest["tiles"]:
        [mesh] = read_render(out_dir / tile["lods"][0]["path"])
        keep = _structure(mesh)
        if keep.any():
            meshes.append(select_triangles(mesh, keep))
    if not meshes:
        raise ValueError("no INFRASTRUCTURE in any tile — has the buildings stage run?")
    return HeightField.from_meshes(meshes, cell_m=_FIELD_CELL_M)


def _plan_edge(edge: dict, spec: Carve, overhead: HeightField) -> EdgePlan:
    """Stations, floors, ceilings and prisms for one configured edge."""
    points = _stations(np.array(edge["polyline"], dtype=np.float64), spec.station_m)
    offsets = mitres(points)
    half_m = float(edge["width_m"]) / 2.0

    ribbon = points[:, 1]
    floors = ribbon - spec.floor_below_m
    soffits = overhead.sample_lowest_soffit_above(
        points[:, 0], points[:, 2], ribbon + spec.headroom_m
    )
    ceilings = np.where(np.isnan(soffits), np.inf, soffits - spec.soffit_clearance_m)

    name = edge["road_name"].get("en") or "(unnamed)"
    row = EdgeCarve(
        edge=edge["id"],
        road_name=name,
        width_m=float(edge["width_m"]),
        width_source=edge["width_source"],
        stations=len(points),
        soffit_bounded=int(np.isfinite(ceilings).sum()),
        triangles_removed=0,
        carved_area_m2=0.0,
        carved_volume_m3=0.0,
        wall_m=0.0,
    )
    return EdgePlan(
        row=row,
        points=points,
        offsets=offsets,
        half_m=half_m,
        floors=floors,
        prisms=_prisms(points, offsets, half_m, floors, ceilings),
        face_above_m=None if spec.parapets is None else spec.parapets.face_above_m,
    )


def _nearest_in_plan(queries: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """For each `(x, z)` query, the index of the nearest `(x, z)` target —
    brute force, for the station-sized target sets the carve has; `_nearest`
    is the chunked one for a whole mesh."""
    return np.argmin(((queries[:, None, :] - targets[None, :, :]) ** 2).sum(axis=2), axis=1)


def _band_plans(
    edge: dict, spec: Carve, overhead: HeightField, listed: tuple[int, ...] = ()
) -> list[EdgePlan]:
    """The parapet band's plans over one edge: the whole polyline on a LISTED
    edge (`Q19`'s eight ramps — walled flanks whose heights came from terrain,
    so `on_structure` never trips) or on a banded level, or each run of
    `on_structure` stations on a level-0 edge (`Q23`'s approaches). Empty where
    the edge is none of these — every edge, as shipped, but the listed ones.

    The prism spans the DECK — the drawn ribbon, `width_m` about `offset_m`,
    or the measured rim (`deck_rim_m`, `Q107`) where that reaches further —
    plus `reach_m` beyond it, floored AT the ribbon rather than `floor_below_m`
    under it: the deck is what the car drives on and `_band_split` is what
    keeps it. 🔴 **The rim, not the authored width, is where the parapet
    stands**: `e208` FLEMING ROAD is authored 5.60 m wide on a deck the rim
    survey reads out to 8.0 m, and a band on the width alone sliced that
    parapet at its edge and left it. One prism over the whole deck rather than
    two beside the rails, because the split already tells deck from wall and
    nothing stands above the deck inside a ribbon a car can drive.
    """
    parapets = spec.parapets
    if parapets is None:
        return []
    polyline = np.array(edge["polyline"], dtype=np.float64)
    level = int(edge.get("elevation_level", 0))
    runs: list[np.ndarray] = []
    if edge["id"] in listed or level in parapets.levels:
        runs.append(polyline)
    elif level == 0 and parapets.on_structure:
        runs.extend(_structure_runs(polyline, edge.get("on_structure") or []))
    if not runs:
        return []

    name = edge["road_name"].get("en") or "(unnamed)"
    row = EdgeCarve(
        edge=edge["id"],
        road_name=name,
        width_m=float(edge["width_m"]),
        width_source=edge["width_source"],
        stations=0,
        soffit_bounded=0,
        triangles_removed=0,
        carved_area_m2=0.0,
        carved_volume_m3=0.0,
        wall_m=0.0,
        population=Population.PARAPET,
    )
    drawn = float(edge["width_m"]) / 2.0 + abs(float(edge.get("offset_m", 0.0)))
    rim_at_vertex = _rim_reach(edge.get("deck_rim_m") or [], len(polyline), drawn)
    plans = []
    for run in runs:
        points = _stations(run, spec.station_m)
        if len(points) < 2:
            continue
        offsets = mitres(points)
        ribbon = points[:, 1]
        # The rim at each station is the nearest source vertex's, in plan.
        nearest = _nearest_in_plan(points[:, [0, 2]], polyline[:, [0, 2]])
        half_at = rim_at_vertex[nearest] + parapets.reach_m
        half_m = float(half_at.max())
        soffits = overhead.sample_lowest_soffit_above(
            points[:, 0], points[:, 2], ribbon + spec.headroom_m
        )
        ceilings = np.where(np.isnan(soffits), np.inf, soffits - spec.soffit_clearance_m)
        row.stations += len(points)
        row.soffit_bounded += int(np.isfinite(ceilings).sum())
        plans.append(
            EdgePlan(
                row=row,
                points=points,
                offsets=offsets,
                half_m=half_m,
                floors=ribbon,
                # No prisms: the band cuts by centroid and floor alone
                # (`_band_candidates`), and the ceiling's work is `wall_max_m`.
                prisms=[],
                band=True,
                wall_tolerance_m=parapets.wall_tolerance_m,
                wall_max_m=parapets.wall_max_m,
                half_at=half_at,
            )
        )
    return plans


def _rim_reach(deck_rim_m: list, count: int, drawn: float) -> np.ndarray:
    """Per source vertex, how far the deck reaches from the centreline: the
    wider of the two published rims (`deck_rim_m`, `Q107`), or the drawn rail
    where that is wider or the rim is unpublished."""
    reach = np.full(count, drawn)
    for index, pair in enumerate(deck_rim_m[:count]):
        if not isinstance(pair, list | tuple):
            continue
        sides = [float(side) for side in pair if side is not None]
        if sides:
            reach[index] = max(drawn, *sides)
    return reach


def _structure_runs(polyline: np.ndarray, on_structure: list) -> list[np.ndarray]:
    """Maximal runs of consecutive vertices published `on_structure`, two or
    more long — a run of one is a point, and a point has no prism."""
    flags = np.zeros(len(polyline), dtype=bool)
    flags[: len(on_structure)] = [bool(flag) for flag in on_structure[: len(polyline)]]
    return [polyline[start:stop] for start, stop in true_runs(flags) if stop - start >= 2]


def _structure(mesh: MeshData) -> np.ndarray:
    """Which triangles came from `INFRASTRUCTURE`, read off `TEXCOORD_1.x`.

    `TEXCOORD_0.y` until `P5-11`, when the marker moved to the identity channel
    and `TEXCOORD_0` became a planar UV. ⚠️ Reading the wrong channel here does
    not fail: every prism finds no soffit, `soffit_bounded` reads 0 on every
    edge and the cut goes through the deck — which is how the move was caught.
    """
    if mesh.uv2 is None:
        return np.zeros(len(mesh.triangles), dtype=bool)
    classes = surface_classes(mesh.uv2)
    return classes[mesh.triangles].min(axis=1) == int(SurfaceClass.STRUCTURE)
