"""`SurfaceReport`: what the surface stage counted while it drew.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from pipeline.gltf import Bounds


@dataclass
class SurfaceReport:
    edges: int = 0
    # Drawn half-width per graph edge id, in metres, **one value per station of
    # that edge's published polyline**. Recorded rather than recomputed
    # downstream: `_prepare` is the one place the widening is applied, and a
    # second evaluation of `drawn_width_m` is a second thing to keep in step with
    # the config.
    carriageway: dict[int, list[float]] = field(default_factory=dict)
    # 🔴 **Where each station's ribbon is CENTRED, beside how wide it is
    # (`Q107`).** Since the clamp the two rails are cut to the deck
    # independently, so the ribbon is not symmetric about the published
    # centreline and `carriageway` alone cannot describe it. `Q106` is what a
    # missing offset costs: four instruments rebuilt the road from a half-width
    # about a centreline the paint had left, and every one was wrong about the
    # off-grade network.
    carriageway_offset: dict[int, list[float]] = field(default_factory=dict)
    # Metres held back from each end of an edge's ribbon so a junction cap can
    # fill the middle, keyed by graph edge id as `(start, end)`. Recorded for the
    # same reason as `carriageway`: `_assign_trims` is the one place the trim is
    # decided, and a downstream re-derivation would be a second thing to keep in
    # step with the junction rule.
    trims_m: dict[int, tuple[float, float]] = field(default_factory=dict)
    # Every junction cap's hull ring, as `(level, (k, 3) x/y/z)` (`Q92`).
    # Recorded for the reason `_record_hidden_kerbs` gives about coverage: the
    # ring depends on where *every* arriving ribbon ended, trims and clamps
    # included, so a second derivation in a marking stage would disagree near
    # the caps and tell nobody which answer was right.
    cap_rings: list[tuple[int, np.ndarray]] = field(default_factory=list)
    # Every stub cluster (`P3-31`) as `(level, node ids)`, two nodes or more, at
    # every level — published for `signals.py` (`Q173`), which reads a junction
    # as one of these or a lone node: a grouping by distance would be a free
    # radius (`Q72`), and these are the two trim decisions already made.
    junction_clusters: list[tuple[int, list[int]]] = field(default_factory=list)
    # Every drawn carriageway strip's two rails, as `(edge id, level, (rail,
    # rail))` with the rails **in the order `_Builder.strip` received them**
    # (`P3-32`'s residue). Recorded where `_draw_edge` lifts them, so the
    # record and the drawing are one pair of arrays: a marking stage that
    # rebuilt the rails from `carriageway[]` would lose the mitre's
    # along-displacement, which is exactly the centimetre `_off_line` measures.
    ribbon_rails: list[tuple[int, int, tuple[np.ndarray, np.ndarray]]] = field(default_factory=list)
    # The level-0 carriageway that is no ribbon (`Q129`, `P3-33c`): `R` less
    # every ribbon, as `(n, 3, 3)` triangles facing up. Published for the reason
    # `cap_rings` is — `DrawnSurface` rebuilds the drawn surface from the
    # manifest, and these are drawn — and it is what the hull caps, the through
    # corridors and the paint flanks were at level 0.
    area_triangles: np.ndarray = field(default_factory=lambda: np.zeros((0, 3, 3)))
    # Level-0 edges whose rails are their territory, and the published stations
    # of those with NO territory, which keep the plain `width_m` ribbon — a run
    # past its region's rectangle (`Q116`). Reachable, so a rise is a finding.
    territory_edges: int = 0
    territory_fallback_stations: int = 0
    # Level-0 edges that HAVE a territory whose `vertex_station` does not index
    # this polyline — `carriageway_region.json` built off another graph than the
    # one being drawn. The edge keeps the plain `width_m` ribbon, whole, which is
    # the invented width back and renders as a road; silent until `P3-35c`.
    # Must be 0: `region` runs before `surface`, so only a stale file reaches it.
    territory_mismatched_edges: int = 0
    # Level-0 edges of this region's own with NO territory row at all, drawn as
    # the plain `width_m` ribbon — `region.json`'s `edges_without_territory` seen
    # from the side that draws it. A run wholly past the rectangle is the
    # ordinary case (`Q116`), so this is reported and not required to be 0.
    territory_missing_edges: int = 0
    # Metres of kerb drawn along an AREA's edge — the junction corners and bays no
    # ribbon's rail runs along. Zero with areas drawn is every corner kerbless.
    area_kerb_m: float = 0.0
    # Area triangles laid flat, steeper than `area_max_grade_pct` and taller than
    # `area_max_rise_m`: at their lowest corner beside a structure (`Q338`), at
    # their highest beside a tunnel approach (`Q349`).
    area_flattened: int = 0
    # Kerbed islands standing in the carriageway, each ringed and topped — the
    # ones a rail was read through lie UNDER a ribbon (`Q131`).
    islands: int = 0
    # Territory edges whose PAINTED lane count was cut to what their share can
    # carry at TPDM's narrow lane. One-sided; reachable at zero.
    territory_lanes_capped: int = 0
    # Per territory edge, `(half widths, offsets)` of the kerb-to-kerb corridor at
    # each published vertex — `carriageway`'s shape and frame, a second extent.
    corridor: dict[int, tuple[list[float], list[float]]] = field(default_factory=dict)
    # The lane count each territory edge is PAINTED with, keyed by edge id — the
    # graph's `lanes` under `territory_lanes_capped`'s ceiling. Published because
    # `tools/lane_paint.py` grades the strip the shader paints, and that strip is
    # cut by this count and not by the graph's.
    lanes_painted: dict[int, int] = field(default_factory=dict)
    junctions: int = 0
    # The region join (`P5-7f`, `Q116`'s one exception): ends of the
    # neighbour's runs offered to the cap hull, caps that took one, and caps
    # refused because their node lies in the neighbour — whose build draws them.
    foreign_ends: int = 0
    caps_with_foreign_mouth: int = 0
    caps_in_neighbour: int = 0
    # `P3-31`: edges clamped at both ends (`_Edge.is_stub`), the clusters of
    # nodes those stubs join, and the nodes in them. A cluster is capped once,
    # so `junctions` falls by `cluster_nodes - clusters` against the per-node
    # count. 🔴 **`clusters` is reachable at zero** — raise
    # `junction_trim_max_fraction` until no ceiling binds and every node is
    # capped on its own again — which is what makes it a counter rather than a
    # tautology (`Q72`); `test_a_looser_ceiling_dissolves_the_cluster` is the
    # mutation.
    stub_edges: int = 0
    clusters: int = 0
    cluster_nodes: int = 0
    # Through corridors drawn across clusters (`P3-31`, second finding): one
    # convex quad per pair of arms at different nodes whose far axes run
    # through, drawn as a cap of its own. Reachable at zero — a cluster whose
    # arms all turn off, or none of whose arms splays — so it is a counter.
    corridors: int = 0
    # Edge **ends** that resolved to half of an opposed one-way pair — two per
    # pair, because each half publishes its own offset. Reported because it is
    # the population two markings depend on and neither the graph nor the ribbon
    # states it: a detection that stopped matching would put a centre line back
    # on nothing, silently.
    opposed_pair_ends: int = 0
    # Ends that were detected and then could not be said. Counted separately
    # rather than folded into the line above, because the two failures want
    # different fixes — nothing detected is a pairing problem, detected and
    # unpublishable is a range problem — and one number cannot tell them apart.
    opposed_pairs_unpublishable: int = 0
    # Ends that chose a partner which did not choose them back, and so published
    # nothing. 🔴 **This is the counter that can fail**, and it is the whole
    # reason the pairing is mutual: each half computes the join in its own lane
    # coordinate, so two halves naming different partners name different lines —
    # which is the 3.9 m double line `P3-12` shipped and then removed. It is
    # reachable at zero (`test_a_one_sided_vote_publishes_nothing`) and non-zero
    # on this region, which is `Q72`'s test of a counter passed both ways.
    opposed_pairs_one_sided: int = 0
    # 🔴 **The pairs themselves, for the stage that draws the join as geometry**
    # (`Q125`). Keyed by the unordered pair of `roadgraph.json` edge ids, so each
    # pair is held once — against `opposed_pair_ends` above, which counts both
    # halves.
    #
    # ⚠️ **Written once, by `build_region`.** `_read_offside` finds the pairs by
    # list position and *returns* them rather than booking them here, because the
    # published ids are in scope only in `build_region`: a field whose keyspace
    # changed meaning partway down the stage would be one a later counter or an
    # early return could read in the wrong frame.
    #
    # ⚠️ **Not the population `centre_step` publishes.** These are every mutual
    # pair; `opposed_pairs_unpublishable` is the ones whose join the *shader*
    # cannot reach in its own lane coordinate, which is a limit on the codec and
    # not on a line drawn between two centrelines.
    opposed_pairs: dict[tuple[int, int], float] = field(default_factory=dict)
    # Movements that qualified as running through a node and had their mitre fed
    # into its cap. Reported so a predicate that stopped matching would show.
    #
    # ⚠️ **Not** a count of caps this changed. A straight-through movement
    # qualifies, and its apex lands on the boundary the hull already had — so a
    # region of pure crossroads reports a number here and draws exactly what it
    # drew before. Saying how many caps actually grew would mean hulling twice.
    through_movements: int = 0
    triangles: int = 0
    # Vertices of the mesh as BUILT, before the cut — the count the shader and
    # every attribute is stated in. `chunk_vertices` is the count after the cut,
    # summed over the chunks, and their difference is what the cut cost:
    # `cut_vertices = chunk_vertices - vertices`, published rather than derived.
    vertices: int = 0
    chunk_vertices: int = 0
    bytes: int = 0
    aabb: Bounds | None = None
    # One row per road chunk written — `id`, `file`, `triangles`, `vertices`,
    # `bytes`, `aabb` — in tile-id order. The chunk is the tile the quad's (or
    # cap's) plan centre falls in; see `_Builder.chunk`.
    chunks: list[dict[str, Any]] = field(default_factory=list)
    # Ends held back from a node so a cap can fill the middle, and how many of
    # those hit the length ceiling instead of the junction radius. A high clamp
    # count means the trim factor is wide for the region's block size.
    trimmed_ends: int = 0
    clamped_trims: int = 0
    # The vertical step at each node where the graph changes elevation level.
    # Reported every run because it is the one thing about this output that is
    # not drivable, and it is inherited rather than introduced.
    #
    # Kept as the whole distribution rather than a running maximum since
    # `P2-7`: the maximum is now the five tunnel portals, which are a void and
    # will never close, and quoting it alone would report a stage that closed 26
    # of these 36 as one that closed none.
    level_steps_m: list[float] = field(default_factory=list)
    # `P4-3`: off-grade node groups left untrimmed and uncapped because a street
    # meets them there; see `_landing_groups`.
    landing_groups: int = 0
    # Metres of kerb line dropped because a neighbouring carriageway had already
    # covered it. Reported every run because it is a *large* number against a
    # region's total kerb, and a collapse in it would mean the overlap test had
    # stopped finding anything rather than that the region had tidied itself up.
    buried_kerb_m: float = 0.0
    # Per edge and side, the ribbon-metre ranges where the kerb is not drawn —
    # `buried_kerb_m`'s own decision, kept rather than only summed, because
    # `P3-19` has to know *where*. Ribbon metres, so zero is the trimmed start
    # and a consumer subtracts `trim_m[0]` from a published-polyline distance.
    kerb_hidden_m: dict[int, dict[str, list[list[float]]]] = field(default_factory=dict)
    # Triangles left facing downward, and the area they cover. Tracked rather
    # than assumed away: `boundary` removes all but a handful at the region's
    # sharpest hairpin, and a jump in either number means a ribbon has started
    # folding somewhere new.
    inverted: int = 0
    inverted_area_m2: float = 0.0
    # `Q23`'s own number: metres of **level-0** centreline the graph reports as
    # resting on structure, and which this stage therefore draws at its authored
    # width instead of widening. 1,070 m of it when the question was raised, all
    # of it widened. Reported here so the acceptance figure comes off the stage
    # that acted on it rather than only off `tools/overhang.py`.
    on_structure_m: float = 0.0
    # `Q19`'s equivalent: metres of level-0 centreline with structure standing
    # *beside* it.
    #
    # 🔴 **Measured and NOT acted on**, which is the difference between this and
    # every other number in this block. `_half_widths` says why the narrowing it
    # would license was built, measured and refused. Reported so the population
    # stays visible while nothing draws on it — a flag published with no counter
    # is a flag nobody can tell has stopped being computed.
    #
    # ⚠️ **Reported beside `on_structure_m` and never summed with it.** The two
    # overlap — a deck station is usually walled as well — so a total would
    # double-count the viaducts. What the pair is for is the *gap*: metres
    # bounded but not on structure are exactly what `Q23`'s flag cannot reach.
    structure_bounded_m: float = 0.0
    # `P3-13`'s cost and `P3-13`'s known error.
    #
    # ⚠️ `kerb_stations` is **stations, not vertices**: a station lands on the
    # carriageway strip and on every kerb strip beside it that keeps it, so
    # Wan Chai's 1,179 cost 4,252 vertices rather than 2,358.
    #
    # `kerb_rail_stations` is how many the kerb rails still carry — 390 of the
    # 1,179 — and `_rail_stations` has the argument for why that is not zero.
    # `kerb_rail_offset_m` is the worst distance any *dropped* station sat off
    # the line it was dropped onto, against `_STRAIGHT_M`'s bar.
    #
    # `kerb_minority_m` is metres drawn as the wrong *kind* of line, because the
    # codec says one kind per edge side and the source does not promise one; see
    # `_kerbside`.
    kerb_stations: int = 0
    kerb_rail_stations: int = 0
    kerb_rail_offset_m: float = 0.0
    # `Q107`. Edges that carried a deck rim at all — the population the clamp
    # can reach, and every other edge is untouched by arithmetic.
    deck_rim_edges: int = 0
    # `Q113`. Published vertices whose rim was discarded because the edge is not
    # on structure there — a descending ramp standing on the ground, whose deck
    # walk still found a sliver of slab. Counted rather than assumed silent: it
    # is the population the fix reaches, and a jump in it means the deck walk or
    # `on_structure` has moved rather than the roads having.
    deck_rim_off_structure: int = 0
    # Published stations where the clamp actually cut the ribbon. ⚠️ **Counted
    # against the published width, not against the rim**, so it says how often
    # the deck was narrower than the paint rather than how often a rim existed —
    # the second is `deck_rim_edges` and reads as the flag rather than the
    # finding (`Q58`).
    clamped_stations: int = 0
    # 🔴 **Stations where the two rails would have crossed and the ribbon was
    # left as it was.** The fallback `Q105` said any build owes: the drawn
    # ribbon lies wholly off its own deck there, so the clamp has no answer, and
    # collapsing to zero would put a hole in the road rather than a narrow one.
    # ⚠️ **A rise here is a finding to go and look at, never a bar to retune** —
    # it means more of the network is drawn off its own structure.
    clamp_refused_stations: int = 0
    # `P3-35g1`. Published stations whose ribbon was carried back onto its deck
    # before the cut, and those left hanging because the deck would hold the
    # ribbon twice. ⚠️ The second is the counter that can fail: at zero with the
    # first in the hundreds, the whose-deck bar has stopped refusing.
    slid_stations: int = 0
    slide_refused_stations: int = 0
    kerb_minority_m: float = 0.0
    # Two-way edges whose published `lanes_forward` is past what the codec's
    # two bits can say, drawn at their old middle instead (`Q126`). 0 here and
    # reachable only by a two-way single carriageway with four lanes one way.
    lanes_forward_unsaid: int = 0

    @property
    def level_changes(self) -> int:
        return len(self.level_steps_m)

    @property
    def max_level_step_m(self) -> float:
        return max(self.level_steps_m, default=0.0)
