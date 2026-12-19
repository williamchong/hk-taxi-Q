"""What stands in the carriageway: the measurement `carriageway_occupancy.py` reports.

The bumper band, the index of what could stand in it, the walk across each
road and down each centreline, and the survey that holds the readings. The
script says what the instrument is for and how to read it.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import numpy as np
from pipeline.config import Config
from pipeline.gltf import read_glb

# `wears` is the single statement of how a class is told apart once a tile is
# merged into one primitive — a colour *ray* from black through the base, because
# `colour_for` jitters by a single scale factor across all three channels. Made
# public for this tool on the precedent `overhang.py` set for its own four
# helpers: `class_faces` cannot serve here, since it returns near-horizontal
# `Faces` and refuses any class without a `class_materials` entry — which is
# every building.
from _lib.bundle import (
    GAME_DIR,
    GENERATED_RES_ROOT,
    Faces,
    class_triangles,
    nearest,
    wears,
)
from _lib.ribbon import (
    corridors,
    cross_section,
    drawn_offsets,
    half_width_at,
    half_widths,
    left_of,
    offset_at,
    walk_width,
)

# `Q19`'s band, mirrored so this tool reproduces the frame the 5.17% was measured
# in. The floor clears the 0.15 m kerb and the road's own thickness; the ceiling
# is where a podium stops being an obstacle and starts being Hong Kong working as
# intended — the city overhangs its pavements everywhere, and a soffit 6 m up is
# not something a car can hit.
BUMPER_LOW_M = 0.30
BUMPER_HIGH_M = 2.00

# The elevation levels the corridor half judges. ✅ **`(0, 1)` since
# 2026-09-04, moved in the same diff as `pipeline.clearance.LEVELS`** — the
# bundle now carries a level-1 `clear_width_m`, so this half grades the
# population the pipeline publishes rather than a subset of it. `--levels` is
# still that stage's knob at the second instrument and it still buys the level
# the bundle does not carry: level -1, which `_levels_argument` refuses below
# for its own reason.
#
# 🔴 **Widening this does NOT widen the gate.** `split_by_level` keeps the
# off-grade rows out of `--accept-corridor-lanes` and `off_grade_report` prints
# them apart, because ground proud of a street and a parapet on a viaduct want
# opposite fixes (`Q57`). What changed is that the second population is now the
# default rather than something a flag had to ask for.
#
# ⚠️ **Moving this default moves `clearance_reconcile.py`'s `EXPECT_GRADER`**,
# and `Q51`'s ratchet is what keeps the pipeline's count and this tool's count
# describing one bundle — so a default flipped here and not there stops the two
# figures being about the same thing. That is why the two moved together.
#
# ⚠️ **The parse below is written out rather than imported from
# `pipeline.clearance`.** `ground_clearance.py` imports that module's bumper
# *bounds* deliberately and the rule attached to it is explicit: a shared bound
# is not a shared reading, and no second import comes in on that precedent. The
# whole value of this tool is that it shares no method with what it grades.
CORRIDOR_LEVELS = (0, 1)

# Plan cell for the occupier index, and **the dominant error term in every
# corridor width below** — not `--across-m`, which only quantises the answer.
# A cell blocks in full as soon as one surface sample lands in it, so a wall
# `w` metres thick in plan blocks up to `w + 2 * INDEX_CELL_M` of carriageway,
# and a corridor bounded by two obstructions loses up to twice that again.
#
# ⚠️ **This is why the tool reads more starved edges than `clearance.py` does,
# and it is deliberate.** `Q51` records 26 here against the pipeline's 21, and
# the gap was measured to this constant: brute-forcing `e132` from its own
# geometry reproduces **0.98 m at 1.0 m** and **4.00 m at 0.25 m**, which are
# the two instruments' published numbers exactly. Sweep it with
# `--index-cell-m` to price that; the default stays coarse on purpose, because
# the smear is also what makes this tool immune to the aliasing the pipeline is
# exposed to — a wall between two of its 1 m cross-sections is missed outright,
# while a 1 m bin cannot miss one. Two instruments, two error dimensions.
INDEX_CELL_M = 1.0

# Coarse cell for the pruning pass. Free to choose — the prune is a superset
# test — and set to `deck_error`'s own index cell because that is a size this
# region's geometry is already known to bin well at.
COARSE_CELL_M = 8.0

# How much of a station's drawn width must actually be there before a corridor is
# judged from it. See the guard in `survey`.
_CORRIDOR_MEASURED = 0.90


def _trimmed(judged: int, cells: int) -> bool:
    """Too little road drawn across this station to judge a corridor from it.

    🔴 **One statement of the rule, called from both places that apply it** —
    `survey.close_station`, which decides what reaches `corridor_profile`, and
    `Standing.trimmed`, which decides what `occupier_report` prints "not judged"
    over. The reader lines those two listings up against each other, so a
    flipped operator or a `<=` on one side alone makes a probe row with no
    profile counterpart, and that reads as a missing obstruction rather than as
    two rules. Sharing the constant was not enough: the comparison was the
    second copy. `_starved_shape` delegating to `_clear_run` is the precedent.
    """
    return judged < _CORRIDOR_MEASURED * cells


# The walk's own defaults, named rather than typed into `argparse` alone because
# `tools/clearance_reconcile.py` grades with them too. Hand-copied into a second
# parser, they could drift and the reconciler would quietly ratchet `Q51`'s counts
# against settings this tool no longer uses.
SPACING_M = 1.0
ACROSS_M = 0.5
SAMPLE_M = 0.25

# Names for the two classes the config cannot supply. `INFRASTRUCTURE` is the
# city's to name (`buildings.structure_class`); these two are not, and
# `tools/narrowing.py` already declares them for the same reason.
BUILDING = "BUILDING"
LANDMARK = "LANDMARK"

# `roads.py` writes `width_source` and `offset_source` as bare literals and
# exports no constant, so this is **restated rather than imported** — the same
# call `tools/centreline_error.py` makes, and for its reason: these graders
# share no code with the pipeline they grade, and an import would be the first
# one. A drift here is caught by the counters reading 0 of 4.
_DECK_SOURCE = "deck"


@dataclass(frozen=True)
class Occupied:
    """Surface sample heights of one occupier class, binned in plan.

    Heights are sorted per cell so the band test is a binary search rather than a
    scan: the carriageway asks this roughly a million times.
    """

    cells: dict[tuple[int, int], np.ndarray]
    triangles_kept: int
    triangles_seen: int
    samples: int
    # The plan cell the heights were binned at. Carried rather than read off the
    # module constant so a sweep cannot bin at one size and query at another —
    # which reads as a city that has cleared itself up.
    cell_m: float = INDEX_CELL_M

    def in_band(self, x: float, z: float, low: float, high: float) -> bool:
        """Is there surface between `low` and `high` at this plan position?"""
        heights = self.cells.get((int(np.floor(x / self.cell_m)), int(np.floor(z / self.cell_m))))
        if heights is None:
            return False
        index = int(np.searchsorted(heights, low, side="left"))
        return index < len(heights) and bool(heights[index] <= high)

    def band_extent(
        self, x: float, z: float, low: float, high: float
    ) -> tuple[float, float] | None:
        """`in_band`'s question answered with *heights* — what is standing here,
        and how far up and down its column reaches. `None` where nothing is.

        ⚠️ **Not a replacement for `in_band` and deliberately a second query.**
        That one is asked ~1.1 M times a run and returns the moment it can; this
        one is asked for a handful of named edges. What they must never do is
        disagree about *whether* a cell is occupied — a probe reporting an
        occupier the corridor half never saw would be diagnosing a different
        city — so `test_band_extent_agrees_with_in_band` pins the two together
        rather than a comment claiming they share a rule.

        🔴 **Both column bounds are ONE-SIDED, and which side is the whole
        reading.** `index_corners` keeps a triangle only where its own height
        range overlaps the band, so geometry lying entirely above or below is
        absent:

        - `column_high` is a **lower** bound. A short reading is weak evidence of
          a low object and never proof of headroom above it.
        - `column_low` is an **upper** bound, which is the safe direction for the
          question that matters here: a value at or under `low` is proof that
          solid geometry reaches down to the road, and so refutes headroom
          outright. That is the reading `Q103` could not get for `e489`.

        ⚠️ **The surface's position *within* the band is deliberately NOT
        returned.** It is clipped to `[low, high]` by construction, so it is the
        one number here that could never be a finding — `Q58`'s `drawn_gauge_m`
        trap in miniature — and a value that cannot mean anything is worse
        carried than absent: it reads as an extent, which is exactly what the
        two bounds above are for. It was returned for one revision, with a
        warning, and no caller ever wanted it.
        """
        heights = self.cells.get((int(np.floor(x / self.cell_m)), int(np.floor(z / self.cell_m))))
        if heights is None:
            return None
        # The same `searchsorted` and the same comparison as `in_band` above,
        # so the two cannot answer the occupancy question differently.
        first = int(np.searchsorted(heights, low, side="left"))
        if first >= len(heights) or not heights[first] <= high:
            return None
        return float(heights[0]), float(heights[-1])


def _barycentric(steps: int) -> np.ndarray:
    """Weights for a triangle sampled `steps` times along its longest edge."""
    first, second = np.meshgrid(np.arange(steps + 1), np.arange(steps + 1), indexing="ij")
    keep = (first + second) <= steps
    alpha = first[keep] / steps
    beta = second[keep] / steps
    return np.stack([alpha, beta, 1.0 - alpha - beta], axis=1)


def _touches_band(
    plan_low: np.ndarray,
    plan_high: np.ndarray,
    height_low: float,
    height_high: float,
    bands: dict[tuple[int, int], tuple[float, float]],
) -> bool:
    """Could one triangle reach the carriageway's occupiable band anywhere?

    Both tests admit more than the real one — a plan *box* against a coarse cell,
    and a height *range* against the widest band in it — so this is a superset of
    what is really occupied. That direction is the safe one: it keeps geometry a
    finer test would have to look at, and never drops any.
    """
    for column in range(int(plan_low[0]), int(plan_high[0]) + 1):
        for row in range(int(plan_low[1]), int(plan_high[1]) + 1):
            band = bands.get((column, row))
            if band is not None and height_high >= band[0] and height_low <= band[1]:
                return True
    return False


def class_predicates(
    city: Config,
) -> tuple[str, Callable[[np.ndarray], np.ndarray], Callable[[np.ndarray], np.ndarray]]:
    """The structure class's name, and the two colour tests that select occupiers.

    Public because `tools/clearance_reconcile.py` has to index the *same* classes
    this tool does — that is the entire premise of comparing the two instruments —
    and a second copy of the complement below is a second place for it to stop
    being true. `deck_error.class_triangles` carries the same argument about
    itself, having already been written out twice.
    """
    structure_class = city.buildings.structure_class
    if structure_class is None:
        raise SystemExit(f"city '{city.id}' declares no buildings.structure_class")
    material = city.buildings.class_materials[structure_class]
    jitter = city.buildings.jitter_for(structure_class)

    def is_structure(colours: np.ndarray) -> np.ndarray:
        return wears(colours, material.colour, jitter)

    def is_building(colours: np.ndarray) -> np.ndarray:
        # Everything the config gives a flat material to, subtracted. Buildings
        # take height-banded colours, so they occupy many rays rather than one
        # and cannot be selected positively — but every class that *can* be is
        # named in `class_materials`, so the complement is buildings.
        #
        # ⚠️ **Every entry, not just structure and ground.** Subtracting only the
        # two named above left a third flat-material class counted as `BUILDING`
        # and gated against `--accept-building-share`, while the comment claimed
        # the complement "stays right when a class is added". It does now.
        other = np.zeros(len(colours), dtype=bool)
        for name, entry in city.buildings.class_materials.items():
            other = other | wears(colours, entry.colour, city.buildings.jitter_for(name))
        return ~other

    return structure_class, is_structure, is_building


def index_classes(
    city: Config,
    generated: Path,
    manifest: dict[str, Any],
    tiles: list[Path],
    bands: dict[tuple[int, int], tuple[float, float]],
    *,
    sample_m: float,
    cell_m: float,
) -> dict[str, Occupied]:
    """Every occupier class, indexed at one plan cell.

    One call site for all three, so a caller cannot bin two of them at one cell
    size and the third at another — `survey` would consume that mixed dict without
    complaint and the mismatched class would simply stop being found.
    """
    structure_class, is_structure, is_building = class_predicates(city)
    return {
        structure_class: occupiers(tiles, is_structure, bands, sample_m, cell_m=cell_m),
        BUILDING: occupiers(tiles, is_building, bands, sample_m, cell_m=cell_m),
        LANDMARK: landmark_occupiers(generated, manifest, bands, sample_m, cell_m=cell_m),
    }


def occupiers(
    tiles: list[Path],
    keep: Callable[[np.ndarray], np.ndarray],
    bands: dict[tuple[int, int], tuple[float, float]],
    sample_m: float,
    *,
    cell_m: float = INDEX_CELL_M,
) -> Occupied:
    """Index one occupier class's surfaces across the shipped tiles.

    The class rule — a triangle joins only if **all three** corners wear it —
    belongs to `deck_error.class_triangles` and is applied there, not restated
    here.
    """
    return index_corners(class_triangles(tiles, keep), bands, sample_m, cell_m=cell_m)


def index_corners(
    blocks: Iterator[np.ndarray],
    bands: dict[tuple[int, int], tuple[float, float]],
    sample_m: float,
    *,
    cell_m: float = INDEX_CELL_M,
) -> Occupied:
    """Bin the surfaces of every triangle that could reach the road.

    ⚠️ **The pruning is what makes this affordable, and it is a superset rather
    than an approximation.** Sampling every building triangle in the region would
    be hundreds of millions of points to answer a question about the lowest two
    metres of the wall. A triangle survives only if its plan bounding box meets a
    coarse cell holding carriageway *and* its own height range overlaps that
    cell's band. Both tests admit more than the real one, so nothing that could
    have been occupied is dropped.
    """
    binned: dict[tuple[int, int], list[np.ndarray]] = {}
    kept = seen = sampled = 0

    for corners in blocks:
        seen += len(corners)
        plan_low = np.floor(corners[:, :, [0, 2]].min(axis=1) / COARSE_CELL_M).astype(np.int64)
        plan_high = np.floor(corners[:, :, [0, 2]].max(axis=1) / COARSE_CELL_M).astype(np.int64)
        height_low = corners[:, :, 1].min(axis=1)
        height_high = corners[:, :, 1].max(axis=1)

        wanted = [
            index
            for index in range(len(corners))
            if _touches_band(
                plan_low[index],
                plan_high[index],
                float(height_low[index]),
                float(height_high[index]),
                bands,
            )
        ]
        if not wanted:
            continue

        chosen = corners[np.asarray(wanted, dtype=np.int64)]
        kept += len(chosen)

        # Grouped by how many steps each triangle needs, so one lattice is
        # built per group and applied to the whole group at once. Per-triangle
        # lattices dominated the runtime when this was written the obvious way.
        longest = np.sqrt(
            np.maximum.reduce(
                [
                    np.sum((chosen[:, 1] - chosen[:, 0]) ** 2, axis=1),
                    np.sum((chosen[:, 2] - chosen[:, 1]) ** 2, axis=1),
                    np.sum((chosen[:, 0] - chosen[:, 2]) ** 2, axis=1),
                ]
            )
        )
        steps = np.clip(np.ceil(longest / sample_m), 1, 64).astype(np.int64)
        for count in np.unique(steps):
            block = chosen[steps == count]
            points = np.einsum("kc,tcd->tkd", _barycentric(int(count)), block).reshape(-1, 3)
            sampled += len(points)
            keys = np.floor(points[:, [0, 2]] / cell_m).astype(np.int64)
            order = np.lexsort((keys[:, 1], keys[:, 0]))
            keys, heights = keys[order], points[order, 1]
            cuts = np.flatnonzero(np.any(np.diff(keys, axis=0) != 0, axis=1)) + 1
            for piece_keys, piece in zip(
                np.split(keys, cuts), np.split(heights, cuts), strict=True
            ):
                if not len(piece):
                    continue
                binned.setdefault((int(piece_keys[0, 0]), int(piece_keys[0, 1])), []).append(piece)

    return Occupied(
        cells={key: np.sort(np.concatenate(value)) for key, value in binned.items()},
        triangles_kept=kept,
        triangles_seen=seen,
        samples=sampled,
        cell_m=cell_m,
    )


@dataclass(frozen=True)
class Centreline:
    """What stands on the centreline itself, at the station that condemned an edge.

    `Q19`'s building half turns entirely on this and nothing published could
    answer it: `lanes`, `width_m` and the carriageway floor all move the ribbon's
    *edges*, so if the occupier is on the centreline no width rule reaches it,
    however the corridor figure moves. That is the argument that refused both
    remaining width candidates without building either, and until now it lived
    in a scratch script.
    """

    occupier: str | None
    centre_offset_m: float
    # Sideways distance from the centreline cell to the nearest cell of each
    # state, and that cell's own signed offset. **Both**, because `Q19` reads
    # them in opposite directions: the way out for a centreline that is inside
    # the occupier, and — for the two edges that are clear at the centre — how
    # narrowly they escaped, which is the figure that makes those two exceptions
    # rather than counter-examples. The one matching the centre's own state is
    # 0.0 by construction; `inf` means the whole cross-section is in one state.
    #
    # The sign is the side, against edge direction, because `walk_carriageway`
    # emits offsets across `left_of(along)` — so a systematic registration shift
    # of one layer shows up as a consistent sign and a per-site disagreement
    # does not.
    to_clear_m: float
    clear_offset_m: float
    to_occupier_m: float
    occupier_offset_m: float


@dataclass(frozen=True)
class Standing:
    """What occupied one cross-section of a probed edge, across and in height.

    One of these per station, in walk order, so the reader can watch an occupier
    *move* along an edge. `Centreline` above answers the same question at the
    one station that condemned the edge; this answers it everywhere, which is
    what tells a fixed obstruction from one the ribbon crosses obliquely.

    ⚠️ **`bands` is the occupied runs, never their hull.** A `min .. max` over
    the occupied cells reads `-2.57 .. +2.57` for a cross-section blocked at both
    rims and wide open down the middle — the exact opposite of what it says.
    Each entry is one contiguous occupied stretch, so the gaps between them are
    the clear ones `corridor_profile` measures.
    """

    # Cells walked at this station, and how many of them had road drawn.
    # **A short station is not "clear"** — it is a junction trim with nothing to
    # judge, and the two must stay distinguishable for `Survey.no_road`'s reason
    # one class up.
    cells: int
    judged: int
    occupier: str | None
    bands: tuple[tuple[float, float], ...]
    # Column bottom and top over the drawn road. One-sided bounds in opposite
    # directions — see `Occupied.band_extent`, which says which way each leans
    # and why only the bottom can carry the headroom reading.
    base_m: float
    top_m: float

    @property
    def trimmed(self) -> bool:
        """Too little road drawn here for `survey` to have judged a corridor.

        🔴 **`_CORRIDOR_MEASURED`, the corridor half's own guard, and not a
        weaker test of this report's own.** The reader lines these stations up
        against the `profile` line printed directly above them, so a station
        this calls judged and that one skipped is a row with no counterpart —
        and the discrepancy reads as a missing obstruction rather than as two
        rules. Measured before this was shared: `e257` walked 266 stations
        against the profile's 265.
        """
        return _trimmed(self.judged, self.cells)


@dataclass
class Survey:
    """Every carriageway cell, and what stands in it.

    ⚠️ **`asked` and the misses are counted, not merely skipped**, and that is
    `deck_error`'s hardest-won lesson rather than bookkeeping. Its fourth defect
    left unmeasurable stations out of the denominator: breaking a third of the
    carriageway made the broken third stop being measured, every ratio improved,
    and the tool exited 0.
    """

    asked: int = 0
    measured: int = 0
    no_road: int = 0
    # Area by level, and the occupied part of it by level and class. Area rather
    # than a cell count, so the share does not move when the sampling lattice
    # does — a narrow ramp and a wide arterial are not equals.
    area_m2: dict[int, float] = field(default_factory=dict)
    occupied_m2: dict[tuple[int, str], float] = field(default_factory=dict)
    # The narrowest clear corridor found on each drivable judged edge, and where.
    corridor_m: dict[int, float] = field(default_factory=dict)
    corridor_at: dict[int, tuple[float, float]] = field(default_factory=dict)
    # The elevation level each judged edge was walked at. Recorded here rather
    # than re-derived in `main` because `close_station` already holds it: a
    # second pass over `graph["edges"]` would be a *different* derivation of the
    # same fact, free to drift from the one that decided the population, and it
    # would put `elevation_level`'s spelling in two places. `Q57`'s split — the
    # level-0 rows gate, the rest are reported — reads off this.
    corridor_level: dict[int, int] = field(default_factory=dict)
    # The same corridor measured only inside the authored width, at the same
    # worst station — how much of the blockage the playability widening owns.
    corridor_authored_m: dict[int, float] = field(default_factory=dict)
    # The across-spacing the reported corridor was counted in, per edge. Every
    # width above is an integer multiple of it, and it is *not* `--across-m`:
    # `cross_section` divides the drawn width into whole cells, so a 10.24 m
    # ribbon at 0.5 m becomes 21 cells of 0.4876. Published because `Q51`'s
    # table read as centimetre measurement when "0.49 m" only ever meant
    # "one cell", and the reader cannot tell those apart without this.
    corridor_span_m: dict[int, float] = field(default_factory=dict)
    # What was standing at the worst station, most cells first, at the moment
    # that station became the worst. `Q19` could name the *class* split across
    # the population and never the blocker on one edge, so a reader could not
    # tell which of two questions an edge belonged to without re-running a
    # second tool over a different population.
    corridor_blockers: dict[int, tuple[str, ...]] = field(default_factory=dict)
    # Every judged level-0 station's clear run, in walk order, per edge. The
    # corridor figure above is the minimum of one of these lists; the **shape**
    # of the list is what tells a wall crossing the street from a frontage
    # standing in it, and those two do not share a fix.
    #
    # ⚠️ Trimmed stations are absent rather than recorded as clear, so a starved
    # run measured from this can bridge a junction trim and read as one run where
    # there are two. On Wan Chai that is 129 stations of 47,275, and the
    # alternative — scoring an unjudgeable station — is the defect that once
    # condemned 18 innocent edges.
    corridor_profile: dict[int, list[float]] = field(default_factory=dict)
    # What stood on the centreline at the binding station, and how far sideways
    # the nearest clear cell was. Recorded beside `corridor_blockers` and under
    # the same rule: a fact about the cross-section that condemned the edge, not
    # about the edge. It is what tells a width defect from a centreline one, and
    # no width rule moves a centreline.
    corridor_centre: dict[int, Centreline] = field(default_factory=dict)
    # Stations whose cross-section was too trimmed to judge a corridor from.
    # Counted rather than silently skipped, for the reason in the class docstring.
    corridor_stations: int = 0
    corridor_skipped: int = 0

    def add(self, level: int, class_name: str | None, area_m2: float) -> None:
        self.area_m2[level] = self.area_m2.get(level, 0.0) + area_m2
        if class_name is not None:
            key = (level, class_name)
            self.occupied_m2[key] = self.occupied_m2.get(key, 0.0) + area_m2

    def share(self, level: int, class_name: str) -> float:
        """Occupied share of one level's own drawn area."""
        area = self.area_m2.get(level, 0.0)
        return 0.0 if area <= 0.0 else self.occupied_m2.get((level, class_name), 0.0) / area

    def drawn_share(self, level: int, class_name: str) -> float:
        """Occupied share of **all** drawn carriageway — `Q19`'s denominator.

        ⚠️ The two are not interchangeable and the gates ride on this one.
        `Q19` publishes `BUILDING` 1.72%, `INFRASTRUCTURE` 1.60% and off-grade
        1.87% as three shares that **sum to its 5.17% headline**, so they are
        all shares of the same whole. Gating the level-0 pair against a level-0
        denominator instead reads them as ~10% looser than they were written,
        which is the bar being quietly moved by a choice of divisor.
        """
        total = sum(self.area_m2.values())
        return 0.0 if total <= 0.0 else self.occupied_m2.get((level, class_name), 0.0) / total

    @property
    def coverage(self) -> float:
        return 0.0 if not self.asked else self.measured / self.asked


def _clear_run(occupied: list[bool], span_m: float) -> float:
    """The widest continuous clear width across one station."""
    best = run = 0
    for blocked in occupied:
        run = 0 if blocked else run + 1
        best = max(best, run)
    return best * span_m


def _starved_shape(profile: list[float], bar_m: float, spacing_m: float) -> tuple[float, float]:
    """How much of an edge is below the bar, and its longest unbroken stretch.

    The first number is a total and the second is a run, and the gap between
    them is the reading: 2 m of 2 m is a wall across the street, 40 m of 40 m is
    a frontage standing in it, and 6 m of 60 m in three pieces is a pier field.

    ⚠️ **Both figures are upper bounds, from two causes, and neither is tight.**
    It counts only judged stations, so a junction trim between two starved
    stretches joins them into one. And `spacing_m` is the walk's *nominal* pitch
    rather than its real one: `walk_width` cuts each segment into whole equal
    pieces, so the true pitch is `L / ceil(L / spacing_m)` and lands anywhere in
    `(spacing_m / 2, spacing_m]` — on the shipped graph the length-weighted mean
    is **0.968 m against a nominal 1.0**, and the shortest segment runs at
    0.451 m. So a published extent reads a few per cent high typically and up to
    twice on a short segment. Both errors are the direction the corridor figure
    already takes: it can overstate a blockage, never a clearance. Quoting these
    metres as a measurement rather than as a bound is the mistake to avoid.
    """
    # `_clear_run` reads its argument as "blocked", so handing it the stations
    # that *pass* makes each of them a wall bounding a starved stretch, and the
    # longest run it finds is the longest starvation. Delegated rather than
    # rewritten: the corridor figure this is read against is `_clear_run` across
    # a station, and the two are now provably the same scan rather than two
    # hand-copies of it.
    passes = [clear >= bar_m for clear in profile]
    return passes.count(False) * spacing_m, _clear_run(passes, spacing_m)


def _profile_runs(profile: list[float], ndigits: int = 1) -> list[tuple[float, int]]:
    """The clear-run profile, run-length encoded in walk order.

    `_starved_shape` reduces the same list to two numbers, and the two numbers
    are what let `Q19` read a spot blockage as a frontage for two corrections
    running. The *shape* is the reading: `10.2 x7 . 1.0 . 1.5 . 10.2 x3` is a
    street at full drawn width with something across it, and a frontage standing
    in the carriageway cannot produce it — it would leave about half the ribbon
    for the whole of its own length.

    ⚠️ **Round first, then group.** Every clear run is an integer multiple of the
    station's across-span, which `cross_section` sizes to divide the drawn width
    into whole cells — 0.4876 m on a 10.24 m ribbon. Grouping the raw floats and
    rounding afterwards therefore prints 21 runs of one where the reader needs
    `10.2 x21`, because two neighbouring stations that both read "full width"
    differ in the last bits.
    """
    runs: list[tuple[float, int]] = []
    for clear in profile:
        value = round(clear, ndigits)
        if runs and runs[-1][0] == value:
            runs[-1] = (value, runs[-1][1] + 1)
        else:
            runs.append((value, 1))
    return runs


def _centreline_verdict(
    standing_at: list[str | None], offset_at: list[float], span_m: float
) -> Centreline | None:
    """Read the centreline cell of one cross-section, and its way out.

    ⚠️ **Indexed over the *judged* cells, never over the walked ones.** A cell
    with no road drawn never reaches `standing_at`, so the centreline is
    `argmin(|offset|)` of what was judged — which at a junction trim can be
    several metres off the true centre, and is still the closest thing to a
    centreline this station has. Taking the walk's own min-offset cell instead
    would index a list it is not aligned with; taking index 0 would silently
    report the left rim, half the drawn width away.
    """
    if not standing_at:
        return None
    centre = min(range(len(standing_at)), key=lambda i: abs(offset_at[i]))

    def nearest(wanted: bool) -> tuple[float, float]:
        """Distance and signed offset of the closest cell in one state.

        ⚠️ `inf` and NaN rather than 0.0 when the state does not occur. A
        fully blocked cross-section has no way out and a fully clear one has no
        occupier, and 0.0 would read as "it is right here" — the reading that
        matters most is exactly the one at 0.0-0.5 m.

        ⚠️ **A tie returns NaN for the offset, and that is the point.** `Q19`
        reads the *sign* of this to ask whether the disagreement is one layer
        shifted sideways or fifteen separate sites, so breaking a tie toward
        either rim would manufacture the answer: the walk starts at the left rim,
        so "lowest index wins" leans negative on every symmetric cross-section
        and the signs would read less mixed than they are. A cross-section clear
        by the same margin on both sides carries no side, and says so.
        """
        found = [i for i, name in enumerate(standing_at) if (name is not None) == wanted]
        if not found:
            return float("inf"), float("nan")
        steps = min(abs(i - centre) for i in found)
        # At most two cells sit at the same distance — one either side — so two
        # candidates *is* the tie, and there is nothing further to compare.
        closest = [i for i in found if abs(i - centre) == steps]
        return steps * span_m, offset_at[closest[0]] if len(closest) == 1 else float("nan")

    to_clear_m, clear_offset_m = nearest(False)
    to_occupier_m, occupier_offset_m = nearest(True)
    return Centreline(
        standing_at[centre],
        offset_at[centre],
        to_clear_m,
        clear_offset_m,
        to_occupier_m,
        occupier_offset_m,
    )


@dataclass(frozen=True)
class Lattice:
    """Every drawn carriageway cell, walked **once**.

    ⚠️ **One walk, because two walks is a silent false pass.** This tool needs
    two passes — the occupier index can only be pruned to the band the road
    actually occupies, so the road has to be measured before the buildings are
    read — and the obvious way to write that is to walk the carriageway twice.
    Measured, the second walk cost **22 s of a 47 s run**: `heights_at` alone was
    2,231,164 calls, exactly twice the 1,115,582 cells, and the two walks emitted
    a byte-identical cell sequence.

    The cost was the smaller half of the problem. The prune is only sound while
    pass one visits a **superset** of what pass two asks about, and with the walk
    written out twice nothing enforced that. Change the level filter, the spacing,
    or the attribution window in one copy and the index is pruned away from
    carriageway the survey then asks about — and every one of those cells reads
    **clear**, which is the one direction this tool must never flatter. Walking
    once makes the superset property structural instead of a convention.

    🔴 **Once per WINDOW since `P3-33e`, and that is not the second walk above.**
    `main` builds two of these — the ribbon and the corridor, `walk_carriageway`'s
    `corridor` flag — because they are two different sets of cells, where the walk
    this refused was the same set twice. The superset property is kept the same
    way it was won: `band_map` takes every lattice a survey will read, so there
    is still no second copy of the walk to fall out of step with.

    Stored as parallel arrays rather than objects: 1.1 M cells is ~45 MB this way
    and several times that as Python tuples.
    """

    edge: np.ndarray  # int32, which edge the cell belongs to
    level: np.ndarray  # int8, elevation level
    station: np.ndarray  # int32, cells sharing one cross-section
    x: np.ndarray  # float64, plan position
    z: np.ndarray
    span: np.ndarray  # float64, the width this cell stands for
    offset: np.ndarray  # float64, signed distance from the centreline
    authored_half: np.ndarray  # float64, half the un-widened width at this cell
    surface_y: np.ndarray  # float64, drawn road height — NaN where none is drawn
    spacing_m: float

    @property
    def asked(self) -> int:
        return len(self.surface_y)

    @property
    def drawn(self) -> np.ndarray:
        """Which cells had road drawn at them."""
        return np.isfinite(self.surface_y)


def walk_carriageway(
    graph: dict[str, Any],
    manifest: dict[str, Any],
    drawn: Faces,
    *,
    spacing_m: float,
    across_m: float,
    attribute_within_m: float,
    corridor: bool = False,
) -> Lattice:
    """Walk every drawn carriageway cell once, recording what both passes need.

    🔴 **Two windows since `P3-33e`, and each half of `survey` is owed its own.**
    The default is the drawn RIBBON, which is what the area half asks about:
    ribbons do not overlap, so their cells sum to an area. `corridor=True` walks
    kerb to kerb instead (`_lib.ribbon.corridors`), which is what a car fits in
    and what `clearance.py` walks — a level-0 ribbon is its centreline's share
    (`Q129`), and a corridor read across a share is starved by open asphalt.
    Corridors of centrelines sharing a carriageway overlap, so that lattice's
    cells are NOT an area and its shares are never read (`survey_both`).
    """
    ribbon_widths, ribbon_offset_by_edge = half_widths(manifest), drawn_offsets(manifest)
    widths, drawn_offset_by_edge = (
        corridors(manifest) if corridor else (ribbon_widths, ribbon_offset_by_edge)
    )

    edges: list[int] = []
    levels: list[int] = []
    stations: list[int] = []
    xs: list[float] = []
    zs: list[float] = []
    spans: list[float] = []
    offsets: list[float] = []
    authored: list[float] = []
    surfaces: list[float] = []
    station_id = 0

    for edge in graph["edges"]:
        level = int(edge["elevation_level"])
        # Level -1 is a void under the terrain that nothing can see and nobody
        # can drive — `Q21`'s question, and not evidence about this one.
        if level < 0:
            continue
        edge_id = int(edge["id"])
        polyline = np.asarray(edge["polyline"], dtype=np.float64)
        if len(polyline) < 2:
            continue

        # The width before the carriageway floor lifted it. `Q19` names the
        # widening as the cause of its building half, so the report separates a
        # blockage that reaches the real lanes from one that only eats the
        # frontage the widening took — those are not the same defect, and only
        # the first one strands a car that drives where the street actually is.
        authored_half = float(edge["width_m"]) / 2.0
        for vertex, station in walk_width(polyline, spacing_m):
            along = polyline[vertex + 1] - polyline[vertex]
            normal = left_of(along[[0, 2]])
            half = half_width_at(widths.get(edge_id, []), vertex)
            drawn_offset_m = offset_at(drawn_offset_by_edge.get(edge_id, []), vertex)
            if corridor:
                # 🔴 **Tapered between the two vertices, as `clearance.py` walks
                # it.** Read at the segment's first vertex — the ribbon's rule,
                # good to a station's worth of taper — a corridor is not: `e751`
                # LAN FONG ROAD runs 22.5 m to 6.4 m in 9.5 m, and the wide end's
                # window laid over the narrow end read 21.04 m clear where the
                # pipeline reads 0.75 m. Seven edges turned pipeline-only on it.
                run = math.hypot(along[0], along[2])
                gone = station - polyline[vertex]
                part = 0.0 if run <= 0.0 else math.hypot(gone[0], gone[2]) / run
                half += part * (half_width_at(widths.get(edge_id, []), vertex + 1) - half)
                drawn_offset_m += part * (
                    offset_at(drawn_offset_by_edge.get(edge_id, []), vertex + 1) - drawn_offset_m
                )
            first_cell = len(surfaces)
            for x, z, span, cell_offset_m in cross_section(
                station[[0, 2]], normal, half, across_m, drawn_offset_m
            ):
                # The drawn road first, because the question is what stands in
                # *what is drawn*. Falling back to the graph's own y would ask
                # about a surface that may never have been built.
                found_y = nearest(drawn.heights_at(x, z), float(station[1]), attribute_within_m)
                edges.append(edge_id)
                levels.append(level)
                stations.append(station_id)
                xs.append(x)
                zs.append(z)
                spans.append(span)
                # 🔴 **Taken from `cross_section` rather than rebuilt.** It is
                # the distance from the CENTRELINE — the frame `authored_half`
                # and "the centreline cell" below are in — and it now has two
                # terms, so a caller re-deriving one of them puts `offset == 0`
                # wherever the paint happens to be rather than on the road's
                # published centre. That is `Q106`'s defect at this seam.
                offsets.append(cell_offset_m)
                authored.append(authored_half)
                # NaN, not a sentinel height: "no road drawn here" is a junction
                # trim or a stale width table, and it has to stay distinguishable
                # from a road at y = 0 rather than quietly leave the denominator.
                surfaces.append(float("nan") if found_y is None else found_y)
            if corridor:
                _stand_on_own_road(
                    surfaces,
                    offsets,
                    first_cell,
                    half_width_at(ribbon_widths.get(edge_id, []), vertex),
                    offset_at(ribbon_offset_by_edge.get(edge_id, []), vertex),
                )
            station_id += 1

    return Lattice(
        edge=np.asarray(edges, dtype=np.int32),
        level=np.asarray(levels, dtype=np.int8),
        station=np.asarray(stations, dtype=np.int32),
        x=np.asarray(xs, dtype=np.float64),
        z=np.asarray(zs, dtype=np.float64),
        span=np.asarray(spans, dtype=np.float64),
        offset=np.asarray(offsets, dtype=np.float64),
        authored_half=np.asarray(authored, dtype=np.float64),
        surface_y=np.asarray(surfaces, dtype=np.float64),
        spacing_m=spacing_m,
    )


def _stand_on_own_road(
    surfaces: list[float],
    offsets: list[float],
    first_cell: int,
    ribbon_half_m: float,
    ribbon_offset_m: float,
) -> None:
    """Give one corridor station's undrawn cells the height of its own ribbon.

    A corridor is kerb to kerb in PLAN (`Q129`: HyD's polygons carry no level),
    so it holds cells with no road drawn at this road's height — a ramp rising
    alongside, the pavement a taper overshoots. Dropped, they took the station
    with them: `e402` WAN CHAI INTERCHANGE lost 28 stations to the trimmed guard
    exactly where the ramp's deck walls it to 2.75 m, and read 9.71 m clear. The
    car is on THIS road, so that is the band a wall beside it has to reach — the
    same question `clearance.py` asks at the centreline's height.

    🔴 **Only where the station's own ribbon is drawn.** Inside a junction trim
    it is not, the cells stay undrawn, and `_trimmed` refuses the station as it
    always has — the guard is about the ribbon, and a corridor must not dilute it.
    """
    cells = range(first_cell, len(surfaces))
    own = [
        surfaces[cell] for cell in cells if abs(offsets[cell] - ribbon_offset_m) <= ribbon_half_m
    ]
    # `math` and `statistics`, not numpy: these are Python floats a dozen at a
    # time, 53,656 stations over, and numpy's per-call overhead was 0.78 s of it.
    drawn = [height for height in own if math.isfinite(height)]
    if not drawn or _trimmed(len(drawn), len(own)):
        return
    stand_at = statistics.median(drawn)
    for cell in cells:
        if not math.isfinite(surfaces[cell]):
            surfaces[cell] = stand_at


def band_map(*lattices: Lattice) -> dict[tuple[int, int], tuple[float, float]]:
    """Coarse plan cell to the height band any carriageway in it could be occupied at.

    The prune's whole input. Built from the same lattices `survey_both` consumes,
    so nothing they cover can be missing from what the survey asks about — every
    one of them, since a corridor cell beyond its ribbon is asked about too.
    """
    coarse: dict[tuple[int, int], tuple[float, float]] = {}
    for lattice in lattices:
        drawn = lattice.drawn
        if not drawn.any():
            continue
        keys = np.floor(np.stack([lattice.x[drawn], lattice.z[drawn]], axis=1) / COARSE_CELL_M)
        keys = keys.astype(np.int64)
        low = lattice.surface_y[drawn] + BUMPER_LOW_M
        high = lattice.surface_y[drawn] + BUMPER_HIGH_M
        for (column, row), band_low, band_high in zip(map(tuple, keys), low, high, strict=True):
            key = (int(column), int(row))
            seen = coarse.get(key)
            coarse[key] = (
                (float(band_low), float(band_high))
                if seen is None
                else (min(seen[0], float(band_low)), max(seen[1], float(band_high)))
            )
    return coarse


def survey(
    lattice: Lattice,
    classes: dict[str, Occupied],
    *,
    corridor_levels: tuple[int, ...] = CORRIDOR_LEVELS,
) -> Survey:
    """Ask every drawn carriageway cell what stands in it.

    ⚠️ `corridor_levels` reaches the corridor half alone. The area half folds
    every walked level in regardless and always has — `Survey.add` is keyed by
    level — so widening this changes which edges get a *corridor* and changes
    no share.
    """
    found = Survey()
    found.asked = lattice.asked

    # One list, not a `blocked` flag beside it: the flag was `standing is not
    # None` appended in the same breath, so the two were one fact in two
    # encodings kept in step by nothing but the order of two lines.
    standing_at: list[str | None] = []
    inside: list[bool] = []
    # Index-aligned with `standing_at`, and appended in the same breath for the
    # reason its neighbour above gives: the alignment is the whole contract, and
    # `zip(..., strict=True)` below is what holds it.
    offset_at: list[float] = []
    station_span = 0.0
    station_cells = 0
    current = -1
    current_edge = -1
    current_level = 0
    # Where a failing station is *reported*, and it has to be the centreline
    # rather than whichever cell happened to be walked last: a rim cell is half
    # the drawn width away, which on a widened arterial is 5 m of "go and look
    # here".
    seen_x = seen_z = 0.0
    seen_offset = float("inf")

    def close_station() -> None:
        # The corridor is a level-0 question *by default*. An off-grade ribbon
        # nobody can reach cannot strand a traffic car, and `Q21`/`Q22` own its
        # defects — but `P4-1` opens that network, and `--levels` is how the
        # corridor up there is measured before it does (`Q103`).
        if current_level not in corridor_levels or not standing_at:
            return
        found.corridor_stations += 1

        # ⚠️ **A trimmed cross-section cannot be judged, and judging one anyway
        # invents blocked edges.** Cells with no road drawn are not recorded at
        # all, so at a junction trim the corridor would be measured across
        # whatever few cells survived — one clear cell out of twenty reads
        # as a 0.49 m corridor and condemns the edge. Measured on Wan Chai before
        # this guard: 44 edges failed, and seven of the eight tightest sat at
        # exactly one cell's width, which is the artefact rather than a wall.
        if _trimmed(len(standing_at), station_cells):
            found.corridor_skipped += 1
            return
        blocked = [name is not None for name in standing_at]
        clear = _clear_run(blocked, station_span)
        found.corridor_profile.setdefault(current_edge, []).append(clear)
        found.corridor_level[current_edge] = current_level
        if clear < found.corridor_m.get(current_edge, float("inf")):
            found.corridor_m[current_edge] = clear
            found.corridor_at[current_edge] = (seen_x, seen_z)
            found.corridor_span_m[current_edge] = station_span
            found.corridor_authored_m[current_edge] = _clear_run(
                [wall for wall, within in zip(blocked, inside, strict=True) if within],
                station_span,
            )
            # ⚠️ Read off `offset_at` rather than the walk's own `seen_offset`.
            # That one tracks the min-offset cell over **every** walked cell,
            # including the undrawn ones it exists to send a reader to; this
            # list holds only the judged cells, and the two are not aligned.
            verdict = _centreline_verdict(standing_at, offset_at, station_span)
            if verdict is not None:
                found.corridor_centre[current_edge] = verdict
            # Recorded at the binding station and nowhere else. An edge's
            # blocker is a fact about the cross-section that condemned it, not
            # about the edge: a street can meet a flyover pier at one end and a
            # shopfront at the other, and averaging the two would name neither.
            #
            # The cell counts order the names and are then dropped: they are a
            # fact about one cross-section, where the extent that separates the
            # two fix families is measured *along* the edge and is reported as
            # `starved` / `worst run`. Ordered rather than `most_common()` —
            # that breaks a tie by insertion order, which is the order cells
            # were walked across the section, and the listing has to be stable.
            tally = Counter(name for name in standing_at if name is not None)
            found.corridor_blockers[current_edge] = tuple(
                name for name, _ in sorted(tally.items(), key=lambda item: (-item[1], item[0]))
            )

    for i in range(lattice.asked):
        station = int(lattice.station[i])
        if station != current:
            close_station()
            standing_at = []
            inside = []
            offset_at = []
            station_cells = 0
            seen_offset = float("inf")
            current = station
            current_edge = int(lattice.edge[i])
            current_level = int(lattice.level[i])
        station_cells += 1
        station_span = float(lattice.span[i])
        # Converted once. Three readers want it now — the reporting position
        # below, the authored-width flag and the centreline list — and a numpy
        # scalar unbox is not free 1.1 M times over.
        offset = float(lattice.offset[i])
        if abs(offset) < seen_offset:
            seen_offset = abs(offset)
            seen_x, seen_z = float(lattice.x[i]), float(lattice.z[i])

        surface_y = lattice.surface_y[i]
        if not np.isfinite(surface_y):
            # Counted so it cannot quietly leave the denominator.
            found.no_road += 1
            continue
        found.measured += 1

        x, z = float(lattice.x[i]), float(lattice.z[i])
        low, high = float(surface_y) + BUMPER_LOW_M, float(surface_y) + BUMPER_HIGH_M
        standing = next(
            (name for name, index in classes.items() if index.in_band(x, z, low, high)),
            None,
        )
        found.add(current_level, standing, float(lattice.span[i]) * lattice.spacing_m)
        standing_at.append(standing)
        inside.append(abs(offset) <= float(lattice.authored_half[i]))
        offset_at.append(offset)
    close_station()

    return found


def survey_both(
    ribbon: Lattice,
    across: Lattice,
    classes: dict[str, Occupied],
    *,
    corridor_levels: tuple[int, ...] = CORRIDOR_LEVELS,
) -> Survey:
    """The area half off the ribbon walk and the corridor half off the corridor walk.

    One `Survey`, because every report below reads both halves off one. The
    ribbon pass judges no corridor and the corridor pass's areas are dropped —
    overlapping windows count the shared asphalt once per centreline — so neither
    half can leak the other's window. `bands` must cover both lattices.
    """
    found = survey(ribbon, classes, corridor_levels=())
    judged = survey(across, classes, corridor_levels=corridor_levels)
    return replace(
        found,
        **{
            each.name: getattr(judged, each.name)
            for each in fields(Survey)
            if each.name.startswith("corridor_")
        },
    )


def occupier_walk(
    lattice: Lattice,
    classes: dict[str, Occupied],
    edge_id: int,
) -> list[Standing]:
    """Re-ask one edge's cells what stands in them, keeping the heights.

    ⚠️ **A second reading of the same cells, and not a second walk.** It indexes
    the `Lattice` the survey consumed and queries the same pruned `classes`, so
    it cannot reach a cell the corridor half did not, and the occupancy test is
    `band_extent(...) is not None` — pinned equal to `in_band` by test. What is
    new is the *heights*, which `Survey` has no field for because the corridor
    question is answered in plan.

    ⚠️ Asked only for edges the reader names on the command line, which is why
    looping the whole lattice per edge is affordable — `np.flatnonzero` cuts it
    to that edge's few thousand cells before any Python runs.
    """
    rows: list[Standing] = []
    cells = judged = 0
    names: set[str] = set()
    occupied: list[tuple[float, float]] = []
    base = float("inf")
    top = float("-inf")
    current = -1

    def close() -> None:
        if current < 0:
            return
        # Contiguous occupied runs, in walk order across the section. The list
        # is already ordered because `cross_section` starts at
        # `offset_m - half_width_m` — the RIGHT rim under `left_of`'s normal —
        # and steps across to the left, so neighbouring cells are adjacent by
        # construction. ⚠️ The frame is named here because the label said
        # "left rim" through two entries with the signs correct underneath it,
        # and `Q78` is what an unnamed direction costs.
        rows.append(
            Standing(
                cells=cells,
                judged=judged,
                occupier=" + ".join(sorted(names)) if names else None,
                bands=tuple(occupied),
                base_m=base if names else float("nan"),
                top_m=top if names else float("nan"),
            )
        )

    for i in np.flatnonzero(lattice.edge == edge_id):
        station = int(lattice.station[i])
        if station != current:
            close()
            cells = judged = 0
            names = set()
            occupied = []
            base, top = float("inf"), float("-inf")
            current = station

        cells += 1
        surface_y = lattice.surface_y[i]
        if not np.isfinite(surface_y):
            continue
        judged += 1
        x, z = float(lattice.x[i]), float(lattice.z[i])
        low, high = float(surface_y) + BUMPER_LOW_M, float(surface_y) + BUMPER_HIGH_M
        offset, span = float(lattice.offset[i]), float(lattice.span[i])

        found = next(
            (
                (name, extent)
                for name, index in classes.items()
                if (extent := index.band_extent(x, z, low, high)) is not None
            ),
            None,
        )
        if found is None:
            continue
        name, (column_low, column_high) = found
        names.add(name)
        base = min(base, column_low - float(surface_y))
        top = max(top, column_high - float(surface_y))

        # Extended rather than appended where this cell continues the last run.
        # The rim-inward walk means "continues" is decidable from the offsets
        # alone — no cell can arrive out of order.
        left, right = offset - 0.5 * span, offset + 0.5 * span
        if occupied and abs(occupied[-1][1] - left) < 1e-9:
            occupied[-1] = (occupied[-1][0], right)
        else:
            occupied.append((left, right))
    close()

    return rows


def _standing_runs(walk: list[Standing]) -> list[tuple[Standing, int]]:
    """Consecutive stations that read alike, run-length encoded in walk order.

    ⚠️ **Grouped on the occupier and its across-position, never on the height
    columns.** Those drift by centimetres between neighbouring stations — the
    deck is not flat — so folding them into the key prints one line per station
    and buries the reading. They are reduced over each run instead, which is
    `_profile_runs`' round-then-group rule meeting a tuple.
    """

    def key(station: Standing) -> tuple[Any, ...]:
        return (
            station.trimmed,
            station.occupier,
            tuple((round(low, 2), round(high, 2)) for low, high in station.bands),
        )

    runs: list[tuple[Standing, int]] = []
    for station in walk:
        if runs and key(runs[-1][0]) == key(station):
            last, count = runs[-1]
            runs[-1] = (
                Standing(
                    # 🔴 **Carried from the head, never reduced across the run.**
                    # `trimmed` is a *ratio* over these two and it is in the key
                    # above, so every member of a run already shares its verdict
                    # — but reducing them independently invents a third ratio
                    # that belongs to no station. `max(cells)` beside
                    # `min(judged)` read 19/25 over stations of 19/20 and 24/25
                    # and flipped a run of three JUDGED stations to `trimmed`,
                    # printing "not judged" over cross-sections that were. The
                    # head's own pair is the one that decided the verdict the
                    # key grouped on, and nothing prints these two directly.
                    cells=last.cells,
                    judged=last.judged,
                    occupier=last.occupier,
                    bands=last.bands,
                    # ⚠️ Plain `min`/`max`, and that is safe **because an
                    # unoccupied station has empty `bands`**: it can never share
                    # a key with an occupied one, so these never see a real
                    # number beside its NaN. `np.fmin`/`fmax` were written here
                    # to guard that mix and the mutation could not be made to
                    # fail a test — the state is unreachable twice over, and an
                    # unreachable guard reads as a hazard someone has handled.
                    # `occupier` is in the key for a different reason: two
                    # classes standing at the same offsets are two runs.
                    base_m=min(last.base_m, station.base_m),
                    top_m=max(last.top_m, station.top_m),
                ),
                count + 1,
            )
        else:
            runs.append((station, 1))
    return runs


def _covers_centreline(station: Standing) -> bool:
    """Does an occupied stretch of this cross-section contain the centreline?

    ⚠️ **Asked of the stretches, never of their hull.** `Standing.bands` says why
    a `min .. max` is the wrong shape, and this is the reading that would be
    wrongest under it: a cross-section blocked at both rims spans the centreline
    without anything standing on it.
    """
    return any(low <= 0.0 <= high for low, high in station.bands)


def _closest_approach(walk: list[Standing]) -> float:
    """How near the centreline the occupier gets anywhere along the edge.

    `inf` where nothing stands on the edge at all, on `Centreline.nearest`'s
    rule: 0.0 would read as "it is right here", which is the one answer that
    must not be manufactured.
    """
    return min(
        (
            0.0 if low <= 0.0 <= high else min(abs(low), abs(high))
            for station in walk
            for low, high in station.bands
        ),
        default=float("inf"),
    )


def _levels_label(levels: tuple[int, ...]) -> str:
    """The levels as one token, so a log line and a refusal spell them alike.

    Signed, because an elevation level's sign is its whole meaning here. Written
    out for `_levels_argument`'s reason rather than to save four joins: the same
    run was printing `+0,+1` in one line and `0,1` in another.
    """
    return ",".join(f"{level:+d}" for level in levels)


def landmark_occupiers(
    generated: Path,
    manifest: dict[str, Any],
    bands: dict[tuple[int, int], tuple[float, float]],
    sample_m: float,
    *,
    cell_m: float = INDEX_CELL_M,
) -> Occupied:
    """Hero buildings, which since `P3-6` are not in the tiles at all.

    ⚠️ **Without this the tool is blind exactly where the player starts.**
    `P3-6` gave `landmarks.json` an `excluded_bounds` and took HKCEC *out* of the
    shipped tiles, so a tile-only survey sees a hole where the largest building on
    Expo Drive used to be — and Expo Drive is where `RoadSpawn` puts the car. A
    reading that fell because a building stopped being a tile is not the
    carriageway getting clearer.

    No colour filter: a landmark is building geometry end to end, and it wears a
    hand-authored palette that matches none of the class rays anyway. Each asset
    is placed by its own `transform` — position and a yaw — because these ship
    unbaked, unlike the tiles whose vertices are already in world space.
    """
    entry = manifest.get("landmarks")
    if not entry:
        return Occupied(cells={}, triangles_kept=0, triangles_seen=0, samples=0, cell_m=cell_m)
    catalogue = json.loads((generated / entry).read_text())

    def blocks() -> Iterator[np.ndarray]:
        for landmark in catalogue.get("landmarks", []):
            asset = str(landmark["asset"])
            # A generated asset is spelled under `res://assets/generated/` and
            # means this region's bundle, which is `generated` itself since
            # `P5-9b` (`CityManifest.resolve_asset`); anything else is under
            # `res://`, Godot's project root, which is `game/`.
            if asset.startswith(GENERATED_RES_ROOT):
                path = generated / asset.removeprefix(GENERATED_RES_ROOT)
            else:
                path = GAME_DIR / asset.removeprefix("res://")
            if not path.exists():
                raise SystemExit(
                    f"landmark '{landmark['id']}' names {asset}, which is not at {path}. "
                    "Rebuild the region, or sync the generated assets."
                )
            place = landmark.get("transform") or {}
            offset = np.asarray(place.get("pos", (0.0, 0.0, 0.0)), dtype=np.float64)
            # ⚠️ **`rot_y_deg` is a compass bearing, so it is applied negated**,
            # and getting this wrong is silent. Bearings run clockwise from north
            # while game north is -Z, so `generated_landmarks.gd` places a hero
            # with `Basis(Vector3.UP, deg_to_rad(-rot_y_deg))` and this has to
            # match it exactly or the tool measures a building the game draws
            # somewhere else. Written the obvious way first, and HKCEC's bearing
            # is 0.0 — so the error hid completely until Central Plaza, at 143.1,
            # was checked against the scene.
            # The negation itself is `gltf.placed_positions`' one statement.
            bearing = float(place.get("rot_y_deg", 0.0))
            for mesh in read_glb(path):
                if not len(mesh.triangles):
                    continue
                yield mesh.placed(offset, bearing)[mesh.triangles]

    return index_corners(blocks(), bands, sample_m, cell_m=cell_m)
