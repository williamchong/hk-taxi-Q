"""Published turn arrows, drawn as their own mesh (`P3-15`, closes `Q53`'s arrow half).

`Q53` held arrows out of `P3-12` because "there is no marking data in any
source". `Q57` retired that reason on 2026-08-20 — it reasoned about Road
Network v2, the *semantic* dataset, and concluded about the whole estate — and
what was left was a **cost and registration** argument. This is that work.

Three things make this stage different from the ribbon markings beside it, and
each one is why it is a separate mesh rather than another field in
`surface.py`'s codec:

- **`TEXCOORD_1.x` has no room and the wrong shape.** It is a per-edge constant
  with no spare bits since `Q126` filled the last two; an arrow is a *point*
  feature, which is `Q54`'s V-range problem, and `COLOR_0.a` — the channel that
  solved it for the kerbside — is spent on the kerbside extent.
- **The junction fade blanks exactly where arrows live.** `road_markings.tres`
  fades the last `fade_m` = 6 m of every edge, priced against the 4.21 m
  worst-case cap overlap, and already leaves 121 of 797 edges with no marking at
  all. An approach arrow drawn on the ribbon would fade out at the junction it
  is about.
- **The cap overlap is still there.** `Q53`: "anything drawn *on* a cap
  re-exposes it immediately." Separate geometry lifted above both cap and arm is
  immune, the same way `ART_DESIGN.md` says a world-space box junction is.

🔴 **An arrow is drawn where TD surveyed it since `P3-36` (`Q134`), and the lane
slot is the fallback and the instrument.** Until then the published position
was read as a fraction across the road and the arrow redrawn at its slot's
centre, because an arrow at its true offset sat about a metre off the lane
dividers `P3-12`'s shader cut the ribbon into. `Q132` switched those dividers
off and drew TD's surveyed lines instead, so the reason inverted: the slot
centre became the position that reads as a rendering fault — FLEMING ROAD's row
of three stood up to 2.07 m off the lanes painted beside it, one arrow astride
a line. The arrows and the lines are one survey and are now drawn in one frame.
⚠️ **The slot still carries an arrow whose surveyed offset is outside the drawn
ribbon** (`_placed_offset`, the `outside_drawn_ribbon` population), and
`_lane_of` still reads the offset as a fraction for every counter that grades
`lanes` — that half of `Q96` is untouched.

⚠️ **Nothing here rotates an arrow.** A symbol whose bearing disagrees with its
edge has matched the wrong edge and is refused; turning it to agree would be an
invented marking in `Q54`'s sense, and it would render perfectly.

🔴 **Since `P5-4` (`Q115`) `arrows.glb` is a LIBRARY — one mesh per `RM` code,
drawn flat at the origin with its nose north — and the city is
`arrows_placements.json`**: one stand per drawn arrow carrying its position,
its heading as the compass `rot_y_deg`, and a **`pitch_deg`** between the deck
heights under its tail and its nose, so a rigid glyph reproduces the arrow laid
along its grade. The lane snap, every refusal and every counter stay here; only
the output form changed, from triangles to a transform. ⚠️ **The glyph is
rigid, where the merged build sheared it** — the old draw kept every vertex at
its plan position and interpolated the height along the shaft, which is not a
rotation and has no transform. On the region's grades the two differ by
millimetres (measured at the build, `Q115`), and the rigid form is the more
faithful one: TD's `LENGTH` is the length painted *on* the road, not its plan
projection.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from pipeline.arrow_glyphs import (  # noqa: F401
    _AT_GRADE,
    _SIDES,
    Symbol,
    ccw,
    glyph_polygons,
    read_symbols,
)
from pipeline.arrow_report import ArrowReport, DeckArrowReport
from pipeline.arrow_rows import (  # noqa: F401
    _along,
    _count_overlapping,
    _count_rows,
    _count_stacked,
    _grade_against_the_graph,
    _Laid,
    _offset,
    _row_reading,
    _runs,
)
from pipeline.config import (
    ArrowGlyph,
    Arrows,
    Config,
    load_config,
)
from pipeline.documents import read_document, write_document
from pipeline.drawnroad import Ribbon, nearside, ribbons
from pipeline.drawnsurface import DrawnSurface
from pipeline.gltf import MeshData
from pipeline.meshbuild import FlatBuilder
from pipeline.placements import Placement, pitch_between, placement, stand_library, stood
from pipeline.polyline import (
    Segments,
    axis_residual_deg,
    directed_residual_deg,
    frame,
)
from pipeline.roads import ROADGRAPH_NAME, read_graph
from pipeline.surface import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA, downward_facing

log = logging.getLogger(__name__)

ARROWS_NAME = "arrows.glb"
ARROWS_MANIFEST_NAME = "arrows.json"
# 2 since `P5-4` (`Q115`): `arrows.glb` is a LIBRARY — one mesh per `RM` code,
# flat at the origin, nose north — and the arrows stand where
# `arrows_placements.json` puts them, pitched to their grade. `triangles`,
# `vertices` and `aabb` still describe what is DRAWN, so a reader comparing them
# to the merged build reads the same numbers; `library_*`, `placements`,
# `placements_document` and `pitch_deg` are new. A v1 reader publishing a
# `city.json` with no `arrows_placements` would ship a library and stand nothing
# on it.
ARROWS_MANIFEST_SCHEMA = 2
ARROWS_PLACEMENTS_NAME = "arrows_placements.json"


def glyph_mesh_name(code: str) -> str:
    """The library mesh drawn for one publisher code: `RM1017`.

    ⚠️ **No `-col` suffix.** Paint is not a collider. The same reasoning
    `TRAMWAY_MESH_NAME` records, with less room for doubt: a 15 mm step of paint
    modelled as collision geometry is a kerb across every lane in the city.
    Per code rather than per movement set because the code is what the
    publisher wrote and what an artist replacing a glyph would look up — the
    4 m and 6 m variants of one marking are two codes and two meshes.
    """
    return f"RM{code}"


# glTF material name, the contract channel `SURFACE_MATERIAL` and
# `TRAMWAY_MATERIAL` use: `tools/generated_scene_import.gd` maps this string onto
# `tuning/arrows.tres` and nothing else.
ARROWS_MATERIAL = "arrows"


def _place(polygon: np.ndarray, x: float, z: float, heading_deg: float) -> np.ndarray:
    """A glyph polygon in game plan space, at `(x, z)` pointing along `heading_deg`.

    Heading is clockwise from north, and north is `-Z`: forward is
    `(sin h, -cos h)` and right is `(cos h, sin h)`.
    """
    forward, right = frame(heading_deg)
    return np.array([x, z]) + polygon[:, :1] * right + polygon[:, 1:2] * forward


def _lane_of(offset_m: float, carriageway_m: float, lanes: int) -> tuple[int, bool]:
    """Which drawn lane slot a surveyed offset falls in, and whether it fell outside.

    ⚠️ **Outside the SURVEYED carriageway, which is not 'past the kerb'.** The
    kerb is the edge of the ribbon `surface.py` drew, and that test is
    `outside_drawn_ribbon` at the call site. Since `drawn = max(width_m, floor)`
    the drawn ribbon is never narrower, so this fires on a strict superset —
    38 against 9 — and the two names must not be traded for each other.

    The published offset read as a fraction of the carriageway rather than as a
    distance — the one step that survives the widening, because the ribbon is
    drawn wider about the same centreline.

    🔴 **The denominator is the SURVEYED carriageway and never
    `lanes x lane_width_m`.** That identity was `roadgraph.json`'s until `Q95`
    measured `width_m`, and this stage went on reconstructing it for itself on
    292 of 737 level-0 edges — reading `e351` CANAL ROAD EAST's 16.11 m as 6.4.
    Too small a denominator inflates the fraction, so arrows reach the clamp
    early and pile into the outer lanes while the centre lane goes
    under-populated. Dividing by `lane_width_m` would also be `Q94`'s refusal one
    frame over: 3.2 m is the constant under test.

    ⚠️ **`lanes` is the slot count on the DRAWN ribbon, and stays.** `U` is
    `TEXCOORD_0`'s lane coordinate — 0 at the nearside kerb, `lanes` at the
    offside — and `offset_m` is positive to the nearside, so the two run opposite
    ways and `U = lanes * (1 - fraction) / 2` is the conversion.

    ⚠️ **At `lanes == 2` this reduces to the SIDE of `offset_m` and no width can
    reach it**: `int(1 - fraction)` is 1 below the centreline and 0 above it
    whatever the denominator. ⚠️ Not `sign`, which is 0 at the centreline where
    this returns 1 — every bucket boundary ties toward the higher index, so an
    arrow digitised exactly on the centre of a two-lane road is offside.

    The graph calls **670 of 737** level-0 edges two-lane,
    leaving **67** with three or more — and of those, the **36** whose published
    width is not `lanes x lane_width_m` are every edge this can move. Recorded
    in `Q96` as a finding about how little the width buys downstream, and pinned
    by a test so a change to this arithmetic has to face it rather than discover
    it.

    The clamp is returned rather than counted here, because an offset past the
    surveyed carriageway is a disagreement between two published quantities —
    `e309` is 6.52 m wide carrying an authored three lanes — and naming it is the
    detector this stage did not have.
    """
    if not carriageway_m > 0.0 or offset_m != offset_m:
        # ⚠️ **Unreachable from `build_region` — `ribbons()` refuses such an edge
        # before a ribbon exists**, so this never reaches `outside_carriageway`
        # and the counter stays one population. Kept so the function is honest
        # standalone rather than returning a confident lane 0.
        #
        # 🔴 **`not x > 0.0` and `x != x`, never `x <= 0.0`.** Both
        # comparisons are False for NaN, so the arithmetic form of this guard
        # lets a NaN through, `min(1.0, nan)` returns 1.0, and the arrow draws
        # neatly at the nearside kerb with no counter firing.
        return 0, True
    fraction = offset_m / (0.5 * carriageway_m)
    clamped = abs(fraction) > 1.0
    fraction = max(-1.0, min(1.0, fraction))
    return max(0, min(lanes - 1, int(0.5 * lanes * (1.0 - fraction)))), clamped


def _offset_of(lane: int, half_width_m: float, lanes: int) -> float:
    """Where a lane slot's centre sits on the DRAWN ribbon, from that ribbon's middle.

    ⚠️ **From the ribbon's middle, not from the centreline** — the caller adds
    `Ribbon.offset_at`, because the drawn ribbon is `[offset - half, offset +
    half]` (`Q106`) and this knows only the half.

    🔴 **The exact inverse of `_lane_of`, and they must be read together.** One
    rule — `U = 0` at the nearside kerb, `offset_m` positive to the nearside — is
    expressed once each way, and a change to that convention is a change to both.
    Split across a named function and an inline expression it was a change to one
    of them, which is `Q59`'s mirrored-city class: the whole region renders
    perfectly with every arrow on the wrong side.

    ⚠️ **The two differ in FRAME and that is the entire point of `Q96`.**
    `_lane_of` divides by the carriageway the publishers surveyed; this
    multiplies by the half-width `surface.py` actually drew, which is floored.
    Reading a published offset against the drawn ribbon would pull every arrow
    toward the centre on a floored street.
    """
    return half_width_m * (1.0 - 2.0 * (lane + 0.5) / lanes)


def _slot_offset(ribbon: Ribbon, t: float, lane: int) -> float:
    """Where a lane slot's centre is drawn, from the centreline, nearside positive.

    🔴 **The slot is found in the surveyed frame and DRAWN in the drawn one, and
    the drawn one has a middle that is not the centreline** (`Q106`). `_lane_of`
    stays `Q96`'s; only where the slot's centre lands moves. Without the middle,
    `EXPO DRIVE EAST` `e657`'s arrows stood 2.2 m out of the lanes the markings
    shader paints, because the shader cuts the ribbon it is handed and this cut
    one centred on a line the ribbon is not centred on.
    """
    return ribbon.offset_at(t) + _offset_of(lane, ribbon.half_width_at(t), ribbon.lanes)


def _inside_share(ribbon: Ribbon, t: float, offset_m: float) -> bool:
    """Whether a surveyed offset lies inside its host's drawn ribbon — one
    definition for `outside_drawn_ribbon` and for `_placed_offset`, which must
    not disagree about it. `<=` and never `>`, `_lane_of`'s guard: a NaN
    offset is inside nothing."""
    return abs(offset_m - ribbon.offset_at(t)) <= ribbon.half_width_at(t)


def _placed_offset(
    ribbon: Ribbon, t: float, offset_m: float, lane: int, *, on_drawn_road: bool
) -> tuple[float, bool]:
    """Where an arrow is DRAWN across its host, and whether the slot had to carry it.

    🔴 **At the offset TD surveyed, since `P3-36` (`Q134`)** — the frame the
    white lines beside it have been drawn in since `Q132`. The slot centre was
    the right answer while `road_markings.tres` cut the ribbon into equal
    strips; with `draw_lane_lines` off the only lane a driver can see is the
    one TD's lines enclose, and FLEMING ROAD's row of three stood 0.82, 0.08
    and 2.07 m off it, the last one straddling a line.

    ⚠️ **The slot is the fallback and not the rule**: a surveyed position over
    no drawn road would paint a footway, so that arrow keeps the slot
    `_lane_of` chose and is counted `placed_by_slot`. 🔴 **"Over no drawn road"
    is two questions and the host's own ribbon is only the first.** At level 0
    `half_width_m` is the host's TERRITORY — its share of a carriageway it may
    split with a neighbour (`Q57`, `Q129`) — and the arrow this task was opened
    over is outside its host's share with the neighbour's tarmac under it:
    `e446` holds 4.18 m of FLEMING ROAD where TD's row of three spans ten. So
    `on_drawn_road` is `DrawnSurface.covers` at the surveyed point, and 14 of
    the two regions' 36 `outside_drawn_ribbon` arrows stand on it.
    ⚠️ **`_lane_of` and the slot stay the lane-count INSTRUMENT** (`stacked_*`,
    `lane_shift_m`, the row reading): they say how well `lanes` describes the
    paint, and they must not move when this does.
    """
    if _inside_share(ribbon, t, offset_m) or (on_drawn_road and offset_m == offset_m):
        return offset_m, False
    return _slot_offset(ribbon, t, lane), True


def build_region(
    city: Config,
    region_id: str,
    *,
    sources_root: Path | None = None,
    out_root: Path | None = None,
) -> ArrowReport:
    """Read the region's published turn arrows and write its `arrows.glb`."""
    spec = city.arrows
    report = ArrowReport()
    out_dir = city.out_dir(region_id, out_root)
    if spec is None:
        # Not an error, and the same shape `tramway` takes: a city whose estate
        # publishes no marking symbols ships none rather than inferring them.
        log.info("city '%s' declares no arrows block; nothing to draw", city.id)
        _write_manifest(out_dir, city, region_id, report)
        return report

    transform = city.game_transform(region_id)
    on_deck: list[Symbol] = []
    symbols = read_symbols(
        city, spec, region_id, transform, report, sources_root=sources_root, deck=on_deck
    )

    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    # ⚠️ **Through `read_document`, not a bare parse.** Every arrow's lane comes
    # from `half_width_m` in here, so a manifest from a build before
    # `SURFACE_MANIFEST_SCHEMA` 4 — when that field was one number rather than
    # one per station — would register the whole region against another build's
    # widths and report `drawn` normally. That is the failure `documents.py`
    # exists to stop, and `clearance.py` reads the same document the same way.
    surface = read_document(
        out_dir / SURFACE_MANIFEST_NAME,
        SURFACE_MANIFEST_SCHEMA,
        f"python -m pipeline.surface --region {region_id}",
    )
    drawn = ribbons(graph, surface)
    # The road as `surface.py` drew it, caps and every edge's share together —
    # what `_placed_offset` asks whether a surveyed arrow has tarmac under it.
    road = DrawnSurface.of(surface, level=0)
    # Level 0 only, the same restriction `kerbside.py` and `tramway.py` both
    # make: for 7% of the kerbside samples the nearest edge of *any* level was
    # elevated, and the street the marking is actually on was a median 4 m away.
    segments = Segments.of([edge for edge in graph["edges"] if int(edge["elevation_level"]) == 0])

    # The accumulator is `meshbuild.FlatBuilder`; the channel decision is this
    # stage's and stays recorded here. ⚠️ **Position and normal only — no `COLOR_0`,
    # no `TEXCOORD_0`, no `TEXCOORD_1`.** The colour is authored in
    # `game/tuning/arrows.tres` beside the markings it matches (`Q53` deliberately
    # kept paint out of `materials:`), and the first draft's unread glyph-local
    # `TEXCOORD_0` cost 59 KB of a 257 KB asset — a channel earns its place when
    # something reads it (`Q54`).
    # 🔴 **One builder per code, not one for the region** (`P5-4`). A code is
    # drawn ONCE, flat at the origin with its nose north, and every arrow of it
    # is a stand — position, heading, pitch — so the library glyph is the
    # arrow `_place` would have drawn at heading 0, and `tests/test_arrows.py`
    # pins the stood copy against the in-place draw.
    library: dict[str, FlatBuilder] = {}
    stands: list[Placement] = []
    laid: list[_Laid] = []
    for symbol in symbols:
        snap = segments.nearest(symbol.x, symbol.z)
        if snap.distance_m > spec.max_offset_m:
            report.too_far += 1
            continue
        residual = axis_residual_deg(symbol.heading_deg, snap.heading_deg)
        # ⚠️ **Recorded before the refusal, not after**, and the order is the
        # whole value of the number. Appending it below the guard would confine
        # every percentile to `bearing_tolerance_deg` **by construction** — the
        # exact trap `Q58` recorded when `drawn_gauge_m` was published as the
        # tramway join's detector and could not read outside `pair_tolerance_m`.
        # Published from here, the distribution's tail is the population that
        # matched badly, and `off_bearing` counts what it cost.
        report.axis_residual_deg.append(residual)
        report.offset_m.append(abs(snap.offset_m))
        if residual > spec.bearing_tolerance_deg:
            # Matched a road it is not on. Refused, never rotated onto it.
            report.off_bearing += 1
            continue
        ribbon = drawn.get(snap.edge)
        if ribbon is None or ribbon.lanes < 1:
            report.no_lane += 1
            continue

        directed = directed_residual_deg(symbol.heading_deg, snap.heading_deg)
        if ribbon.one_way and directed > 90.0:
            # ⚠️ **Refused, not recorded.** An arrow pointing against a one-way
            # street is not a thing the world contains, so this symbol has
            # either matched the wrong edge or found a one-way the graph has
            # backwards — and both mean drawing it would assert something false
            # on a street the `P3-9a` drivers know.
            #
            # Measured, the population is two shapes. Most of it is an opposed
            # carriageway pair — Fleming Road, Tonnochy Road — where the arrow
            # belongs to the *other* ribbon a few metres away and the axis test
            # cannot see it, because the two ribbons are parallel by
            # construction. The rest sit 2 m from a street whose own direction
            # is the thing in doubt.
            #
            # Re-matching to the nearest edge that agrees would recover them and
            # is deliberately not done: it would move an arrow onto a road
            # nothing checked, and `GAME_DESIGN.md` prices a missing arrow at
            # nothing against a misplaced one. The count is the finding.
            report.against_one_way += 1
            continue
        if not ribbon.one_way:
            report.drawn_on_two_way += 1

        lane, outside_carriageway = _lane_of(snap.offset_m, ribbon.carriageway_m, ribbon.lanes)
        if outside_carriageway:
            report.outside_carriageway += 1
        glyph = spec.glyphs[symbol.code]
        along_m = snap.t * ribbon.length_m
        slot_offset_m = _slot_offset(ribbon, snap.t, lane)
        report.lane_shift_m.append(abs(slot_offset_m - snap.offset_m))
        if not _inside_share(ribbon, snap.t, snap.offset_m):
            report.outside_drawn_ribbon += 1
        drawn_offset_m, by_slot = _placed_offset(
            ribbon, snap.t, snap.offset_m, lane, on_drawn_road=road.covers(symbol.x, symbol.z)
        )
        if by_slot:
            report.placed_by_slot += 1
            report.fallback_shift_m.append(abs(drawn_offset_m - snap.offset_m))

        # The deck under the arrow's two ends, off the host edge's own polyline.
        # ⚠️ **The sign is load-bearing.** `axis_residual_deg` folds modulo 180,
        # so an arrow on the far side of a two-way street legitimately points
        # *backwards* along its edge — and without this its nose and tail heights
        # come out swapped, tilting it against the grade instead of with it.
        half_t = 0.5 * glyph.length_m / ribbon.length_m
        if directed > 90.0:
            half_t = -half_t
        y_tail = float(np.interp(snap.t - half_t, ribbon.at, ribbon.height_m))
        y_nose = float(np.interp(snap.t + half_t, ribbon.at, ribbon.height_m))
        if along_m < ribbon.trim_start_m or along_m > ribbon.length_m - ribbon.trim_end_m:
            report.over_a_cap += 1

        # Nearside is *left* of travel — `U = 0` is the rail `surface.mitres`
        # offsets to the left — so it is `-right` in the edge's own frame.
        near = nearside(snap.heading_deg)
        centreline = np.array([symbol.x, symbol.z]) - snap.offset_m * near
        placed = centreline + drawn_offset_m * near
        slot_at = centreline + slot_offset_m * near
        y_tail, y_nose, off_road = _end_heights(
            road, placed, symbol.heading_deg, glyph.length_m, (y_tail, y_nose)
        )
        report.ends_off_drawn_road += off_road

        if symbol.code not in library:
            library[symbol.code] = FlatBuilder(ARROWS_MATERIAL)
            _draw_glyph(library[symbol.code], spec, glyph)
        stand = _stand(spec, symbol, glyph, placed, y_tail, y_nose)
        stands.append(stand)
        report.pitch_deg.append(abs(float(stand["transform"]["pitch_deg"])))
        report.drawn += 1
        key = "+".join(glyph.movements)
        report.by_glyph[key] = report.by_glyph.get(key, 0) + 1
        laid.append(
            _Laid(
                slot_at,
                int(snap.edge),
                lane,
                glyph.movements,
                glyph.length_m,
                along_m,
                float(snap.offset_m),
                directed > 90.0,
                placed,
            )
        )

    # After the street and into the same library, so a region's first `RM` code
    # is still the street's and the level-0 stands keep their order (`P3-37b`).
    for symbol, placed, y_tail, y_nose in stand_on_decks(
        graph, surface, on_deck, spec, report.deck
    ):
        glyph = spec.glyphs[symbol.code]
        if symbol.code not in library:
            library[symbol.code] = FlatBuilder(ARROWS_MATERIAL)
            _draw_glyph(library[symbol.code], spec, glyph)
        stands.append(_stand(spec, symbol, glyph, placed, y_tail, y_nose))

    _count_stacked(laid, report)
    _count_overlapping(laid, report)
    _count_rows(laid, drawn, report)
    _grade_against_the_graph(graph, report)

    # A library mesh is named after the code it draws — `RM1017` — so a region
    # publishing both lengths of one marking ships two meshes, and an artist
    # replacing one replaces one.
    meshes: list[MeshData] = []
    for code in sorted(library):
        built = library[code].build(glyph_mesh_name(code))
        if built is not None:
            meshes.append(built)
    library = stand_library(meshes, stands)
    if meshes:
        # ⚠️ **`inverted` is asked of every DRAWN copy, not of the library.** A
        # rotation about `Y` preserves winding, so the library's answer would be
        # the city's — but the pitch is a second rotation, and a stand pitched
        # past vertical faces the ground while its glyph faces the sky. Asked
        # of the stood copies it is reachable in exactly that way, which is the
        # test `Q72` says a counter has to pass.
        by_name = library.by_name
        for entry in library.stands:
            count, area = downward_facing(stood(by_name[entry["mesh"]], entry))
            report.inverted += count
            report.inverted_area_m2 += area
        library.publish(report)
        standing = report.drawn + report.deck.drawn
        library.require_every_stand(standing, f"{standing} arrows")
        report.bytes = library.write(
            out_dir, ARROWS_NAME, ARROWS_PLACEMENTS_NAME, city.id, region_id
        )

    _write_manifest(out_dir, city, region_id, report)
    return report


def _end_heights(
    road: DrawnSurface,
    placed: np.ndarray,
    heading_deg: float,
    length_m: float,
    centreline: tuple[float, float],
) -> tuple[float, float, int]:
    """A street arrow's tail and nose heights, and how many of the two ends
    kept the host centreline's.

    🔴 **The road drawn under the glyph's own two ends (`P3-39`, `Q135`), as
    `stand_on_decks` reads a deck.** Since `P3-36` an arrow stands where TD
    surveyed it — metres off its host's centreline, on a neighbour's share or
    a cap — and the host's polyline is the height of neither: deeper than
    10 mm inside the carriageway read 31 → 9 of Wan Chai's 3,284 triangles and
    36 → 21 of Causeway Bay's 647 on `paint_clearance`. ⚠️ **An end over
    nothing drawn keeps `centreline`'s height and is counted**, never refused:
    the street's void rule is `Q54`'s, a footway is under it, and the rim
    refusal is the decks' alone (`roadmarks.md`).
    """
    ahead = 0.5 * length_m * frame(heading_deg)[0]
    heights, off_road = [], 0
    for end, fallback in zip((placed - ahead, placed + ahead), centreline, strict=True):
        x, z = float(end[0]), float(end[1])
        if road.covers(x, z):
            heights.append(road.height_at(x, z))
        else:
            heights.append(fallback)
            off_road += 1
    return heights[0], heights[1], off_road


def stand_on_decks(
    graph: dict,
    surface: dict,
    symbols: Sequence[Symbol],
    spec: Arrows,
    report: DeckArrowReport,
) -> list[tuple[Symbol, np.ndarray, float, float]]:
    """Each deck arrow that stands: its symbol, plan position, tail and nose heights.

    🔴 **Hosted among OFF-GRADE edges only, and stood where TD surveyed it on
    the host level's drawn surface** — `roadmarks.draw_decks`' two rules, for
    its reasons. The street's own bars apply unchanged (`max_offset_m`,
    `bearing_tolerance_deg`, against a one-way); the heights are the deck's
    under the glyph's two ends rather than the host centreline's, because up
    here nothing else says the arrow has a deck under all of it.
    """
    decks = DrawnSurface.decks(surface)
    edges = [edge for edge in graph["edges"] if int(edge["elevation_level"]) in decks]
    if not symbols or not edges:
        report.no_deck_drawn += len(symbols)
        report.check()
        return []
    by_id = {int(edge["id"]): edge for edge in edges}
    segments = Segments.of(edges)

    standing = []
    for symbol in symbols:
        snap = segments.nearest(symbol.x, symbol.z)
        if snap.distance_m > spec.max_offset_m:
            report.too_far += 1
            continue
        if axis_residual_deg(symbol.heading_deg, snap.heading_deg) > spec.bearing_tolerance_deg:
            report.off_bearing += 1
            continue
        host = by_id[int(snap.edge)]
        against = directed_residual_deg(symbol.heading_deg, snap.heading_deg) > 90.0
        if str(host["direction"]) != "both" and against:
            report.against_one_way += 1
            continue
        deck = decks[int(host["elevation_level"])]
        ahead = 0.5 * spec.glyphs[symbol.code].length_m * frame(symbol.heading_deg)[0]
        centre = np.array([symbol.x, symbol.z])
        tail, nose = centre - ahead, centre + ahead
        if not all(deck.covers(float(x), float(z)) for x, z in (centre, tail, nose)):
            report.off_deck += 1
            continue
        report.drawn += 1
        report.under_another_deck += int(
            any(
                other.covers(symbol.x, symbol.z)
                for level, other in decks.items()
                if level != int(host["elevation_level"])
            )
        )
        standing.append((symbol, centre, deck.height_at(*tail), deck.height_at(*nose)))
    report.check()
    return standing


def _draw_glyph(builder: FlatBuilder, spec: Arrows, glyph: ArrowGlyph) -> None:
    """One library glyph: flat in `y = 0`, centred on the origin, nose north.

    This is `_place` at heading 0 — `+v` along `-Z`, `+u` along `+X` — so a
    stand at the symbol's own heading is the arrow that function would have
    drawn in place, and `tests/test_arrows.py` holds the two together. Flat
    rather than at `lift_m`: the lift is the stand's, vertical whatever the
    pitch, which is what the merged build did too.
    """
    for polygon in glyph_polygons(spec, glyph.movements, glyph.length_m):
        plan = _place(polygon, 0.0, 0.0, 0.0)
        builder.polygon(plan, np.zeros(len(plan)))


def _stand(
    spec: Arrows,
    symbol: Symbol,
    glyph: ArrowGlyph,
    placed: np.ndarray,
    y_tail: float,
    y_nose: float,
) -> Placement:
    """Where one arrow stands: between its two deck heights, lifted clear of them.

    ⚠️ **The entry is `placement()`'s shape and nothing more.** `PLAN.md`'s row
    for `P5-4` said "plus lane slot", and the first build wrote the host `edge`
    and the `lane` beside the transform — 26,777 B, 14.6% of the document, that
    no tool, verifier or scene read. `Q54`'s rule is this module's own, two
    dozen lines up: a channel earns its place when something reads it. `_Laid`
    carries both for the graders that do (`_count_stacked`, `_count_rows`).

    ⚠️ **Pitched between the ends rather than laid flat at the centre.** A 4 m
    glyph laid flat on a 5% grade stands 0.1 m proud at one end and 0.1 m
    under the road at the other, and `lift_m` is 0.015 — the sunk end simply
    disappears. One pitch rather than a height per vertex because the
    longitudinal slope is the one that matters and the cross-slope is camber.

    The glyph is rigid and lies along the chord from the deck under its tail
    to the deck under its nose, so its plan footprint is `length_m x cos(pitch)`
    — shorter than the merged build's by `length_m x (1 - cos)`, millimetres
    on a street. `pitch_deg` is positive nose-up, `placed_positions`' sign.
    """
    return placement(
        glyph_mesh_name(symbol.code),
        (float(placed[0]), 0.5 * (y_tail + y_nose) + spec.lift_m, float(placed[1])),
        symbol.heading_deg,
        pitch_deg=pitch_between(y_nose - y_tail, glyph.length_m),
    )


def _write_manifest(out_dir: Path, city: Config, region_id: str, report: ArrowReport) -> int:
    document = {
        "schema_version": ARROWS_MANIFEST_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        # Gated on what was written, for the reason `tramway.json` records: a
        # manifest naming an asset the bundle does not hold is what `CITY_SCHEMA`
        # 11 was bumped over.
        "asset": ARROWS_NAME if report.triangles else None,
        "placements_document": ARROWS_PLACEMENTS_NAME if report.triangles else None,
        # The read, as four disjoint parts of `symbols`.
        "symbols": report.symbols,
        "not_a_turn_arrow": report.not_a_turn_arrow,
        "on_structure": report.on_structure,
        "empty_geometry": report.empty_geometry,
        "candidates": report.candidates,
        # The join, as five disjoint parts of `candidates`.
        "drawn": report.drawn,
        "too_far": report.too_far,
        "off_bearing": report.off_bearing,
        # ⚠️ **A refusal and a finding at once.** See `build_region`: an arrow
        # against a one-way street cannot be true, so it is dropped — but the
        # count is where an opposed-pair mismatch and a backwards one-way both
        # land, and it is to be gone and looked at rather than tuned against.
        "against_one_way": report.against_one_way,
        "no_lane": report.no_lane,
        "by_glyph": dict(sorted(report.by_glyph.items())),
        # ⚠️ **Recorded over every symbol that found a host, including the ones
        # `off_bearing` then threw away** — so it can read past
        # `bearing_tolerance_deg`, which is the only way it says anything. A
        # distribution taken after its own filter is confined to that filter by
        # construction, which is what stopped `drawn_gauge_m` being able to see
        # a bad tramway join (`Q58`). p90/p99/max rather than a median for the
        # matching reason: the tail is the finding, and a median near zero is
        # also what a wholly broken join looks like.
        #
        # `off_bearing` beside it is what the tail cost.
        "axis_residual_deg": report.measured(report.axis_residual_deg),
        # What `max_offset_m` is set against, published so the config's comment
        # is checkable against a shipped artefact rather than a scratch script.
        "offset_m": report.measured(report.offset_m),
        "drawn_on_two_way": report.drawn_on_two_way,
        "outside_drawn_ribbon": report.outside_drawn_ribbon,
        # 🔴 The same question asked of the surveyed carriageway rather than the
        # drawn ribbon, and a strict superset of the line above — see
        # `ArrowReport`.
        "outside_carriageway": report.outside_carriageway,
        # What the lane registration moved. The residue of the decision at the
        # top of `arrows.py`, published so that decision can be re-argued
        # against a number rather than against the prose.
        "lane_shift_m": report.measured(report.lane_shift_m),
        "placed_by_slot": report.placed_by_slot,
        "fallback_shift_m": report.measured(report.fallback_shift_m),
        "ends_off_drawn_road": report.ends_off_drawn_road,
        "over_a_cap": report.over_a_cap,
        # 🔴 The pairs that landed on top of each other — see `ArrowReport`.
        # `stacked_disagreeing` is the one to read: it is arrows giving
        # different instructions from the same square metre of lane, and it is
        # `Q19`'s invented lane count arriving where a frame can show it.
        "stacked_pairs": report.stacked_pairs,
        "overlapping_drawn": report.overlapping_drawn,
        # TD's arrows on the decks, counted apart (`P3-37b`). See `DeckArrowReport`.
        "deck": {
            "symbols": report.deck.symbols,
            "empty_geometry": report.deck.empty_geometry,
            "candidates": report.deck.candidates,
            "drawn": report.deck.drawn,
            "no_deck_drawn": report.deck.no_deck_drawn,
            "too_far": report.deck.too_far,
            "off_bearing": report.deck.off_bearing,
            "against_one_way": report.deck.against_one_way,
            "off_deck": report.deck.off_deck,
            "under_another_deck": report.deck.under_another_deck,
        },
        "stacked_disagreeing": report.stacked_disagreeing,
        # 🔴 The lane count the publisher's own arrows state, per edge — see
        # `ArrowReport.implied_lanes`. Published **per edge** rather than as a
        # total, because a grader that can name no edge cannot be checked
        # against a frame, and `Q94`'s figures came from a scratch script that
        # named three roads and shipped none of them (`Q37`'s debt).
        # ⚠️ Keys are edge ids as strings; JSON has no integer key.
        "implied_lanes": {
            str(edge): report.implied_lanes[edge] for edge in sorted(report.implied_lanes)
        },
        "edges_with_arrows": len(report.implied_lanes),
        "lanes_row_published": report.lanes_row_published,
        "lanes_row_disagreement": report.lanes_row_disagreement,
        "edges_implying_more_lanes": report.edges_implying_more_lanes,
        # `Q126`: the two-way rows' forward share, per edge like `implied_lanes`
        # and for the same reason, and the diff against `roadgraph.json`'s
        # `lanes_forward` over the edges where the count agrees.
        "implied_lanes_forward": {
            str(edge): report.implied_lanes_forward[edge]
            for edge in sorted(report.implied_lanes_forward)
        },
        "lanes_split_published": report.lanes_split_published,
        "lanes_split_disagreement": report.lanes_split_disagreement,
        # Published, unread. `SYMBOL_SIZE` may or may not be the arrow's length
        # in metres; the glyph table takes its lengths from the index plan
        # instead. Recorded here so the question is answerable from a shipped
        # artefact — `Q37`'s debt, which `Q55` was the last instance of.
        "symbol_size": report.measured(report.symbol_size),
        # ⚠️ **Must be 0.** `marking_paint.gdshader` is `cull_back`, so winding decides
        # visibility and the normal attribute does not. The tramway shipped
        # 5,111 of 5,112 triangles facing the ground with everything else
        # correct, and the city simply had no tramway in it.
        "inverted": report.inverted,
        "inverted_area_m2": round(report.inverted_area_m2, 4),
        "triangles": report.triangles,
        "vertices": report.vertices,
        "bytes": report.bytes,
        "aabb": report.aabb,
        # The library and its stands (`P5-4`); `triangles`/`vertices`/`aabb`
        # above are what those stands DRAW.
        "placements": report.placements,
        "placements_refused": report.placements_refused,
        "library_meshes": report.library_meshes,
        "library_triangles": report.library_triangles,
        "library_vertices": report.library_vertices,
        # The grade each arrow lies on — see `ArrowReport.pitch_deg`. p90/p99/max
        # like every distribution here: the tail is the arrow standing on its
        # nose, and a median near zero is also what a flat city reads.
        "pitch_deg": report.measured(report.pitch_deg),
    }
    return write_document(out_dir / ARROWS_MANIFEST_NAME, document)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--sources-root", type=Path, default=None)
    parser.add_argument("--out-root", type=Path, default=None)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    city = load_config()
    report = build_region(city, args.region, sources_root=args.sources_root, out_root=args.out_root)
    log.info(
        "arrows: %d symbols -> %d turn arrows drawn (%d too far, %d off bearing), %d triangles; "
        "%d pairs stacked in one lane, %d of them disagreeing",
        report.symbols,
        report.drawn,
        report.too_far,
        report.off_bearing,
        report.triangles,
        report.stacked_pairs,
        report.stacked_disagreeing,
    )
    log.info(
        "  lane rows: %d edges, %d published as a lane count by the roads stage, "
        "%d disagreeing with what it read — a divergence between two implementations",
        len(report.implied_lanes),
        report.lanes_row_published,
        report.lanes_row_disagreement,
    )
    log.info(
        "  two-way splits: %d rows state one, %d published as lanes_forward, %d disagreeing (Q126)",
        len(report.implied_lanes_forward),
        report.lanes_split_published,
        report.lanes_split_disagreement,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
