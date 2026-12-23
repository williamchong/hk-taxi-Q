"""The ribbon's shape per station: widths, territory, kerbside and the deck clamps.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from pipeline import surface_region
from pipeline.config import BOTH, RoadSurface
from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.polyline import MIN_SEGMENT_M as _MIN_SEGMENT_M
from pipeline.polyline import boundary, dedupe, mitres, plan_lengths, plan_steps, trim
from pipeline.polyline import point_at as _at
from pipeline.surface_codec import (
    _INSERTED,
    _KERB_LEFT,
    _KERB_RIGHT,
    _KERB_STATION_M,
    _LANE_SPAN_PERCENTILE,
    _RIM_LEFT,
    _RIM_RIGHT,
    _WIDTH,
    MARKING_KERB_ABSENT,
    MARKING_KERB_KINDS,
    MARKING_KERB_NONE,
    MARKING_LANES_FORWARD_MAX,
)
from pipeline.surface_model import _Edge
from pipeline.surface_report import SurfaceReport


def _prepare(
    published: dict,
    style: RoadSurface,
    report: SurfaceReport,
    stations: surface_region.Stations | None = None,
    rail_tolerance_m: float = 0.0,
    lane_min_m: float = 0.0,
    rail_opening_m: float = 0.0,
) -> _Edge:
    """One published edge as a ribbon-in-waiting, half-widths already resolved.

    The widths are computed against the **published** polyline, before `dedupe`
    drops anything, so `report.carriageway` and `roadgraph.json` index alike —
    which is the contract the game reads them under.
    """
    half_widths = _half_widths(published, style)
    rim_left, rim_right, adrift_rims = _deck_rims(published, len(half_widths))
    kerb_left = kerb_right = np.ones(len(half_widths))
    # 🔴 **A level-0 edge with a territory takes its extents AS its rails**
    # (`Q129`, `P3-33c`) — `Q107`'s columns and `Q107`'s clamp, read exactly
    # rather than as a ceiling. A deck rim, where a level-0 edge ever carries
    # one, still cuts: the territory is a 2D plan and the deck is the structure.
    territory = stations is not None and len(stations.vertex_station) == len(half_widths)
    if stations is not None and not territory:
        report.territory_mismatched_edges += 1
    if territory:
        # The rail is the road's running kerb line, not everything the territory
        # reaches: mouths bridged, then bays and bulges opened away. Both only
        # ever narrow, and what they let go of is drawn as area.
        # `kerb_width_m` is the bump bar: two surfaces a kerb apart are one (the
        # reading `_paint_flanks` made until `P3-35e` deleted it), so anything under
        # it is kerb jitter.
        stations = surface_region.opened(
            surface_region.bridged(stations), rail_opening_m, style.kerb_width_m
        )
    # The DECK rims go into the matrix and the territory is laid over them in
    # `_with_territory_stations`, once every station exists; `published_*` below
    # is provisional for a territory edge and `_publish_territory_table` replaces
    # it after the trims.
    if territory:
        at = stations.vertex_station
        table_left = np.minimum(rim_left, stations.left_m[at])
        table_right = np.minimum(rim_right, stations.right_m[at])
    else:
        table_left, table_right = rim_left, rim_right
    # `published["offset_m"]`, never a `.get` default: `read_graph` pins the
    # schema exactly, so any graph this can open carries the field. A default
    # could not fire on valid input and would silently draw every off-grade
    # ribbon back at zero shift on invalid input, which is the one failure it
    # would ever meet.
    shift_m = float(published["offset_m"])
    points = dedupe(
        _with_territory_stations(
            np.column_stack(
                [
                    _polyline(published),
                    half_widths,
                    np.zeros(len(half_widths)),
                    rim_left,
                    rim_right,
                    kerb_left,
                    kerb_right,
                ]
            ),
            stations if territory else None,
            rail_tolerance_m,
        )
    )
    restrictions, kinds, minority_m = _kerbside(published)
    report.kerb_minority_m += minority_m
    # The same clamp the geometry gets, in the frame the manifest publishes.
    # ⚠️ **`half_widths` itself stays UNCLAMPED** — it is the `_WIDTH` column,
    # and `_shape` clamps it against the rims that travel beside it. Clamping it
    # here as well would apply the cut twice, the second time about a centre
    # that is no longer `shift`.
    # ⚠️ **Slid first, off-grade only** (`P3-35g1`): a territory's rails are its
    # extents and never read the shift at all.
    drawn_shift: float | np.ndarray = shift_m
    slid = slide_refused = 0
    if not territory:
        drawn_shift, slid, slide_refused = _slid_onto_deck(
            half_widths, table_left, table_right, shift_m
        )
    drawn_upper, drawn_lower, refused = _clamped_rails(
        half_widths, table_left, table_right, drawn_shift, exact=territory
    )
    if territory:
        report.territory_edges += 1
        report.territory_fallback_stations += refused
    elif np.isfinite(rim_left).any():
        # ⚠️ **Inside this guard, because the log line reads "N of those
        # vertices" against the edge count above it.** An edge whose every
        # vertex is off structure keeps no finite rim, so it is not one of
        # "those" and must not contribute — 0 such edges in this region, and
        # reachable.
        report.deck_rim_off_structure += adrift_rims
        report.deck_rim_edges += 1
        # ⚠️ Counted here and not in `_shape`, because these are the *published*
        # stations — the frame both counters and the manifest are quoted in, and
        # the only one a reader can join against `roadgraph.json`.
        cut = (drawn_upper - drawn_lower) < 2.0 * half_widths - _MIN_SEGMENT_M
        report.clamped_stations += int(cut.sum())
        report.clamp_refused_stations += refused
        report.slid_stations += slid
        report.slide_refused_stations += slide_refused
    lanes, lanes_forward = int(published["lanes"]), _lanes_forward_code(published, report)
    flare = (
        surface_region.flare_m(stations, rail_opening_m, style.kerb_width_m)
        if territory and rail_opening_m > 0.0
        else (0.0, 0.0)
    )
    mouth_half_m = 0.5 * float(np.median(stations.left_m + stations.right_m)) if territory else 0.0
    if territory and lane_min_m > 0.0:
        # 🔴 **A territory is a CEILING on the PAINTED lane count and never a
        # source of one** — `Q114`'s deck rule, for its reason. `lanes` is
        # bracketed off `width_m`, the carriageway; the ribbon is this
        # centreline's SHARE of it, and the markings shader cuts whatever it is
        # handed into `lanes` strips. GLOUCESTER ROAD `e479` is three authored
        # lanes on a 1.4 m share: three 0.45 m lanes. One-sided on purpose — a
        # share wider than its count leaves the count alone — and it moves the
        # mesh only: the graph's `lanes`, the arrow slots and `RoadGraph`'s
        # driving line are the roads stage's and do not move here.
        #
        # ⚠️ **Reduced at a LOW percentile, clear of the mouths, and not at the
        # median** — `carriageway.DECK_WIDTH_PERCENTILE`'s reduction for its
        # reason: paint has to fit nearly everywhere, and half of every edge's
        # stations are narrower than its median by construction. At the median,
        # 146 mid-block vertices still painted a lane under TPDM's narrow end.
        span = stations.left_m + stations.right_m
        reach = mouth_half_m
        clear = (stations.along_m >= reach) & (stations.along_m <= stations.along_m[-1] - reach)
        span = float(np.percentile(span[clear] if clear.any() else span, _LANE_SPAN_PERCENTILE))
        ceiling = max(1, int(span // lane_min_m))
        if ceiling < lanes:
            report.territory_lanes_capped += 1
            lanes = ceiling
            # The split between the two flows is a boundary INSIDE the count.
            if lanes_forward >= lanes:
                lanes_forward = 0
    if territory:
        report.lanes_painted[int(published["id"])] = lanes
    return _Edge(
        points=points,
        shift_m=shift_m,
        published_half_widths=0.5 * (drawn_upper - drawn_lower),
        published_offsets=0.5 * (drawn_upper + drawn_lower),
        territory=territory,
        flare_start_m=flare[0],
        flare_end_m=flare[1],
        stations=stations if territory else None,
        mouth_half_m=mouth_half_m,
        lanes=lanes,
        lanes_forward=lanes_forward,
        direction=published["direction"],
        bus_lane=bool(published["bus_lane"]),
        tram_tracks=bool(published["tram_tracks"]),
        level=published["elevation_level"],
        length_m=float(plan_lengths(points)[-1]) if len(points) > 1 else 0.0,
        kerb_near=kinds[NEARSIDE],
        kerb_off=kinds[OFFSIDE],
        restrictions=restrictions,
    )


def _publish_territory_table(published: dict, edge: _Edge, report: SurfaceReport) -> None:
    """`carriageway[]` for an edge whose rails are its territory (`P3-33c`).

    🔴 **A published vertex inside a junction trim publishes the ribbon's width
    at the TRIM, not its own.** A territory pinches to a wedge between its
    neighbours as it reaches its node, and no ribbon is drawn there — the
    junction is area. Read where it stands, every street's two end vertices
    would publish a road a few centimetres wide, and `clearance`, the fence and
    every registered post read this table as the carriageway. The ribbon's own
    mouth is the nearest thing to what the table meant before: today's end
    vertex publishes a half-width the trim has also cut away.

    After `_assign_trims`, because the trims are that function's own answer. An
    edge too short to draw reads its middle.
    """
    points = edge.points
    along = plan_lengths(points)
    low, high = edge.trim_start_m, float(along[-1]) - edge.trim_end_m
    if high <= low:
        low = high = 0.5 * float(along[-1])
    at = np.clip(plan_lengths(_polyline(published)), low, high)
    rows = np.vstack([_at(points, along, distance) for distance in at])
    upper, lower, _ = _clamped_rails(
        rows[:, _WIDTH], rows[:, _RIM_LEFT], rows[:, _RIM_RIGHT], edge.shift_m, exact=True
    )
    edge_id = int(published["id"])
    report.carriageway[edge_id] = [round(float(half), 3) for half in 0.5 * (upper - lower)]
    report.carriageway_offset[edge_id] = [round(float(mid), 3) for mid in 0.5 * (upper + lower)]
    # 🔴 **And the CORRIDOR beside it, kerb to kerb through every share.** The
    # table above is what is drawn for this centreline, which on a carriageway
    # several centrelines share is its SHARE — and a share is not a width a car
    # is confined to (`Q57`). `clearance` measures its corridor across this one.
    # Never narrower than the ribbon: where no kerb answers inside the ray's cap
    # the reach is the cap, and a run past its rectangle keeps the ribbon's own.
    stations = edge.stations
    if stations is not None:
        left = np.maximum(np.interp(at, stations.along_m, stations.left_kerb_m), upper)
        right = np.maximum(np.interp(at, stations.along_m, stations.right_kerb_m), -lower)
        report.corridor[edge_id] = (
            [round(float(half), 3) for half in 0.5 * (left + right)],
            [round(float(mid), 3) for mid in 0.5 * (left - right)],
        )


def _stations_kept(stations: surface_region.Stations, tolerance_m: float) -> np.ndarray:
    """The stations a straight line between their neighbours cannot stand in for.

    Douglas-Peucker over `(along, left, right)`, both sides judged together, with
    every published vertex and every station where a side changes between kerb
    and share held fixed. HyD's kerbs are polylines, so a territory's extents
    along a straight street are piecewise linear and this keeps the breakpoints.

    🔴 **Not optional.** Every ribbon station is two carriageway triangles and
    four kerb strips, and `_rail_stations`' pruning — what kept the kerbs cheap —
    cannot fire on a rail that moves a centimetre a station. Unpruned, Wan Chai's
    road surface is 226,824 triangles against the 32,177 it replaces.
    """
    count = len(stations.along_m)
    keep = np.zeros(count, dtype=bool)
    keep[stations.vertex_station] = True
    keep[[0, count - 1]] = True
    for kerb in (stations.kerb_left, stations.kerb_right):
        change = np.flatnonzero(np.diff(kerb) != 0.0)
        keep[change] = keep[change + 1] = True
    spans = [
        (low, high) for low, high in zip(*(np.flatnonzero(keep)[i:] for i in (0, 1)), strict=False)
    ]
    while spans:
        low, high = spans.pop()
        if high - low < 2:
            continue
        inner = np.arange(low + 1, high)
        t = (stations.along_m[inner] - stations.along_m[low]) / max(
            stations.along_m[high] - stations.along_m[low], 1e-9
        )
        worst = np.zeros(len(inner))
        for side in (stations.left_m, stations.right_m):
            worst = np.maximum(
                worst, np.abs(side[inner] - (side[low] + t * (side[high] - side[low])))
            )
        if worst.max() <= tolerance_m:
            continue
        split = int(inner[np.argmax(worst)])
        keep[split] = True
        spans += [(low, split), (split, high)]
    return np.flatnonzero(keep)


def _with_territory_stations(
    points: np.ndarray, stations: surface_region.Stations | None, tolerance_m: float = 0.0
) -> np.ndarray:
    """The published polyline with the territory's own stations added to it.

    🔴 **The rim and kerb columns of an added row are the MEASURED values, never
    the lerp `_at` would give.** A straight street is two vertices, both at
    nodes, where a territory pinches to a wedge — interpolating between those is
    a sliver the length of the block, which is why the region stage stations
    every edge at all.

    Every other column is `_at`'s, so an added station lies ON the published
    polyline with the right height and half-width, and the shape, the plan
    length and the mitres are unchanged — `_insert_stations`' own property.
    """
    if stations is None or len(points) < 2:
        return points
    along = plan_lengths(points)
    added = np.setdiff1d(_stations_kept(stations, tolerance_m), stations.vertex_station)
    # Which territory station each row is: the published vertices first, in their
    # own order, then the added ones — the same order the rows are stacked in.
    station = np.concatenate([stations.vertex_station, added])
    if len(added):
        rows = np.vstack([_at(points, along, stations.along_m[index]) for index in added])
        points = np.vstack([points, rows])
    # 🔴 **ASSIGNED, and `min` only against a deck rim.** The first build took
    # `min(lerped rim, measured)` for an added row, and the lerp runs between the
    # two END vertices — the wedges — so it won everywhere and drew BOWRINGTON
    # ROAD 1.2 m wide down the middle of its own 6.5 m territory.
    points[:, _RIM_LEFT] = np.minimum(points[:, _RIM_LEFT], stations.left_m[station])
    points[:, _RIM_RIGHT] = np.minimum(points[:, _RIM_RIGHT], stations.right_m[station])
    points[:, _KERB_LEFT] = stations.kerb_left[station]
    points[:, _KERB_RIGHT] = stations.kerb_right[station]
    # Stable, so a station landing on a published vertex keeps the vertex first.
    order = np.argsort(np.concatenate([along, stations.along_m[added]]), kind="stable")
    return points[order]


def _lanes_forward_code(published: dict, report: SurfaceReport) -> int:
    """The graph's `lanes_forward` in the codec's two bits (`Q126`).

    `published["lanes_forward"]`, never a `.get`, for the reason `offset_m`
    gives above: `read_graph` pins the schema, so the key is there on every
    graph this can open. `null` and a one-way edge both pack to 0 — the shader
    reads 0 as "draw the middle", which is what a one-way edge's `lanes` would
    otherwise say by mistake — and a split the field cannot hold is written as
    0 and counted rather than raised over, so a region with one such road
    still builds.
    """
    forward = published["lanes_forward"]
    if forward is None or published["direction"] != BOTH:
        return 0
    forward = int(forward)
    if forward > MARKING_LANES_FORWARD_MAX:
        report.lanes_forward_unsaid += 1
        return 0
    return forward


def _deck_rims(published: dict, count: int) -> tuple[np.ndarray, np.ndarray, int]:
    """One published edge's deck rims per vertex, an unconstrained pair, and the
    number of rims `Q113` discarded.

    `Q107`. `[left_m, right_m]` in `mitres`' own frame, straight off the graph —
    `roads._reassign` publishes them without a negation because they are
    unsigned reaches already named for their side of travel, and
    `carriageway._rims_at_vertices` says in full why that is not the same
    question as `offset_m`'s sign.

    🔴 **A missing or short list becomes `inf`, which is no constraint at all.**
    Level 0 publishes none and neither do the nine off-grade edges the deck walk
    could not measure, so this is the ordinary case rather than the exceptional
    one. ⚠️ **A LENGTH mismatch takes the same branch rather than raising**, and
    that is deliberate: the rims are per published vertex and so are the
    half-widths, so a disagreement means the graph and this stage disagree about
    the polyline — a state that should draw the ribbon it always drew rather
    than a clamped one built on a mis-aligned array. The count is reported by
    `SurfaceReport.deck_rim_edges`, so it cannot be silent.
    """
    rims = published.get("deck_rim_m") or []
    if len(rims) != count:
        unbounded = np.full(count, np.inf)
        return unbounded, unbounded.copy(), 0
    pairs = np.asarray(rims, dtype=np.float64)
    left, right = pairs[:, 0].copy(), pairs[:, 1].copy()
    # 🔴 **A vertex that is not ON structure has no deck to be cut to (`Q113`).**
    # `carriageway._deck_reach` walks outward from the centreline and reports
    # whatever contiguous slab it finds, and where a ramp descends to grade it
    # finds the last few centimetres of the structure petering out: `e208`
    # FLEMING ROAD's final four vertices published a left rim of **0.100 m**,
    # which is `carriageway.DECK_ACROSS_M` exactly — the smallest non-zero reach
    # that walk can return, meaning the deck was there at the centreline and
    # gone one step later. The clamp took it for a narrow deck and cut the drawn
    # ribbon **5.60 -> 3.15 m**, which `road_markings.gdshader` then painted as
    # two **1.57 m** lanes. Found from the driving seat, twice.
    #
    # ⚠️ **This is `_RIM_LEFT`'s own rule applied to a case it did not
    # anticipate**: absence of a deck is `inf`. A road resting on the ground is
    # as deckless as a road nobody measured, and the graph already says which is
    # which per vertex. It reaches **15 vertices over 4 edges** on this region.
    #
    # ⚠️ **A length mismatch is ignored rather than raised**, for the reason the
    # branch above gives: the two arrays are per published vertex, so a
    # disagreement means the graph and this stage disagree about the polyline,
    # and the honest response is the ribbon that was always drawn.
    on_structure = published.get("on_structure") or []
    if len(on_structure) != count:
        return left, right, 0
    # 🔴 **Counted here and returned, never re-derived by the caller.** The
    # count was taken in `_prepare` under its own guard — `deck_rim_m`'s length
    # rather than `on_structure`'s — so on a graph where the two disagree the
    # report booked discards this function had deliberately not made. A counter
    # describing a population the code did not act on is exactly what the
    # field's own comment exists to detect, so there is one rule behind one
    # guard. It is the rims actually *dropped*: a vertex already carrying `inf`
    # is not a discard.
    adrift = ~np.asarray(on_structure, dtype=bool)
    discarded = int((adrift & (np.isfinite(left) | np.isfinite(right))).sum())
    left[adrift] = np.inf
    right[adrift] = np.inf
    return left, right, discarded


def _add_kerb_stations(edge: _Edge) -> int:
    """Give this edge the stations its restriction boundaries need (`P3-13`).

    ⚠️ **After the trims are assigned, not in `_prepare` where the runs arrive.**
    A boundary under a junction cap is one no marking can be drawn at, and this
    region puts a lot of them there — restrictions start and stop at junctions,
    which is exactly where the ribbon does not reach. Filtering by the drawn
    extent is free and it is the difference between paying for every boundary
    and paying for the ones that show.

    The trims are this stage's own number, so this couples to nothing. ⚠️ The
    *fade* would cut more still and must not be used: `fade_m` is shader tuning
    (`tuning/road_markings.tres`), and an ETL that read it would rebuild the
    city every time someone turned a dial.
    """
    if not edge.restrictions:
        return 0
    low, high = edge.trim_start_m, edge.length_m - edge.trim_end_m
    edge.points, inserted = _insert_stations(
        edge.points,
        (
            bound
            for runs in edge.restrictions.values()
            for run in runs
            for bound in run
            if low < bound < high
        ),
    )
    # Marked here rather than in `_insert_stations`, which stays ignorant of
    # what any column means — it is handed distances and gives back rows.
    edge.points[inserted, _INSERTED] = 1.0
    return len(inserted)


def _kerbside(
    published: dict,
) -> tuple[dict[str, list[tuple[float, float]]], dict[str, int], float]:
    """One edge's no-stopping runs, the kind each side carries, and what that cost.

    ⚠️ **The codec can say one kind per side and the source does not promise
    one.** `TIME_ZONE` separates a 24-hour restriction from a posted-hours one,
    and where a side carries both, the longer wins and the shorter is drawn as
    the wrong line. That is a real error and it is small — **188 m of Wan Chai's
    26,065**, across 9 of 650 covered sides — so it is measured and reported
    rather than designed around. Giving the kind its own per-run channel would
    cost a second byte on every road vertex to fix 0.7% of one region.

    A side with no run at all is `MARKING_KERB_NONE` rather than `ABSENT` when the
    graph published a `kerbside` list, because it is then a positive statement:
    the source was consulted about this kerb and restricts nothing on it. Only a
    city whose graph carries no such list reports `ABSENT`.
    """
    runs = published.get("kerbside")
    if runs is None:
        return {}, {NEARSIDE: MARKING_KERB_ABSENT, OFFSIDE: MARKING_KERB_ABSENT}, 0.0

    extents: dict[str, list[tuple[float, float]]] = {NEARSIDE: [], OFFSIDE: []}
    metres: dict[str, dict[int, float]] = {NEARSIDE: {}, OFFSIDE: {}}
    for run in runs:
        side = str(run["side"])
        start, stop = float(run["from_m"]), float(run["to_m"])
        extents[side].append((start, stop))
        kind = MARKING_KERB_KINDS[str(run["kind"])]
        metres[side][kind] = metres[side].get(kind, 0.0) + stop - start

    kinds: dict[str, int] = {}
    minority_m = 0.0
    for side, votes in metres.items():
        if not votes:
            kinds[side] = MARKING_KERB_NONE
            continue
        # Ties broken by the kind's own code, so a rebuild publishes the same
        # file — the same reason `kerbside.merge_runs` sorts before taking a maximum.
        kinds[side] = max(sorted(votes), key=lambda kind: votes[kind])
        minority_m += sum(votes.values()) - votes[kinds[side]]
    return extents, kinds, minority_m


def _insert_stations(points: np.ndarray, at: Iterable[float]) -> tuple[np.ndarray, np.ndarray]:
    """The polyline with a station added at each given distance along it.

    Returns the merged polyline and the **row indices of the added stations
    within it**, so a caller can mark them without re-deriving where they went.
    Indices rather than a count because the merge is a sort: the new rows are
    interleaved, not appended, and their positions are this function's own
    answer.

    This is what buys the exact V-range. `TEXCOORD_1` is `flat` across a strip
    and `COLOR_0` is interpolated between stations, so an extent written on the
    stations the graph happens to have would ramp over whole city blocks. A pair
    of stations `_KERB_STATION_M` either side of a boundary makes the ramp half
    a metre instead, which is closer than a driver can see the end of a line.

    ⚠️ **Nothing else about the ribbon changes, and that is the property being
    relied on.** The new stations lie *on* the existing polyline, so the shape,
    the plan length and the mitres are all identical — and `_at` interpolates
    every column, so each one arrives with the correct height and half-width
    without this function knowing there is a `_WIDTH` column at all.

    A boundary within half a station's spacing of a vertex the polyline already
    has is skipped: the extent then starts at that vertex instead, which is at
    most `_KERB_STATION_M / 2` out, and the alternative is a quad thin enough to
    collapse in `_Builder.build`.
    """
    empty = np.zeros(0, dtype=int)
    if len(points) < 2:
        return points, empty
    along = plan_lengths(points)
    wanted: list[float] = []
    for bound in at:
        for distance in (bound - _KERB_STATION_M, bound + _KERB_STATION_M):
            if 0.0 < distance < along[-1] and np.abs(along - distance).min() > _KERB_STATION_M / 2:
                wanted.append(distance)
    wanted = sorted(set(wanted))
    if not wanted:
        return points, empty

    added = np.vstack([_at(points, along, distance) for distance in wanted])
    merged = np.vstack([points, added])
    # Stable, so a new station landing exactly on an old one keeps the old one
    # first and the pair stays in the order `mitres` expects.
    order = np.argsort(np.concatenate([along, wanted]), kind="stable")
    # Where each added row ended up: `order` says which source row each output
    # row came from, so the rows drawn from the back of the stack are the new
    # ones. Read off the sort rather than recomputed, for the same reason
    # `_Edge` stores `lip_left` instead of re-deriving it — a second expression
    # for the same thing is a second thing to drift.
    return merged[order], np.flatnonzero(order >= len(points))


def _half_widths(published: dict, style: RoadSurface) -> np.ndarray:
    """Half the drawn carriageway at every station of one published edge.

    Closes `Q23`. Two factors and a blend between them: what this edge is drawn
    at on the street, and what it is drawn at on a deck. Where the two agree —
    every off-grade edge, and every edge of a city that samples no decks — the
    blend is arithmetically inert and this is the constant it always was.

    The taper reaches *backwards* from the structure into the approach, so the
    ribbon is already at its authored width by the time it arrives. Distance is
    measured to the nearest on-structure station in **plan along the edge**, not
    in station counts: `roads.py` resamples a lifted edge at 10 m but leaves the
    source's own vertices in place, so consecutive stations are not evenly
    spaced and counting them would taper a densely drawn curve over a few metres
    and a straight over a hundred.

    🔴 **`structure_bounded` is published and deliberately NOT read here, and
    that is a measured decision rather than an omission (`Q19`, 2026-08-30).**
    Schema 8 adds a second per-station flag saying a station has structure
    standing *beside* it at bumper height — the case `on_structure` cannot see,
    because it is height provenance and an approach ramp sampled off the terrain
    reports every station off structure. Narrowing on the union was built,
    validated and **measured**: 43 edges narrowed, 0 widened, and the region's
    overhang p50 fell 1.59 → 1.55 m.

    ⚠️ **It was refused because it made the city less drivable, not because it
    was wrong.** Where the centreline is itself inside the wall, the clear
    asphalt is a strip *off* the centre — `e55`'s was 4.49 m off it inside a
    12.48 m ribbon — and narrowing to the surveyed 5.57 m puts that strip
    outside the ribbon. `carriageway_occupancy.py` read `e55` 2.00 → **0.00 m**,
    `e398` 2.50 → 0.00 and `e788` 0.48 → 0.00. Narrowing **exposes** `Q19`'s
    centreline defect rather than fixing it, which is what that entry has said
    since 2026-08-21 about `lanes`, `width_m` and the floor: no width rule moves
    a centreline.

    ⚠️ **So do not "finish the job" by reading the flag here.** The flag's
    consumer is whatever moves or refuses a centreline; until that exists,
    reading it trades invented asphalt for an impassable interchange. The
    metres are still reported, from `_on_structure_length_m`, so the population
    stays visible without being acted on.
    """
    level = published["elevation_level"]
    limit = published["speed_limit_kph"]
    width = published["width_m"]
    at_grade = style.drawn_width_m(width, limit, elevation_level=level)
    on_deck = style.drawn_width_m(width, limit, elevation_level=level, on_structure=True)

    flags = np.asarray(published["on_structure"], dtype=bool)
    if at_grade == on_deck or not flags.any():
        return np.full(len(flags), at_grade / 2.0)

    along = plan_lengths(_polyline(published))
    gap = np.abs(along[:, None] - along[flags][None, :]).min(axis=1)
    # A zero taper is the literal reading — width changes at the boundary and
    # nowhere else — and it has to stay reachable rather than dividing by zero,
    # because it is what a city with a hard kerb line beside its viaducts wants.
    blend = (gap <= 0.0) if style.structure_taper_m <= 0.0 else 1.0 - gap / style.structure_taper_m
    blend = np.clip(blend, 0.0, 1.0)
    # ⚠️ **The blend runs between the two DRAWN widths, not between two floors.**
    # Interpolating the floors and taking `max` once at the end would hold a road
    # already wider than the floor at its own width for the whole taper and then
    # step it, which is the jog `structure_taper_m` exists to remove.
    return (at_grade + (on_deck - at_grade) * blend) / 2.0


def _on_structure_length_m(published: dict, key: str) -> float:
    """Metres of this edge's centreline under one structure flag, if it is level 0.

    `Q23`'s measurement, reproduced by the stage that acts on it, and `Q19`'s
    beside it — one function because the two are the same reduction over
    different flags, and writing it twice would let the halves drift into
    reporting incomparable lengths. Level 0 only: an off-grade edge is on
    structure along its whole length by definition and counting it would bury
    the number this exists to report.

    The trapezoid rule on the flag — a segment counts fully when both its ends
    are flagged and half when one is. A flag is a property of a station and
    length is a property of what lies between two of them, so some rule has to
    bridge the two; this one is symmetric, and it cannot report a length for an
    edge with no flag set at all.
    """
    if published["elevation_level"] != 0:
        return 0.0
    flags = np.asarray(published.get(key) or [], dtype=float)
    if len(flags) < 2 or not flags.any():
        return 0.0
    steps = plan_steps(_polyline(published))
    return float((steps * 0.5 * (flags[:-1] + flags[1:])).sum())


def _polyline(published: dict) -> np.ndarray:
    return np.asarray(published["polyline"], dtype=np.float64)


def _slid_onto_deck(
    half: np.ndarray, rim_left: np.ndarray, rim_right: np.ndarray, shift: float
) -> tuple[np.ndarray, int, int]:
    """The shift per station, slid back onto the deck where the ribbon hangs off
    one rim and the other side has room; how many slid; how many were refused.

    `P3-35g1`. `shift` is the median of the deck walk's offsets, one number for
    a deck whose middle wanders 4 to 7 m along nearly every off-grade edge, and the
    clamp cuts per station against it. `e364` is the case that named this
    (`Q116`): its far half, over Causeway Bay's structure, drags the median to
    -2.9 m and the near half was cut 3.35 → 2.05 m on a deck whose rims never
    moved. The ribbon is carried back by its overhang and the clamp then cuts
    whatever hangs off the far rim — so where the deck is narrower than the
    paint this changes nothing, and nowhere does it widen anything.

    🔴 **It never reads the deck's MIDDLE, and that is the line `Q103` drew.**
    A per-vertex offset fitted to the structure centres the paint on whatever
    contiguous slab lies at ribbon height, which at an interchange is not this
    carriageway. Here the published offset stays the ribbon's intent and a
    station that fits its deck where it stands does not move at all.

    🔴 **Three refusals, none of them a knob.**

    * A rim that is `inf` — no deck, or `Q113`'s off-structure discard — has no
      edge to come back from and no room that means anything. Level 0 never
      reaches here; this is what keeps a half-measured station still.
    * A ribbon **wholly off** its deck is `_clamped_rails`' crossing fallback
      and stays that: a slide that carries paint a ribbon's width to reach a
      slab is chasing another structure.
    * **A deck that would hold this ribbon twice is somebody else's as well**
      (`Q103`'s `e208`: 7.9 m read under a 5.60 m ribbon beside 24 m of
      interchange). Refused and counted. Swept on both regions the count of
      slides kept runs 238 / 258 / 274 / 302 over 1.25x / 1.5x / 2x / 3x — no
      cliff to sit beside, which is what a derived bar needs.
    """
    upper, lower = shift + half, shift - half
    over_left, over_right = upper - rim_left, -rim_right - lower
    measured = np.isfinite(rim_left) & np.isfinite(rim_right)
    on_deck = (np.minimum(upper, rim_left) - np.maximum(lower, -rim_right)) > _MIN_SEGMENT_M
    # The two are exclusive: hanging off one rim is having no room on that side.
    left = measured & on_deck & (over_left > 0.0) & (over_right < 0.0)
    right = measured & on_deck & (over_right > 0.0) & (over_left < 0.0)
    shared = (rim_left + rim_right) > 4.0 * half
    refused = (left | right) & shared
    # By the overhang and no less: where the room is shorter than that, the clamp
    # cuts what then hangs off the far rim and the drawn interval is the same.
    slide = np.where(left & ~shared, -over_left, 0.0) + np.where(right & ~shared, over_right, 0.0)
    return shift + slide, int((slide != 0.0).sum()), int(refused.sum())


def _clamped_rails(
    half: np.ndarray,
    rim_left: np.ndarray,
    rim_right: np.ndarray,
    shift: float | np.ndarray,
    *,
    exact: bool = False,
) -> tuple[np.ndarray, np.ndarray, int]:
    """The two rails, cut back to the deck's own edges where there is one.

    `Q107`. The ribbon wants to run `[shift - half, shift + half]`; the deck
    runs `[-right, +left]`. Where the paint reaches past the structure it is cut
    to it, per station, on each side independently — which is the whole of the
    fix, because `width_m` and `offset_m` are one number each for a deck that
    changes width along its length (`Q103` measured per-edge `over p50` getting
    *worse* on 22 of 35 edges for exactly that reason).

    🔴 **It cuts and never extends.** `min`/`max` against the ribbon's own rails
    means a deck WIDER than the paint changes nothing — the clamp cannot invent
    carriageway, which is `Q54`'s rule and the reason this is licensed at all.
    `Q105` priced it as paint and explicitly not as a width: `width_m` does not
    move here, and a deck rim is one contiguous run of structure that at an
    interchange is not this carriageway's.

    🔴 **A station whose rails would cross keeps the ribbon it had.** That is
    the fallback `Q105` said any build owes: where the drawn ribbon lies wholly
    off its own deck the clamp has no answer — `upper < lower` is a carriageway
    of negative width — and inventing one by collapsing to zero would put a hole
    in the road. It reads **0 in this region**, which is a measurement and not a
    construction: the shift is a per-edge median while the rims are local, so a
    station can reach it, and
    `test_crossing_rails_keep_the_unclamped_ribbon_and_are_counted` is what says
    the counter is not stuck. A rise is a finding to go and look at.

    ⚠️ **Absence of a deck is `inf`** (see `_RIM_LEFT`), so every level-0 edge
    takes the untouched branch by arithmetic rather than by a test.

    ⚠️ **Plain arrays rather than the points matrix, because it is applied
    TWICE** — to the ribbon's own stations for the geometry, and to the
    published vertices for `roadsurface.json`'s table. Those are different
    polylines (`dedupe` drops stations, `_add_kerb_stations` inserts them), and
    a second expression of this arithmetic for the manifest is a second thing to
    drift from the road it claims to describe.

    🔴 **THREE things it deliberately does not reach, recorded rather than
    quietly left (`Q107`).** Each needs rim data at a station the deck walk
    refuses, so none is fixable by moving this function:

    * **The junction caps.** `end_half_width_m` reads the unclamped `_WIDTH`, so
      `_assign_trims`' radius and `_through_corners`' arms are sized before the
      cut and the cap hull can re-draw paint the clamp removed. The hull only
      ever grows, so it will.
    * **The ends of every clamped edge.** `carriageway._stations` skips stations
      within `JUNCTION_M` of a node, so an edge's first and last few metres
      publish no rim and `np.interp` flat-extrapolates the nearest one inward —
      and a deck normally *flares* at a junction, so the ends are over-cut in
      exactly the place the caps are drawn uncut.
    * **The kerb and its lip**, drawn at `± kerb_width_m` outside the clamped
      rails, so 0.5 m of kerb block still overhangs at every clamped station.
      ⚠️ **No instrument can see it**: `overhang.py` and `deck_margin.py` both
      read the carriageway half-width from the manifest, which is now the
      clamped one.
    """
    if exact:
        # 🔴 **`exact` is `P3-33c`'s and it is the one place this EXTENDS.** The
        # rims are then the edge's territory — the carriageway a publisher drew,
        # nearest this centreline — and the rails ARE those, wider than
        # `width_m` as readily as narrower. That is not `Q54`'s invented
        # carriageway: the invented number here is `half`, and it is what yields.
        # A station with no territory (a run past its region's rectangle, `Q116`)
        # has rims of zero, crosses, and keeps the plain ribbon below.
        upper = np.where(np.isfinite(rim_left), rim_left, shift + half)
        lower = np.where(np.isfinite(rim_right), -rim_right, shift - half)
    else:
        upper = np.minimum(shift + half, rim_left)
        lower = np.maximum(shift - half, -rim_right)
    # ⚠️ **`_MIN_SEGMENT_M` and not zero.** Rails that merely touch leave a
    # zero-width quad, which `_Builder.build` collapses and which reads as a
    # gap in the collider rather than as a narrow road.
    crossed = (upper - lower) <= _MIN_SEGMENT_M
    if crossed.any():
        upper = np.where(crossed, shift + half, upper)
        lower = np.where(crossed, shift - half, lower)
    return upper, lower, int(crossed.sum())


def _shape(edge: _Edge, style: RoadSurface) -> None:
    """Trim the edge back from its junctions and offset what is left."""
    points = dedupe(trim(edge.points, edge.trim_start_m, edge.trim_end_m))
    if len(points) < 2:
        return
    edge.ribbon = points
    edge.offsets = mitres(points)
    half = points[:, _WIDTH]
    # `mitres` is left of travel and `shift_m` is published in that same frame
    # (`roads.Edge.offset_m`), so it adds to both sides — carrying the ribbon
    # bodily across without changing its width. `boundary` takes a signed
    # distance, so the right-hand side is `-half + shift` rather than
    # `-(half + shift)`; the kerb lips ride along with the sides they belong to.
    shift: float | np.ndarray = edge.shift_m
    if not edge.territory:
        # The counts are dropped for the reason the clamp's is, below.
        shift, _, _ = _slid_onto_deck(half, points[:, _RIM_LEFT], points[:, _RIM_RIGHT], shift)
    # ⚠️ The refusal count is dropped here on purpose: `_prepare` already
    # counted it over the published stations, and adding the ribbon's own — a
    # different polyline, after `dedupe` and `_add_kerb_stations` — would report
    # one quantity twice under one name.
    upper, lower, _ = _clamped_rails(
        half, points[:, _RIM_LEFT], points[:, _RIM_RIGHT], shift, exact=edge.territory
    )
    if edge.territory:
        # A side that ends in another territory is asphalt, not a kerb. Set here
        # and left alone by `_hide_buried_kerbs`: territories cannot overlap, so
        # there is nothing for a kerb to be buried under.
        # ⚠️ One flag per QUAD, which is `_runs`' unit and not a station's: a
        # quad keeps its kerb where both stations it spans end at one.
        kerb_left, kerb_right = points[:, _KERB_LEFT] >= 0.5, points[:, _KERB_RIGHT] >= 0.5
        edge.kerb_left = kerb_left[:-1] & kerb_left[1:]
        edge.kerb_right = kerb_right[:-1] & kerb_right[1:]
    edge.left = boundary(points, edge.offsets, upper)
    edge.right = boundary(points, edge.offsets, lower)
    edge.lip_left = boundary(points, edge.offsets, upper + style.kerb_width_m)
    edge.lip_right = boundary(points, edge.offsets, lower - style.kerb_width_m)
