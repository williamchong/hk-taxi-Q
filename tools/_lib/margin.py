"""The carriageway width re-surveyed: the measurement `carriageway_margin.py` reports.

The stations, the kerb index, the openings, the width per edge and the lane
verdict. The script says what the instrument is for; this is a second
implementation of what `pipeline/carriageway.py` publishes and imports none
of it.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from pipeline import gdb
from pipeline.config import (
    BOTH,
    CARRIAGEWAY_AREA,
    FORWARD,
    CarriagewayEdge,
    Config,
    WidthBounds,
)
from pipeline.crs import GameTransform
from pipeline.export import read_manifest
from pipeline.fetch import source_reads
from pipeline.polyline import plan_lengths
from pipeline.roads import ROADGRAPH_NAME, read_graph

from _lib.ribbon import half_width_at, half_widths, left_of, walk_width
from _lib.streets import road_names

# Cell size of the segment index, in game metres. Only a lookup accelerator —
# it changes runtime and nothing reported, unlike the resolution constants in
# `clearance.py` that `Q51` found were deciding a published count.
_INDEX_CELL_M = 20.0

# Did the two-sided ray reach past the carriageway its centreline is drawn in?
# `UNRESOLVED` is a real answer and not a missing one — see `EdgeWidth.crossing`.
UNCROSSED = "uncrossed"
UNRESOLVED = "unresolved"
CROSSED = "crossed"
_CROSSINGS = (UNCROSSED, UNRESOLVED, CROSSED)

# Which route licensed a width. ⚠️ The two one-way bases measure different
# things — `BASIS_DECOMPOSED` publishes half a span and `BASIS_UNCROSSED`
# publishes the whole of one — so the basis is carried beside every width this
# tool writes rather than pooled into a single column.
BASIS_TWO_WAY = "two_way_span"
BASIS_UNCROSSED = "one_way_uncrossed"
BASIS_DECOMPOSED = "decomposed"
_BASES = (BASIS_TWO_WAY, BASIS_UNCROSSED, BASIS_DECOMPOSED)


@dataclass
class Station:
    """One measured cross-section of one edge."""

    edge: int
    # Distance to the nearest published edge on either side. The measurement;
    # `overhang_m` is it subtracted from the drawn half-width, kept beside it so
    # a reader can check one against the other without the ribbon in hand.
    nearest_m: float
    # Metres the drawn ribbon reaches past that edge. Negative means the ribbon
    # stops short of it, which is the normal, healthy case.
    overhang_m: float
    # Which `carriageway_survey.edges` entry answered.
    source: str
    # Whether the station sits within `--junction-m` of a graph node.
    near_junction: bool

    # ── the two-sided half (`Q95`), NaN and "" where no publisher spanned ──
    #
    # ⚠️ **`width_source` is not `source`.** The publisher that wins the near
    # side and the publisher that spans the road are different sets — the
    # drawings are the semantically better edge and are far too sparse to reach
    # across a street — so crediting a width to `source` would attribute most of
    # them to the wrong publisher.
    width_source: str = ""
    # The two rays of the *spanning* publisher, kept on `left_of`'s own sign
    # rather than sorted.
    #
    # ⚠️ **Stored raw and sorted on read, rather than sorted on write.** A sum
    # needs no side convention, which is why these were `(near, far)` with the
    # sign discarded. Deriving the ordering instead keeps `width_m` and
    # `off_centre` byte-identical while leaving the pair recoverable, which is
    # one less thing a later reader can get wrong — the same argument
    # `Report.spans` makes for the population. ⚠️ The decomposition does **not**
    # use the side: `_partner_at` casts both ways, because a station whose two
    # rays are near-equal has no far side to prefer and picking one is picking
    # noise.
    width_forward_m: float = float("nan")
    width_backward_m: float = float("nan")

    # ── the partner candidate (`Q95` follow-on), measured and NOT judged ────
    #
    # 🔴 **The angle is recorded and the bound is applied where the table is
    # printed**, which is the same discipline `survey` follows for `width_bounds`
    # and for the same reason: a tolerance applied here would confine the
    # population to itself, so no sweep of it could ever report a refusal, and
    # mutation-checking it would need a re-survey per row. `-1` and NaN mean neither
    # ray reached a graph edge, or the station is one `_candidate` never reads.
    partner_edge: int = -1
    # Degrees off anti-parallel — 0.0 is a perfectly opposed centreline, 90.0 a
    # perpendicular one. Never signed: which way it leans says nothing here.
    partner_offset_deg: float = float("nan")

    # ── the junction opening (`Q127`), measured and NOT judged ────────────
    #
    # 🔴 **`near_junction` asks "is a node close?"; these ask "is a side street
    # open beside me?"**, which is the failure the 12 m guard stands in for — a
    # ray escaping across a junction mouth to the far kerb of the crossing
    # (`Q126` measured it: `e263` LEIGHTON ROAD 10.57 → 15.34 m at a 10 m guard).
    # The corner allowance is applied where the table is printed, never here,
    # for `partner_offset_deg`'s reason: a bar applied at record time confines
    # the population to itself and no sweep of it could read a refusal.
    #
    # Plan distance to the nearer of this edge's OWN two end nodes. Other
    # edges' nodes are deliberately not asked — a node on the opposed
    # carriageway is not a mouth, and the crossing rule already sees that ray.
    node_m: float = float("nan")
    # Plan distance to the nearest node that is NOT one of this edge's ends — the
    # opposed carriageway's junction, a cross street passing close. Recorded
    # because the first reading refuted dropping the guard there outright: the
    # stations it held back read `> 0.5 m` off their median on 56% against a
    # mid-block 29%, and `e263` LEIGHTON ROAD's over-read is one of them.
    foreign_node_m: float = float("nan")
    # How far INSIDE the widest side-street opening at either own end this
    # station sits, before any corner allowance: `half-width of the side street
    # - node_m`. Positive is in the mouth; NaN is an end with no side street at
    # all (a continuation only, or a dead end).
    mouth_m: float = float("nan")

    def in_opening(self, corner_m: float) -> bool:
        """Whether a side street's opening, grown by `corner_m`, reaches this station."""
        return not math.isnan(self.mouth_m) and self.mouth_m + corner_m > 0.0

    @property
    def width_near_m(self) -> float:
        """The shorter of the spanning publisher's two rays.

        ⚠️ **Both rays are set together or neither is** — `width_published`
        chooses a publisher only when it answers both sides — which is what makes
        `min`/`max` safe here. Python's `min` is not NaN-symmetric
        (`min(nan, 5.0)` is NaN, `min(5.0, nan)` is 5.0), so a hand-built station
        with one ray would read its own near ray as its far one and double it
        into a carriageway.
        """
        return min(self.width_forward_m, self.width_backward_m)

    @property
    def width_far_m(self) -> float:
        """The longer — the one a junction mouth and a dual carriageway corrupt."""
        return max(self.width_forward_m, self.width_backward_m)

    @property
    def width_m(self) -> float:
        return self.width_forward_m + self.width_backward_m

    @property
    def off_centre(self) -> float:
        """How far off the middle of its own span the centreline sits, 0 to 1.

        🔴 **The confounder detector, and the ceiling is not one.** 621 of the
        region's 737 level-0 edges are one-way, and Hong Kong runs those as
        opposed pairs — so the centreline sits *inside* one carriageway and the
        two-sided ray legitimately spans both plus whatever lies between. Two
        carriageways summing to 13 m are a legal four-lane single carriageway
        and pass `max_m` cleanly; what separates them is that the near ray is
        short and the far one long, which is this number.
        """
        width = self.width_m
        return abs(self.width_far_m - self.width_near_m) / width if width > 0 else float("nan")


@dataclass
class Report:
    stations: list[Station] = field(default_factory=list)
    # Stations walked but unmeasurable — no published edge either side within
    # the ray cap. Counted rather than dropped: coverage that silently falls is
    # indistinguishable from a city whose ribbon suddenly fits.
    unmeasured: int = 0
    # Level-0 edges considered, and those that got at least one reading.
    edges_walked: int = 0
    edges_measured: set[int] = field(default_factory=set)
    # Segments read per configured source, after code and grade filtering.
    segments: dict[str, int] = field(default_factory=dict)
    # Stations where more than one source answered, and the absolute spread
    # between their nearest-edge distances. This is the cross-check.
    agreement: list[float] = field(default_factory=list)
    # Per level-0 edge, its plan length and street name — report data rather
    # than extra return values, so `render` takes one argument.
    lengths: dict[int, float] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)

    # ── the two-sided half (`Q95`) ────────────────────────────────────────
    #
    # Stations more than one publisher spanned, and by how much they differ.
    # ⚠️ Reported separately from `agreement` rather than folded into it: the
    # near-side cross-check is two orders of magnitude larger, and quoting one
    # for the other would be `Q57`'s own generalisation in a new place.
    width_agreement: list[float] = field(default_factory=list)
    # `roadgraph.json`'s own `direction`, for the split `off_centre` explains.
    directions: dict[int, str] = field(default_factory=dict)
    lanes: dict[int, int] = field(default_factory=dict)
    # ⚠️ **Which of the two a given count is** (`Q94`). Once part of the region
    # carries a count the pipeline bracketed off its own survey, "the graph's
    # lanes" is two populations and `LaneVerdict` has to say which it is
    # reporting. Defaulted rather than required, so this tool still reads a
    # graph built before schema 6.
    lanes_source: dict[int, str] = field(default_factory=dict)
    widths_authored: dict[int, float] = field(default_factory=dict)
    # `roadgraph.json`'s own `width_source`, so the opening table can say how
    # many of a rule's gains land on edges the pipeline left authored (`Q127`).
    width_sources: dict[int, str] = field(default_factory=dict)

    @property
    def spans(self) -> list[Station]:
        """Every station a publisher reached across, refusals included.

        🔴 **Derived rather than accumulated, and that is what makes the
        `drawn_gauge_m` trap unreachable here.** The rule the trap breaks is
        that a distribution must be recorded over the refusals as well as the
        keeps; four other stages have shipped it recorded below their own guard,
        confined to the bar by construction and reporting a clean sweep whatever
        the region did. A second list appended beside the counters can always
        drift to the wrong side of the `if`. One unfiltered population that both
        `n` and the keeps are computed from cannot: the bounds are applied where
        the table is printed, and never where the measurement is stored.
        """
        return [station for station in self.stations if station.width_source]

    @property
    def stations_walked(self) -> int:
        """Every station with a usable normal, answered or not."""
        return self.measured + self.unmeasured

    @property
    def width_no_span(self) -> int:
        """Stations no publisher reached across — zero rays or one.

        ⚠️ A station with one ray has no width, so it is reported beside the
        distribution rather than inside it with a placeholder. Recording a zero
        would be `touchdown_error.py`'s `ends_no_target`, which review found
        holding an identity true by never reaching the list it was counted in.
        """
        return self.stations_walked - len(self.spans)

    @property
    def width_coverage(self) -> float:
        walked = self.stations_walked
        return len(self.spans) / walked if walked else 0.0

    @property
    def measured(self) -> int:
        return len(self.stations)

    @property
    def coverage(self) -> float:
        walked = self.stations_walked
        return self.measured / walked if walked else 0.0


def _segments(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A polyline's segments as start and end arrays, dropping zero-length ones.

    Zero-length segments are not hypothetical here: `Q57` records iB1000's
    transport lines arriving with repeated vertices, and a degenerate segment
    makes the ray/segment determinant vanish rather than miss.
    """
    if len(points) < 2:
        return np.empty((0, 2)), np.empty((0, 2))
    starts, ends = points[:-1], points[1:]
    keep = np.hypot(ends[:, 0] - starts[:, 0], ends[:, 1] - starts[:, 1]) > 1e-9
    return starts[keep], ends[keep]


class _Index:
    """Published-edge segments in game plan metres, bucketed for ray casting.

    A segment is filed under every cell its **bounding box** covers, and that is
    what makes the query exact without a neighbourhood halo: if a segment
    crosses the ray inside a cell then part of it lies in that cell, so its box
    covers that cell, so it is already in that bucket. Cell size is a lookup
    accelerator only — unlike the constants in `clearance.py`, which `Q51` found
    were deciding a published count, nothing reported here moves with it.

    ⚠️ **`tramway.py`'s `_Rails` is this class's twin** — same cell size, same
    bucket build, same solve, same owner array and self-exclusion — and it
    already cites this file for the arithmetic. They are not shared because one
    lives in `tools/` and one in `etl/pipeline/`; change either and read the
    other, or promote both.
    """

    def __init__(
        self, starts: np.ndarray, ends: np.ndarray, owners: np.ndarray | None = None
    ) -> None:
        self.starts = starts
        self.ends = ends
        # Which object each segment came from, for an index built over something
        # whose identity the caller needs back. The published-edge indexes do
        # not — a kerb is a distance and nothing else — so this stays optional
        # rather than making every caller invent an id.
        self.owners = np.full(len(starts), -1, dtype=np.intp) if owners is None else owners
        buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        low = np.floor_divide(np.minimum(starts, ends), _INDEX_CELL_M).astype(np.intp)
        high = np.floor_divide(np.maximum(starts, ends), _INDEX_CELL_M).astype(np.intp)
        for i in range(len(starts)):
            for cx in range(low[i, 0], high[i, 0] + 1):
                for cy in range(low[i, 1], high[i, 1] + 1):
                    buckets[(cx, cy)].append(i)
        # Packed once: the query concatenates whole buckets, and a list of
        # Python ints would be re-boxed into an array on every one of ~27k casts.
        self.cells = {cell: np.asarray(rows, dtype=np.intp) for cell, rows in buckets.items()}

    def cast_both(
        self, origin: np.ndarray, direction: np.ndarray, max_m: float
    ) -> tuple[float | None, float | None]:
        """Distance to the nearest segment each way along `direction`, or None.

        Both directions out of one solve: negating `direction` negates the
        determinant and `along` while leaving `across` untouched, so the
        backward ray is the same arithmetic read at negative `along`. That
        halves the work, and — the reason it is written this way rather than as
        two calls — it makes it impossible for the two sides of a station to be
        measured by subtly different code.

        Nearest rather than first-found: a bucket holds its segments in the
        order the sheets were read, so taking the first hit would make the
        answer depend on which of six map sheets happened to load first.
        """
        solved = self._solve(origin, direction, max_m)
        if solved is None:
            return None, None
        _, along, on_segment = solved
        forward = on_segment & (along >= 0.0) & (along <= max_m)
        backward = on_segment & (along <= 0.0) & (along >= -max_m)
        return (
            float(along[forward].min()) if forward.any() else None,
            float(-along[backward].max()) if backward.any() else None,
        )

    def _solve(
        self, origin: np.ndarray, direction: np.ndarray, max_m: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """Candidate rows, their ray parameter, and which of them are on segment.

        🔴 **One arithmetic, every caller**, which is `cast_both`'s own argument
        carried one level down. That docstring says the two directions share a
        solve so it is impossible for the two sides of a station to be measured
        by subtly different code; the same holds for the two *questions* asked at
        a station — how far the kerb is, and which edge lies across the far ray.
        A second copy of this would let a partner be found beyond a kerb that the
        same station says was never crossed.
        """
        near, far = origin - direction * max_m, origin + direction * max_m
        low = np.floor_divide(np.minimum(near, far), _INDEX_CELL_M).astype(np.intp)
        high = np.floor_divide(np.maximum(near, far), _INDEX_CELL_M).astype(np.intp)
        chunks = [
            rows
            for cx in range(low[0], high[0] + 1)
            for cy in range(low[1], high[1] + 1)
            if (rows := self.cells.get((cx, cy))) is not None
        ]
        if not chunks:
            return None

        # A segment spanning several cells appears in several chunks. Left in:
        # a duplicate cannot change a minimum, and de-duplicating costs more
        # than the arithmetic it would save. ⚠️ Nor can it change an *argmin*'s
        # answer, which `cast_hit` relies on: the duplicate rows are the same
        # segment, so they carry the same owner and the same tangent.
        rows = chunks[0] if len(chunks) == 1 else np.concatenate(chunks)
        start = self.starts[rows]
        edge = self.ends[rows] - start
        offset = start - origin
        denominator = direction[1] * edge[:, 0] - direction[0] * edge[:, 1]
        solvable = np.abs(denominator) >= 1e-12
        if not solvable.any():
            return None

        safe = np.where(solvable, denominator, 1.0)
        along = (offset[:, 1] * edge[:, 0] - offset[:, 0] * edge[:, 1]) / safe
        across = (direction[0] * offset[:, 1] - direction[1] * offset[:, 0]) / safe
        on_segment = solvable & (across >= -1e-9) & (across <= 1.0 + 1e-9)
        return rows, along, on_segment

    def cast(self, origin: np.ndarray, direction: np.ndarray, max_m: float) -> float | None:
        """`cast_both`'s forward half, for a caller measuring one direction."""
        return self.cast_both(origin, direction, max_m)[0]

    def cast_all(
        self, origin: np.ndarray, direction: np.ndarray, max_m: float
    ) -> list[tuple[float, int]]:
        """EVERY hit within `max_m` either way, as `(signed distance, row)` in ray order.

        `Q127`'s lane spacing needs every painted line across a station, not the
        nearest, so this is the one reader of `_solve` that keeps them all. From
        the same solve for `_solve`'s own reason. ⚠️ **De-duplicated on the row**:
        `_solve` leaves a segment spanning two cells in twice, harmless to a
        minimum and a double-counted line here.
        """
        solved = self._solve(origin, direction, max_m)
        if solved is None:
            return []
        rows, along, on_segment = solved
        keep = on_segment & (np.abs(along) <= max_m)
        seen: dict[int, float] = {}
        for row, distance in zip(rows[keep].tolist(), along[keep].tolist(), strict=True):
            seen.setdefault(int(row), float(distance))
        return sorted(((distance, row) for row, distance in seen.items()), key=lambda hit: hit[0])

    def cast_hit(
        self, origin: np.ndarray, direction: np.ndarray, max_m: float, *, exclude: int
    ) -> tuple[tuple[float, int] | None, tuple[float, int] | None]:
        """`cast_both`'s answer with the winning row, and `exclude`'s owner skipped.

        A row per direction rather than a distance, because the caller wants both
        what was hit and which way it runs, and `ends[row] - starts[row]` is the
        only place the second lives.

        🔴 **Both directions from one solve, for `cast_both`'s own reason.** The
        first draft called this twice, once per heading, which made `_solve`'s
        "one arithmetic, every caller" claim false in the same commit that wrote
        it — negating `direction` negates `along` and leaves the cell set and
        `across` untouched, so the second solve was a duplicate of the first.

        ⚠️ **`exclude` is not an optimisation.** The origin sits on its own
        polyline, so without it every cast returns that edge at zero distance and
        no partner is ever found. It is passed rather than inferred because an
        index does not know which of its owners the caller is standing on.
        """
        solved = self._solve(origin, direction, max_m)
        if solved is None:
            return None, None
        rows, along, on_segment = solved
        usable = on_segment & (self.owners[rows] != exclude)
        return (
            self._nearest(rows, along, usable & (along >= 0.0) & (along <= max_m), 1.0),
            self._nearest(rows, along, usable & (along <= 0.0) & (along >= -max_m), -1.0),
        )

    @staticmethod
    def _nearest(
        rows: np.ndarray, along: np.ndarray, mask: np.ndarray, sign: float
    ) -> tuple[float, int] | None:
        """The masked hit nearest the origin, as a positive distance and its row.

        `np.where` rather than compressing the arrays: the row index is what is
        being asked for, so it may not be renumbered on the way.
        """
        if not mask.any():
            return None
        candidates = np.where(mask)[0]
        winner = candidates[np.argmin(sign * along[candidates])]
        return float(sign * along[winner]), int(rows[winner])


def published_edges(
    city: Config,
    spec: CarriagewayEdge,
    region_id: str,
    transform: GameTransform,
    *,
    sources_root: Path | None,
) -> _Index:
    """One publisher's carriageway edge, in the region's game plan frame.

    Read into game space rather than leaving the graph in projected metres,
    because the graph's polylines are what the drawn ribbon is measured from and
    they are already here. `to_game` is used vectorised for the reason its
    docstring gives: the sign on Z is a consequence of Godot's handedness, and
    restating it is how it drifts.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)

    wanted = set(spec.codes)
    off_grade = set(spec.off_grade_codes)
    elevation_field = spec.elevation_field
    starts: list[np.ndarray] = []
    ends: list[np.ndarray] = []
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=city.projected_bounds(region_id).bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        codes = layer.column(spec.layer.field("edge_type"))
        # Grade, on whichever term the publisher offers, and both are
        # exclusions because at grade is the *unmarked* case in both files — a
        # null relative level in the drawings, a code absent from `codes` in
        # iB1000. See the city file for the measurement behind the drawing
        # codes; it is the opposite of the obvious reading.
        levels = layer.column(elevation_field) if elevation_field else None
        # 🔴 **An AREA publisher is a different measurement, not a different
        # reader** (`Q94`). HyD draws the maintained carriageway as polygons and
        # tiles Wan Chai's into 552 of them, so the boundary between two is a
        # maintenance division rather than a kerb — a ray stops at the first one
        # and reports a plausible, short width. The outline of the *union* is
        # what may be cast at, and a seam is the segment two polygons both draw.
        #
        # ⚠️ **Derived here rather than imported from `pipeline/carriageway.py`,
        # on this tool's founding rule**: it shares no code with what it grades,
        # and the two arriving at the same outline independently is the check.
        area = spec.geometry == CARRIAGEWAY_AREA
        if area:
            owners, polygons = gdb.polygons(layer)
            parts = [
                (owner, ring)
                for owner, rings in zip(owners, polygons, strict=True)
                for ring in rings
            ]
        else:
            owners, lines = gdb.polylines(layer)
            parts = list(zip(owners, lines, strict=True))
        drawn_starts: list[np.ndarray] = []
        drawn_ends: list[np.ndarray] = []
        for owner, points in parts:
            if str(codes[owner]) not in wanted:
                continue
            if levels is not None and str(levels[owner]) in off_grade:
                continue
            projected = np.asarray(points, dtype=np.float64)
            game_x, _, game_z = transform.to_game(projected[:, 0], projected[:, 1])
            part_starts, part_ends = _segments(np.column_stack([game_x, game_z]))
            drawn_starts.append(part_starts)
            drawn_ends.append(part_ends)
        if area and drawn_starts:
            drawn_starts, drawn_ends = _outline(drawn_starts, drawn_ends)
        starts.extend(drawn_starts)
        ends.extend(drawn_ends)

    if not starts:
        return _Index(np.empty((0, 2)), np.empty((0, 2)))
    return _Index(np.vstack(starts), np.vstack(ends))


def _outline(
    starts: list[np.ndarray], ends: list[np.ndarray]
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Abutting polygons' own edge, with the seams between them removed.

    A seam is drawn by both polygons that meet on it and so appears twice; the
    outline appears once. Counting is enough, and it needs no adjacency graph.

    ⚠️ **Written from the rule rather than from `pipeline/carriageway.py`'s
    version of it**, which is this tool's whole standing: the two are expected
    to agree and a divergence is a finding about one of them.
    """
    first, second = np.vstack(starts), np.vstack(ends)
    a, b = np.round(first, 3), np.round(second, 3)
    # Canonical per segment, so a seam its two owners traverse in opposite
    # directions — the usual case for polygons wound the same way — matches.
    flip = (a[:, 0] > b[:, 0]) | ((a[:, 0] == b[:, 0]) & (a[:, 1] > b[:, 1]))
    key = np.hstack([np.where(flip[:, None], b, a), np.where(flip[:, None], a, b)])
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    alone = counts[inverse.ravel()] == 1
    return [first[alone]], [second[alone]]


def graph_edges(graph: dict[str, Any]) -> _Index:
    """The graph's own level-0 centrelines, indexed so a ray can name one.

    A second index over a different population from `published_edges`': that one
    holds a publisher's kerbs, this one holds `roadgraph.json`'s own polylines,
    and the decomposition needs to ask which *edge* lies across a station's far
    ray. Owners carry `edge["id"]` so the answer comes back as a graph id.

    ⚠️ **Level 0 only, matching the walk.** A ramp overhead shares plan position
    with the street beneath it, and a flyover is nobody's opposed carriageway.
    """
    starts: list[np.ndarray] = []
    ends: list[np.ndarray] = []
    owners: list[np.ndarray] = []
    for edge in graph["edges"]:
        if int(edge["elevation_level"]) != 0:
            continue
        polyline = np.asarray(edge["polyline"], dtype=np.float64)
        if len(polyline) < 2:
            continue
        head, tail = _segments(polyline[:, [0, 2]])
        if not len(head):
            continue
        starts.append(head)
        ends.append(tail)
        owners.append(np.full(len(head), int(edge["id"]), dtype=np.intp))
    if not starts:
        return _Index(np.empty((0, 2)), np.empty((0, 2)))
    return _Index(np.concatenate(starts), np.concatenate(ends), np.concatenate(owners))


def opposed_offset_deg(here: np.ndarray, there: np.ndarray) -> float:
    """Degrees off anti-parallel — 0 opposed, 90 perpendicular, 180 alongside.

    🔴 **Anti-parallel and not merely parallel, and the graph is what makes that
    readable.** `roads.py` normalises every one-way so the file "only ever says
    `forward`", which means a one-way polyline is drawn in its own travel
    direction. Two carriageways of a pair therefore run 180° apart, and a
    service road running *with* its neighbour reads 0° apart — a distinction a
    parallelism test throws away and this one keeps.

    ⚠️ Unsigned. Which way the partner leans says nothing about whether it is
    one.

    ⚠️ **`polyline.directed_residual_deg` is the heading-space sibling** — this is
    `180 - that`, exactly — and it is not reused because it takes *headings*,
    and there is no shared vector-to-heading helper: `signs._heading_deg` is
    already a knowing second copy of `fares.Snap.heading_deg`. Reusing it would
    add a third copy of the atan2 convention to save a dot product. ⚠️ And the
    `axis_residual_deg` family folds mod 180, which cannot tell parallel from
    anti-parallel — the one distinction this function exists for.
    """
    a, b = np.hypot(*here), np.hypot(*there)
    if a <= 0.0 or b <= 0.0:
        return float("nan")
    cosine = float(np.clip((here @ there) / (a * b), -1.0, 1.0))
    return 180.0 - math.degrees(math.acos(cosine))


@dataclass(frozen=True)
class Openings:
    """Which side streets leave each graph node, which way, and how wide (`Q127`).

    🔴 **The graph's own directions, and no new geometry.** A junction mouth is
    where another centreline leaves the node this edge ends at, and the
    publishers' kerb lines break across exactly that gap — so an opening is read
    off `roadgraph.json` rather than off a kerb the ray may or may not find.

    ⚠️ **A continuation is not an opening.** An edge leaving the node within the
    bearing bar of straight on (or straight back) carries this street on past a
    node the graph put there for its own reasons — a speed limit, a region cut —
    and there is no gap in either kerb. The bar is `pair_bearing_tolerance_deg`,
    the one this tool already reads centrelines against, so there is no second
    angle.

    ⚠️ **The opening's half-width is the side street's graph `width_m`**, authored
    or measured, and never the drawn ribbon — the drawn width is the playability
    floor, and reading it would size every mouth by the thing `Q127` asks about.
    """

    positions: np.ndarray
    # node -> every level-0 edge ending there, as `(edge id, unit heading AWAY
    # from the node, graph width_m)`.
    leaving: dict[int, list[tuple[int, np.ndarray, float]]]
    # edge -> `(from node, to node)`.
    ends: dict[int, tuple[int, int]]

    @staticmethod
    def of(graph: dict[str, Any]) -> Openings:
        positions = np.asarray([node["pos"] for node in graph["nodes"]], dtype=np.float64).reshape(
            -1, 3
        )[:, [0, 2]]
        leaving: dict[int, list[tuple[int, np.ndarray, float]]] = defaultdict(list)
        ends: dict[int, tuple[int, int]] = {}
        for edge in graph["edges"]:
            if int(edge["elevation_level"]) != 0:
                continue
            plan = np.asarray(edge["polyline"], dtype=np.float64).reshape(-1, 3)[:, [0, 2]]
            head = _heading_away(plan)
            tail = _heading_away(plan[::-1])
            if head is None or tail is None:
                continue
            edge_id = int(edge["id"])
            start, end = int(edge["from"]), int(edge["to"])
            ends[edge_id] = (start, end)
            width = float(edge["width_m"])
            leaving[start].append((edge_id, head, width))
            leaving[end].append((edge_id, tail, width))
        return Openings(positions=positions, leaving=dict(leaving), ends=ends)

    def at(
        self, edge_id: int, point: np.ndarray, continuation_deg: float
    ) -> tuple[float, float, float]:
        """`(node_m, foreign_node_m, mouth_m)` for a station of `edge_id` at `point`.

        NaNs for an edge the graph does not carry at level 0.
        """
        if edge_id not in self.ends:
            return float("nan"), float("nan"), float("nan")
        others = np.ones(len(self.positions), dtype=bool)
        others[list(self.ends[edge_id])] = False
        foreign_m = (
            float(np.hypot(*(self.positions[others] - point).T).min())
            if others.any()
            else float("inf")
        )
        node_m = min(
            float(np.hypot(*(self.positions[node] - point))) for node in set(self.ends[edge_id])
        )
        mouth_m = float("nan")
        for position, widest in self.mouths(edge_id, continuation_deg):
            inside = widest - float(np.hypot(*(position - point)))
            mouth_m = inside if math.isnan(mouth_m) else max(mouth_m, inside)
        return node_m, foreign_m, mouth_m

    def mouths(self, edge_id: int, continuation_deg: float) -> list[tuple[np.ndarray, float]]:
        """Each own end a side street leaves, as `(node position, widest half-width)`.

        A property of the edge rather than of a station, so a caller walking one
        edge reads it once; `at` is the per-station form and adds the distances.
        """
        cosine_bar = math.cos(math.radians(continuation_deg))
        found: list[tuple[np.ndarray, float]] = []
        for node in set(self.ends.get(edge_id, ())):
            own = [heading for owner, heading, _ in self.leaving[node] if owner == edge_id]
            widest = max(
                (
                    width / 2.0
                    for owner, heading, width in self.leaving[node]
                    if owner != edge_id
                    # |cos| near 1 is straight on or straight back — the street
                    # carrying on, not a side street leaving it.
                    and all(abs(float(heading @ mine)) < cosine_bar for mine in own)
                ),
                default=None,
            )
            if widest is not None:
                found.append((self.positions[node], widest))
        return found


def _heading_away(plan: np.ndarray) -> np.ndarray | None:
    """Unit plan direction of a polyline's first non-degenerate step, or None."""
    for step in np.diff(plan, axis=0):
        length = float(np.hypot(*step))
        if length > 0.0:
            return step / length
    return None


def _partner_at(
    centrelines: _Index,
    origin: np.ndarray,
    normal: np.ndarray,
    tangent: np.ndarray,
    max_ray_m: float,
    *,
    edge: int,
) -> tuple[int, float]:
    """The most opposed centreline within reach of one station, and by how much.

    🔴 **Capped at the instrument's OWN ray cap, which REMOVES a knob rather
    than adding one.** `Q72`'s NO ENTRY entry rejected a pairing rule built on a
    free radius `R`, whose count ran 8 → 29 → 49 → 80 as `R` went 10 → 30 m.
    `--max-ray-m` is not that: it is the distance at which this tool already
    declares a station unmeasurable, it caps every other measurement here, and
    `Q95` already swept it and published the result.

    ⚠️ **It was the station's own far ray first, and the six pairs `surface.py`
    already knows about are what refuted that.** All three LOCKHART ROAD pairs
    came back unpaired: e86's span is 7.06 m while its partner's centreline is
    6.82 m away, because the far ray stops at the far kerb of e86's *own*
    carriageway around 3.5 m and never reaches across. A cap that cannot see a
    known pair is measuring its own reach.

    ⚠️ **Both directions, because a symmetric station has no far side.** Where
    the two rays are near-equal — Lockhart again, 3.53 against 3.53 — picking
    "the far one" is picking noise, and the per-station vote would then split a
    real pair across both sides of the road.

    Selecting the *most opposed* candidate is a measurement, not a judgement:
    the bar it is measured against stays in `_candidate`, where the table is
    printed, so a sweep of that bar re-reads this survey rather than re-walking
    the region.

    ⚠️ **`tramway.py`'s `_pair_rails` is this repo's other implementation of
    cast-then-ballot-then-mutual, and the two differ deliberately.** That one
    requires an agreement *fraction* before it accepts a ballot and keeps
    one-way votes; this one takes a plurality and drops them. Neither is the
    other's bug — but a change to the shape here should be read against it.
    """
    best, offset = -1, float("nan")
    for hit in centrelines.cast_hit(origin, normal, max_ray_m, exclude=edge):
        if hit is None:
            continue
        row = hit[1]
        angle = opposed_offset_deg(tangent, centrelines.ends[row] - centrelines.starts[row])
        if math.isnan(angle):
            continue
        if best < 0 or angle < offset:
            best, offset = int(centrelines.owners[row]), angle
    return best, offset


def _sides(
    origin: np.ndarray,
    normal: np.ndarray,
    indexes: list[tuple[str, _Index]],
    max_ray_m: float,
) -> list[tuple[str, float | None, float | None]]:
    """Every publisher's two ray hits at one station, in preference order.

    🔴 **The only place `cast_both` is called per station**, and that is the
    point rather than tidiness. Both readings below — the near-side overhang and
    the two-sided width — consume this one list, so they cannot disagree about
    what was hit. Casting a second, independent pair for the width would re-open
    precisely the failure `cast_both`'s own docstring exists to close.

    A row per configured publisher, including ones that hit nothing, because the
    losers are the cross-check. Short-circuiting once one answers is the obvious
    optimisation and it would delete both the spread and the width's preference
    order in one move.
    """
    return [(name, *index.cast_both(origin, normal, max_ray_m)) for name, index in indexes]


def nearest_published(
    sides: list[tuple[str, float | None, float | None]],
) -> tuple[str, float, list[float]]:
    """The nearest published edge at one station, who published it, and the spread.

    `sides` is read as a preference order — the first publisher that answers
    wins — which is the rule the whole two-source design rests on, so it lives
    in one named function with a test on it rather than inline in the walk.
    Every publisher is still asked: the losers do not decide the measurement but
    they are the cross-check, and `Q57`'s argument for reading two sources is
    exactly that their disagreement is a finding.

    The nearer of a publisher's two rays wins, because the far one is what a
    junction mouth and a dual carriageway corrupt. `width_published` below is
    the reading that wants the far one, and it is a different question with a
    different preference order.

    Returns an empty name and a NaN distance when nobody answered.
    """
    chosen, nearest = "", float("nan")
    spread: list[float] = []
    for name, forward, backward in sides:
        hits = [hit for hit in (forward, backward) if hit is not None]
        if not hits:
            continue
        closest = min(hits)
        spread.append(closest)
        if not chosen:
            chosen, nearest = name, closest
    return chosen, nearest, spread


def width_published(
    sides: list[tuple[str, float | None, float | None]],
) -> tuple[str, float, float, list[float]]:
    """The first publisher that spans the road, and the two rays it spanned with.

    🔴 **Both rays must come from ONE publisher.** The drawings are TD's painted
    carriageway edge and iB1000's `RM` is LandsD's surveyed margin; summing one
    on the near side and the other on the far side adds a cartographic truth to
    a topographic one, and the two disagree by metres where both answer. The sum
    would still look like a road.

    ⚠️ **A different preference order than `nearest_published`'s**, on the same
    list. A publisher can answer the near side and not reach across the street —
    which is the drawings' normal case, being two orders of magnitude sparser —
    so it wins the overhang and loses the width. That is why the caller records
    `width_source` separately.

    ⚠️ **Returns the rays on `left_of`'s sign, not sorted into (near, far).**
    `Station` derives the ordering, so the near/far convention lives in exactly
    one place — `Report.spans`' argument, applied to a pair rather than a
    population. ⚠️ Nothing reads the *side*: `_partner_at` casts both ways.

    Returns an empty name and NaN distances when nobody spanned. The name is the
    presence test; a NaN width summed into a distribution is not.
    """
    chosen, ahead, behind = "", float("nan"), float("nan")
    spread: list[float] = []
    for name, forward, backward in sides:
        if forward is None or backward is None:
            continue
        spread.append(forward + backward)
        if not chosen:
            chosen, ahead, behind = name, forward, backward
    return chosen, ahead, behind, spread


def survey(
    city: Config,
    region_id: str,
    *,
    spacing_m: float,
    max_ray_m: float,
    junction_m: float,
    sources_root: Path | None,
    out_root: Path | None,
    continuation_deg: float | None = None,
) -> Report:
    """Walk every level-0 edge and measure it against each published source.

    `continuation_deg` is the bar `Openings` reads a continuation by; `None`
    leaves every station's opening unmeasured, for a city with no width bounds.
    """
    spec = city.carriageway_survey
    if spec is None:
        raise SystemExit(
            f"city '{city.id}' declares no carriageway_survey block, so there is no published "
            "edge to measure against. That is the honest answer, not a failure."
        )

    out_dir = city.out_dir(region_id, out_root)
    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    widths = half_widths(read_manifest(city, region_id, out_root=out_root))
    transform = city.game_transform(region_id)

    report = Report(names=road_names(graph))
    indexes: list[tuple[str, _Index]] = []
    for entry in spec.edges:
        index = published_edges(city, entry, region_id, transform, sources_root=sources_root)
        report.segments[entry.name] = len(index.starts)
        indexes.append((entry.name, index))

    nodes = np.asarray([node["pos"] for node in graph["nodes"]], dtype=np.float64)[:, [0, 2]]
    centrelines = graph_edges(graph)
    openings = Openings.of(graph) if continuation_deg is not None else None

    for edge in graph["edges"]:
        if int(edge["elevation_level"]) != 0:
            continue
        polyline = np.asarray(edge["polyline"], dtype=np.float64)
        if len(polyline) < 2:
            continue
        edge_id = int(edge["id"])
        report.edges_walked += 1
        report.lengths[edge_id] = float(plan_lengths(polyline)[-1])
        report.directions[edge_id] = str(edge["direction"])
        report.lanes[edge_id] = int(edge["lanes"])
        report.lanes_source[edge_id] = str(edge.get("lanes_source", "authored"))
        report.widths_authored[edge_id] = float(edge["width_m"])
        report.width_sources[edge_id] = str(edge.get("width_source", "authored"))
        drawn_half_widths = widths.get(edge_id, [])

        for vertex, station in walk_width(polyline, spacing_m):
            along = polyline[vertex + 1] - polyline[vertex]
            normal = left_of(along[[0, 2]])
            if not normal.any():
                continue
            origin = station[[0, 2]]
            # One solve, two readings. See `_sides`.
            sides = _sides(origin, normal, indexes, max_ray_m)
            chosen, nearest, spread = nearest_published(sides)
            spanner, ahead, behind, span_spread = width_published(sides)

            if spanner and len(span_spread) > 1:
                report.width_agreement.append(max(span_spread) - min(span_spread))
            if not chosen:
                report.unmeasured += 1
                continue
            if len(spread) > 1:
                report.agreement.append(max(spread) - min(spread))

            near_junction = bool(np.min(np.hypot(*(nodes - origin).T)) <= junction_m)
            node_m, foreign_node_m, mouth_m = (
                openings.at(edge_id, origin, continuation_deg)
                if openings is not None and continuation_deg is not None
                else (float("nan"), float("nan"), float("nan"))
            )
            # ⚠️ **Cast at junction stations too since `Q127`, and still inert
            # for every table above it.** `_candidate` votes only over the
            # stations `edge_widths`' `keep` admits, and the default `keep`
            # drops junction stations exactly as the old skip here did — so the
            # shipped tables cannot see these partners. The opening rule admits
            # some of those stations, and a row it builds without their votes
            # would be refused a decomposition the guard, not the city, denied.
            partner_edge, partner_offset = (
                _partner_at(centrelines, origin, normal, along[[0, 2]], max_ray_m, edge=edge_id)
                if spanner
                else (-1, float("nan"))
            )

            report.stations.append(
                Station(
                    edge=edge_id,
                    nearest_m=nearest,
                    overhang_m=half_width_at(drawn_half_widths, vertex) - nearest,
                    source=chosen,
                    near_junction=near_junction,
                    width_source=spanner,
                    width_forward_m=ahead,
                    width_backward_m=behind,
                    partner_edge=partner_edge,
                    partner_offset_deg=partner_offset,
                    node_m=node_m,
                    foreign_node_m=foreign_node_m,
                    mouth_m=mouth_m,
                )
            )
            report.edges_measured.add(edge_id)

    return report


def _percentiles(values: list[float], points: tuple[int, ...]) -> list[float]:
    if not values:
        return [float("nan")] * len(points)
    return [float(v) for v in np.percentile(np.asarray(values), points)]


def _share_over(values: list[float], threshold: float) -> float:
    return float(np.mean(np.asarray(values) > threshold)) if values else 0.0


def _dominant(names: Iterable[str]) -> str:
    """The publisher that answered most of an edge's stations.

    Not whichever answered last: a preference-ordered fallback means one
    edge can be answered by both, and naming the last would be a coin toss
    printed as a fact. Written once because the overhang listing and the
    span listing both need it, over different fields of the same station.
    """
    return Counter(names).most_common(1)[0][0]


def _share_under(values: list[float], threshold: float) -> float:
    return float(np.mean(np.asarray(values) < threshold)) if values else 0.0


@dataclass
class EdgeWidth:
    """One edge's measured span, and what it does and does not license."""

    edge: int
    median_m: float
    n: int
    # Share of this edge's stations the ceiling refuses. The column that tells a
    # reader which rows are escapes rather than roads.
    refused_share: float
    off_centre: float
    source: str
    refused: bool

    # ── the decomposition (`Q95` follow-on) ───────────────────────────────
    #
    # This edge's own carriageway, taken as twice the median NEAR ray: the
    # centreline is read as the middle of the carriageway it is drawn in, and
    # the far ray — the one that crosses the median and the opposed
    # carriageway — takes no part in it.
    #
    # ⚠️ **An assumption, and the residual below is the only thing that can
    # contradict it.** It is measured for every edge, paired or not, because a
    # number recorded only where it survives is `Q58`'s `drawn_gauge_m` trap.
    own_m: float = float("nan")
    # The edge this one's own stations voted for, after the bearing bar.
    candidate: int | None = None
    # …and the same edge only where the vote is MUTUAL. `surface.py` measures
    # its pair gap from both directions because a one-sided measure lets the
    # two halves disagree, and the region's pairs did disagree, by up to 3.9 m.
    # The same argument applies to the pairing itself.
    partner: int | None = None
    # Span minus both carriageways: what is left for the median, symmetric over
    # the pair. 🔴 **Negative is the reachable failure** — the parts exceed the
    # whole, which cannot be true, so `own = 2 x near` has failed on this pair.
    median_gap_m: float = float("nan")
    # How far the pair's two halves disagree about the span they both crossed.
    # Reported, never gated: this tool grades rather than checks.
    span_disagreement_m: float = float("nan")
    # Whether `own_m` falls outside the manual's *dual* column. Separate from
    # `refused` on purpose: a row may have a perfectly readable span and an
    # unreadable half, and pooling the two flags would hide which failed.
    own_refused: bool = True

    # ── did the ray cross a median at all? (`Q95` follow-on) ──────────────
    #
    # `roadgraph.json`'s own `direction`, carried on the row because the basis
    # below depends on it and a property may not reach into the report.
    two_way: bool = False

    @property
    def beyond_m(self) -> float:
        """What the span leaves BEYOND this edge's own carriageway.

        🔴 **The classifier, and it needs no new measurement.** `median_m` is
        the span and `own_m` is twice the near ray — the carriageway the
        centreline is drawn in — so their difference is the room left over for
        whatever the ray crossed into. `_render_pairs`'s residual says the same
        thing and needs a *mutual partner* to say it, which is why it reaches
        110 rows where this reaches every one.

        ⚠️ **A difference of two medians, not the median of a difference.** On
        an edge whose stations agree the two coincide; where they do not, this
        edge's own stations disagree about where its kerb is, and the middle
        band below is where that lands. Taking the median per station instead
        would hide exactly that.
        """
        return self.median_m - self.own_m

    def crossing(self, bounds: WidthBounds) -> str:
        """Whether the span crossed into an opposed carriageway: the three states.

        🔴 **Both bounds are transcribed TPDM clauses and neither is fitted.**
        Under one through lane (4.3.9.8) there is nowhere for an opposed
        carriageway to be, so the ray stopped at the far kerb of the road it was
        walking. At or above the narrowest dual carriageway in Table 3.4.2.1
        there is room for one, so the span may be two. `Q72` rejected a pairing
        rule built on a free radius whose count ran 8 → 29 → 49 → 80 across it;
        a rule whose ends are published figures cannot be walked toward an
        answer that way.

        ⚠️ **The middle state is load-bearing and is not indecision.** A single
        threshold has to call a reading with room for a lane but not a
        carriageway one way or the other, and `Q95`'s own TONNOCHY ROAD
        counter-example — 16.7 m of span over halves of 6.43 and 11.78, "not a
        ray that stayed put" — sits in that gap. Published as neither, it stays
        out of the widths; published as uncrossed, it would BE one.
        """
        beyond = self.beyond_m
        if math.isnan(beyond):
            return UNRESOLVED
        if beyond < bounds.hard_min_m:
            return UNCROSSED
        if beyond >= bounds.dual_min_m:
            return CROSSED
        return UNRESOLVED

    @property
    def decomposed(self) -> bool:
        """Whether this row's `own_m` is a carriageway width that may be read.

        Mutually paired, the residual non-negative, and the half inside the
        manual's dual column — a different column from the span's, because a
        decomposed half is by definition one carriageway of a pair.
        """
        return self.partner is not None and self.median_gap_m >= 0.0 and not self.own_refused

    def basis(self, bounds: WidthBounds) -> str:
        """Which route, if any, licenses reading a CARRIAGEWAY WIDTH off this row.

        Four states, and the empty one is the common answer — a row with a
        perfectly good span and no way to say whose carriageway it is.

        🔴 **`decomposed` is tested BEFORE `refused`, and that is not an
        oversight.** `refused` is `max_m`, a bound on a *single* carriageway — a
        four-lane one plus a parking strip. A decomposed row is by definition
        one half of a *dual*, and `Q95` settled that a half answers to the dual
        column instead, because reading the single column at both scales bounds
        the half by a figure it could never reach. Applying the span's ceiling
        to a row already split is that same error pointing the other way, and it
        would make this table disagree with `_render_pairs` — which publishes
        all 14 decomposed rows — by exactly the two FLEMING ROAD edges whose
        16.56 m span is a perfectly ordinary 6.82 + 2.19 + 7.54 dual
        carriageway. The dual ceiling still applies, inside `decomposed`.

        🔴 **And it outranks `uncrossed` where both fire, though they name
        different numbers.** A partner whose own half measures small inflates
        this row's residual into the non-negative, so `decomposed` can fire on a
        pair one half of which is junk while `uncrossed` reads the span as this
        edge's whole width. The overlap is counted in the report rather than
        assumed empty; a partner that voted back is the stronger evidence, so it
        wins. ⚠️ The region's own numbers argue the other way — every one of the
        report's cross-check disagreements traces to a partner's reading rather
        than to this rule — but flipping the precedence to suit one run's table
        is fitting, and it moves 2 rows of 276. `Q95` records it for the
        assignment to settle.
        """
        if self.decomposed:
            return BASIS_DECOMPOSED
        if self.refused:
            return ""
        if self.two_way:
            # Already whole: `_render_pairs` never pairs a two-way edge, on the
            # ground that decomposing a street into itself is not a split.
            return BASIS_TWO_WAY
        if self.crossing(bounds) == UNCROSSED:
            return BASIS_UNCROSSED
        return ""

    def carriageway_m(self, bounds: WidthBounds) -> float:
        """The width this row licenses, or NaN where it licenses none.

        ⚠️ **Two different measurements behind one number, which is why the
        basis travels with it.** A decomposed row's width is `own_m`, half of a
        span; every other published row's is the span itself. Quoting the two
        as one column without the basis beside it would be `Q57`'s
        generalisation — a property established on one population and read
        across another.
        """
        basis = self.basis(bounds)
        if not basis:
            return float("nan")
        return self.own_m if basis == BASIS_DECOMPOSED else self.median_m


def _away_from_junction(station: Station) -> bool:
    """The shipped station filter: nothing within `--junction-m` of any node."""
    return not station.near_junction


def edge_widths(
    report: Report,
    bounds: WidthBounds,
    *,
    minimum_n: int = 3,
    keep: Callable[[Station], bool] = _away_from_junction,
    agree_m: float | None = None,
) -> list[EdgeWidth]:
    """Per-edge span: the median FIRST, then the refusal.

    🔴 **Order matters, and the obvious order is the wrong one.** Refusing
    stations at `max_m` and then taking a median manufactures a median just
    under the ceiling for an edge most of whose stations escape through a
    junction mouth — a number that looks like a careful reading of a wide street
    and is an average of the crossings beside it. Taking the median over every
    two-sided station and refusing the *edge* on that median cannot do this, and
    it leaves `refused_share` to say how much of the edge was escaping.

    That also gives the `n` exceeds keeps tell at edge level: the edges that have
    a median outnumber the edges published.

    Junction stations are dropped, as everywhere else in this report — a station
    in a junction mouth has no far kerb to find, and it reads as a wide road.

    ⚠️ **`keep` and `agree_m` exist for `Q127`'s variants and nothing else**, and
    their defaults are the shipped rule, which every table above the opening
    section is printed under. `agree_m` refuses an edge resting on exactly two
    stations that disagree by more than it: a median of two is a mean of two
    rays, so the one thing that can stand in for the third station is that the
    two already say the same thing.
    """
    per_edge: dict[int, list[Station]] = defaultdict(list)
    for station in report.spans:
        if keep(station):
            per_edge[station.edge].append(station)

    rows: list[EdgeWidth] = []
    for edge_id, stations in per_edge.items():
        if len(stations) < minimum_n:
            continue
        if (
            agree_m is not None
            and len(stations) == 2
            and abs(stations[0].width_m - stations[1].width_m) > agree_m
        ):
            continue
        widths = [s.width_m for s in stations]
        median = float(np.median(widths))
        own = 2.0 * float(np.median([s.width_near_m for s in stations]))
        rows.append(
            EdgeWidth(
                edge=edge_id,
                median_m=median,
                n=len(stations),
                refused_share=_share_over(widths, bounds.max_m),
                off_centre=float(np.median([s.off_centre for s in stations])),
                source=_dominant(s.width_source for s in stations),
                refused=not bounds.hard_min_m <= median <= bounds.max_m,
                own_m=own,
                candidate=_candidate(stations, bounds),
                own_refused=not bounds.hard_min_m <= own <= bounds.dual_max_m,
                two_way=report.directions.get(edge_id) == BOTH,
            )
        )
    _pair_up(rows, report)
    return sorted(rows, key=lambda row: -row.median_m)


def _candidate(stations: list[Station], bounds: WidthBounds) -> int | None:
    """The edge this one's stations most often found within reach either side.

    Modal rather than nearest-anything: an edge is walked at 4 m stations and a
    junction mouth at one end can hand two or three of them a cross street, so
    taking any single station's answer would let the shortest edges be paired by
    their worst reading. `_dominant` makes the same argument for the publisher.

    ⚠️ **This is where the bearing bar is applied, and it is applied to a
    measurement `survey` already took.** The angle was recorded per station and
    judged nowhere, so sweeping the bar re-reads the same survey rather than
    re-walking the region — which is what makes it mutation-checkable at all.
    """
    votes = Counter(
        station.partner_edge
        for station in stations
        if station.partner_edge >= 0
        and station.partner_offset_deg <= bounds.pair_bearing_tolerance_deg
    )
    return votes.most_common(1)[0][0] if votes else None


def _pair_up(rows: list[EdgeWidth], report: Report) -> None:
    """Resolve mutual pairs and fill each half's residual, in place.

    🔴 **Mutual, and one-way both ways.** `surface.py` measures its pair gap from
    both directions and says why: a one-sided measure lets the two halves
    disagree, and the region's pairs did disagree, by up to 3.9 m. The same holds
    for the pairing itself — an edge that finds a neighbour on either side
    has found *something*, and only the neighbour finding it back says the two
    are halves of one road. A `direction=both` edge is excluded on the far
    stronger ground that it is already a whole carriageway; pairing it would
    decompose a street into itself.

    ⚠️ **The residual is symmetric, `0.5 x (span_A + span_B)`**, for the reason
    `_centreline_gap_m` gives: the two halves are supposed to name the same pair
    of kerbs, so taking either edge's own span would publish two different
    residuals for one median.
    """
    by_edge = {row.edge: row for row in rows}
    for row in rows:
        other = by_edge.get(row.candidate) if row.candidate is not None else None
        if other is None or other.candidate != row.edge:
            continue
        ways = (report.directions.get(row.edge), report.directions.get(other.edge))
        if ways != (FORWARD, FORWARD):
            continue
        row.partner = other.edge
        row.span_disagreement_m = abs(row.median_m - other.median_m)
        row.median_gap_m = 0.5 * (row.median_m + other.median_m) - row.own_m - other.own_m


@dataclass
class LaneVerdict:
    """How the graph's lane counts stand against the spans THIS tool measured.

    🔴 **Split by `lanes_source` since `Q94`, because it stopped being one
    question.** The graph used to carry an authored count on every edge and
    "outside the bracket" meant one thing. Now part of the region carries a
    count the pipeline bracketed off its *own* measurement, and pooling the two
    reports a single number over an authored table and an independent second
    survey — `Q57`'s generalisation, a property established on one population
    and quoted for another.

    ⚠️ **And the two halves are read in opposite directions.** On an authored
    edge, outside-the-bracket is the invented count failing against a
    measurement, which is the finding `Q19` has been narrowing for weeks. On a
    *measured* edge it is the two independent surveys disagreeing about the same
    street — this tool's ray against `pipeline/carriageway.py`'s — which is a
    much stronger statement and must not be diluted into the same total. It is
    reported, never a bar to retune: `Q95` records that the two agree on the
    width to a 5 mm median, so a lane disagreement here is where to go and look.
    """

    too_few: int = 0
    too_many: int = 0
    ambiguous: int = 0
    # The measured half of the two above: edges whose count the pipeline
    # bracketed off its own survey and which this one brackets differently.
    measured_total: int = 0
    measured_disagreeing: int = 0
    # 🔴 **Counted apart from the measured rows, and NOT as disagreement.** A
    # floored count sits above its own bracket by construction — the floor is
    # what puts it there — so folding these into `measured_disagreeing` reports
    # the floor working as two surveys conflicting. Measured when this was
    # written: 88 of 88 measured rows agreed and all 54 "disagreements" were
    # floored ones, which was the whole of the difference.
    #
    # ⚠️ **A pre-schema-11 path since `Q114`, and 0 on any current bundle.** The
    # ETL no longer floors a lane count at all — the floor moved into
    # `RoadGraph.lane_offset`, so those 57 edges publish `measured` and land in
    # the row below, still agreeing. Kept rather than deleted because this tool
    # reads whatever `roadgraph.json` is in `etl/out` and nothing stops that
    # being an older bundle; ⚠️ **the line it prints is conditional on it**, so a
    # current run does not carry a sentence about a population that no longer
    # exists.
    floored_total: int = 0
    # Two-way edges whose bracket is unambiguously odd and at least three, which
    # 3.4.2.7 forbids — a finding about the measurement or the direction field.
    findings: list[tuple[int, float]] = field(default_factory=list)

    @property
    def outside(self) -> int:
        return self.too_few + self.too_many


# The `lanes_source` values a row of turn arrows stated (`Q94`, `Q130`).
ROW_SOURCES = ("arrows", "arrows_unmeasured")


def lane_verdict(rows: list[EdgeWidth], report: Report, bounds: WidthBounds) -> LaneVerdict:
    """Bracket every published edge and count where the graph falls outside."""
    verdict = LaneVerdict()
    for row in rows:
        two_way = report.directions.get(row.edge) == BOTH
        source = report.lanes_source.get(row.edge, "authored")
        # A count a row of arrows resolved is graded before 3.4.2.7 (`Q126`) —
        # `lane_bracket`'s docstring says why — and `two_way=False` is the
        # bracket without the narrowing, as `pipeline/carriageway.py` spells it.
        # `arrows_unmeasured` is a row's count too (`Q130`), on an edge the
        # pipeline licensed no width for.
        low, high = lane_bracket(
            row.median_m, bounds, two_way=two_way and source not in ROW_SOURCES
        )
        published = report.lanes.get(row.edge, 0)
        outside = published < low or published > high
        if published < low:
            verdict.too_few += 1
        elif published > high:
            verdict.too_many += 1
        if source == "floored":
            verdict.floored_total += 1
        elif source != "authored":
            verdict.measured_total += 1
            verdict.measured_disagreeing += int(outside)
        if high > low:
            verdict.ambiguous += 1
        elif two_way and low >= 3 and low % 2:
            verdict.findings.append((row.edge, row.median_m))
    return verdict


def lane_bracket(width_m: float, bounds: WidthBounds, *, two_way: bool) -> tuple[int, int]:
    """How many through lanes a span could hold, as a range.

    🔴 **Never `width / lane_width_m`.** 3.2 m is the authored constant this
    whole question is about, and dividing by it would make the instrument agree
    with the value under test by construction — `Q72`'s tautology, one dimension
    over from the one it was written for. The divisor is TPDM 4.3.9.8's
    published through-lane range instead, so the answer is a bracket and its
    ambiguity is reported rather than resolved by fiat.

    On a two-way edge 3.4.2.7 removes the odd counts from the bracket — a
    two-way single carriageway may not be divided into three lanes, other than a
    climbing lane on a gradient. ⚠️ That narrows an *ambiguous* bracket only. A
    bracket that is unambiguously odd is left standing, because it is then a
    finding about the measurement or the direction field rather than a reading
    to be corrected into agreement.

    ⚠️ **A count a row of turn arrows resolved is graded against the range
    TD's widths allow, before 3.4.2.7 (`Q126`).** The clause's own exception is
    a lane added on one side, and two arrows abreast in one direction of a
    two-way street is that lane painted — so `pipeline/carriageway.py`
    publishes the odd count and a caller grades it against the same range by
    passing `two_way=False`, which is the bracket without the narrowing and
    the spelling that module uses. No second parameter: it would collapse to
    this one, and a knob that provably does invites the gaming the first
    paragraph warns about.
    """
    low = int(width_m // bounds.lane_m[1])
    high = int(width_m // bounds.lane_m[0])
    if two_way and high > low:
        allowed = [n for n in range(low, high + 1) if not (n >= 3 and n % 2)]
        if allowed:
            return min(allowed), max(allowed)
    return low, high


# `pipeline/carriageway.py`'s two-station licence, RESTATED rather than
# imported — a grader that imports the stage's own constants is graded by it,
# which is `_Index`'s argument at a second layer. They must move together.
_AGREEING_STATIONS = 2
_AGREEMENT_PERCENTILE = 90


def shipped_rows(report: Report, bounds: WidthBounds) -> list[EdgeWidth]:
    """The rows the SHIPPED rule licenses: three stations, or two that agree.

    🔴 **This tracks `pipeline/carriageway.py`, and it has to** — `STATION_M` and
    `JUNCTION_M` carry the rule that both surveys walk the instrument's defaults
    *"because two surveys that walk differently cannot be compared and comparison
    is the whole point of keeping the second one"*. `Q128` moved the pipeline's
    floor to two agreeing stations, so this moved with it.

    ⚠️ **The tolerance is derived from the THREE-station rows, never from the
    result.** Deriving it from the rows this returns would let a two-station edge
    widen the bar that admitted it, and the scatter is over edges with three
    stations anyway — so the circularity would be silent rather than visible.

    ⚠️ **Additive by construction**: `edge_widths` reduces every edge the same
    way at either floor, so the two-station read is the three-station one plus
    the pairs that agree. Nothing already licensed can move or be lost, which is
    the same property the pipeline's `_assign` holds on its side.
    """
    three = edge_widths(report, bounds)
    scatter = mouth_noise(report, three)
    if not scatter:
        # A region whose own stations never said what their scatter is has not
        # licensed anything extra. The pipeline's `_agree_m` refuses the same way.
        return three
    agree_m = _percentiles(scatter, (_AGREEMENT_PERCENTILE,))[0]
    return edge_widths(report, bounds, minimum_n=_AGREEING_STATIONS, agree_m=agree_m)


def mouth_noise(report: Report, rows: list[EdgeWidth]) -> list[float]:
    """Mid-block station scatter: |width - median of the edge's OTHER mid-block stations|.

    The floor a reinstated station has to be read against. ⚠️ Leave-one-out, not
    the edge's own median, which contains the station and shrinks its error by
    construction — `Q58`'s trap in the one number the rest of the section is
    graded against.
    """
    readable = {row.edge for row in rows if not row.refused}
    per_edge: dict[int, list[float]] = defaultdict(list)
    for station in report.spans:
        if station.edge in readable and not station.near_junction:
            per_edge[station.edge].append(station.width_m)
    scatter: list[float] = []
    for widths in per_edge.values():
        if len(widths) < 3:
            continue
        for i, width in enumerate(widths):
            others = widths[:i] + widths[i + 1 :]
            scatter.append(abs(width - float(np.median(others))))
    return scatter
