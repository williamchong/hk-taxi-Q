"""Published road centrelines to a drivable graph (`P1-3`).

Reads the road network geodatabase a previous fetch cached, clips it to the
region, snaps shared endpoints into nodes, and writes `roadgraph.json` per the
contract in `docs/ARCHITECTURE.md`.

Three properties of the source shape everything here, all of them measured
rather than assumed — see `docs/DATA_SOURCES.md`:

- **Endpoints coincide exactly.** Centrelines that meet share a vertex to full
  float precision, and the nearest *distinct* pair of endpoints in the region is
  2.26 m apart. So nodes are found by exact coordinate identity, and there is no
  snapping tolerance to tune or to get wrong.
- **Grade separation must not split nodes.** Every endpoint in the region where
  two `ELEVATION` levels meet is a ramp touching down. Keying nodes on the level
  as well as the position severs the elevated network from the ground one.
- **The geometry is wildly over-densified in places.** One 51.7 m centreline
  ships 54,330 vertices. Simplification is a correctness measure for `P1-4`, not
  a size optimisation.

Nothing here knows a Hong Kong fact: layer names, column names, direction codes
and lane policy all arrive from `config/hong_kong.yaml`.
"""

from __future__ import annotations

import argparse
import itertools
import logging
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from pipeline import carriageway, gdb, kerbside
from pipeline.buildings import Placement, read_sheet
from pipeline.config import (
    BACKWARD,
    BOTH,
    FORWARD,
    Config,
    RoadNetwork,
    SourceLayer,
    StreetClass,
    load_config,
)
from pipeline.crs import GameTransform, PlanExtent, inside_plan, transformer
from pipeline.documents import read_document, round_position, write_document
from pipeline.fetch import cached_source, source_reads
from pipeline.road_heights import (  # noqa: F401
    _bridge_uncovered,
    _deck_heights,
    _descend,
    _follow_ground,
    _from_terrain,
    _heights,
    _land_on_street,
    _Landing,
    _levels_at_node,
    _lifted_heights,
    _measured,
    _node_heights,
    _Raised,
    _ramp_down,
    _ramp_ends,
    _shaped,
    _structure_bounded,
)
from pipeline.road_model import (  # noqa: F401
    _JOIN_EPSILON_M,
    Edge,
    Node,
    TurnRestriction,
    _close,
    _Counts,
    _Deck,
    _Pending,
    _perpendicular_distance,
    _segment_inside,
    _Surfaces,
    clip,
    resample,
    resample_anchored,
    simplify,
    simplify_mask,
)
from pipeline.terrain import HeightField

log = logging.getLogger(__name__)

ROADGRAPH_NAME = "roadgraph.json"
# 2 since `P2-7`: an off-grade polyline's `y` is sampled from the structure the
# road is built on, so it varies along an edge instead of being one flat offset
# per level. No field was added or removed — what changed is what the numbers
# mean, which is exactly the change a consumer cannot detect for itself.
#
# 3 closes `Q23`, and this one *does* add a field: `on_structure`, per vertex.
# Schema 2 lifted 16 level-0 edge ends onto the ramps they sit on but had no way
# to say so, and `elevation_level` cannot stand in for it — a road becomes a
# bridge partway along an edge, not at an edge boundary. Nor can `y`: with
# `ground: terrain` an at-grade hill road reaches 49 m. Only this stage knows,
# at the moment it lifts them.
#
# 4 closes `Q54`, and adds a field for the same reason 3 did: `kerbside`, the
# runs of each edge the published no-stopping layer restricts. `P3-12` painted a
# double yellow on every kerb in the region because the graph had no way to say
# where one belongs, and no attribute already here stands in for it — the layer
# joins by geometry rather than by key (`pipeline/kerbside.py`), so only a stage
# holding both it and the finished edges can answer.
# 5 closes the width half of `Q95`, and it bumps because a consumer would be
# *wrong* to keep its old interpretation rather than merely see different bytes.
# `width_m` was `lanes x lane_width_m` on every edge — an identity a reader
# could invert to recover a lane count — and on the edges the publishers span it
# is now a measurement, so that inversion silently returns a number the graph
# never claimed. `width_source` is what says which of the two a given edge
# carries; `lanes` itself is untouched and still authored (`Q94`).
# 6 closes `Q94`, and it is 5's own sentence coming due: `lanes` is no longer
# untouched. Where the measured `width_m` resolves under TPDM 4.3.9.8's
# 3.0-3.65 m through-lane range it is a *reading* rather than authored policy,
# and a consumer treating every count as policy keyed on the speed limit would
# be **wrong** — not merely looking at different bytes, which is hard rule 5's
# test. `lanes_source` says which of `authored`, `measured`, `floored` or
# `arrows` an edge carries. ⚠️ It is a strict subset of the measured widths:
# what neither TD's range nor a row of turn arrows resolves keeps the authored
# count.
# 7 adds `width_publisher`, and it bumps because schema 6 shipped a claim that
# had quietly stopped being true. Through schema 5 every measured `width_m` was
# kerb-to-kerb, read off a line publisher. Schema 6's third publisher draws the
# maintained carriageway as an *area* and carves traffic islands, run-ins and
# car parks out of it, so on the edges it answered `width_m` is the trafficable
# surface instead — p10 **-3.39 m** apart across this region. A consumer reading
# schema 6 as one homogeneous population is **wrong**, which is hard rule 5's
# test; this field is what lets it separate them. ⚠️ Empty where authored.
#
# 8 closes half of `Q19`'s structure half, and adds `structure_bounded`, per
# vertex. Schema 7 could say where a station's height came *from* and had no way
# to say what stands *beside* it, and `on_structure` cannot stand in for the
# second: it is height provenance, so an approach ramp walled on both sides but
# sampled off the terrain reports every station off structure. `e233`, `e55` and
# `e398` do exactly that, and `surface.py` drew them at the 10.24-12.48 m floor
# over surveyed carriageways of 5.42, 5.57 and 6.66 m. Nor can `y`,
# `elevation_level` or `width_m` recover it. A consumer that keeps reading
# `on_structure` as "is this carriageway bounded" is **wrong** about the whole
# Wan Chai Interchange, which is hard rule 5's test.
#
# 9 adds `offset_m` and `offset_source` (`Q103`), and it bumps on hard rule 5's
# test rather than because bytes moved. 🔴 **The drawn ribbon is no longer
# centred on the published centreline.** Off-grade it is shifted onto the deck
# it is actually built on, by up to 4.90 m, so a consumer reconstructing a kerb
# as `polyline ± width_m / 2` — which is what every reader could do through
# schema 8 — is now **wrong** about the whole elevated network. Nothing else in
# the document says so: `width_m` gives the size and only this gives the place.
# ⚠️ The centreline itself is untouched (`Q54`); what changed is the claim that
# the paint is centred on it.
# 10 adds `deck_rim_m` (`Q107`): per **vertex**, `[left_m, right_m]`, how far
# the deck reaches either side of the published centreline in
# `surface.mitres`' LEFT-of-travel frame — so the structure occupies
# `[-right_m, +left_m]` there. 🔴 **`width_m` and `offset_m` are the median of
# the sum and of the difference of exactly these**, and a median cannot fit a
# deck that changes width along its length: `Q103` measured per-edge `over p50`
# getting *worse* on 22 of 35 edges for that reason. A consumer that keeps
# reading `width_m` as the whole story is not wrong about the size, it is wrong
# about where the structure ENDS — which is hard rule 5's test, and it is the
# difference between paint on a deck and paint over air.
# ⚠️ Present only on the off-grade edges the deck walk measured, and `[]`
# elsewhere; a reader must fall back to `width_m` / `offset_m`, which is what
# every edge without it has always been.
# 11 is `Q114`, and it changes no field at all — it withdraws a guarantee and
# widens a vocabulary. Both halves are about `lanes`.
# 🔴 **`lanes` can be 1.** Through schema 10 a measured single lane was
# published as **two**, so every consumer could take `lanes >= 2` for granted —
# and one did: `RoadGraph.lane_offset` returns 0 at a count of one, which puts
# the nearside lane centre on the centreline, the one place on the network a
# wheel must not go. A reader keeping schema 10's assumption is not looking at
# different bytes, it is driving down the seam, which is hard rule 5's test. The
# floor now lives in that consumer as `LANE_FLOOR`, so the driving line is
# unchanged and the published count is the measurement. `lanes_source` loses
# `floored` with it and those 57 edges read `measured`.
# 🔴 **And `lanes` is capped by the deck an off-grade edge stands on**, with
# `lanes_source: deck_capped` saying where that bit — a fourth value a consumer
# enumerating schema 10's set would not know. ⚠️ **A refusal and never a
# reading**: no turn arrows are painted on a bridge deck and the line
# publishers' 2D rays find the street underneath, so the deck licenses no lane
# count — only the ceiling that paint cannot be wider than the structure it is
# painted on, which is `Q107`'s own licence for cutting the ribbon to
# `deck_rim_m`. A count the deck can hold is left exactly as authored, and 8 of
# this region's 36 deck edges sit *below* their ceiling untouched.
# ⚠️ **`width_m` does NOT move in either half.** A lane count is not a width
# (hard rule 4), and the drawn ribbon is `max(width_m, floor)` either way.
#
# 13 adds `lanes_forward` (`Q126`): how many of `lanes` carry the edge's own
# direction, so a consumer knows where a two-way road's two flows meet. Through
# schema 12 every consumer put that at `lanes / 2` — `road_markings.gdshader`
# drew the centre line there — and on a two-way street the arrows resolve to
# three lanes (two forward, one back) that line runs down the middle of the
# right-turn lane, which is hard rule 5's test: not different bytes but a wrong
# reading. `null` where the split is not known — a two-way edge with an odd
# count and no row of arrows to say which side the extra lane is on — and a
# consumer falls back to the middle it always assumed. `lanes` on a one-way
# edge, so the field is total. ⚠️ **No geometry moves and no driving line
# moves**: `RoadGraph.lane_offset` is a function of the count alone, and the
# nearside lane of either flow sits the same distance off the centreline
# whichever side the extra lane is on.
# 12 since `P5-7e` (`Q116`): the cut moved from the rectangle to the graph. A
# feature crossing into a declared neighbour is kept whole and owned by the
# region holding its travel-start vertex; every edge carries `source_id` and
# `run`, the identity a consumer merging two regions dedupes on; and the
# non-owner publishes its copy under a SEPARATE top-level `foreign_edges` list,
# each flagged `foreign: <owner>`. `id` stays the read ordinal on both lists, so
# `edges` keeps every id it had and gains gaps where a run turned foreign —
# `e207`, `e233` and the carve list mean what they meant, and no consumer
# indexed by position (checked: every reader keys a dict on `id`).
# 🔴 **A separate list rather than a flag on `edges`, so every reader of
# `edges` is inert by construction** — nineteen stages and tools iterate that
# list, and a flag each of them had to honour would be nineteen places to draw
# a road nobody owns. `turn_restrictions` may name a foreign id, because the
# region owning the pivot node publishes the turn and one arm may be the
# neighbour's road. Bumped because a consumer merging two graphs would be
# wrong to treat `id` as identity.
#
# 14 (`Q128`): `width_source` gains a FIFTH value, `hyd_strip`, and every
# edge gains `width_confirmed_by`. Bumped on hard rule 5's own test — a
# consumer treating the source set as closed is *wrong*, not merely reading
# different bytes, and `tools/centreline_error.py` reads it as an allowlist
# that refuses an unknown value rather than pricing it.
#
# 15 (`Q130`): `lanes_source` gains `arrows_unmeasured` — a row of two or more
# turn arrows abreast RAISING the count on an edge whose width the survey did
# not license, so the width beside it is `authored`. Bumped because schema 14
# guaranteed the opposite: every `lanes_source` other than `authored` and
# `deck_capped` stood on a measured width — `verify_road_graph.gd` asserted
# exactly that — and a consumer reading a non-authored count as a reading of
# `width_m` is now *wrong* on these edges, not merely reading different bytes.
ROADGRAPH_SCHEMA = 15

# `Node.kind` in the data contract. Degree three or more is somewhere a
# driver can choose; anything else is a road continuing or stopping.
JUNCTION = "junction"
ENDPOINT = "endpoint"

# Endpoints are rounded to this many decimal places before being compared —
# millimetres. Anything from roughly a millimetre to a metre gives the identical
# graph, because the nearest *distinct* pair of endpoints in the region is
# 2.26 m apart, so this is not a tolerance that needs tuning.
#
# It does have to be at least this coarse. Two of the region's endpoint clusters
# differ in the last few bits and agree only once rounded: at a tenth of a
# millimetre they split into separate nodes, which silently disconnects
# Johnston Road at Fenwick Street and drops the turn restriction there.
_SNAP_DECIMALS = 3

# Leading integer of a speed-limit string. The source writes "70 km/h", and the
# units are not guaranteed to be spelled the same way twice. Anchored, so a
# label like "Route 4, 70 km/h" is rejected rather than read as 4 km/h.
_LEADING_INTEGER = re.compile(r"\s*(\d+)")


@dataclass
class RoadReport:
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    # The neighbour-owned runs this region publishes for the join (`P5-7e`):
    # drawn by nothing, measured by nothing, there so a boundary junction keeps
    # its mouth and a merged graph has its handover edge.
    foreign_edges: list[Edge] = field(default_factory=list)
    turn_restrictions: list[TurnRestriction] = field(default_factory=list)
    # Owned runs that reach past this region's own rectangle into a neighbour,
    # and runs read within the reach that never touch this region at all.
    owned_crossing: int = 0
    margin_dropped: int = 0
    # Owned-run vertices outside the read extent: stations no source covered,
    # so a width or height there is the fallback and not a reading (`Q54`).
    stations_beyond_reach: int = 0
    # Ownership decided by the clip rectangle rather than the geodetic box —
    # only reachable on the floored outer strip, and asserted never on an
    # internal line.
    owner_fallback: int = 0
    # Turns resolved on both arms but whose pivot node another region owns.
    turns_foreign_pivot: int = 0
    # Centreline parts read, and how many the region boundary left nothing of.
    # The geodatabase's spatial filter selects on bounding box, so a long
    # feature can be selected without ever entering the region.
    read: int = 0
    clipped: int = 0
    # Turns whose two edges both survived clipping but share no endpoint.
    turns_unresolved: int = 0
    # Vertices before and after simplification, and how many fell outside the
    # terrain. All three are the numbers a silent regression would show up in.
    #
    # ⚠️ Since `P2-7` the first two are commensurable with each other but not
    # with the third: `vertices_off_terrain` is counted over the *resampled*
    # stations, so lowering `deck.resample_m` raises it with no regression
    # behind it. `Q24` added a third population to it, so the denominator is
    # `vertices_kept + vertices_added + vertices_followed`.
    vertices_read: int = 0
    vertices_kept: int = 0
    vertices_off_terrain: int = 0
    # `P2-7`'s half of that, and the reason it needs any. The failure this stage
    # can now have is a *quiet* one — a deck sample that never happens leaves
    # the ribbon on the old flat offset and produces a graph that is entirely
    # well-formed, so these are the only place it shows.
    #
    # `vertices_sampled` is stations where the structure answered *directly* and
    # the terrain gate accepted it. The rest of a sampled edge is interpolated
    # between those, so it is a floor on how much of the ribbon is measured
    # rather than a count of it. `vertices_added` spans both the off-grade edges
    # and the lifted level-0 ones, which no other counter here does.
    vertices_added: int = 0
    vertices_sampled: int = 0
    vertices_gated: int = 0
    edges_sampled: int = 0
    ends_lifted: int = 0
    # Lifted ends walked on past a touch of the ground, and let down from a
    # structure that stops in the air (`Q336`).
    ends_carried_on: int = 0
    ends_let_down: int = 0
    ends_not_let_down: int = 0
    # `Q90`'s, and they partition one population: off-grade edge ends whose
    # structure stops before the node. `touchdown_grade_pct` is recorded over
    # the first two, so `len(...) == ends_descended + ends_over_grade` and `n`
    # exceeding `ends_descended` is what says the distribution is not confined
    # to the cap by construction — `Q58`'s `drawn_gauge_m` trap, which
    # `arrows.py` and `roadmarks.py` have each been corrected for.
    #
    # ⚠️ `ends_no_target` is the third and it is deliberately OUTSIDE that
    # distribution: an end with no terrain to measure from has no grade, and
    # appending one would be inventing the number the other two are graded on.
    # It is counted rather than dropped because a refusal this change cannot see
    # is the exact failure the two above are written against — review found it
    # holding the identity true by never reaching the list.
    ends_descended: int = 0
    ends_over_grade: int = 0
    ends_no_target: int = 0
    touchdown_grade_pct: list[float] = field(default_factory=list)
    # Off-grade edges the structure covers nowhere, and how many of them
    # `_bridge_uncovered` drew between the roads at their two ends rather than
    # on the level's flat offset. The rest keep the offset and are the
    # population a reader should go and look at.
    edges_uncovered: int = 0
    edges_bridged: int = 0
    # `P4-3`'s, `_land_on_street`: street ends raised to meet a deck that stops
    # above them, with the lift each took, and the ends whose run out at the
    # cap's grade does not meet the street's own profile inside the edge.
    ends_landed: int = 0
    ends_unlanded: int = 0
    landed_lift_m: list[float] = field(default_factory=list)
    # `Q24`'s, on the at-grade edges the two counters above never reach.
    #
    # ⚠️ `edges_followed` counts edges that took the path, **not** edges that
    # gained a station. Those are wildly different populations — 721 against
    # 217 — because the whole point of the thinning is that a flat street keeps
    # nothing. Copying `edges_sampled`'s `> 0` idiom to here would report a
    # third of the region and call it "edges that follow the ground".
    #
    # `vertices_offered` is the denominator `tolerance_m` moves, and without it
    # `vertices_followed` is a number with nothing to compare against.
    vertices_followed: int = 0
    vertices_offered: int = 0
    edges_followed: int = 0
    # `Q23`'s counter, and the one `surface.py` narrows against. Not derivable
    # from `vertices_sampled`: that counts stations the structure answered
    # *directly*, while this counts stations published as resting on it — which
    # includes everything an interpolated deck spans.
    vertices_on_structure: int = 0
    # `Q19`'s counter, and — unlike the one above — the one `surface.py`
    # deliberately does **not** narrow against. `_half_widths` records why the
    # narrowing this would license was built, measured and refused.
    # ⚠️ **Reachable at zero and at the full station count**, which is how it is
    # tested: `Q72`'s tautology was a counter that read 0 because no
    # configuration could make it anything else. Drop the probe and this reads 0;
    # widen `bound_high_m` past a storey and it approaches every station in the
    # region. Neither is a bar — a *moving* count is a finding to go and look at.
    vertices_structure_bounded: int = 0
    components: list[int] = field(default_factory=list)
    # `P3-13`'s counters. `None` for a city whose sources carry no no-stopping
    # layer, which is not the same as one that carries an empty one.
    kerbside: kerbside.KerbsideReport | None = None
    # The street hierarchy's join: edges per class, and the two ways an edge
    # goes unclassed — no street code on it, or no same-code segment in reach.
    street_classes: dict[str, int] = field(default_factory=dict)
    street_no_code: int = 0
    street_no_segment: int = 0
    # `Q95`'s counters. `None` for a city whose file transcribes no design
    # manual, which is not the same as one whose survey measured nothing.
    carriageway: carriageway.CarriagewayReport | None = None

    @property
    def connectivity(self) -> float:
        """Share of nodes in the largest connected component."""
        return max(self.components) / sum(self.components) if self.components else 0.0

    def add(self, counts: _Counts) -> None:
        """Fold one edge's tally in."""
        self.vertices_off_terrain += counts.off_terrain
        self.vertices_added += counts.added
        self.vertices_sampled += counts.sampled
        self.vertices_gated += counts.gated
        self.edges_sampled += int(counts.sampled > 0)
        self.ends_lifted += counts.ends_lifted
        self.ends_carried_on += counts.ends_carried_on
        self.ends_let_down += counts.ends_let_down
        self.ends_not_let_down += counts.ends_not_let_down
        self.ends_descended += counts.ends_descended
        self.ends_over_grade += counts.ends_over_grade
        self.ends_no_target += counts.ends_no_target
        self.touchdown_grade_pct += counts.touchdown_grade_pct
        self.edges_uncovered += int(counts.uncovered)
        self.vertices_on_structure += counts.on_structure
        self.vertices_structure_bounded += counts.bounded
        self.vertices_followed += counts.followed
        self.vertices_offered += counts.offered
        self.edges_followed += counts.edges_followed


# --------------------------------------------------------------------------
# Attributes
# --------------------------------------------------------------------------


def clean_text(value: object, null_values: Sequence[str]) -> str | None:
    """A source text field as a string, or None where it means "no value".

    The null sentinel arrives in four spellings in this data — `-99`, and three
    variants using full-width digits and an en-dash. NFKC folds the full-width
    forms; the dash has to be folded by hand, because Unicode quite reasonably
    does not consider an en-dash a hyphen.

    The value returned is NFC, and only the *comparison* is NFKC. NFKC is a
    compatibility fold, so it also rewrites the full-width brackets Chinese
    text sets its parentheticals in as their narrow ASCII equivalents. That is
    wrong typography in 98 of the fare-node names `P1-5` reads, and those names
    go on a bilingual HUD; `test_fares.py` pins the case. No road name in the
    region is affected — all 198 are already NFC.

    Internal whitespace runs collapse to a single space. Not cosmetic either:
    the taxi datasets wrap long place names across lines, so `Location_EN`
    arrives with newlines inside it in 31 of the territory's 793 points.
    """
    if value is None:
        return None
    text = " ".join(unicodedata.normalize("NFC", str(value)).split())
    if not text:
        return None
    compatible = unicodedata.normalize("NFKC", text)
    folded = "".join("-" if unicodedata.category(ch) == "Pd" else ch for ch in compatible)
    return None if folded in null_values else text


def parse_speed_limit(value: object, default_kph: int) -> int:
    """Kilometres per hour from a text field like "70 km/h".

    Matched from the start of the string, not searched for anywhere in it: the
    field is free text, and a label like "Route 4, 70 km/h" would otherwise read
    as a 4 km/h speed limit rather than falling back to the city default.
    """
    if value is None:
        return default_kph
    match = _LEADING_INTEGER.match(str(value))
    return int(match.group(1)) if match else default_kph


# --------------------------------------------------------------------------
# Building the graph
# --------------------------------------------------------------------------


class _Nodes:
    """Endpoints to node ids, by exact coordinate identity.

    Deliberately not keyed on `ELEVATION`. Every one of the 36 endpoints in Wan
    Chai where two levels meet is a ramp touching down — `HUNG HING ROAD
    FLYOVER` at level 1 meeting itself at level 0, and so on. Adding the level
    to the key takes the region from 6 connected components to 24 and cuts a
    163-node elevated island adrift. `docs/DATA_SOURCES.md` says two edges may
    only form a junction if their levels match; that is right about *crossings*,
    which this never creates, and wrong about junctions.

    Identity is plan-only, and deliberately carries no height. That is what lets
    `build_region` name every node before it knows how high any of them are,
    which `P2-7` needs: a level-0 edge is lifted onto its ramp only where it
    meets a node another level also reaches, and which nodes those are is not
    known until every centreline has been read. `_node_heights` fills the gap
    afterwards.
    """

    def __init__(self) -> None:
        self._ids: dict[tuple[float, float], int] = {}

    def id_for(self, x: float, z: float) -> int:
        key = (round(x, _SNAP_DECIMALS), round(z, _SNAP_DECIMALS))
        if key not in self._ids:
            self._ids[key] = len(self._ids)
        return self._ids[key]

    def positions(self, heights: Sequence[float]) -> list[tuple[float, float, float]]:
        """Node positions in id order, given a height for each id."""
        return [(x, heights[index], z) for (x, z), index in self._ids.items()]

    def __len__(self) -> int:
        return len(self._ids)


def build_region(
    city: Config,
    region_id: str,
    *,
    sources_root: Path | None = None,
    out_root: Path | None = None,
) -> RoadReport:
    """Read the region's roads and write its `roadgraph.json`."""
    style = city.roads
    transform = city.game_transform(region_id)

    # The read box, not the region's own rectangle: where a declared neighbour
    # shares an edge the read reaches `join.reach_m` past it (`P5-7c`), so a
    # crossing feature's far half is in hand when the cut moves to the graph.
    # `clip` below still cuts at the rectangle, so until `P5-7e` the extra
    # features are read and clipped away.
    source = _Source(
        path=cached_source(city, style.source, root=sources_root),
        city=city,
        bbox=city.read_box(region_id).bbox,
    )
    centrelines = source.read(style.centrelines)
    owners, parts = gdb.polylines(centrelines)

    region_high = city.region_high(region_id)
    clip_low, clip_high = city.clip_extent(region_id)
    read_low, read_high = city.read_extent(region_id)
    owner_of = Ownership(city, region_id, transform)

    surfaces = _surfaces(city, region_id, sources_root)
    report = RoadReport(read=len(parts))
    nodes = _Nodes()

    speed_limits, bus_lanes = _route_overlays(source, style)
    route = centrelines.column(style.centrelines.field("route"))
    elevation = centrelines.column(style.centrelines.field("elevation"))
    direction_code = centrelines.column(style.centrelines.field("travel_direction"))
    name_en = centrelines.column(style.centrelines.field("name_en"))
    name_zh = centrelines.column(style.centrelines.field("name_zh"))
    street_code = (
        None
        if style.street_class is None
        else centrelines.column(style.centrelines.field("street_code"))
    )
    streets = (
        None
        if style.street_class is None
        else _StreetIndex.read(city, region_id, style.street_class, transform, sources_root)
    )

    # Read, clipped and named in one pass; measured in a second. The seam is
    # forced by `P2-7`: whether a level-0 edge sits on a ramp depends on whether
    # its node is also reached by another level, and no edge can know that until
    # every edge has been placed. `_Nodes` keys on plan position alone, so node
    # *identity* survives the split intact and only heights wait.
    pending: list[_Pending] = []
    for owner, points in zip(owners, parts, strict=True):
        report.vertices_read += len(points)

        level = int(elevation[owner])
        direction = _direction(style, int(direction_code[owner]), centrelines.name)
        if direction == BACKWARD:
            # Normalised away here so `roadgraph.json` only ever says `forward`.
            points, direction = points[::-1], FORWARD

        english = clean_text(name_en[owner], style.null_values)
        limit = parse_speed_limit(
            speed_limits.get(int(route[owner])), style.default_speed_limit_kph
        )
        lanes = style.lanes_for(limit)
        source_id = int(centrelines.fids[owner])

        game_x, _, game_z = transform.to_game(points[:, 0], points[:, 1])
        plan = np.column_stack([game_x, game_z])
        # Cut at the outer edge of declared territory and kept whole across the
        # internal line (`Q116`). Both neighbours clip a feature to the same
        # box along the shared axis, so `run` below is the same ordinal in both
        # builds; `Config.clip_extent` says by how much they differ across it.
        runs = clip(plan, clip_high, low=clip_low, min_length_m=style.min_edge_length_m)
        if not runs:
            report.clipped += 1
        for ordinal, run in enumerate(runs):
            # Simplified after clipping, so the vertices the cut introduced are
            # endpoints and therefore cannot be moved.
            run = simplify(run, style.simplify_tolerance_m)
            if not _touches(run, region_high):
                # Read within the reach and wholly the neighbour's: nothing to
                # publish here, and counted so the reach is seen to be read.
                report.margin_dropped += 1
                continue
            report.vertices_kept += len(run)
            classed = None
            if streets is not None and street_code is not None:
                code = street_code_text(street_code[owner])
                classed = None if code is None else streets.class_of(code, run)
                if code is None:
                    report.street_no_code += 1
                elif classed is None:
                    report.street_no_segment += 1
                else:
                    report.street_classes[classed] = report.street_classes.get(classed, 0) + 1
            # The owner is the region holding the run's first vertex in the
            # direction of travel — after the `BACKWARD` reversal above, source
            # order for `both`. Tolerance-free, and the same answer from either
            # region's build, because both read the same whole feature.
            owner_region = owner_of(run[0])
            foreign = None if owner_region == region_id else owner_region
            if foreign is None and not _touches_only(run, region_high):
                report.owned_crossing += 1

            pending.append(
                _Pending(
                    edge=Edge(
                        id=len(pending),
                        source_id=source_id,
                        run=ordinal,
                        foreign=foreign,
                        from_node=nodes.id_for(run[0, 0], run[0, 1]),
                        to_node=nodes.id_for(run[-1, 0], run[-1, 1]),
                        polyline=[],
                        on_structure=[],
                        structure_bounded=[],
                        direction=direction,
                        lanes=lanes,
                        width_m=round(lanes * style.lane_width_m, 3),
                        speed_limit_kph=limit,
                        bus_lane=int(route[owner]) in bus_lanes,
                        tram_tracks=english in style.tram_streets,
                        elevation_level=level,
                        road_name={
                            "en": english,
                            "zh": clean_text(name_zh[owner], style.null_values),
                        },
                        street_class=classed,
                    ),
                    plan=run,
                )
            )

    edges_of_source: dict[int, list[int]] = {}
    for item in pending:
        edges_of_source.setdefault(item.edge.source_id, []).append(item.edge.id)

    # Every run gets its heights, because a foreign run's near half is in this
    # region and its far-end node needs a height like any other; only an owned
    # run's counts are published, so a neighbour's road moves no counter here.
    # 🔴 **`every_edge` stays in id order** — `_turn_restrictions` indexes it by
    # id — where `report.edges` has a gap at every foreign run. Built once as
    # `edges + foreign_edges`, and every turn past the first foreign id resolved
    # against the wrong edge: 35 → 11 in Causeway Bay, with nothing raised.
    levels = _levels_at_node(item.edge for item in pending)
    every_edge: list[Edge] = []
    uncovered: set[int] = set()
    for item in pending:
        edge, counts = _measured(
            item, surfaces, city.deck_height_m(item.edge.elevation_level), levels
        )
        every_edge.append(edge)
        if counts.uncovered:
            uncovered.add(edge.id)
        if edge.foreign is None:
            report.add(counts)
    if surfaces.deck is not None:
        bridged = _bridge_uncovered(every_edge, uncovered, surfaces.deck) if uncovered else {}
        for i, bounded in bridged.items():
            if every_edge[i].foreign is None:
                report.edges_bridged += 1
                report.vertices_structure_bounded += bounded
        # After the bridge, so a bridged link's ends are measured heights a
        # street can land against; the edges still on the flat offset are not.
        landing = _land_on_street(every_edge, uncovered - bridged.keys(), surfaces.deck)
        for i, raised in landing.landed.items():
            if every_edge[i].foreign is None:
                report.ends_landed += raised.ends
                report.landed_lift_m.append(raised.lift_m)
                report.vertices_structure_bounded += raised.bounded
        report.ends_unlanded += sum(1 for i in landing.unlanded if every_edge[i].foreign is None)
    for edge in every_edge:
        (report.edges if edge.foreign is None else report.foreign_edges).append(edge)
    report.stations_beyond_reach = sum(
        _outside(np.asarray(edge.polyline)[:, [0, 2]], read_low, read_high) for edge in report.edges
    )
    _refuse_past_the_reach(city, region_id, report.edges, read_low, read_high)

    heights = _node_heights(len(nodes), every_edge)
    report.nodes = _nodes_with_kind(nodes.positions(heights), every_edge)
    turns, report.turns_unresolved = _turn_restrictions(source, style, every_edge, edges_of_source)
    # A turn is published by the region owning its pivot node (`Q116` rule 7),
    # so two regions never publish one movement twice and a merge needs no
    # dedupe of turns. Its arms may be foreign ids — the crossing road is one.
    report.turn_restrictions = []
    for turn in turns:
        pivot = report.nodes[turn.via_node].pos
        if owner_of(np.array([pivot[0], pivot[2]])) == region_id:
            report.turn_restrictions.append(turn)
        else:
            report.turns_foreign_pivot += 1
    report.owner_fallback = owner_of.fallbacks
    # Over every edge, so the far end of a foreign run — a node this region
    # publishes only because of the join — is never counted as an island.
    report.components = _components(len(nodes), every_edge)
    _kerbside(source, style, transform, read_low, read_high, report)
    _carriageway(city, region_id, transform, report, surfaces.deck)

    _write(out_root, city, region_id, report)
    return report


@dataclass(frozen=True)
class _Source:
    """The region's road geodatabase, and the frame every read is checked against.

    Bundled rather than passed around as three arguments because every read has
    to be checked, and a check that is the caller's job to remember is a check
    that gets forgotten on the fourth layer.
    """

    path: Path
    city: Config
    bbox: gdb.Bbox

    def read(self, layer: SourceLayer) -> gdb.Layer:
        """One configured layer, clipped to the region and known to be in its CRS.

        The bounding box handed to OGR is in the city's projected CRS and OGR
        does not reproject it. Reading Hong Kong coordinates on the wrong datum
        moves them ~304 m — a fifth of the width of this region — and the result
        is a plausible-looking road network somewhere it is not.
        """
        return gdb.read_layer(
            self.path,
            layer.layer,
            columns=layer.columns,
            bbox=self.bbox,
            expect_crs=self.city.projected_crs,
        )


def street_code_text(value: object) -> str | None:
    """A street code as the two publishers can agree on it: digits, no float.

    The network stores `ST_CODE` as a number (null as NaN) and the topographic
    map as text, so `10181.0` and `"10181"` must meet as one key.
    """
    if value is None:
        return None
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(float(value)):
            return None
        return str(int(value))
    text = str(value).strip()
    return text or None


@dataclass
class _StreetIndex:
    """The published street hierarchy's segments, by street code, in game plan
    metres — read once per region, asked once per edge.
    """

    spec: StreetClass
    # Street code to (segment starts, segment ends, class) arrays.
    segments: dict[str, tuple[np.ndarray, np.ndarray, list[str | None]]]

    @classmethod
    def read(
        cls,
        city: Config,
        region_id: str,
        spec: StreetClass,
        transform: GameTransform,
        sources_root: Path | None,
    ) -> _StreetIndex:
        starts: dict[str, list[np.ndarray]] = defaultdict(list)
        ends: dict[str, list[np.ndarray]] = defaultdict(list)
        kinds: dict[str, list[str | None]] = defaultdict(list)
        # The read box widened by the join's reach: an edge at the box's edge
        # still finds its street's segment just outside it.
        box = city.read_box(region_id)
        reach = spec.max_distance_m
        bbox = (
            box.min_easting - reach,
            box.min_northing - reach,
            box.max_easting + reach,
            box.max_northing + reach,
        )
        # Sheets selected over the same widened box: a street at the region's
        # edge is drawn in the sheet beyond it.
        sheets = source_reads(
            city,
            spec,
            region_id,
            root=sources_root,
            bounds=city.bounds_past(region_id, reach),
        )
        for path, member in sheets:
            layer = gdb.read_layer(
                path,
                spec.layer.layer,
                columns=spec.layer.columns,
                bbox=bbox,
                zip_member=member,
                expect_crs=city.projected_crs,
            )
            codes = layer.column(spec.layer.field("street_code"))
            types = layer.column(spec.layer.field("type"))
            owners, parts = gdb.polylines(layer)
            for owner, points in zip(owners, parts, strict=True):
                code = street_code_text(codes[owner])
                if code is None or len(points) < 2:
                    continue
                game_x, _, game_z = transform.to_game(points[:, 0], points[:, 1])
                plan = np.column_stack([game_x, game_z])
                starts[code].append(plan[:-1])
                ends[code].append(plan[1:])
                kinds[code].extend([spec.class_of(str(types[owner]))] * (len(plan) - 1))
        return cls(
            spec=spec,
            segments={
                code: (np.concatenate(starts[code]), np.concatenate(ends[code]), kinds[code])
                for code in starts
            },
        )

    def class_of(self, code: str, run: np.ndarray) -> str | None:
        """The class of the same-code segment nearest `run`'s middle, or None
        where the code has no segment within `max_distance_m` of it.

        The middle by length, not the middle vertex: a run simplified to two
        vertices has no middle vertex at all.
        """
        found = self.segments.get(code)
        if found is None:
            return None
        middle = _middle_of(run)
        a, b, kinds = found
        along = b - a
        span = np.maximum((along * along).sum(axis=1), 1e-12)
        t = np.clip(((middle - a) * along).sum(axis=1) / span, 0.0, 1.0)
        apart = np.hypot(*(a + along * t[:, None] - middle).T)
        nearest = int(np.argmin(apart))
        if apart[nearest] > self.spec.max_distance_m:
            return None
        return kinds[nearest]


def _middle_of(run: np.ndarray) -> np.ndarray:
    """The point halfway along a plan polyline by length."""
    steps = np.hypot(*np.diff(run, axis=0).T)
    half = steps.sum() * 0.5
    walked = np.concatenate([[0.0], np.cumsum(steps)])
    index = int(np.clip(np.searchsorted(walked, half) - 1, 0, len(steps) - 1))
    share = (half - walked[index]) / max(steps[index], 1e-12)
    return run[index] + (run[index + 1] - run[index]) * share


def _kerbside(
    source: _Source,
    style: RoadNetwork,
    transform: GameTransform,
    region_low: tuple[float, float],
    region_high: tuple[float, float],
    report: RoadReport,
) -> None:
    """Attach each edge's published no-stopping runs (`P3-13`, closes `Q54`).

    Last, and after every edge exists, because the join is geometric rather than
    by key: `NSR` keys on street codes, not on `ROUTE_ID`, so which centreline a
    restriction belongs to is a question about the finished graph. That is the
    whole reason this is not folded into `_route_overlays` beside the speed
    limits and the bus lanes, where a reader would look for it first.

    ⚠️ **Only level-0 edges are offered.** A kerb is a thing at ground level,
    and the alternative was measured rather than assumed — `pipeline/kerbside.py`
    has the 7% and the 4.0 m that decided it.
    """
    if style.kerbside is None:
        return
    # 🔴 **Foreign edges are offered as tracks and published on nothing.** The
    # join is nearest-road, and past the shared line the nearest road is
    # usually the neighbour's: with only owned tracks to choose from, a Wan
    # Chai restriction 20 m into Causeway Bay's read box snapped to Causeway
    # Bay's `e0` and painted a run on a kerb it was never posted on. Offered,
    # the foreign copy takes the sample and drops it here; its owner reads the
    # same line and publishes it (`P5-7e`).
    tracks = [
        (edge.id, np.asarray(edge.polyline, dtype=np.float64))
        for edge in (*report.edges, *report.foreign_edges)
        if edge.elevation_level == 0 and len(edge.polyline) > 1
    ]
    # The read extent, not the rectangle: an owned run's far half has kerbs
    # too, and the restriction lines there were read within the reach.
    found = kerbside.build(
        source.read(style.kerbside.layer),
        style.kerbside,
        transform,
        region_high,
        tracks,
        region_low=region_low,
    )
    report.kerbside = found

    runs: dict[int, list[kerbside.Restriction]] = defaultdict(list)
    for item in found.restrictions:
        runs[item.edge].append(item)
    report.edges = [replace(edge, kerbside=tuple(runs.get(edge.id, ()))) for edge in report.edges]


def _carriageway(
    city: Config,
    region_id: str,
    transform: GameTransform,
    report: RoadReport,
    deck: _Deck | None = None,
) -> None:
    """Replace the authored `width_m` with what the publishers drew (`Q95`).

    After `_kerbside` and for the same reason it is last: the survey is a
    geometric join, and a station has to know which graph nodes are near it,
    which needs every edge to exist. ⚠️ It also has to run **before** `_write`,
    so `roadgraph.json` is published once carrying the final width rather than
    written and then corrected by a later stage.

    ⚠️ **The authored value stays wherever nothing licensed a measurement**, and
    that is most of the region — a width is assigned only where a single
    publisher spanned the road at three or more non-junction stations and the
    span survived TD's own bounds. Silence is not evidence of a narrow street.
    """
    if city.carriageway_survey is None or city.carriageway_survey.width_bounds is None:
        return
    nodes = np.array([node.pos for node in report.nodes], dtype=np.float64)
    found = carriageway.measure(
        city,
        region_id,
        transform,
        report.edges,
        nodes[:, [0, 2]] if len(nodes) else np.empty((0, 2)),
        # ⚠️ **The same field this stage already built for the polyline's own
        # height** (`_deck_heights`), handed on rather than re-read. It is the
        # only source that knows where a viaduct deck is, and re-indexing 74
        # source meshes to ask it a second question would cost the build for
        # nothing (`Q103`).
        deck=(deck.field, deck.thresholds.slab_gap_m, deck.thresholds.clearance_m)
        if deck is not None
        else None,
    )
    report.carriageway = found
    report.edges = [_reassign(edge, found) for edge in report.edges]


def _reassign(edge: Edge, found: carriageway.CarriagewayReport) -> Edge:
    """Carry the survey's readings onto one edge, each field independently.

    ⚠️ **The lane count is a strict SUBSET of the widths, not a second name for
    them** (`Q94`). A width is licensed wherever a publisher spanned the road;
    a count is published only where TD's 3.0-3.65 m through-lane range resolves
    that width to one integer, which it does on rather over half of them. So an
    edge may perfectly well carry a measured width and an authored count, and
    the two `_source` fields are what say so.
    """
    changes: dict[str, object] = {}
    if edge.id in found.assigned_m:
        changes = {
            "width_m": round(found.assigned_m[edge.id], 3),
            "width_source": found.basis[edge.id],
            "width_publisher": found.publishers[edge.id],
        }
        if edge.id in found.confirmed_by:
            # ⚠️ **A separate field from `width_publisher`, never appended to
            # it** (`Q128`). That field's `+` split means "publishers whose line
            # a ray hit", and a consumer reading `hyd_pavement+arrows` would
            # find a fourth source that published no geometry at all — the exact
            # confusion `verify_road_graph.gd` says the field exists to prevent.
            changes["width_confirmed_by"] = found.confirmed_by[edge.id]
        if edge.id in found.lanes:
            changes["lanes"] = found.lanes[edge.id]
            changes["lanes_source"] = found.lanes_basis[edge.id]
    # 🔴 **Outside the width licence, and only where it did not run** (`Q130`):
    # `lanes_unmeasured` is disjoint from `assigned_m` by construction, so this
    # never overrides a bracket's count.
    if edge.id in found.lanes_unmeasured:
        changes["lanes"] = found.lanes_unmeasured[edge.id]
        changes["lanes_source"] = "arrows_unmeasured"

    # ⚠️ **A separate licence from the publishers' above, not a fallback to
    # them.** The deck answers where they are silent *and* where they are
    # wrong — off-grade their 2D lines find the street underneath — so an edge
    # may carry a deck width having been spanned by nobody, which is most of the
    # off-grade network (36 edges against their 5).
    if edge.id in found.deck_span_m:
        changes["width_m"] = round(found.deck_span_m[edge.id], 3)
        changes["width_source"] = "deck"
        changes["width_publisher"] = ""
        # 🔴 **The one negation, by name.** `carriageway._stations` emits the
        # RIGHT normal and `surface.mitres` the LEFT one; the two are opposite
        # on purpose (`CLAUDE.md`) and this is where the difference is paid,
        # once, rather than by every reader.
        changes["offset_m"] = round(-found.deck_offset_m[edge.id], 3)
        changes["offset_source"] = "deck"
        # ⚠️ **No negation here, deliberately, where the line above needs one.**
        # `offset_m` is signed and crosses between two opposite normals;
        # `deck_rim_m` is a pair of unsigned reaches already named for their
        # side of travel, so it carries its own frame — `_rims_at_vertices` says
        # so in full. A second negation applied here would mirror every
        # off-grade carriageway and render as a city.
        changes["deck_rim_m"] = tuple(
            (round(left, 3), round(right, 3)) for left, right in found.deck_rim_m[edge.id]
        )
        # 🔴 **The deck is a CEILING on the lane count, never a source of one**
        # (`Q114`). Off-grade there is no lane-count evidence — no turn arrows
        # are painted on a bridge deck and the line publishers' 2D rays find the
        # street underneath — so `lanes` is `lanes_for(speed_limit)`, and that
        # table read `e306` CANAL ROAD FLYOVER's 70 kph as three lanes over a
        # 5.80 m deck, which `road_markings.gdshader` painted as 1.15 m strips.
        # What is licensed here is only the refusal: paint cannot be wider than
        # the structure under it, which is the licence `Q107` already took to
        # cut the ribbon to `deck_rim_m`.
        #
        # ⚠️ **Composed with whatever stands, not with `edge.lanes`.** A ray
        # licence above may already have published a count for this edge; the
        # cap has to apply to that rather than to the authored number it
        # replaced, or the two rules would fight over which ran last.
        # ⚠️ **`get`, not an index**: a deck too narrow to hold one through lane
        # licenses no ceiling at all (`_deck_lane_ceiling`), so this key is
        # absent where the other three deck fields are present. It is the one
        # deck field that is not all-or-none with the rest.
        ceiling = found.deck_lane_ceiling.get(edge.id)
        standing = int(changes.get("lanes", edge.lanes))
        if ceiling is not None and standing > ceiling:
            changes["lanes"] = ceiling
            changes["lanes_source"] = "deck_capped"

    # 🔴 **The split is read against the count that STANDS, after every rule
    # above has had its say (`Q126`).** A row of arrows is a lower bound on the
    # count, so its split describes the road only where its count is the
    # published one — whether the width, the row itself or the authored table
    # published it. A row stating three over a measured four says nothing about
    # which of the four is the odd one.
    row = found.lane_rows.get(edge.id)
    standing = int(changes.get("lanes", edge.lanes))
    if row is not None and row.forward is not None and row.lanes == standing:
        changes["lanes_forward"] = row.forward
    if not changes:
        return edge
    return replace(edge, **changes)


def published_lanes_forward(edge: Edge) -> int | None:
    """`lanes_forward` as the document carries it (`Q126`).

    Total over the graph rather than sparse: a one-way edge's lanes are all its
    own, and a two-way edge with an even count nobody split is read as half and
    half — which is what every consumer assumed before the field existed, so
    saying it changes nothing they draw. ⚠️ **`None` is the odd two-way count
    with no row to say which side the extra lane is on**: the honest answer is
    that the split is not known, and the markings shader keeps its old middle
    rather than being handed a guess (`Q54`).
    """
    if edge.direction != BOTH:
        return edge.lanes
    if edge.lanes_forward is not None:
        return edge.lanes_forward
    if edge.lanes % 2 == 0:
        return edge.lanes // 2
    return None


def _direction(style: RoadNetwork, code: int, layer: str) -> str:
    if code not in style.travel_directions:
        known = ", ".join(str(k) for k in sorted(style.travel_directions))
        raise KeyError(
            f"layer '{layer}' has travel direction {code}, which the city maps no "
            f"direction for. Mapped: {known}"
        )
    return style.travel_directions[code]


def _touches(run: np.ndarray, high: tuple[float, float]) -> bool:
    """Whether a run has any point inside this region's own rectangle.

    The vertex test is the fast path; the segment walk is what decides for a
    run whose vertices all lie outside. With one neighbour the margin is a
    convex strip and a segment between two of its points cannot re-enter, so
    the walk never says yes today — it is reachable only with neighbours on two
    perpendicular sides, where the margin is L-shaped.
    """
    if _outside(run, (0.0, 0.0), high) != len(run):
        return True
    return any(
        _segment_inside(start, end, high) is not None for start, end in itertools.pairwise(run)
    )


def _touches_only(run: np.ndarray, high: tuple[float, float]) -> bool:
    """Whether every vertex of a run lies inside this region's own rectangle.

    With a micrometre of slack: a vertex the clip put *on* the outer edge sits
    past it by float epsilon, and read exactly that counted TAI HANG ROAD as
    crossing into a neighbour it does not touch.
    """
    slack = 1e-6
    return _outside(run, (-slack, -slack), (high[0] + slack, high[1] + slack)) == 0


def _outside(plan: np.ndarray, low: tuple[float, float], high: tuple[float, float]) -> int:
    """How many plan points fall outside `low`-`high`."""
    return int((~inside_plan(plan[:, 0], plan[:, 1], low, high)).sum())


def _refuse_past_the_reach(
    city: Config,
    region_id: str,
    edges: list[Edge],
    low: tuple[float, float],
    high: tuple[float, float],
) -> None:
    """Stop where an owned run goes further past the read box than the outer
    strip (`Q312`).

    `join.reach_m` is one pair's longest far half, measured and not a margin, so
    the next neighbour's crossing road may be longer — and past the reach every
    width and height on it is the fallback, published as if read (`Q54`). The
    count alone said so on a line of the log; this names the road and the reach
    it needs. Under `_OUTER_STRIP_M` it is the floored edge of the rectangle,
    which every region has, with or without a neighbour.
    """
    worst_m, worst = 0.0, None
    for edge in edges:
        plan = np.asarray(edge.polyline)[:, [0, 2]]
        past = np.maximum.reduce(
            [low[0] - plan[:, 0], plan[:, 0] - high[0], low[1] - plan[:, 1], plan[:, 1] - high[1]]
        ).max()
        if past > worst_m:
            worst_m, worst = float(past), edge
    if worst is None or worst_m <= _OUTER_STRIP_M:
        return
    reach = 0.0 if city.join is None else city.join.reach_m
    raise ValueError(
        f"{region_id}: e{worst.id} {worst.road_name.get('en') or '(unnamed)'} runs "
        f"{worst_m:.1f} m past what the region read — raise join.reach_m from {reach:g} to "
        f"{math.ceil(reach + worst_m)} or more and rebuild every region with a neighbour"
    )


# How far outside every region's projected box a point may lie and still be
# assigned to the nearest one: the outward flooring is under 1 m and the
# convergence sliver under 0.1 m, so anything further is not the outer strip.
_OUTER_STRIP_M = 1.5


class Ownership:
    """Which declared region a plan point belongs to (`Q116` rule 1).

    Public because `surface.py` asks the same question of a node — a junction
    cap goes whole to the region containing it — and a second containment test
    written there would be two regions answering differently at the line.

    Membership is decided on the geodetic `bounds`, half-open — `west <= lon <
    east`, `south <= lat < north` — and never on the projected rectangle, so the
    0.624 m strip where two rectangles overlap belongs to exactly one region.

    🔴 **With one fallback the written rule did not cover.** The clip rectangle
    is floored *outward* by up to 0.56 m (`Q7`), so a run cut at the west or
    north outer edge starts at a point inside no geodetic box. There the
    NEAREST box decides — each region's projected bounds, in this frame's
    metres — within `_OUTER_STRIP_M`. The boxes and not the clip rectangles,
    because a rectangle is floored outward and two of them overlap on the
    shared side, where a tie would be decided on the region id rather than on
    where the point is. It cannot conflict on the internal line, where every
    point is inside one geodetic box, and the same point reads the same from
    both sides — the one thing an ownership rule must do.
    """

    def __init__(self, city: Config, region_id: str, transform: GameTransform) -> None:
        self._region_id = region_id
        self._transform = transform
        self._to_geodetic = transformer(city.projected_crs, city.geodetic_crs)
        candidates = [region_id, *city.neighbours(region_id).values()]
        self._bounds = [(rid, city.region(rid).bounds) for rid in candidates]
        own = city.game_transform(region_id)
        self._boxes: list[tuple[str, PlanExtent]] = []
        for rid in candidates:
            box = city.projected_bounds(rid)
            low_x, _, low_z = own.to_game(box.min_easting, box.max_northing)
            high_x, _, high_z = own.to_game(box.max_easting, box.min_northing)
            self._boxes.append((rid, ((low_x, low_z), (high_x, high_z))))
        self.fallbacks = 0

    def __call__(self, point: np.ndarray) -> str:
        easting, northing, _ = self._transform.to_source(float(point[0]), 0.0, float(point[1]))
        lon, lat = self._to_geodetic.transform(easting, northing)
        for rid, b in self._bounds:
            if b.west <= lon < b.east and b.south <= lat < b.north:
                return rid
        distance, rid = min(
            (
                max(0.0, x0 - point[0], point[0] - x1, z0 - point[1], point[1] - z1),
                rid,
            )
            for rid, ((x0, z0), (x1, z1)) in self._boxes
        )
        if distance > _OUTER_STRIP_M:
            raise ValueError(
                f"point ({point[0]:.3f}, {point[1]:.3f}) in region {self._region_id!r} lies in "
                f"no geodetic box and {distance:.3f} m from the nearest projected box — "
                f"outside the outer strip the fallback exists for"
            )
        self.fallbacks += 1
        return rid


def _nodes_with_kind(
    positions: Sequence[tuple[float, float, float]], edges: Sequence[Edge]
) -> list[Node]:
    """Label each node `junction` or `endpoint` by how many edge ends meet there.

    Degree, not the source's intersection layer. Two centrelines meeting end to
    end is one road continuing through a geometry break rather than a junction a
    driver could turn at — and the source records those as intersections too.
    """
    degrees = [0] * len(positions)
    for edge in edges:
        degrees[edge.from_node] += 1
        degrees[edge.to_node] += 1
    return [
        Node(id=index, pos=pos, kind=JUNCTION if degrees[index] >= 3 else ENDPOINT)
        for index, pos in enumerate(positions)
    ]


def _route_overlays(source: _Source, style: RoadNetwork) -> tuple[dict[int, str], set[int]]:
    """Speed limits and bus lanes, keyed by the route id they annotate.

    Both layers are linear-referenced events against a route rather than
    attributes of a centreline. That would normally mean measuring where along
    the route each event applies — but in this dataset `ROUTE_ID` is unique per
    centreline (796 distinct values across 796 features in the region), so the
    reference collapses to a key join.
    """
    speeds = source.read(style.speed_limits)
    buses = source.read(style.bus_lanes)
    return (
        dict(
            zip(
                _routes(speeds, style.speed_limits),
                speeds.column(style.speed_limits.field("speed_limit")),
                strict=True,
            )
        ),
        set(_routes(buses, style.bus_lanes)),
    )


def _routes(layer: gdb.Layer, spec: SourceLayer) -> list[int]:
    return [int(route) for route in layer.column(spec.field("route"))]


def _turn_restrictions(
    source: _Source,
    style: RoadNetwork,
    edges: Sequence[Edge],
    edges_of_source: dict[int, list[int]],
) -> tuple[list[TurnRestriction], int]:
    """Banned movements, as `(from_edge, via_node, to_edge)`.

    Every feature in the turn layer *is* a restriction — the data specification
    defines its impedance field as negative-means-restricted and the publisher
    assigns -1 throughout — so there is nothing to filter on.

    The layer names the end of the first edge the turn passes through, and in
    213 of the region's 217 turns that end is shared with the second edge. In
    the other four it is not, while the *opposite* end coincides exactly, so the
    shared node is taken as the truth and the field only as the hint.

    A turn names source features, and clipping can split one of those into
    several edges, so every combination is tried and the pair that actually
    meets wins.

    Returns the restrictions and the count that could not be resolved.
    """
    turns = source.read(style.turns)
    first = turns.column(style.turns.field("first_edge"))
    second = turns.column(style.turns.field("second_edge"))
    at_end = turns.column(style.turns.field("first_end"))

    restrictions: list[TurnRestriction] = []
    unresolved = 0
    for row in range(len(turns)):
        from_source, to_source = int(first[row]), int(second[row])
        prefer_end = str(at_end[row]) == style.turn_at_end_value
        via = next(
            (
                (from_edge, to_edge, node)
                for from_edge in edges_of_source.get(from_source, ())
                for to_edge in edges_of_source.get(to_source, ())
                if (node := _shared_node(edges[from_edge], edges[to_edge], prefer_end=prefer_end))
                is not None
            ),
            None,
        )
        if via is not None:
            restrictions.append(TurnRestriction(from_edge=via[0], via_node=via[2], to_edge=via[1]))
        elif from_source in edges_of_source and to_source in edges_of_source:
            # Both sides survived clipping but share no node. One side merely
            # clipped away with the region is not an error: the turn layer is
            # territory-wide, exactly like the centrelines.
            unresolved += 1
    return restrictions, unresolved


def _shared_node(first: Edge, second: Edge, *, prefer_end: bool) -> int | None:
    """The node a turn passes through, preferring the end the source nominates.

    ⚠️ `prefer_end` is stated against the *source feature's* digitisation, and
    two things here can break that correspondence: reversing a `backward` edge
    swaps its ends, and clipping splits a feature so that only the last run ends
    where the feature did. The fallback below covers both, so the answer is
    right today — but it would stop being right if a turn's two edges ever met
    at *both* ends, which is a loop road or a carriageway pair closing on
    itself. Neither occurs in Wan Chai, and `backward` is unreachable for a
    source that codes direction absolutely. Recorded rather than solved: the fix
    is to carry each edge end's source provenance, which is machinery for a case
    no data has yet produced.
    """
    nominated = first.to_node if prefer_end else first.from_node
    other = first.from_node if prefer_end else first.to_node
    ends = (second.from_node, second.to_node)
    if nominated in ends:
        return nominated
    return other if other in ends else None


def _components(node_count: int, edges: Iterable[Edge]) -> list[int]:
    """Sizes of the graph's connected components, largest first."""
    parent = list(range(node_count))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for edge in edges:
        a, b = find(edge.from_node), find(edge.to_node)
        if a != b:
            parent[a] = b

    sizes: dict[int, int] = {}
    for node in range(node_count):
        root = find(node)
        sizes[root] = sizes.get(root, 0) + 1
    return sorted(sizes.values(), reverse=True)


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def read_graph(path: Path, city_id: str, region_id: str) -> dict:
    """The road graph, at the version this build understands.

    Lives beside the writer below rather than in either consumer: `P1-4` draws
    the graph and `P1-5` snaps to it, and a second copy of this check is a
    second place for the version to be read wrongly.

    Takes the city and region only to name them in the rebuild command. A hint
    that does not run is worse than no hint — `python -m pipeline.roads` on its
    own exits on a missing argument, which is a second puzzle to solve while
    already stuck on the first.
    """
    rebuild = f"python -m pipeline.roads --region {region_id}"
    return read_document(path, ROADGRAPH_SCHEMA, rebuild)


def _write(out_root: Path | None, city: Config, region_id: str, report: RoadReport) -> int:
    out_dir = city.out_dir(region_id, out_root)
    document = {
        "schema_version": ROADGRAPH_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        "nodes": [
            {"id": node.id, "pos": round_position(node.pos), "kind": node.kind}
            for node in report.nodes
        ],
        "edges": [_edge_document(edge) for edge in report.edges],
        "foreign_edges": [_edge_document(edge) for edge in report.foreign_edges],
        "turn_restrictions": [
            {"from_edge": turn.from_edge, "via_node": turn.via_node, "to_edge": turn.to_edge}
            for turn in report.turn_restrictions
        ],
    }
    return write_document(out_dir / ROADGRAPH_NAME, document)


def _edge_document(edge: Edge) -> dict:
    document = {
        "id": edge.id,
        "source_id": edge.source_id,
        "run": edge.run,
        "from": edge.from_node,
        "to": edge.to_node,
        "polyline": [round_position(point) for point in edge.polyline],
        "on_structure": edge.on_structure,
        "structure_bounded": edge.structure_bounded,
        "direction": edge.direction,
        "lanes": edge.lanes,
        "lanes_source": edge.lanes_source,
        "lanes_forward": published_lanes_forward(edge),
        "width_m": edge.width_m,
        "width_source": edge.width_source,
        "width_confirmed_by": edge.width_confirmed_by,
        "width_publisher": edge.width_publisher,
        "offset_m": edge.offset_m,
        "offset_source": edge.offset_source,
        "deck_rim_m": [list(pair) for pair in edge.deck_rim_m],
        "speed_limit_kph": edge.speed_limit_kph,
        "bus_lane": edge.bus_lane,
        "tram_tracks": edge.tram_tracks,
        "elevation_level": edge.elevation_level,
        "road_name": edge.road_name,
        "street_class": edge.street_class,
        "kerbside": [
            {
                "side": run.side,
                "from_m": run.start_m,
                "to_m": run.end_m,
                "kind": run.kind,
            }
            for run in edge.kerbside
        ],
    }
    if edge.foreign is not None:
        document["foreign"] = edge.foreign
    return document


def _surfaces(
    city: Config,
    region_id: str,
    sources_root: Path | None,
) -> _Surfaces:
    """The height fields this region's roads are measured against, and how
    closely the at-grade ones follow the first of them.

    The terrain resolves `Q11`; the structure resolves `Q20`, and is read only
    when the city asks for deck sampling. `load_config` refuses `roads.deck`
    without a `buildings.structure_class`, so the second half of the test below
    is a type narrowing rather than a case that can occur.

    Two passes over the sheet zips rather than one, which costs almost nothing:
    the two classes live in disjoint members, so each pass decompresses only its
    own and the duplicated work is opening the archive. Reading them together
    would mean holding both classes' geometry live to split the stream, and the
    memory note on `_field` is the reason not to.
    """
    if not city.roads.ground_from_terrain:
        # `load_config` refuses either block without `ground: terrain`, so neither
        # can survive into a city with no ground to measure against.
        return _Surfaces(ground=None, deck=None, profile=None)

    profile = city.roads.ground_profile
    # The sheets and the height fields cover the read extent rather than the
    # rectangle, for the same reason the source bbox does: an owned edge's far
    # half needs a deck and a ground to be measured against (`Q90` is what a
    # ramp with no deck to sample looks like). This is the one reader that asks
    # for the widened sheet list; the building stages tile only what is inside.
    place = Placement.resolve(
        city, region_id, sources_root, None, bounds=city.read_bounds(region_id)
    )
    low, high = city.read_extent(region_id)
    ground = _field(
        place, low, high, class_name=city.buildings.terrain_class, city=city, region_id=region_id
    )

    thresholds, structure_class = city.roads.deck, city.buildings.structure_class
    if thresholds is None or structure_class is None:
        return _Surfaces(ground=ground, deck=None, profile=profile)
    return _Surfaces(
        ground=ground,
        profile=profile,
        deck=_Deck(
            field=_field(
                place, low, high, class_name=structure_class, city=city, region_id=region_id
            ),
            thresholds=thresholds,
            level_zero_m=city.deck_height_m(0),
        ),
    )


def _field(
    place: Placement,
    region_low: tuple[float, float],
    region_high: tuple[float, float],
    *,
    class_name: str,
    city: Config,
    region_id: str,
) -> HeightField:
    """One sheet class, as a height field.

    Read through the building stage's sheet reader because it is the same
    sheets, the same zips and the same game-space offset. Any drift between
    where roads think the ground is and where buildings sit would show up as
    kerbs at the wrong height along every street in the region — and, since
    `P2-7`, as a flyover deck that misses the tiles the player drives on.

    A generator, not a list, and stripped of everything but geometry on the way
    through. The terrain ships a 40 MB JPEG per sheet — 224 MB across the six —
    which a height field never looks at, and materialising all six meshes first
    holds every one of those textures live at once. Measured: 962 MB peak RSS
    down to 661 MB.
    """
    meshes = (
        replace(mesh.translated(place.offset), texture=None, uvs=None)
        for _, path in place.sheets
        for _, mesh in read_sheet(path, (class_name,))
    )
    try:
        return HeightField.from_meshes(meshes, region_low=region_low, region_high=region_high)
    except ValueError as error:
        raise ValueError(
            f"city '{city.id}' asks roads to sample '{class_name}', but region '{region_id}' has "
            f"no '{class_name}' geometry inside it in the cached sheets"
        ) from error


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _by_basis(values: Iterable[str]) -> str:
    """A basis histogram for one log line, commonest first.

    Both the width and the lane count report which rule licensed each edge, and
    a reader needs the split rather than the total — a two-way span and a
    one-way one that never crossed a median are different measurements, and
    pooling them is `Q57`'s generalisation.
    """
    counted = sorted(Counter(values).items(), key=lambda kv: -kv[1])
    return ", ".join(f"{count} {name}" for name, count in counted) or "nothing"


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
        "%d centreline parts read, %d clipped away, %d edges over %d nodes, %d turn restrictions",
        report.read,
        report.clipped,
        len(report.edges),
        len(report.nodes),
        len(report.turn_restrictions),
    )
    log.info(
        "  join: %d owned edges cross into a neighbour, %d foreign edges published, "
        "%d runs in the margin dropped, %d owned stations beyond the reach, "
        "%d turns with a foreign pivot, %d owners decided by the outer strip",
        report.owned_crossing,
        len(report.foreign_edges),
        report.margin_dropped,
        report.stations_beyond_reach,
        report.turns_foreign_pivot,
        report.owner_fallback,
    )
    log.info(
        "  %d vertices simplified to %d (%.1f%%)",
        report.vertices_read,
        report.vertices_kept,
        100.0 * report.vertices_kept / max(1, report.vertices_read),
    )
    if report.street_classes or report.street_no_code or report.street_no_segment:
        log.info(
            "  street class: %s; %d runs carry no street code, %d no same-code segment in reach",
            ", ".join(f"{count} {name}" for name, count in sorted(report.street_classes.items())),
            report.street_no_code,
            report.street_no_segment,
        )
    if report.kerbside is not None:
        found = report.kerbside
        by_kind = ", ".join(
            f"{metres:.0f} m {kind}" for kind, metres in sorted(found.metres_by_kind.items())
        )
        log.info(
            "  kerbside: %d of %d no-stopping features painted, %s across %d edge sides",
            found.features_painted,
            found.features_read,
            by_kind or "nothing",
            found.sides_covered,
        )
        log.info(
            "    %.0f m sampled, %.0f m once overlapping features merged, %.0f m published; "
            "%d runs under the minimum dropped (%.0f m)",
            found.metres_sampled,
            found.metres_deduped,
            found.metres_published,
            found.runs_dropped,
            found.metres_dropped,
        )
        refused = ", ".join(
            f"{metres:.0f} m as type {code}"
            for code, metres in sorted(found.metres_refused.items())
        )
        if refused:
            log.info("    refused: %s", refused)
        if found.samples_unassigned:
            log.warning(
                "    %d in-region samples found no edge within the offset guard",
                found.samples_unassigned,
            )
    if report.carriageway is not None:
        width = report.carriageway
        log.info(
            "  carriageway: %d of %d edges measured (%s); %d spanned and unattributed, "
            "%d under TD's %s m minimum — reported, never refused",
            width.measured,
            width.edges_walked,
            _by_basis(width.basis.values()),
            width.unattributed,
            width.under_minimum,
            f"{city.carriageway_survey.width_bounds.min_m:.1f}",
        )
        log.info(
            "    %d of %d stations spanned by one publisher; the rest keep the authored width",
            width.stations_spanned,
            width.stations_walked,
        )
        log.info(
            "    by publisher: %s — ⚠️ NOT one measurement, see `Edge.width_publisher`",
            _by_basis(width.publishers[edge_id] for edge_id in width.assigned_m),
        )
        # ⚠️ **The refusal is the half worth reading and it is reachable at zero**
        # (`Q72`), so this prints both sides rather than the admissions alone —
        # a build where every two-station edge happened to agree and one where
        # the test was deleted log the same admitted count.
        if width.strip_rings:
            # ⚠️ **`unconfirmed` is the counter the design rests on**, not
            # `published`: the strip alone reads |p90| 2.53 m and is no better
            # than the invented width, so a fall towards zero means the
            # confirmation has stopped confirming rather than that the reading
            # improved. `on measured` must stay 0 — the offer is filtered before
            # it and `_confirmed` asserts it — and it is printed so the filter is
            # visible rather than assumed.
            log.info(
                "    HyD strip: %d rings read (%d stations they cover nothing at), %d edges "
                "measured (%d refused under-covered, %d all junction mouth); %d published "
                "confirmed, %d unconfirmed, %d outside TD's bounds, "
                "%d on an edge a ray already measured",
                width.strip_rings,
                # ⚠️ **Not a coverage failure.** HyD does not tile the whole region —
                # `Q104` records HKCEC standing on no HyD carriageway at all — so this
                # is the ceiling on what the strip can ever reach, not a defect.
                width.strip_stations_unsurveyed,
                width.strip_read,
                width.strip_under_covered,
                width.strip_all_mouth,
                len(width.confirmed_by),
                width.strip_unconfirmed,
                width.strip_outside_bounds,
                len(width.strip_agreement_m),
            )
            if width.strip_agreement_m:
                # ⚠️ **Graded, never gated.** These edges publish the RAY's answer
                # whatever this says, so a widening spread is a finding to go and
                # look at rather than a bar. And it is agreement about the long
                # edges a ray could reach, not about the short ones the strip is
                # published on — `Q127` is the reading that grades those.
                gap = np.array(width.strip_agreement_m)
                log.info(
                    "      where BOTH read one edge (%d): |strip - ray| p50 %.2f p90 %.2f "
                    "max %.2f m — recorded, never gated",
                    len(gap),
                    float(np.median(gap)),
                    float(np.percentile(gap, 90)),
                    float(gap.max()),
                )
            log.info(
                "      confirmed by: %s — ⚠️ the ray survey is NOT among them (`Q127`)",
                _by_basis(width.confirmed_by.values()),
            )
        log.info(
            "    two-station licence: %d edges admitted, %d refused, at this region's own "
            "leave-one-out p90 of %s",
            width.stations_two_agreeing,
            width.stations_two_disagreeing,
            "nothing — no scatter, so nothing extra is licensed"
            if width.agree_m is None
            else f"{width.agree_m:.2f} m",
        )
        if width.deck_span_m:
            # ⚠️ **A different truth side from every line above** — the model
            # rather than a publisher's plan line — so it is logged apart rather
            # than folded into the coverage figures, which count only the edges
            # a publisher spanned.
            spans = np.array(list(width.deck_span_m.values()))
            offsets = np.array(list(width.deck_offset_m.values()))
            log.info(
                "    deck: %d off-grade edges measured against their own structure; "
                "span p50 %.2f m, offset p50 %+.2f m (right of travel), |offset| max %.2f m",
                len(spans),
                float(np.median(spans)),
                float(np.median(offsets)),
                float(np.abs(offsets).max()),
            )
            log.info(
                "      %d stations on a deck (%d clipped by the walk), %d with the centreline "
                "off it entirely, %d shared with an opposed road and cut to the middle, %d too "
                "narrow to share (Q306), %d edges unmeasured and left authored (Q103)",
                width.deck_stations_on,
                width.deck_stations_saturated,
                width.deck_stations_off,
                width.deck_stations_shared,
                width.deck_stations_unshared,
                width.deck_edges_unmeasured,
            )
        log.info(
            "    lanes: %d of %d measured widths resolve under TPDM %.2f-%.2f m (%s); "
            "%d ambiguous keep the authored count, %d odd two-way — reported, never corrected",
            len(width.lanes),
            width.measured,
            city.carriageway_survey.width_bounds.lane_m[0],
            city.carriageway_survey.width_bounds.lane_m[1],
            _by_basis(width.lanes_basis.values()),
            width.lanes_unresolved,
            len(width.lanes_odd_two_way),
        )
        # 🔴 **Logged rather than merely computed, which is why the property
        # exists at all** (`Q114`): its predecessor `lanes_floored` was defined
        # and read by nothing. These are the edges `RoadGraph.lane_offset`'s own
        # floor now stands over, and the only place a reader sees how many.
        log.info(
            "      %d measured widths resolve to a SINGLE lane — no lane line is drawn down "
            "them, and RoadGraph.lane_offset floors the driving line off their centreline "
            "(Q114)",
            width.lanes_single,
        )
        if width.deck_lane_ceiling:
            # 🔴 **Derived from the `lanes_source` this stage actually wrote, not
            # from a list the survey kept.** The survey can only see the
            # *authored* count, and the cap is applied to whatever count stands —
            # the ray-licensed one where there is one — so a list built there
            # names a population this code does not act on. Counting the field
            # that was written makes the two agree by construction.
            log.info(
                "      deck ceiling: %d of %d measured decks hold fewer lanes than the "
                "speed-limit table authored, and are cut to it (Q114)",
                sum(1 for edge in report.edges if edge.lanes_source == "deck_capped"),
                len(width.deck_lane_ceiling),
            )
        log.info(
            "    lane rows: %d edges carry turn arrows; %d resolved an ambiguous bracket, "
            "%d agree with the count the width published, %d state a single arrow — not a row",
            len(width.lane_rows),
            width.lanes_ambiguous - width.lanes_unresolved,
            len(width.lanes_row_agreeing),
            len(width.lanes_row_single),
        )
        log.info(
            "      %d state fewer lanes than the width brackets (an unpainted lane), %d state "
            "more (a finding) — both reported, never used",
            len(width.lanes_row_below_bracket),
            len(width.lanes_row_over_bracket),
        )
        log.info(
            "      %d edges with NO measured width raise the authored count to their row "
            "(arrows_unmeasured), %d rows sit at or under it — a lower bound, unused (Q130)",
            len(width.lanes_unmeasured),
            len(width.lanes_row_unmeasured_not_above),
        )
        # 🔴 Derived from the field this stage wrote, for the reason the deck
        # ceiling's line gives: the split is decided against the count that
        # stands, and only `_reassign` knows what stood.
        log.info(
            "      %d two-way edges publish the split their arrows state (lanes_forward), "
            "%d of them a count 3.4.2.7 had struck out and the row put back (Q126)",
            sum(1 for edge in report.edges if edge.lanes_forward is not None),
            len(width.lanes_row_odd_two_way),
        )
    log.info(
        "  largest component holds %d of %d nodes (%.1f%%), %d components in all",
        max(report.components, default=0),
        len(report.nodes),
        100.0 * report.connectivity,
        len(report.components),
    )
    if report.edges_sampled or report.ends_lifted:
        # Two lines because the populations differ: the first counts off-grade
        # edges only, and `vertices_added` spans those and the lifted level-0
        # ones together.
        log.info(
            "  %d off-grade edges took their height from the structure, sampled directly at "
            "%d stations",
            report.edges_sampled,
            report.vertices_sampled,
        )
        log.info(
            "  %d level-0 ends lifted onto a ramp; resampling added %d stations across both",
            report.ends_lifted,
            report.vertices_added,
        )
        log.info(
            "  %d of them carried on past a touch of the ground to the structure's foot, "
            "%d let down from a structure that stops in the air, %d refused for not landing "
            "inside their edge",
            report.ends_carried_on,
            report.ends_let_down,
            report.ends_not_let_down,
        )
        log.info(
            "  %d stations published as resting on structure, drawn at their authored width",
            report.vertices_on_structure,
        )
        # Both counts on one line, because the pair is the finding rather than
        # either number: they measure different things and the gap between them
        # is the population `Q23`'s flag could never reach.
        log.info(
            "  %d stations bounded by structure within %.2f m, in the %.2f-%.2f m band above "
            "the ribbon (Q19) - a different question from the line above, not a subset",
            report.vertices_structure_bounded,
            city.roads.deck.bound_reach_m,
            city.roads.deck.bound_low_m,
            city.roads.deck.bound_high_m,
        )
    if report.touchdown_grade_pct and city.roads.deck is not None:
        # Both halves on one line, because the refusals are the reason the
        # distribution can be trusted and a line reporting only the keeps is the
        # clean sweep `Q90` warns this counter must not be able to report. The
        # second half of the test is a type narrowing: no end can be graded by a
        # city that samples no decks.
        median, worst = np.percentile(report.touchdown_grade_pct, (50, 100))
        log.info(
            "  %d off-grade ends descended to grade, %d refused over %.1f%%, %d with no street "
            "to land on; graded across %d at median %.1f%%, max %.1f%%",
            report.ends_descended,
            report.ends_over_grade,
            city.roads.deck.touchdown_max_grade_pct,
            report.ends_no_target,
            len(report.touchdown_grade_pct),
            median,
            worst,
        )
    if report.edges_uncovered:
        log.info(
            "  %d off-grade edges have no structure under them; %d drawn between the roads at "
            "their ends, the rest on the level's flat offset",
            report.edges_uncovered,
            report.edges_bridged,
        )
    if report.ends_landed or report.ends_unlanded:
        log.info(
            "  %d at-grade ends raised to meet a deck above them (P4-3), lift max %.2f m; "
            "%d could not land inside their edge",
            report.ends_landed,
            max(report.landed_lift_m, default=0.0),
            report.ends_unlanded,
        )
    if report.edges_followed:
        log.info(
            "  %d at-grade edges follow the ground; thinning kept %d of the %d stations offered",
            report.edges_followed,
            report.vertices_followed,
            report.vertices_offered,
        )
    if report.turns_unresolved:
        log.warning("  %d turn restrictions had no shared node", report.turns_unresolved)
    if report.vertices_off_terrain:
        log.warning("  %d vertices fell outside the terrain", report.vertices_off_terrain)
    if report.vertices_gated:
        log.warning(
            "  %d structure samples sat under the terrain and were refused", report.vertices_gated
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
