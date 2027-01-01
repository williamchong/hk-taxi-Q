"""A surveyed road marking and the band it is drawn as.

`roadmarks.py` builds the layer from these and says what it is. Here are the
marking as TD published it, the road that hosts it, the quads a line becomes,
and where a band is placed on the drawn road.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise, product
from pathlib import Path
from typing import Any

import numpy as np

from pipeline import gdb
from pipeline.config import Config, GameTransform, RoadMark, RoadMarks
from pipeline.drawnsurface import DrawnSurface
from pipeline.fetch import source_reads

# `gdb.AT_GRADE` on the same column of the same geodatabase the other layers
# read: 209 of the region's 211 parts are null.
from pipeline.gdb import AT_GRADE
from pipeline.geometry import wound_up
from pipeline.meshbuild import (
    PolygonBuilder,
    import_quantum_m,
)
from pipeline.polyline import Segments, plan_lengths_2d, plan_projections
from pipeline.report import tail_of
from pipeline.roads import clip

# ⚠️ **No `-col` suffix.** Paint is not a collider — `BOXJUNCTIONS_MESH_NAME`'s
# reasoning, and sharper again: a stop line runs across every approach in the
# city, so a 16 mm step modelled as collision geometry is a kerb the player
# mounts at every junction while braking.
ROADMARKS_MESH_NAME = "roadmarks"

# glTF material name, the contract channel `BOXJUNCTIONS_MATERIAL` uses:
# `tools/generated_scene_import.gd` maps this string onto `tuning/roadmarks.tres`
# and nothing else. One name for all three markings, because all three are the
# same white paint and one material is one draw call.
ROADMARKS_MATERIAL = "roadmarks"


# Below this, a dash module's last painted run is rounding rather than paint.
# The same shape of bar as `meshbuild.MIN_TWICE_AREA_M2` and it exists for a measured
# reason: `_runs` used to advance by `start += period`, which drifts a few ULPs
# *below* the true multiple, so a give-way line whose length lands on a module
# boundary emitted a final mark 3e-16 m long. It never rendered — the collapsed
# triangle is dropped downstream — but it was counted in `slivers_dropped`,
# which is a published counter this stage asks readers to trust.
_MIN_MARK_M = 1e-6


# A piece the street refused under a drawn deck, with the band quad it was cut
# from (`Q378`): the deck's to place.
UnderDeck = tuple[np.ndarray, np.ndarray]


@dataclass
class DeckReport:
    """TD's surveyed paint on the decks (`P3-37`, `Q134`), counted APART.

    🔴 **Nothing here enters `RoadMarkReport`'s partitions, `drawn_by_id` or any
    of its distributions** — the join's rule (`Q125`) for the opposite reason:
    those are over the level-0 survey, and they coming out byte-identical is the
    proof that painting the decks moved nothing on the street.

    Until `P3-37` every feature with a `level` was refused on `Q13`'s closed
    elevated network; `Q111` opened level 1, and with `draw_lane_lines` off
    (`Q132`) nothing else paints a deck. Only `road_marks.deck_codes` are read —
    `A01`, 87% of whose vertices stand over the drawn level-1 deck; `A03` is the
    bores, which stay shut (`Q21`).

    The partitions:

        parts == empty_geometry + outside_region + candidates
        candidates == drawn + no_edge_in_range + host_off_carriageway
                      + no_host_on_axis + wholly_off_deck
    """

    parts: int = 0
    empty_geometry: int = 0
    outside_region: int = 0
    candidates: int = 0

    drawn: int = 0
    no_edge_in_range: int = 0
    host_off_carriageway: int = 0
    no_host_on_axis: int = 0
    # Hosted, and not one piece of it stood on the deck its host is drawn at.
    wholly_off_deck: int = 0

    drawn_by_id: dict[str, int] = field(default_factory=dict)
    drawn_m_by_id: dict[str, float] = field(default_factory=dict)
    # Over the refusals as well as the keeps, `RoadMarkReport`'s rule (`Q58`).
    axis_residual_deg: list[float] = field(default_factory=list)

    # 🔴 **A piece the host level's drawn surface does not cover is REFUSED and
    # counted, never floated** — the user's call, and `stations_on_drawn_structure`
    # from the other side. On the street a void piece is kept, because a stop
    # line reaching past a kerb has a footway under it (`Q54`); past a deck's
    # rim there is air, and the nearest-edge height would hang paint in it.
    pieces_placed: int = 0
    stations_off_deck: int = 0
    off_deck_m: float = 0.0

    # 🔴 **Drawn markings with ANOTHER deck level drawn over or under them, and
    # the metres of them that lie there (`P3-41`, `Q135`).** `A01` says "on a
    # structure" and never which, the lines carry no Z, and the host is the
    # plan-nearest edge over every level above the street — so where two decks
    # cross, the level is a guess. 0 where a region draws one level; Sha Tin
    # reads 33 / 324 m, one hatched island's stripes split 11 and 20 between
    # decks 9 m apart. A finding, never a refusal: nothing here says which
    # deck is right, so nothing is moved on its authority (`Q54`).
    under_another_deck: int = 0
    under_another_deck_m: float = 0.0

    # 🔴 **Street paint the street refused for lying under a drawn deck, stood
    # on that deck (`Q378`), counted apart from everything above.** TD files a
    # ramp's lower lines with no `ELEVATION` code, so they come down the street
    # path, find no level-0 road under them and a deck over them, and were
    # refused there (`RoadMarkReport.stations_on_drawn_structure`) while
    # `deck_codes` never saw them: the lane lines stopped where a road climbed
    # onto its bridge. The pieces, never the marking: what the street placed
    # stays the street's. Hosted among the deck's own edges under the street's
    # own bars, as every deck marking is; a marking those refuse carries
    # nothing (`carried_refused`), and a piece the deck does not cover is
    # `stations_off_deck`'s, as any deck piece.
    carried_markings: int = 0
    carried_refused: int = 0
    carried_pieces: int = 0
    carried_m: float = 0.0

    slivers_dropped: int = 0
    triangles: int = 0

    def check(self) -> None:
        if self.parts != self.empty_geometry + self.outside_region + self.candidates:
            raise ValueError(f"the deck parts partition does not close: {self}")
        refused = (
            self.no_edge_in_range
            + self.host_off_carriageway
            + self.no_host_on_axis
            + self.wholly_off_deck
        )
        if self.candidates != self.drawn + refused:
            raise ValueError(f"the deck candidates partition does not close: {self}")


@dataclass
class RoadMarkReport:
    """What the stage read, matched and drew.

    ⚠️ **The counters are what can see this stage fail** — `Q58`'s lesson,
    inherited via `arrows.py` and `boxjunctions.py`. A bar on the wrong street
    is a perfectly drawn bar; a bar whose host was picked by proximity is drawn
    in exactly the right place at the wrong height; an inverted mesh renders as
    *nothing*.

    The partitions:

        parts == not_a_road_mark + on_structure + empty_geometry + outside_region
                 + candidates
        candidates == drawn + no_host_on_axis + host_off_carriageway + no_edge_in_range

    ⚠️ **The partition is over PARTS, not features, and the two differ by 2.5x
    on this layer** — 1,679 features against 4,162 parts, because `RM1001` and
    `RM1109` are published as long multi-part lines. `features` is published
    beside it as the publisher's own row count so neither number can be read as
    the other; `railings.py` splits them the same way and for the same reason.
    """

    features: int = 0
    parts: int = 0
    not_a_road_mark: int = 0
    on_structure: int = 0
    empty_geometry: int = 0
    # Parts that clipped to nothing: wholly outside the region, or grazing it and
    # leaving a run shorter than the marking's own width. ⚠️ **Distinct from
    # `empty_geometry`** — that is a NULL or single-vertex geometry, this is a
    # real marking somewhere else.
    #
    # 🔴 **0 here, and UNEXERCISED — do not read it as proven.** Driving it needs
    # a published part outside the region and this region has none, so no test in
    # the suite reaches the increment: removing it leaves the whole suite green.
    # `test_clip_returns_nothing_the_two_ways_the_partition_must_survive` pins
    # the two ways `clip` returns nothing, which is the half that *can* be tested
    # here. Before this leg existed the identity closed anyway while `parts`
    # leaked, which is the failure it is written against.
    outside_region: int = 0
    candidates: int = 0

    drawn: int = 0
    no_host_on_axis: int = 0
    # Longitudinal markings whose host centreline lies outside that host's own
    # drawn ribbon — the line is not on the road it matched. Counted separately
    # because it is a different refusal from an off-axis one and wants a
    # different fix: this one is a join that landed on the wrong carriageway.
    host_off_carriageway: int = 0
    # The same refusal in METRES by marking, because an oblique marking has no
    # bearing guard and this is the only bar it meets (`P3-35g3`): a hatched
    # island stands exactly where a median was paved over, which is where the
    # drawn ribbon is least likely to reach it.
    host_off_carriageway_m_by_id: dict[str, float] = field(default_factory=dict)
    # 🔴 **Both sides of the empty band `chevron_turn_deg` sits in**, over every
    # 3-vertex part of a marking that declares one, before any refusal: the
    # straightest part called a chevron and the sharpest that was not. The two
    # closing on the bar is the rule failing (`P3-35g3`).
    chevrons: int = 0
    chevron_m: float = 0.0
    chevron_straightest_deg: float | None = None
    outline_sharpest_deg: float | None = None
    no_edge_in_range: int = 0

    # Per marking id, how many were drawn and how many metres of published line
    # that was. Keyed by id because that is what makes the `marks:` table
    # reviewable — an entry that silently drew nothing is otherwise invisible.
    drawn_by_id: dict[str, int] = field(default_factory=dict)
    drawn_m_by_id: dict[str, float] = field(default_factory=dict)
    # Metres of published line refused **by the whitelist**, keyed by the code
    # that published it. The honest form of reading three codes of a 61.9 km
    # layer is a figure for the other 59 km.
    #
    # ⚠️ **Whitelist refusals only.** An on-structure refusal of an admitted code
    # is counted in `on_structure_m` instead, because pooling them would put
    # `RM1012` in a table whose every other row reads "this code is not a road
    # marking" — and `RM1012` is one.
    refused_m_by_code: dict[str, float] = field(default_factory=dict)
    on_structure_m: float = 0.0
    # 🔴 **The BUNDLE's word on structure, beside the SOURCE's.** `on_structure`
    # is what the publisher's `level` column says of a whole feature; this is a
    # station quad — or a piece of one, cut at the host strip's end line —
    # every vertex of which is over nothing drawn at level 0 and under
    # something drawn at a level above. A 7.1 m `RM1001` hosted on level-0
    # `e168` runs 3.5 m past the touchdown onto the WAN CHAI INTERCHANGE deck,
    # where level-0 sampling is over void and snaps to the ramp's end 52-131 mm
    # under the deck (`Q92`'s third class). Refused and counted, never placed
    # on the deck: this stage draws level 0 (`Q15`). Two coverage facts the
    # reader already answers, no radius and no knob. ⚠️ **A void station with
    # nothing drawn over it is KEPT** — that is the on-kerb population `Q54`
    # protects, and the mutation a test of this must fail on. Stationed, not
    # per feature: `drawn`, `drawn_by_id` and the partitions do not move.
    stations_on_drawn_structure: int = 0
    on_drawn_structure_m: float = 0.0
    # What `on_structure` refuses and the decks then draw (`P3-37`) — its own
    # partitions, so nothing above moves. See `DeckReport`.
    deck: DeckReport = field(default_factory=DeckReport)
    # `roadmark_bores.BoreLineReport` where the region has a bore open at both ends.
    bore: Any = None

    # 🔴 **The INFERRED join between two opposed carriageways (`Q125`), and it
    # is its own partition because it is not a published marking.** Nothing
    # here enters `drawn`, `drawn_by_id` or the two partitions above: those are
    # over what TD surveyed, and folding an invented line into them would put
    # the project's own placement inside the number that says what the
    # publisher drew.
    #
    #     join_m == join_covered_m + join_drawn_m + join_refused_m
    #
    # ⚠️ **`join_covered_m` is the counter that can fail**, and it is what makes
    # this different from `Q117`: the metres where TD's own `RM1001` runs beside
    # the join and the inferred line yields to it. It is reachable at zero (a
    # region with no surveyed line) and it is 3,416 m of survey against 95 pairs
    # here, so mutation-check it rather than reading its value — with the cut
    # disabled the two lines are drawn on top of each other and the frame is
    # how you see it.
    join_pairs: int = 0
    join_m: float = 0.0
    join_covered_m: float = 0.0
    join_drawn_m: float = 0.0
    # Uncovered join shorter than the mark's own line width, which is
    # `read_markings`' bar for a clipped run said in the same terms. A run this
    # short is a slot between two surveyed lines, not a line.
    join_refused_m: float = 0.0
    joins_drawn: int = 0
    # 🔴 **Where the inferred line stands in for a survey line this stage
    # REFUSED**, in metres — a surveyed `RM1001` whose host was off its own
    # carriageway or off axis, with the join then drawn over that same stretch
    # because nothing was painted there. ⚠️ **A finding to go and look at, never
    # a bar to retune**: it is the one place the invention hides a refusal
    # instead of a silence, and a rise in it means the survey is being refused
    # more often rather than the join being drawn better.
    join_over_refused_survey_m: float = 0.0

    # 🔴 **The counter that can see the join regress**, and the reason it is not
    # `axis_residual_deg`. The residual grades a rule that optimises the very
    # thing it reports — `Q58`'s `drawn_gauge_m` trap — so what is published
    # beside it is how often the transverse pick and the naive nearest edge
    # disagree about the host. Measured at 53 of 120 and 36 of 83 when this
    # shipped; a fall towards zero means the pick has stopped picking.
    host_disagreement: int = 0

    # `|90 - angle between the marking and its chosen host|`, recorded over
    # every candidate that found an edge in range — **including the ones the
    # bearing guard then refuses**, so `n` exceeding `drawn` is how a reader
    # tells the distribution can see past its own filter (`Q58`). Move the
    # append below the guard and every percentile is confined to
    # `bearing_tolerance_deg` by construction, which is the defect review caught
    # in `arrows.py` and in `railings.py` before it.
    axis_residual_deg: list[float] = field(default_factory=list)
    # How far the chosen host sits from the marking's midpoint, over drawn
    # markings. Much larger than `arrows.offset_m` by design: a bar across a
    # four-lane mouth starts on the far kerb.
    host_distance_m: list[float] = field(default_factory=list)

    # ⚠️ **The underfill, published rather than corrected.** The host's drawn
    # width less the marking's published length: positive where the bar stops
    # short of the drawn kerb, which is most of the estate because the ribbon is
    # widened 1.6x (`Q19`) and the bar was surveyed on the real carriageway.
    # Negative where the bar spans more lanes than the host's own width claims.
    # Stretching it to the ribbon would be inventing an extent (`Q54`), which is
    # the call `P3-18` already made for box junctions.
    underfill_m: list[float] = field(default_factory=list)
    mark_length_m: list[float] = field(default_factory=list)
    # Per drawn marking, max minus min of its vertices' snapped road heights.
    # What the per-vertex join actually moved.
    height_spread_m: list[float] = field(default_factory=list)

    # 🔴 **The tripwire on the cap join (`Q92`)**, and it matters more here than
    # on any other layer: a stop line sits *at* a junction mouth, so most of this
    # paint stands on cap tarmac and the height model it replaced was furthest
    # wrong exactly there. `vertices_over_cap` reads **0** if `roadsurface.json`
    # stops publishing `caps`, or publishes them at a level this stage does not
    # read — the one way the fix reverts with every partition still closing.
    vertices_drawn: int = 0
    vertices_over_cap: int = 0
    # 🔴 **The tripwire on the RAIL join (`P3-32`'s residue)**: a vertex over
    # nothing drawn — no cap, no carriageway strip — takes the nearest drawn
    # edge's height, `void_reach_m` away. It reads **every vertex** if
    # `roadsurface.json` stops publishing `ribbons`, which is the one way that
    # half of `DrawnSurface` reverts with every partition still closing; and it
    # is reachable, not a tautology — a bar drawn past the kerb lands here.
    vertices_over_void: int = 0
    void_reach_m: list[float] = field(default_factory=list)
    # 🔴 **The tripwire on the crease cut (`Q92`'s chord residue)** —
    # `BoxJunctionReport`'s three, for its reason: every quad is cut along the
    # creases of the drawn surface before it is placed, and both counts fall
    # to `polygons_placed` and zero the moment the cut stops firing. Reachable:
    # a quad inside one strip triangle cuts nothing.
    polygons_placed: int = 0
    polygons_split: int = 0
    pieces_placed: int = 0

    # Triangles dropped for being thinner than the engine's import lattice, and
    # the lattice pitch they were judged against — `boxjunctions._import_quantum_m`
    # for the measured mechanism. ⚠️ **This asset is more exposed to it than any
    # other**: a give-way dash is 600 mm by 200 mm, and 200 mm is twelve lattice
    # cells at Wan Chai's pitch, so the margin is real but it is not large.
    slivers_dropped: int = 0
    import_quantum_m: float = 0.0

    # Triangles wound so they face the ground. ⚠️ Must be 0 — `cull_back` drew
    # none of the first tramway, 5,111 triangles of 5,112.
    inverted: int = 0
    inverted_area_m2: float = 0.0
    triangles: int = 0
    vertices: int = 0
    # The meshes `roadmarks.glb` carries, one a plan cell of `cell_m` (`P3-40`),
    # and the largest of them — what a camera looking at one cell draws.
    cells: int = 0
    cell_triangles_max: int = 0
    bytes: int = 0
    aabb: list[list[float]] = field(default_factory=list)

    # One distribution as the manifest publishes it: p50/p90/p99/max, the tail
    # rather than the middle, for `report.tail_of`'s stated reason — every
    # distribution here is a residual, and the tail is the finding.
    measured = staticmethod(tail_of)


@dataclass(frozen=True)
class Marking:
    """One published transverse marking, in game plan space."""

    code: str
    mark: RoadMark
    # The published polyline, `(n, 2)` as `(x, z)`.
    line: np.ndarray

    @property
    def along_m(self) -> np.ndarray:
        """Cumulative distance to each of its vertices, starting at zero."""
        return plan_lengths_2d(self.line)

    @property
    def length_m(self) -> float:
        return float(self.along_m[-1])

    @property
    def midpoint(self) -> np.ndarray:
        """The point half its own length along, not the mean of its vertices.

        The two agree on a straight two-point line, which is 192 of the region's
        211 parts, and the mean drifts towards a dense end on the other 19.
        """
        along = self.along_m
        return _point_at(self.line, along, 0.5 * float(along[-1]))

    @property
    def turn_deg(self) -> float | None:
        """How far a 3-vertex part turns at its middle vertex; None for any other.

        What tells a chevron from its outline (`RoadMark.chevron_width_m`): TD
        surveys a chevron as one V.
        """
        if len(self.line) != 3:
            return None
        arrive, leave = self.line[1] - self.line[0], self.line[2] - self.line[1]
        cosine = float(arrive @ leave) / float(np.linalg.norm(arrive) * np.linalg.norm(leave))
        return math.degrees(math.acos(min(max(cosine, -1.0), 1.0)))

    @property
    def is_chevron(self) -> bool:
        turn, bar = self.turn_deg, self.mark.chevron_turn_deg
        return turn is not None and bar is not None and turn > bar

    @property
    def axis_deg(self) -> float:
        """Game heading of the marking's own chord, in [0, 180)."""
        span = self.line[-1] - self.line[0]
        return math.degrees(math.atan2(span[0], -span[1])) % 180.0


def read_markings(
    city: Config,
    spec: RoadMarks,
    region_id: str,
    transform: GameTransform,
    region_high: tuple[float, float],
    report: RoadMarkReport,
    *,
    sources_root: Path | None,
    deck: list[Marking] | None = None,
) -> list[Marking]:
    """Every published stop and give-way line in the region, in game plan space.

    ⚠️ **What is returned is the level-0 survey and only that.** A feature on a
    structure is refused here as it always was; where its `level` is one of
    `deck_codes` and the caller hands a `deck` list, its runs are ALSO appended
    there, counted in `report.deck` and nowhere else (`P3-37`).

    Everything refused here is refused on what the *publisher* says — a code
    outside the `marks:` table, a feature on a structure, an empty line — and
    each refusal is counted rather than logged (`Q58`). The refused metres are
    keyed by code because the layer carries 61.9 km over dozens of codes and the
    honest form of reading three of them is a published figure for the rest.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)

    markings: list[Marking] = []
    # `layer` first, so the parts of a region with no `more_layers` are read in
    # the order they always were and its mesh is byte-identical (`Q132`).
    for (path, member), source_layer in product(reads, spec.layers):
        layer = gdb.read_layer(
            path,
            source_layer.layer,
            columns=source_layer.columns,
            bbox=city.projected_bounds(region_id).bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        types = layer.column(source_layer.field("mark_type"))
        levels = layer.column(source_layer.field("level"))
        owners, parts = gdb.polylines(layer)
        report.features += len(layer.fids)

        for owner, points in zip(owners, parts, strict=True):
            report.parts += 1
            code = str(types[owner])
            source = np.asarray(points, dtype=np.float64)
            mark = spec.mark_of(code)
            if mark is None:
                report.not_a_road_mark += 1
                report.refused_m_by_code[code] = report.refused_m_by_code.get(code, 0.0) + _length(
                    source
                )
                continue
            if str(levels[owner]).strip().lower() not in AT_GRADE:
                # On a structure, so not the street's: the nearest level-0 edge
                # to a bar on a deck is the street underneath it. ⚠️ This read
                # "`Q13` keeps the elevated network closed" until `Q111` opened
                # level 1; the decks' own paint is `draw_decks`' (`P3-37`).
                report.on_structure += 1
                report.on_structure_m += _length(source)
                if deck is not None and str(levels[owner]).strip().upper() in spec.deck_codes:
                    deck.extend(_deck_runs(code, mark, source, transform, region_high, report.deck))
                continue
            if len(source) < 2 or not np.isfinite(source[:, :2]).all():
                report.empty_geometry += 1
                continue
            game_x, _, game_z = transform.to_game(source[:, 0], source[:, 1])
            line = np.column_stack([game_x, game_z])
            # A repeated vertex leaves a zero-length step, which has no
            # direction to take a perpendicular from.
            line = line[np.concatenate([[True], np.linalg.norm(np.diff(line, axis=0), axis=1) > 0])]
            if len(line) < 2:
                report.empty_geometry += 1
                continue
            # 🔴 **Clipped to the region, on `roads.py`'s own rule and against
            # the same geometry it names.** That docstring's example is the
            # Central-Wan Chai Bypass, which enters the spatial filter because
            # its bounding box grazes the region and then runs out into the
            # harbour — and `RM1001` is painted *on* that corridor, so this layer
            # inherits the defect the moment it stops being short bars at
            # junctions. Measured before the clip: **6 of 143** at-grade parts
            # carried vertices outside, the worst a 450 m line with **44 of 55**
            # of them out, which is paint over void — no road, no ground and no
            # tile is built there. A stop line never reached this because it is
            # 10 m long.
            #
            # ⚠️ **Cutting is safe here for `clip`'s own reason** — a polyline cut
            # in two is two polylines, and unlike a mesh there is no open shell
            # to seam. Each run keeps the code and the mark, so a marking cut by
            # the boundary counts as two candidates; the partition is over parts
            # and this is where a part becomes its drawable runs.
            runs = clip(line, region_high, min_length_m=mark.line_width_m)
            if not runs:
                # 🔴 **Counted, or the parts partition leaks silently.** `clip`
                # returns nothing two ways — a part wholly outside the region,
                # and one that only grazes it and leaves a run shorter than the
                # marking's own width — and `parts` was incremented above. It is
                # **0 in this region**, which is why the identity closed anyway;
                # it is reachable the moment a part's bounding box grazes the
                # filter without its geometry entering. Its own counter rather
                # than `empty_geometry`, which means a NULL or single-vertex
                # geometry: this marking is real and is somewhere else.
                report.outside_region += 1
                continue
            for run in runs:
                report.candidates += 1
                markings.append(Marking(code=code, mark=mark, line=run))
    return markings


def _deck_runs(
    code: str,
    mark: RoadMark,
    source: np.ndarray,
    transform: GameTransform,
    region_high: tuple[float, float],
    report: DeckReport,
) -> list[Marking]:
    """One deck part's drawable runs — `read_markings`' own steps below the
    level guard, step for step, against `DeckReport`'s counters. Restated
    rather than shared so the level-0 path is not touched by the task whose
    proof is that the level-0 numbers do not move."""
    report.parts += 1
    if len(source) < 2 or not np.isfinite(source[:, :2]).all():
        report.empty_geometry += 1
        return []
    game_x, _, game_z = transform.to_game(source[:, 0], source[:, 1])
    line = np.column_stack([game_x, game_z])
    line = line[np.concatenate([[True], np.linalg.norm(np.diff(line, axis=0), axis=1) > 0])]
    if len(line) < 2:
        report.empty_geometry += 1
        return []
    runs = clip(line, region_high, min_length_m=mark.line_width_m)
    if not runs:
        report.outside_region += 1
        return []
    report.candidates += len(runs)
    return [Marking(code=code, mark=mark, line=run) for run in runs]


def _length(source: np.ndarray) -> float:
    """A source part's published length, or zero where it has none to measure."""
    if len(source) < 2 or not np.isfinite(source[:, :2]).all():
        return 0.0
    return float(plan_lengths_2d(source[:, :2])[-1])


# --------------------------------------------------------------------------
# The join
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Host:
    """The level-0 edge a marking was matched to, and how well."""

    # Index into the flattened segment arrays.
    segment: int
    # The graph edge that segment belongs to.
    edge_id: int
    # Degrees of error away from the axis this marking is meant to lie on:
    # `|90 - crossing|` transverse, the crossing angle itself longitudinal.
    residual_deg: float
    distance_m: float
    # The host's **drawn** carriageway width, for the underfill — read from
    # `roadsurface.json` and never from the graph. See `Network.width_m`.
    width_m: float
    # Whether the plain nearest segment would have chosen a different edge.
    disagrees: bool
    # Plan distance from the marking's midpoint to every segment, computed on
    # the way to choosing the host and handed back rather than thrown away:
    # `_place_row` narrows the height join with it, which is the difference
    # between one full scan of the network per marking and one per vertex.
    distance_m_all: np.ndarray


@dataclass(frozen=True)
class Network:
    """The level-0 network's per-segment heading and drawn width.

    ⚠️ **A view over `Segments`, not a second flattening of the graph.** The
    first draft walked `edges` itself and rebuilt `start`/`delta`, which made
    two arrays of the same 2,959 segments in the same order — and, worse, two
    slightly different ones: `Segments.of` skips an edge whose polyline has
    fewer than two points and this did not. Derived here so the two cannot
    disagree about what a segment is.

    What it adds is the two things `Segments` has no reason to carry: the
    heading this join matches on, and the drawn width the underfill is measured
    against.
    """

    segments: Segments
    heading_deg: np.ndarray
    edge_id: np.ndarray
    width_m: np.ndarray
    # Whether the segment has a direction at all. False for a zero-length one,
    # whose heading above is `arctan2(0, -0)` and means nothing.
    drawn: np.ndarray

    @staticmethod
    def of(segments: Segments, drawn_width_m: dict[int, float]) -> Network:
        """Per-segment heading and drawn width over an existing `Segments`.

        ⚠️ **`drawn_width_m` comes from `roadsurface.json`, not from
        `roadgraph.json`.** The graph publishes the *authored* width,
        `lanes x lane_width_m`, while the ribbon is drawn at
        `max(width_m, floor_for(...))` — `surface.py`'s own manifest docstring says
        a consumer must read the surface table rather than assume, and that
        off-grade edges are the case where the two coincide. Reading the graph
        here made `underfill_m` p50 **0.22 m** where the drawn ribbon it claimed
        to measure reads **4.04 m**, an 18x error in a published number, and it
        is what `railings.py` already reads this same file to avoid.
        """
        delta = segments.delta[:, [0, 2]]
        edge_id = segments.edge
        return Network(
            segments=segments,
            heading_deg=np.degrees(np.arctan2(delta[:, 0], -delta[:, 1])) % 180.0,
            drawn=(delta**2).sum(axis=1) > 0.0,
            edge_id=edge_id,
            # An edge the surface stage drew no ribbon for has no drawn width to
            # measure against; NaN rather than the authored width, so it drops
            # out of the percentiles instead of quietly contributing the wrong
            # quantity.
            width_m=np.array([drawn_width_m.get(int(one), math.nan) for one in edge_id]),
        )

    def distances(self, point: np.ndarray) -> np.ndarray:
        """Plan distance from `point` to every segment.

        `Segments.nearest`'s projection with the winner-take-all dropped — the
        gap the height join used to record: a caller that needs every distance
        cannot use a helper that returns only the winner.
        """
        return plan_projections(
            point, self.segments.start[:, [0, 2]], self.segments.delta[:, [0, 2]]
        )[1]


def transverse_host(network: Network, marking: Marking, spec: RoadMarks) -> Host | None:
    """The level-0 edge this marking belongs to, or None if none is in range.

    🔴 **Chosen by transversality, not by proximity, and this is the one place
    this stage departs from `arrows.py` and `boxjunctions.py`.** Both of those
    take the nearest level-0 edge and both are right to — an arrow sits mid-lane
    and a box sits mid-junction, so the nearest centreline is the one they
    belong to. A stop line sits at a junction **mouth**: it is drawn across the
    minor road while lying a metre off the *major* road's kerb, so proximity
    hands it the wrong host by construction. `RM1013`'s midpoint is p50 1.10 m
    from the nearest centreline and p90 3.30.

    Measured over the region before this shipped, as `|90 - angle to host|`:

        join                RM1011                       RM1013
        nearest edge        p50 10.8, over 30 deg 47/120  p50 16.5, 28/83
        transverse pick     p50  1.8, over 30 deg  5/120  p50  4.0,  8/83

    and the two disagree about the host on **53 of 120** and **36 of 83**.

    ⚠️ **A wrong host does not move the paint**, because the extent is
    published. It moves the height, the refusal and every counter — and two arms
    of one junction disagree about the deck by up to a measured 0.43 m where
    they meet (`Q92`), so it is a bar sunk into or
    floating over the asphalt at the one place the player is looking.

    The score is angular error plus `proximity_weight_deg_per_m` per metre, so
    distance breaks ties between candidates that are equally square and never
    decides between candidates that are not. Returning None means no segment was
    within `host_radius_m` at all; a host whose residual then exceeds
    `bearing_tolerance_deg` is returned and refused by the caller, so the
    residual can be recorded before the guard.
    """
    midpoint = marking.midpoint
    distance = network.distances(midpoint)
    # ⚠️ **A zero-length segment is excluded, not scored.** `arctan2(0, -0)` is
    # pi, so a repeated vertex would enter the transversality score carrying an
    # invented heading of 0 deg — and a repeated vertex is *legal* in the
    # published graph, which `surface.dedupe` and `clearance.py` both record.
    # `read_markings` drops them on the marking side for the same reason. The
    # region's 2,959 level-0 segments contain none today, so this is latent.
    in_range = np.flatnonzero((distance <= spec.host_radius_m) & network.drawn)
    if not len(in_range):
        return None

    gap = np.abs(marking.axis_deg - network.heading_deg[in_range]) % 180.0
    # The angle between the marking and the candidate, folded to 0-90.
    crossing = np.minimum(gap, 180.0 - gap)
    # 🔴 **The two axes score OPPOSITE quantities off the same angle**, and that
    # is the whole of what lets one stage draw both. A stop line wants the edge
    # it is square across, so its residual is the distance from 90. A double
    # white line runs *along* the carriageway, so its residual is the angle
    # itself. ⚠️ **The bar is shared and means the same thing in both** — degrees
    # of error away from the axis this marking is supposed to lie on — so
    # `bearing_tolerance_deg` needs no second value, and `axis_residual_deg`
    # stays one distribution over the two.
    residual = np.abs(90.0 - crossing) if marking.mark.transverse else crossing
    if marking.mark.oblique:
        # 🔴 **No axis, so no residual** (`P3-35g3`): a hatch stripe lies at
        # whatever angle the island's taper gave it, and scoring that angle would
        # hand it to whichever road happened to run across it. Zero for every
        # candidate leaves the score to proximity and the pick to the `on`
        # preference below — and ⚠️ `build_region` keeps these zeros OUT of
        # `axis_residual_deg`, which grades a rule this marking does not take.
        residual = np.zeros_like(crossing)
    score = residual + spec.proximity_weight_deg_per_m * distance[in_range]
    if not marking.mark.transverse:
        # 🔴 **A line painted ALONG a road is hosted by a road it lies ON, where
        # there is one** (`Q132`). Scored on angle alone, a line on one
        # carriageway of a multi-carriageway road picks whichever centreline in
        # 20 m is a fraction of a degree more parallel and is then refused by
        # `_on_its_own_carriageway` for standing beside it — 44 of 143 `RM1001`
        # and 55 of 201 `RM1101` went that way. Both bars already exist: the
        # candidate's own drawn half-width, and `bearing_tolerance_deg`. Where no
        # candidate passes both, the old pick stands and is refused as before.
        on = (distance[in_range] <= 0.5 * network.width_m[in_range]) & (
            residual <= spec.bearing_tolerance_deg
        )
        if on.any():
            score = np.where(on, score, np.inf)
    winner = int(np.argmin(score))
    chosen = int(in_range[winner])
    nearest = int(np.argmin(distance))
    return Host(
        segment=chosen,
        edge_id=int(network.edge_id[chosen]),
        residual_deg=float(residual[winner]),
        distance_m=float(distance[chosen]),
        width_m=float(network.width_m[chosen]),
        disagrees=bool(network.edge_id[chosen] != network.edge_id[nearest]),
        distance_m_all=distance,
    )


# --------------------------------------------------------------------------
# Plan geometry
# --------------------------------------------------------------------------
#
# Everything below works in the game's `(x, z)` plan. ⚠️ **Winding: a triangle
# wound counter-clockwise in `(x, z)` faces the ground.** The frame the maths is
# done in is `(x, -z)` wherever orientation matters, so that the classic
# positive-area convention comes out facing `+Y` — and `downward_facing` plus
# `RoadMarkReport.inverted` are what actually hold that end, as they do for
# arrows and boxes.


def _point_at(line: np.ndarray, along: np.ndarray, distance: float) -> np.ndarray:
    """The point `distance` metres along the polyline."""
    index = int(np.clip(np.searchsorted(along, distance, side="right") - 1, 0, len(line) - 2))
    span = along[index + 1] - along[index]
    fraction = 0.0 if span <= 0.0 else (distance - along[index]) / span
    return line[index] + fraction * (line[index + 1] - line[index])


def band_quads(marking: Marking, spec: RoadMarks) -> list[np.ndarray]:
    """The marking as flat quads facing `+Y`, one per band, mark and station.

    Walked by arclength so a polyline with a bend is handled the same way as the
    straight two-point line 192 of the region's 211 parts actually are. Every
    cut point is a station, a module boundary **or a vertex of the source line**
    — the last of those is what keeps each quad inside one segment, so its two
    ends share one perpendicular and the quad is a true rectangle. The cost is a
    hairline notch on the outside of a bend, at 200 mm wide and on the 19 parts
    in region that bend at all.

    ⚠️ **The dash phase is anchored at the start of the line, not centred on
    it.** The publisher draws the line and not the dashes; where a real gap
    falls inside a 600/300 module is not published anywhere, so anchoring is a
    choice, and anchoring at an end the source *does* publish is the one that
    does not also invent a symmetry.
    """
    mark = marking.mark
    along = marking.along_m
    total = float(along[-1])
    # ⚠️ **The DRAWN width, which is not the published one for a longitudinal
    # marking** — see `RoadMarks.longitudinal_legibility_scale`. The offsets take
    # the same scale, so the pair keeps the sheet's shape at the drawn size.
    scale = spec.longitudinal_legibility_scale
    half = 0.5 * mark.drawn_line_width_m(scale)
    offsets = mark.drawn_band_offsets_m(scale)
    if marking.is_chevron:
        # The sheet's `CHEVRON WIDTH`, which no legibility scale touches: it is a
        # broad stroke already, and `_require`d beside the turn that selects it.
        half = 0.5 * float(mark.chevron_width_m)

    # 🔴 **One pass per module, and a marking whose lines share one is a single
    # pass in the order it always was** — so `RM1001` and the transverse bars are
    # byte-identical. `RM1002`/`RM1003` break ONE line of the pair (`Q132`): the
    # continuous line is a pass over the whole length and the broken one a pass
    # over the module's runs.
    broken = mark.broken_bands()
    unbroken_offsets = [o for o, b in zip(offsets, broken, strict=True) if not b]
    broken_offsets = [o for o, b in zip(offsets, broken, strict=True) if b]
    passes = [(unbroken_offsets, [(0.0, total)])]
    if broken_offsets:
        passes.append((broken_offsets, _runs(mark, total)))

    quads: list[np.ndarray] = []
    for bands, runs in passes:
        if not bands:
            continue
        for start, stop in runs:
            cuts = _cuts(start, stop, along, spec.station_m)
            for head, tail in pairwise(cuts):
                middle = np.searchsorted(along, 0.5 * (head + tail), side="right") - 1
                index = int(np.clip(middle, 0, len(marking.line) - 2))
                step = marking.line[index + 1] - marking.line[index]
                direction = step / np.linalg.norm(step)
                # 🔴 **RIGHT of the digitised direction in the `(x, z)` plan** —
                # east is `+x` and north is `-z`, so heading east this points
                # south. It read "left of travel" while every marking was
                # symmetric and the sign could not matter; `RM1002`/`RM1003` are
                # not, and `RoadMark.broken_bands` is written against this frame.
                across = np.array([-direction[1], direction[0]])
                first = _point_at(marking.line, along, head)
                last = _point_at(marking.line, along, tail)
                for offset in bands:
                    quads.append(_band_quad(first, last, across, offset, half))
    if marking.is_chevron:
        quads.append(_apex(marking.line, half))
    return quads


def _apex(line: np.ndarray, half: float) -> np.ndarray:
    """The outside of a chevron's point, which its two leg quads leave open.

    Each leg is a rectangle square to itself, so at the V they overlap on the
    inside and gape on the outside — a hairline at 150 mm and a 0.45 m bite out
    of the tip at 900. A bevel between the two outer corners, not a mitre: 40 of
    Wan Chai's chevrons turn past 120 deg, where a mitred point runs to four
    times the half-width and further.
    """
    arrive, leave = line[1] - line[0], line[2] - line[1]
    turn = float(arrive[0] * leave[1] - arrive[1] * leave[0])
    # The outer side is away from the turn.
    side = -1.0 if turn > 0.0 else 1.0
    corners = [
        side * half * np.array([-step[1], step[0]]) / np.linalg.norm(step)
        for step in (arrive, leave)
    ]
    return wound_up(np.array([line[1], line[1] + corners[0], line[1] + corners[1]]))


def _band_quad(
    first: np.ndarray, last: np.ndarray, across: np.ndarray, offset: float, half: float
) -> np.ndarray:
    """One band's quad between two stations, wound to face `+Y`.

    `across` is the marking's own perpendicular, `offset` the band's centre
    across it and `half` half the drawn line width. Which side `across` points
    does not matter and could not: the bands are symmetric about the published
    line and each is symmetric about its own centre, so a flipped normal draws
    the same marking.
    """
    centre = offset * across
    return wound_up(
        np.array(
            [
                first + centre - half * across,
                first + centre + half * across,
                last + centre + half * across,
                last + centre - half * across,
            ]
        )
    )


def _runs(mark: RoadMark, total: float) -> list[tuple[float, float]]:
    """The painted intervals along a marking of length `total`.

    One interval for a continuous line; one per module for a dashed one, the
    last of them clipped where the line ends rather than overrun.
    """
    if mark.continuous:
        return [(0.0, total)]
    period = mark.mark_m + mark.gap_m  # type: ignore[operator]  # `continuous` covers None
    runs: list[tuple[float, float]] = []
    # ⚠️ `index * period`, never `start += period`. See `_MIN_MARK_M`.
    for index in range(math.ceil(total / period)):
        start = index * period
        stop = min(start + mark.mark_m, total)  # type: ignore[operator]
        if stop - start > _MIN_MARK_M:
            runs.append((start, stop))
    return runs


def _cuts(start: float, stop: float, along: np.ndarray, station_m: float) -> np.ndarray:
    """`[start, stop]` split at every station boundary and every source vertex.

    ⚠️ **Cuts closer together than `_MIN_MARK_M` are merged**, for that
    constant's own reason and against the same failure. `first` is meant to put
    the first station strictly inside the run, but where `start` sits a few ULPs
    below a station multiple it lands essentially *on* it — measured at
    **7.1e-15 m** on a real `RM1013` run — and the hairline quad that follows
    pollutes `slivers_dropped`, a published counter this stage asks readers to
    trust. Latent rather than live today: the marking it fires on is one the
    bearing guard already refuses.
    """
    first = math.floor(start / station_m) + 1
    last = math.ceil(stop / station_m) - 1
    stations = np.arange(first, last + 1, dtype=np.float64) * station_m
    vertices = along[(along > start) & (along < stop)]
    ordered = np.unique(np.concatenate([[start], stations, vertices, [stop]]))
    keep = np.concatenate([[True], np.diff(ordered) > _MIN_MARK_M])
    # The run's own end is never dropped: merging towards it would shorten the
    # painted mark, where merging away from it only removes a hairline.
    keep[-1] = True
    return ordered[keep]


# The accumulator is `meshbuild.FlatBuilder` — `arrows.py`'s channel decision
# (position and normal only; the colour is authored in
# `game/tuning/roadmarks.tres`, `Q53`). This asset is the one most exposed to
# the sliver bar: a give-way dash is 600 mm by 200 mm, so its fan's long
# diagonal is the needle the import lattice can flip.


def _import_quantum_m(markings: list[Marking]) -> float:
    """The plan pitch Godot's importer will quantise this mesh to.

    `boxjunctions._import_quantum_m`, over the **candidates'** extent rather
    than the drawn mesh's — the pitch is a property of the region's size, not a
    number anyone should tune, and taking it before the join is what lets the
    lattice guard run before anything is built. Conservative in the safe
    direction: the shipped mesh's own AABB gives 0.024985 against the published
    0.025187, so the bar is if anything slightly strict.
    """
    if not markings:
        return 0.0
    return import_quantum_m(np.vstack([marking.line for marking in markings]))


def _drawn_widths(surface: dict) -> dict[int, float]:
    """Each level-0 edge's **drawn** carriageway width, from `roadsurface.json`.

    ⚠️ **Not `roadgraph.json`'s `width_m`, and the difference is 18x on the one
    number that reads it.** The graph publishes the *authored* width,
    the graph's own `width_m`; the ribbon is drawn at `max(width_m, floor_for(...))`,
    and `surface.py`'s manifest docstring is explicit that a consumer must read
    the surface table rather than assume — off-grade edges being the case where
    the two coincide. `underfill_m` measures a drawn bar against a drawn kerb,
    so the drawn width is the only one that answers it: against the authored
    width it read p50 0.22 m, against the ribbon 4.04 m.

    Averaged over the edge's own stations because `half_width_m` is per station
    since `Q23` — a level-0 edge climbing onto a ramp is widened along part of
    its length — and a marking is matched to a segment rather than to a station.
    The whole quantity is a report-only cost figure, so the mean is honest where
    carrying the profile would imply a precision the match does not have.

    `railings.py` already reads this file for this same half-width. The document
    itself is read once by the caller and handed here, because `Q92` gave this
    stage a second thing to take from it — the junction caps `DrawnSurface`
    reads — and two reads of one manifest is two chances to read two versions.
    """

    # 🔴 **The CORRIDOR where the surface publishes one** (`Q129`, `P3-33c`). At
    # level 0 `half_width_m` is the host's TERRITORY — its share of a carriageway
    # it may share with another centreline — and both readers of this number mean
    # the carriageway: a stop line is painted kerb to kerb, and a double white
    # line between two opposed flows lies exactly ON the boundary of their two
    # territories, where a bar of one share refuses it at the margin. Measured:
    # 91 double white lines drawn fell to 66 on the share and the refusals rose
    # 52 -> 77. `clearance` walks the same table for the same reason.
    def half_widths(entry: dict) -> list[float]:
        return entry.get("corridor_half_width_m", entry["half_width_m"])

    return {
        int(entry["edge"]): 2.0 * float(np.mean(np.asarray(half_widths(entry), dtype=np.float64)))
        for entry in surface["carriageway"]
        if len(entry["half_width_m"])
    }


def _check_marks_clear_the_lattice(spec: RoadMarks, thinness_bar_m: float) -> None:
    """Refuse a region whose smallest configured mark is a sliver by construction.

    🔴 **The silent failure this exists for.** `_import_quantum_m` derives the
    lattice pitch from the *region's own extent*, so the sliver bar grows with
    the region while a give-way dash stays 600 x 200 mm. Past an extent of about
    6.2 km every `RM1013` dash is dropped as thin — the give-way lines vanish
    from the mesh, `drawn_by_id` still reports 75 of them, and the only trace is
    `slivers_dropped` jumping. With `P3-20`'s GIVE WAY plates already on the
    street that renders as 74 signs over bare asphalt.

    Wan Chai's extent is 1,637 m against the 6,217 m where this trips, a 3.8x
    margin — so this never fires today and is written for the second city, which
    is the whole reason the ETL is city-agnostic. Raised rather than counted:
    a region that cannot draw its own smallest marking is a build to stop, not
    a number to publish.
    """
    for mark in spec.marks:
        length = mark.line_width_m if mark.continuous else min(mark.mark_m, mark.line_width_m)  # type: ignore[type-var]
        span = mark.line_width_m if mark.continuous else mark.mark_m
        # The bar `FlatBuilder.build` applies: twice-area against the longest plan
        # edge, which for a rectangle is twice its width.
        twice_area = span * mark.line_width_m  # type: ignore[operator]
        longest = math.hypot(span, mark.line_width_m)  # type: ignore[arg-type]
        if twice_area < thinness_bar_m * longest:
            raise ValueError(
                f"road_marks:{mark.id} draws a {length} m x {mark.line_width_m} m mark, which is "
                f"thinner than the import lattice bar {thinness_bar_m:.4f} m for a region this "
                f"size. Every one would be dropped as a sliver and the manifest would still "
                f"report them drawn"
            )


def _on_its_own_carriageway(marking: Marking, host: Host) -> bool:
    """Whether this marking lies on the ribbon of the edge it matched.

    🔴 **A longitudinal marking must be ON its host, and the bar is that host's
    own drawn half-width rather than a number anyone chose.** `DrawnSurface`
    reads the highest drawn surface covering a plan point, which is the right
    rule for a bar at a junction mouth and no rule at all where a level-0 ramp
    climbs beside a street. ⚠️ **Two separate facts, and they are not the same
    edges**: level-0 heights climb by up to **7.87 m** along a single edge here
    (`e465` CROSS HARBOUR TUNNEL, which is *not* on structure), and **16** other
    level-0 edges do stand on structure. Either way two level-0 ribbons stack in
    plan, and nothing published says which one the paint sits on.
    Measured: refusing these took the buried share
    `tools/paint_clearance.py` gates from **1.50% to 0.21%** and the worst height
    spread across one marking from **4.51 m to 1.18 m**.

    ⚠️ **Transverse markings are exempt, and that is not an oversight.** A stop
    line at a four-lane mouth is *supposed* to sit a long way from the centreline
    it is square across — `host_distance_m` reads p90 16.1 m on this layer — so
    the same bar would refuse the markings `P3-23` exists to draw.

    ⚠️ **This is a refusal and never a correction** (`Q54`): the paint is not
    moved onto a road, it is left undrawn and counted, because nothing published
    says which of the two stacked ribbons it belongs to.

    ⚠️ **`host.width_m` is `_drawn_widths`' edge MEAN, and that function calls
    itself a report-only figure — this gates on it, so the gap is stated rather
    than assumed.** Two things could make it wrong and both are measured on this
    region: the ribbon is `[offset - half, offset + half]` per station and not
    `±half` about the centreline (`Q106`) — 🔴 **and "`offset_m` is exactly 0.0 on
    all 737 level-0 edges", which this paragraph said, EXPIRED at `P3-33c`**: 288
    of 734 level-0 ribbons now sit more than 1 m off their centreline, so this bar
    is asked about the centreline where the road may not be. It errs toward
    refusing, which is the safe side, and an oblique marking (`P3-35g3`) meets no
    other bar — `host_off_carriageway_m_by_id` is what it costs; and the half-width
    varies per station since
    `Q23`, but on **721 of 737** edges it does not vary at all. The **16** that do
    — up to 4.319 m — are the ramp-climbers, which is the same population this
    refusal exists to catch, so where the mean is least representative is where
    the answer is least in doubt.

    ⚠️ **A midpoint measure, like everything else `Host` carries.** A marking
    that crosses its host reads 0.0 however far its ends stray, so this catches a
    line lying *beside* the wrong road and not one lying across it — which is
    what the bearing guard is for, and why the two refusals are separate.
    """
    if marking.mark.transverse:
        return True
    return host.distance_m <= 0.5 * host.width_m


def _place(
    builder: PolygonBuilder,
    drawn: DrawnSurface,
    quad: np.ndarray,
    lift_m: float,
    report: RoadMarkReport,
    thin_m: float = 0.0,
    above: Sequence[DrawnSurface] = (),
    carried: list[UnderDeck] | None = None,
) -> list[float]:
    """One band quad onto the road under it, each vertex at its own drawn height.

    A piece refused for lying under a drawn deck is handed back in `carried`
    where the caller passes one: the deck's to place (`Q378`).

    `paintplace.place`, for this layer: the same `DrawnSurface.sample` per
    vertex (`Q92`), the same counters, and 🔴 **the same cut along the road's
    creases first** — a quad across a station line on the `e311` ramp chorded
    10-18 mm under it on the shipped bundle with every corner right, and the
    cut is what closes that by construction. Returns the road heights so the
    caller can publish their spread. Kept as a function rather than inlined in
    `build_region` so the placement half of this stage has a seam a test can
    reach, which it did not.

    🔴 **A piece over nothing at level 0 and under a deck drawn in `above` is
    refused, after the cut and before the counters** (`Q92`'s deck stub). The
    cut has already parted the quad at the host strip's end line, so the piece
    past the touchdown is exactly what stands over the void and the piece on
    the ramp is placed as it was. `above` empty — a region with no level drawn
    above the street — refuses nothing, and a void piece with no deck over it
    is placed and counted in `vertices_over_void` as before.

    ⚠️ **The inferred join is placed by exactly this function** (`Q125`), void
    rule included: the measured population of join pieces over nothing drawn is
    **zero**, so a refusal of its own would be a rule this region never
    exercises — and a published extent over void is kept here for `Q54`'s
    reason, which is a reason about who drew the extent.
    """
    sampled = drawn.sampled_pieces(quad, thin_m=thin_m)
    report.polygons_placed += 1
    report.polygons_split += int(len(sampled) > 1)
    heights: list[float] = []
    for piece, centre, drawn_here in sampled:
        # Asked of the piece's SIDE, not of the corner: a cut corner sits on
        # the strip's end line and `sample` counts it covered, so the piece
        # past the touchdown is over nothing only from its own side of the cut.
        if not any(drawn.covers(float(px), float(pz), toward=centre) for px, pz in piece) and (
            _under_a_deck(above, piece, centre)
        ):
            report.stations_on_drawn_structure += 1
            report.on_drawn_structure_m += _length_along(quad, piece)
            if carried is not None:
                carried.append((quad, piece))
            continue
        report.pieces_placed += 1
        piece_heights = [sample.height_m for sample in drawn_here]
        builder.polygon(piece, np.asarray(piece_heights) + lift_m)
        heights.extend(piece_heights)
        report.vertices_drawn += len(drawn_here)
        report.vertices_over_cap += sum(1 for sample in drawn_here if sample.cap_m is not None)
        for sample in drawn_here:
            if sample.over_void:
                report.vertices_over_void += 1
                report.void_reach_m.append(sample.reach_m)
    return heights


def _under_a_deck(above: Sequence[DrawnSurface], piece: np.ndarray, centre: np.ndarray) -> bool:
    """Whether every corner of a plan piece has something drawn over it at a
    level above the street — each corner by any of the readers, asked from
    the piece's own side as the level-0 question is."""
    return bool(above) and all(
        any(reader.covers(float(px), float(pz), toward=centre) for reader in above)
        for px, pz in piece
    )


def _length_along(quad: np.ndarray, piece: np.ndarray) -> float:
    """A piece's extent along its band quad's longer side — the marking's own
    direction for every station longer than the band is wide, whichever corner
    `wound_up` put first."""
    sides = quad[[1, 2]] - quad[[0, 1]]
    axis = sides[int(np.argmax(np.hypot(sides[:, 0], sides[:, 1])))]
    length = float(np.hypot(*axis))
    if length <= 0.0:
        return 0.0
    along = piece @ (axis / length)
    return float(along.max() - along.min())
