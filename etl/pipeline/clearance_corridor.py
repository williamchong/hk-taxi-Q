"""The corridor `clearance.py` measures: its resolution, its samples and its report.

`walk` lays a cross-section every `ALONG_M` along every edge at `LEVELS` and
returns them as one `Corridor`; `clearance_occupiers.py` marks what stands in
it, and `clearance.py` reads the answer and writes `clearance.json`. The
constants are here because both halves read them, and `_Occupancy` because the
report counts one.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from pipeline import gltf, through_bores
from pipeline.polyline import plan_lengths
from pipeline.roads import ROADGRAPH_NAME
from pipeline.surface import SURFACE_MANIFEST_NAME

# The band a car occupies, in metres above the deck. `Q19`'s numbers are taken
# over exactly this band and the two instruments have to agree about it, so the
# figures stay comparable — change one and the other is measuring something else.
BUMPER_LOW_M = 0.30
BUMPER_HIGH_M = 2.00

# Spacing of the samples across a cross-section, and so the resolution of every
# width this stage publishes: a run of `n` clear samples is `n * ACROSS_M` wide.
# Finer than the tool's 0.5 m because the answer here is a published number
# rather than a table to read, and a lane bar of 3.20 m deserves better than
# being rounded to the nearest half metre.
ACROSS_M = 0.25

# The largest plan extent of one occupier piece. Below this a piece's height
# range is tight enough over its own plan box that taking the whole of it across
# every cell the box touches is honest rather than a smear.
SUBDIVIDE_M = 0.5

# The plan cell a piece is matched to a cross-section sample through. Equal to
# `SUBDIVIDE_M` so a piece usually lands in the four cells its box touches —
# usually, not always, which is why `_emit` rasterises the box in full: the
# subdivision cap can leave a piece wider than a cell.
CELL_M = SUBDIVIDE_M

# Spacing of the cross-sections along an edge, and **`CELL_M` rather than a value
# of its own, because the equality is the whole argument**. Occupiers are binned
# in plan at `CELL_M`, so a walk stepping at cell pitch cannot stride over a cell
# without sampling it — on axis. Every other error here over-blocks, which is what
# makes a published width a lower bound; the spacing was the one exception,
# because a wall standing between two cross-sections is not smeared but *missed*,
# and a missed wall reads as clear road that `RoadGraph.is_routable` then hands a
# car. ⚠️ Written as `CELL_M` and not as `0.5` so that moving `SUBDIVIDE_M` cannot
# leave this behind: nothing else checks the match, and losing it would retire the
# bound while every comment here still claimed it.
#
# ⚠️ It read 1.0 until `Q51`, and over that period the published widths were
# **not** a lower bound. Swept with `--along-m` on the same bundle: **21 starved
# edges at 1.00 m, 24 at 0.50 m and 25 at 0.25 m**, and `e636` HARBOUR ROAD — one
# of the six edges the grader condemned and this stage cleared — went from
# passable to **0.00 m clear**. There the grader was simply right.
#
# ⚠️ **One residue survives, and it is why 0.25 m finds one edge more.** The cells
# are axis-aligned in plan and an edge runs at whatever angle it likes, so a
# diagonal walk stepping 0.50 m advances 0.35 m in each of x and z and can
# corner-cross a cell without landing in it — `e520` TONNOCHY ROAD, 4.50 m here
# against 2.50 m at 0.25 m.
#
# ⚠️ **Below `CELL_M` the extra samples mostly land in cells already sampled**, and
# that is the argument for stopping here rather than the cost. Unique plan cells
# reached go 846,087 at 1.0 m to 1,461,818 at 0.5 m — and then to 1,478,556 at
# 0.25 m, **+1.1% for twice the samples**. All a finer walk buys against this cell
# index is depth within a cell, at a peak **1.088 GB** RSS against this one's
# 789 MB, back toward the 1.64 GB `PIECE_BUDGET` exists to cut.
# `tools/clearance_reconcile.py` holds the counts, so neither the fix nor the
# residue can go quiet.
ALONG_M = CELL_M

# The elevation levels the shipped walk covers. Named as a constant for
# `ALONG_M`'s own reason: `walk`, `build_region`, `_write` and the CLI all need
# to say "the shipped value" and four literals would be four things to forget.
#
# ✅ **`(0, 1)` since 2026-09-04, and it was `(0,)` for `Q13`'s reason until
# then.** That refusal expired where it stood: `Q13` is a *graph* refusal, but
# `surface.py` still draws the off-grade ribbon and `roads.glb` still collides
# with it, so once `Q90` ramped the touchdowns a user drove `e208` FLEMING ROAD
# into a parapet on a network no instrument graded. Level 1 now publishes a real
# `clear_width_m` — `e208` reads **2.00 m**, under the lane bar and over the car's
# own 1.80 m — so the defect is a number a consumer can act on rather than a
# `-1.0`, and it lands on the side of each bar that says what to do about it:
# `is_passable` refuses to route down it, `fits_car` does not fence the player
# out. ⚠️ **It read 1.25 m in the frame this stage used to measure in**, which is
# the reading a publish that skipped the fix below would have recorded.
#
# ⚠️ **Level -1 is left out, and deliberately.** `carriageway_survey.levels`
# leaves it out too and the reason carries: a bore has no deck for this walk to
# find. `e489`'s defect is 0.22 m of *headroom* published as a 0.00 m width, and
# a horizontal corridor cannot express a vertical fact — folding the tunnels in
# would publish a number meaning something different from every other row.
# ⚠️ `tools/carriageway_occupancy.py::_levels_argument` refuses negatives too and
# **for a different reason** — theirs is a denominator, that a negative level's
# area would enter `drawn_share`'s all-level divisor and loosen two gated bars.
# Two arguments landing on one exclusion, which is worth more than one argument
# would be. What must stay equal is this and `carriageway_survey.levels`: a
# corridor measured across a width nothing surveyed is the failure, and
# `test_the_shipped_levels_match_the_width_surveys` is the ratchet.
#
# ⚠️ **The knob is still a measurement and never a publication.** `_write`
# refuses anything but this value for the same reason it refuses a swept
# `ALONG_M`, and `CarriagewaySurvey.levels` is the same rule at a second key.
LEVELS = (0, 1)

# Plan cell of the coarse occupancy grid the prune tests against. Coarser than
# `CELL_M` because it only has to answer "could this triangle be near any
# carriageway at all", and a road is a small share of a city's plan area — the
# region's whole ground is 1.7 km2 and its drawn carriageway is a fraction of it.
COARSE_M = 2.0

# Pieces held in flight at once. Without it the whole of one mesh is subdivided
# and rasterised in a single breath, and the biggest is a hero: 2.1 M pieces and
# 6.9 M cell rows, which put peak RSS at 1.64 GB — more than the buildings stage,
# the longest in the pipeline. A budget on *pieces* rather than on triangles is
# what actually bounds it, because `MAX_SUBDIVISIONS` means 3,773 triangles can
# produce 763,000 pieces. Measured when it went in: 1.64 GB -> 482 MB, and not a
# second slower. ⚠️ Neither is today's peak — `ALONG_M` has halved since, and the
# stage now runs at 789 MB.
PIECE_BUDGET = 64_000

# Pieces per triangle are capped, so a single enormous face cannot turn one
# triangle into a hundred thousand. 32 across covers a 16 m plan span at
# `SUBDIVIDE_M`.
#
# ⚠️ This comment used to end "anything wider than that in plan is ground, and
# ground is excluded below". **Counted, that is 9,779 triangles per run** — hero
# meshes and long ramp faces, none of them ground. Each keeps pieces wider than
# `CELL_M`, and `_emit` then blocks by the piece's plan box at its *whole* height
# range, so this is where the stage over-blocks hardest. `_plan_steps` returns the
# count and `build_region` warns it, because a smear nobody counts reads as a wall.
MAX_SUBDIVISIONS = 32

# What a station whose ribbon was trimmed away publishes. Negative because no
# real clearance can be, so a consumer that forgets to check it gets an obviously
# wrong answer rather than a plausible zero — and zero is the one value that
# would read as "blocked solid" on precisely the stations that are not.
NOT_MEASURED = -1.0


@dataclass
class ClearanceReport:
    """What one region's measurement found."""

    # Clear width in metres per station, keyed by graph edge id, one value per
    # station of that edge's published polyline. `NOT_MEASURED` where the ribbon
    # did not reach.
    corridor_m: dict[int, list[float]] = field(default_factory=dict)
    edges: int = 0
    # Cross-sections, not stations: `ALONG_M` decides these and the graph's own
    # vertices decide the stations they are reported at.
    sections_measured: int = 0
    sections_trimmed: int = 0
    # Triangles that reached the band, of those read. A collapse in the first
    # would mean the prune had started throwing away occupiers rather than that
    # the city had cleared itself up.
    occupier_triangles: int = 0
    occupier_pieces: int = 0
    # Triangles `MAX_SUBDIVISIONS` held back from reaching `SUBDIVIDE_M` in plan,
    # each of which then blocks by a box carrying its whole height range. This
    # stage's own smear, and the direction it over-blocks in — see `_plan_steps`.
    occupier_clipped: int = 0
    tiles_read: int = 0
    landmarks_read: int = 0
    # The spacing the cross-sections were taken at. Carried so `_write` can refuse
    # to publish a sweep — see `ALONG_M` — rather than trusting every caller of
    # `build_region` to remember that only the shipped value may reach the bundle.
    along_m: float = ALONG_M
    # The elevation levels the walk covered, carried for exactly `along_m`'s
    # reason. ⚠️ **Without it that guard is half a guard**: `build_region` is
    # public and takes `levels` too, so a caller could publish the 15 tunnels
    # *at the shipped spacing* and nothing in the document or the code would say
    # the measurement had changed shape.
    levels: tuple[int, ...] = LEVELS
    # Off-grade edges left unmeasured and so closed to the game: `stubs`
    # (`P4-3`) and `cut_off` (`Q360`).
    closed: list[int] = field(default_factory=list)

    def count(self, occupancy: _Occupancy) -> None:
        """Fold one `occupy` pass into the running totals."""
        self.occupier_triangles += occupancy.triangles
        self.occupier_pieces += occupancy.pieces
        self.occupier_clipped += occupancy.clipped

    def tightest(self) -> dict[int, float]:
        """The narrowest measured station of every edge that has one.

        Refusals are filtered before the `min`, never clamped after: `-1.0` is
        the narrowest number in any row it appears in, so folding it would make
        every part-trimmed edge the most blocked in the region.
        """
        return {
            edge_id: min(width for width in widths if width != NOT_MEASURED)
            for edge_id, widths in self.corridor_m.items()
            if any(width != NOT_MEASURED for width in widths)
        }

    def starved(self, bar_m: float) -> list[tuple[int, float]]:
        """Edges whose tightest measured station is under `bar_m`, worst first."""
        found = (row for row in self.tightest().items() if row[1] < bar_m)
        return sorted(found, key=lambda row: row[1])


@dataclass(frozen=True)
class Corridor:
    """Every cross-section sample in the region, as flat parallel arrays.

    One array set rather than a nest of per-edge lists for the same reason
    `tools/carriageway_occupancy.py` keeps a `Lattice`: the occupier pass below
    is a single vectorised sweep over all of them at once, and a million rows is
    tens of megabytes this way and several times that as Python objects.

    Samples of one cross-section are contiguous, so `section_count` is enough to
    cut them apart again — no per-sample section id has to be carried.
    """

    x: np.ndarray  # (n,) float64 — plan position of one sample
    z: np.ndarray  # (n,) float64
    deck_y: np.ndarray  # (n,) float64 — the graph's own height at that station
    section_count: np.ndarray  # (s,) int64 — samples in each cross-section
    section_edge: np.ndarray  # (s,) int32 — graph edge id
    section_station: np.ndarray  # (s,) int32 — polyline vertex it is reported at
    section_width: np.ndarray  # (s,) float64 — the drawn carriageway there

    def band(self) -> tuple[np.ndarray, np.ndarray]:
        return self.deck_y + BUMPER_LOW_M, self.deck_y + BUMPER_HIGH_M

    def __len__(self) -> int:
        return len(self.x)


# --------------------------------------------------------------------------
# The walk: where the carriageway is, and how wide it was drawn
# --------------------------------------------------------------------------


def _spread(counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Expand per-group counts into a group index and a position within it."""
    total = int(counts.sum())
    group = np.repeat(np.arange(len(counts)), counts)
    within = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
    return group, within


def _across(forward: np.ndarray) -> np.ndarray:
    """The plan normal to the **right** of travel, one per station.

    🔴 **Named rather than inlined so a test can read the sign off the code
    instead of transcribing it.** The first version of
    `test_the_walk_normal_is_the_negation_of_mitres` rebuilt this expression by
    hand and compared *that* to `mitres`, which passes whatever `walk` does —
    `Q72`'s tautology, in the guard against `Q78`'s defect. The two conventions
    in this repo are opposite on purpose: `pipeline/carriageway.py::_stations`
    emits this one, `surface.mitres` and `tools/overhang.py::left_of` emit the
    left, and `offset_m` is published in the latter's frame.
    """
    return np.stack([-forward[:, 1], forward[:, 0]], axis=1)


def stubs(graph: dict) -> set[int]:
    """Off-grade edges that stand on nothing and lead nowhere, closed to the game.

    `P4-3`, on the user's call. An off-grade edge with **no station on
    structure** and **an end no other road reaches** is a stub of a road the
    region does not hold: `roads.py` found nothing under it, `_bridge_uncovered`
    had no road at one end to draw it to, and it keeps the level's flat offset.
    `ISLAND EASTERN CORRIDOR`'s `e425` is Wan Chai's one — it starts at the region
    edge and ends 6.0 m above Victoria Park Road at node 388. Left measured, the
    game routes traffic down it and drops each car 6 m at the junction.

    Unmeasured rather than dropped from the graph: `RoadGraph._drivable` opens an
    off-grade edge on a judged width and nothing else, so `NOT_MEASURED` on every
    station closes it to the player, the router and the reset with no schema
    change, the way level -1 is closed. Both conditions are needed: a bridged
    link (`Q257`) stands on nothing but meets a road at both ends, and a deck
    ending at the region edge leads nowhere but stands on its structure.
    """
    # Foreign runs count as reaching a node: a road the neighbour owns is still
    # a road. An edge with no nodes (a hand-built test graph) reaches nothing
    # and can be no stub.
    edges = [e for e in graph["edges"] if "from" in e and "to" in e]
    reached: Counter[int] = Counter()
    linked = [e for e in graph.get("foreign_edges", []) if "from" in e and "to" in e]
    for edge in [*edges, *linked]:
        reached.update((int(edge["from"]), int(edge["to"])))
    return {
        int(edge["id"])
        for edge in edges
        if int(edge.get("elevation_level", 0)) > 0
        and not any(edge.get("on_structure", []))
        and min(reached[int(edge["from"])], reached[int(edge["to"])]) == 1
    }


def cut_off(graph: dict) -> set[int]:
    """Off-grade edges no street leads to, closed as a stub is (`Q360`).

    A deck whose roads, followed at and above ground, reach no level-0 edge and
    no neighbour's run is entered only out of a bore the region keeps shut:
    `central`'s unnamed flyover the Bypass rises into, on its structure 17 m up
    and ended at the west line. It is no stub, since it stands on its deck, and
    measured it was fenced for a pinch nobody can drive to, with no mouth to
    stand a barrier at. A bore open at both ends is a street (`Q351`).
    """
    bores = through_bores.ids(graph)
    root: dict[int, int] = {}

    def find(node: int) -> int:
        while root.setdefault(node, node) != node:
            root[node] = root[root[node]]
            node = root[node]
        return node

    def level(edge: dict) -> int:
        return 0 if int(edge["id"]) in bores else int(edge.get("elevation_level", 0))

    edges = [e for e in graph["edges"] if "from" in e and "to" in e]
    linked = [e for e in graph.get("foreign_edges", []) if "from" in e and "to" in e]
    above = [e for e in [*edges, *linked] if level(e) >= 0]
    for edge in above:
        root[find(int(edge["from"]))] = find(int(edge["to"]))
    led_to = {find(int(e["from"])) for e in above if level(e) == 0}
    led_to |= {find(int(e["from"])) for e in linked if level(e) >= 0}
    return {int(e["id"]) for e in edges if level(e) > 0 and find(int(e["from"])) not in led_to}


def walk(
    graph: dict,
    drawn: dict[int, dict],
    *,
    along_m: float = ALONG_M,
    levels: tuple[int, ...] = LEVELS,
    bores: bool = True,
) -> tuple[Corridor, ClearanceReport]:
    """Every cross-section of every edge at `levels`, at `along_m` spacing.

    🔴 **`levels` exists so a TOOL can measure a level the bundle does not
    carry, and the default must stay `LEVELS`.** What ships is `(0, 1)`; the 15
    level -1 tunnels are the population this parameter now buys without buying a
    republish, and `LEVELS` carries why they are not shipped. The exception is
    by edge and never by level: a bore open at both ends (`through_bores`,
    `Q351`) is walked whatever `levels` says, since `press` stood a tube of the
    car's headroom round it. A tool that asks for one level alone passes
    `bores=False` (`narrowing.py`: a bore has no floor to sweep). ⚠️ **A wider
    `levels` is still not a runtime change on its own**: `RoadGraph.is_drivable`
    is level 0, and both `impassable_edge_ids` and `fenced_edge_ids` filter
    through it, so the level-1 widths published here are inert until `P4-1`
    reverses that as well. They exist so that when it does, the refusal is
    already measured.

    ⚠️ **`along_m` is the one dimension this stage can be *wrong* in rather than
    merely coarse** — everything else over-blocks, where a spacing too coarse to
    reach a wall *misses* it. `ALONG_M` carries why the shipped value bounds that,
    and the residue that survives. It stays a parameter so the cost of the choice
    remains measurable rather than assumed; sweeping it does not publish, see
    `main`.

    `drawn` is `roadsurface.json`'s carriageway table, keyed by edge id, giving
    the half-width per station and the trims at the two ends.

    ⚠️ **Sampled along the edge, and reported at the nearest station.** The two
    are not the same thing and an earlier draft measured only at the stations
    themselves, which is wrong twice over: `roads.py` simplifies to 0.2 m, so a
    straight street is *two* vertices and a wall halfway along it stands between
    them unmeasured — and both of those vertices are the ends, which is exactly
    the stretch the junction trims remove. That version measured nothing at all
    on every two-vertex edge while reporting a full table.
    """
    # 🔴 **Stamped here and not by the caller.** `walk` is public — `narrowing.py`
    # imports and calls it directly — and it is the only frame that knows what it
    # was asked to walk, so a report built with the defaults and corrected two
    # frames later *lies* to every other caller: one handed `levels=(0, 1)`
    # returned a report claiming level 0, which `_write` would then publish
    # without complaint. `along_m` carried that hole from the day it was added.
    # ⚠️ `tuple` is the one coercion here, and only `levels` needs it: an
    # annotation does not stop a caller passing a list, and `report.levels` is
    # compared with `!=` against a tuple constant.
    report = ClearanceReport(along_m=along_m, levels=tuple(levels))
    closed = stubs(graph) | cut_off(graph)
    report.closed = sorted(closed)
    open_bores = through_bores.ids(graph) if bores else frozenset()
    xs: list[np.ndarray] = []
    zs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    counts: list[np.ndarray] = []
    widths: list[np.ndarray] = []
    section_edge: list[np.ndarray] = []
    section_station: list[np.ndarray] = []

    for published in graph["edges"]:
        # `LEVELS` rather than every level, and that is `Q13`'s remainder
        # rather than an optimisation — see the constant for what is left out
        # and why. Every edge still gets a full-length row below, so the table
        # covers the graph rather than a subset of it, and an unwalked level is
        # `NOT_MEASURED` rather than absent.
        edge_id = int(published["id"])
        points = np.asarray(published["polyline"], dtype=np.float64)
        entry = drawn.get(edge_id)
        # 🔴 **The CORRIDOR where the surface publishes one, and the drawn ribbon
        # elsewhere** (`Q129`, `P3-33c`). At level 0 the ribbon is this
        # centreline's territory, which on a carriageway several centrelines share
        # is its SHARE — open asphalt either side, not a wall. Walked as the
        # corridor, GLOUCESTER ROAD `e390`'s 1.56 m share was fenced off a 25 m
        # carriageway. The corridor is kerb to kerb, which is what a car fits in.
        entry = entry or {}
        halves = np.asarray(
            entry.get("corridor_half_width_m", entry.get("half_width_m", [])), dtype=np.float64
        )
        shifts = np.asarray(
            entry.get("corridor_offset_m", entry.get("offset_m", [])), dtype=np.float64
        )
        report.corridor_m[edge_id] = [NOT_MEASURED] * len(points)
        # A bore open at both ends is walked with the street it joins
        # (`Q351`): the width it publishes is what opens it to the game.
        if (
            (int(published.get("elevation_level", 0)) not in levels and edge_id not in open_bores)
            or len(points) < 2
            or edge_id in closed
        ):
            continue
        for name, table in (("half-widths", halves), ("offsets", shifts)):
            if len(table) != len(points):
                # The manifest and the graph disagree about this edge. Refused
                # rather than clamped: `surface.py` writes all three from one
                # array, so a mismatch means they came from different runs and
                # every width after it would be attributed to the wrong station.
                # ⚠️ **The offset is required rather than defaulted to zero**,
                # which `tools/overhang.py` can afford and this cannot: a zero
                # read here is a cross-section taken about the centreline, which
                # is the defect below and reads as a full and plausible table.
                raise SystemExit(
                    f"edge {edge_id} has {len(points)} stations but "
                    f"{len(table)} published {name}; {SURFACE_MANIFEST_NAME} and "
                    f"{ROADGRAPH_NAME} are from different runs"
                )

        along = plan_lengths(points)
        length = float(along[-1])
        trim_start, trim_end = (entry or {}).get("trim_m", (0.0, 0.0))
        at = (np.arange(np.ceil(length / along_m)) + 0.5) * along_m
        at = at[(at >= float(trim_start)) & (at <= length - float(trim_end))]
        report.sections_trimmed += int(np.ceil(length / along_m)) - len(at)
        if not len(at):
            # Wholly inside its own junction caps. Common and not an error: 208
            # of the region's trims are clamped by edge length precisely because
            # the edge is shorter than the two caps that meet on it.
            continue

        # Which segment each station falls on, and how far along it — one
        # interpolation serving the position, the height and the drawn width, so
        # the three cannot disagree about where the cross-section is.
        segment = np.clip(np.searchsorted(along, at, side="right") - 1, 0, len(points) - 2)
        span = along[segment + 1] - along[segment]
        fraction = np.divide(at - along[segment], span, out=np.zeros_like(at), where=span > 0.0)
        centre = points[segment] + (points[segment + 1] - points[segment]) * fraction[:, None]
        half = halves[segment] + (halves[segment + 1] - halves[segment]) * fraction
        shift = shifts[segment] + (shifts[segment + 1] - shifts[segment]) * fraction

        # `normalise` rather than a bare divide, and that is correctness rather
        # than reuse: a vertex repeating the previous one in plan is **legal in
        # the published graph** — `surface.dedupe` exists to drop them — and this
        # walk never dedupes, so a zero-length segment would divide by zero. The
        # NaN cross-section it produced fell in no plan cell and so read *clear*.
        forward = gltf.normalise((points[segment + 1] - points[segment])[:, [0, 2]])
        across = _across(forward)

        count = np.ceil(2.0 * half / ACROSS_M).astype(np.int64)
        keep = count > 0
        if not keep.any():
            continue
        centre, half, across, count = centre[keep], half[keep], across[keep], count[keep]
        shift, fraction, segment = shift[keep], fraction[keep], segment[keep]
        # Counted here, past both guards, because `main` reports it as edges
        # *measured* — an edge whose cross-sections were all trimmed away or came
        # out zero-width has been looked at and not measured.
        report.edges += 1

        # Reported at the nearer of the two vertices bracketing it, so the
        # published table stays indexed by `roadgraph.json`'s own numbering —
        # the same indexing `half_width_m` uses, which is what lets the game
        # read both off one station.
        station = np.where(fraction < 0.5, segment, segment + 1)

        index, within = _spread(count)
        # 🔴 **`[shift - half, shift + half]`, never `+/-half` about the
        # centreline (`Q106`, `Q107`).** `surface._shape` draws the two rails at
        # the graph's `offset_m` and `Q103` moved every off-grade ribbon onto the
        # middle of its own deck — 36 of the region's 45 level-1 edges carry one,
        # up to **4.95 m** on `e337` against half-widths near 2.8 m, so a section
        # about the centreline and the road it is meant to measure barely meet.
        # It is **0.0 on all 737 level-0 edges**, which is what makes this inert
        # on the at-grade network rather than merely small.
        #
        # 🔴 **NEGATED, because `across` is the opposite of `offset_m`'s frame.**
        # `across` is `[-forward.z, forward.x]`, the **right** of travel that
        # `pipeline/carriageway.py::_stations` also emits; `offset_m` is
        # published in `surface.mitres`' frame, the **left**. The two
        # conventions in this repo are opposite deliberately and
        # `test_the_walk_normal_is_the_negation_of_mitres` is what fails if
        # either moves — a sign read the wrong way here mirrors every off-grade
        # cross-section onto the far side of its own deck and publishes a full
        # table either way, which is `Q78`'s defect at a third instrument.
        offset = (within + 0.5) * ACROSS_M - half[index] - shift[index]
        xs.append(centre[index, 0] + across[index, 0] * offset)
        zs.append(centre[index, 2] + across[index, 1] * offset)
        ys.append(centre[index, 1])
        counts.append(count)
        # Clamped against the *station's* drawn width as well as this
        # cross-section's own. The two differ where the ribbon tapers, and the
        # number is published at the station — so a consumer reading the
        # clearance and the half-width off one station would otherwise find a
        # corridor wider than the carriageway it is measured across.
        widths.append(2.0 * np.minimum(half, halves[station]))
        section_edge.append(np.full(len(count), edge_id, dtype=np.int32))
        section_station.append(station.astype(np.int32))
        report.sections_measured += len(count)

    if not counts:
        raise SystemExit(
            f"no carriageway at level(s) {_levels_label(levels)} in {ROADGRAPH_NAME}"
            " — nothing to measure"
        )
    corridor = Corridor(
        x=np.concatenate(xs),
        z=np.concatenate(zs),
        deck_y=np.concatenate(ys),
        section_count=np.concatenate(counts),
        section_width=np.concatenate(widths),
        section_edge=np.concatenate(section_edge),
        section_station=np.concatenate(section_station),
    )
    return corridor, report


class _Occupancy(NamedTuple):
    """What one pass over some meshes contributed, for `ClearanceReport.count`."""

    triangles: int
    pieces: int
    clipped: int


def _levels_label(levels: tuple[int, ...]) -> str:
    """The levels as one token, so a log line and a refusal spell them alike."""
    return "/".join(str(level) for level in levels)
