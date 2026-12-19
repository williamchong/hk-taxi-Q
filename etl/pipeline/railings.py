"""Published pedestrian railings, drawn on the kerb the ribbon has (`P3-19`).

`GAME_DESIGN.md` names pedestrian railings as the thing that makes a Hong Kong
street a Hong Kong street, and then lists them under *"deliberately diverge
on — omit or make breakable"*. Both halves are kept here: the fence ships as
**geometry with no collider**, so it narrows nothing and the divergence that
doc protects is untouched, and it ships from TD's own `DTAD_RAILING_LINE`
rather than from a rule about kerbs.

Three things make this stage different from `arrows.py` and `boxjunctions.py`,
and each is recorded where it bites.

**1. The publisher does not define its own vocabulary, and this is the only
layer in the bundle of which that is true.** Every other coded field the
pipeline reads is transcribed from a published sheet — `RM` markings and `TS`
signs from TD's index plans, iB1000's features from LandsD's dictionary. Here
the fgdb data specification gives `LINETYPE` the description *"Line Type"* and
stops, and the index-plan bundle's two "Miscellaneous Details" sheets are sign
pictograms and lettering with no railing row on either. So `Q59`'s glyph-table
rule cannot be satisfied from inside the bundle. Nor is there a second column to
fall back on: the layer's other 40 are cartography, and `Q60` records the
measurement — `SYMBOL_SIZE_*` is the spec's own *"symbol size of marker symbol"*
in inches on paper, `COLOR` is an undomained pen index, `LINE_WIDTH_*` is null
throughout.

What follows is the shape of `classes` (`Q61`). The layer is split by **class of
object** — fence, bollard, vehicle restraint — on the strength of the code
strings, and **never within a class**: all five fence codes draw one fence,
because nothing published says `CRAIL1` differs from `HCAIL2`. Every code no
class admits has its metres published per code, so the table is an argument a
reader can check rather than an assumption.

**2. The position is registered, and that is this stage's debt.** `Q59`'s 1.6x
widening has already moved the drawn kerb a median 0.9 m *past* the surveyed
railing line: measured over the region, **67.9% of published railing metres fall
inside the drawn ribbon**. Drawn where surveyed, the signature Hong Kong railing
is a picket fence down the middle of the drivable surface. So this stage does
what `arrows.py` does to a position and `boxjunctions.py` refused to do to an
extent, and the difference between the two axes is the argument:

- the **longitudinal** extent — where a railing starts and stops along a street
  — is read, and never stretched;
- the **lateral** offset is a rigid move onto the kerb the ETL itself drew.

🔴 **"The kerb" is the ROAD's running kerb line since `P3-35d` (`Q133`)** —
`drawnroad.Ribbon.kerb_at`, the door signs and lamps already came through — and
not the ribbon's rail, which since `P3-33c` is a territory's edge: a share of
the asphalt (`Q57`), a line down the middle of a road several centrelines
divide. See `Ribbon.points`.

That move is not free and is not asserted to be small. `max_shift_m` refuses a
sample that would travel too far, and `shift_m` is published over every assigned
sample *including the refusals*, so `n` exceeding what was drawn is how a reader
tells the distribution can still see past its own filter (`Q58`).

**3. A drawn kerb is not always drawn.** `surface.py:_hide_buried_kerbs` drops
the kerb wherever another ribbon already covers it — 33 km of it in this region,
because a 1.6x-widened opposed pair merges into one surface. A railing joined to
one of those kerbs is a fence standing in the middle of merged tarmac, and
**11.1% of the region's railing metres join to exactly that**. The ranges come
from `roadsurface.json`, which publishes them for this stage (`SURFACE_MANIFEST_
SCHEMA` 5) rather than letting a second implementation of the coverage test
disagree with the first near the junction caps (`Q56`).

**The join is `kerbside.py`'s**, not a second one: `resample`, `SideIndex` and
`merge_runs` are that stage's own, and the side convention is therefore
`surface.mitres`'s own expression rather than a restatement of it. A railing run
is the same shape as a kerbside restriction — `(edge, side, V-range)` — because
it is the same kind of fact about the same kerb.

⚠️ **Nothing here invents a railing.** The region publishes 20.3 km of them
against 90.2 km of kerb line, of which 57.1 km is actually drawn once the buried
kerbs come out; a fallback keyed on kerbs would run a wall down every street that
has none, and it would render perfectly.

🔴 **Since `P5-5` (`Q115`) `railings.glb` is a LIBRARY — one unit panel per
class, `panel_m` wide, drawn at the origin along north with the road to its
east — and the city is `railings_placements.json`**: every visible piece of a
run is tiled with rigid copies of its class's panel, stood end to end along the
fence line at the class's pitch, yawed to the chord under each panel and
pitched to the deck beneath it. **The join, the registration, the buried-kerb
cut, the two `Q112` repairs and every counter above `drawn_m` are untouched**;
what changed is the geometry below them. Two things are traded, and both are
published rather than hidden: a piece's ends snap to a panel multiple
(`metres_snapped`, the residual, never a stretched panel), and a rigid panel
cannot follow a bend, so at every joint the far faces open a wedge
(`joint_gap_m`, and `bends` above `bend_report_deg`). The trade runs *toward*
the city: a Hong Kong railing is standard panels between posts, and the
shader's post pitch is exactly `panel_m`, so every joint stands under a post.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np

from pipeline.config import Config, Railings, load_config
from pipeline.documents import read_document, write_document
from pipeline.drawnroad import kerbed_ribbons
from pipeline.gltf import MeshData, write_glb
from pipeline.kerbside import NEARSIDE, OFFSIDE, SideIndex, merge_runs, resample
from pipeline.placements import (
    Placement,
    stand_library,
    write_placements,
)
from pipeline.railing_mesh import (  # noqa: F401
    _UNIT_FACING,
    _Builder,
    _run_uvs,
    _unit,
    facing_away,
)
from pipeline.railing_report import ClassReport, RailingReport
from pipeline.railing_ribbons import (  # noqa: F401
    _NEAR,
    _OFF,
    AT_GRADE,
    Ribbon,
    _kerbs_at,
    _own_places,
    _sides,
    _station,
    _stationed,
    read_lines,
    ribbons,
)
from pipeline.railing_runs import (  # noqa: F401
    _bridged_m,
    _distinct,
    _draw_run,
    _facing,
    _folded,
    _Piece,
    _tile,
    _unfold,
    _visible,
)
from pipeline.roads import ROADGRAPH_NAME, read_graph
from pipeline.surface import (
    SURFACE_MANIFEST_NAME,
    SURFACE_MANIFEST_SCHEMA,
)

log = logging.getLogger(__name__)

RAILINGS_NAME = "railings.glb"
RAILINGS_MANIFEST_NAME = "railings.json"
# 2 since `Q61`: the layer is drawn as three classes, so `drawn_m` no longer
# means "railing metres" and a consumer keeping that reading would be **wrong**
# — hard rule 5's own bar. The top-level key is gone rather than broadened, so
# an old reader fails loudly instead of quietly counting bollards as fence.
# 3 since `P5-5` (`Q115`): `railings.glb` is a LIBRARY of one panel per class
# stood by `railings_placements.json`, and a class's `drawn_m` is the metres of
# panel laid — a run's clipped extent snapped to a panel multiple, with the
# residual beside it as `metres_snapped`. A v2 reader taking `drawn_m` as the
# clipped extent is off by that residual, and one instantiating the asset as a
# scene draws three panels at the origin.
RAILINGS_MANIFEST_SCHEMA = 3
RAILINGS_PLACEMENTS_NAME = "railings_placements.json"

# ⚠️ **A class's `id` is its mesh name and its glTF material name, verbatim.**
# One string for one identity: `tools/generated_scene_import.gd` dispatches a
# material by name, and the graders find a class's geometry by mesh name. The
# contract channel is `ARROWS_MATERIAL`'s.
#
# ⚠️ **No `-col` suffix on any of them**, and here that is a design decision
# rather than a rendering one. A railing is the one piece of street furniture
# whose real-world purpose is to stop things, and `GAME_DESIGN.md` lists
# railings under "deliberately diverge on — omit or make breakable" precisely
# because a faithfully solid one turns a narrow street into a corridor.
# Collision is a `B3` question, after `P2-6` has measured a frame on the device
# floor; until then the fence is scenery and the car drives through it, which is
# the recorded cost. The guard used to be this one string; now that the name
# comes from config it is `config._railing_class`, which refuses an id ending in
# `-col`, plus `verify_railings.gd` in the engine.

# The collapse bar is shared: see `meshbuild.MIN_TWICE_AREA_M2`.


def build_region(
    city: Config,
    region_id: str,
    *,
    sources_root: Path | None = None,
    out_root: Path | None = None,
) -> RailingReport:
    """Read the region's published railings and write its `railings.glb`."""
    spec = city.railings
    report = RailingReport()
    out_dir = city.out_dir(region_id, out_root)
    if spec is None:
        # Not an error, and the shape `tramway`, `arrows` and `boxjunctions` all
        # take: a city whose estate publishes no railing layer ships none rather
        # than running a fence down every kerb it drew.
        log.info("city '%s' declares no railings block; nothing to draw", city.id)
        _write_manifest(out_dir, city, region_id, report)
        return report

    transform = city.game_transform(region_id)
    lines = read_lines(city, spec, region_id, transform, report, sources_root=sources_root)

    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    # ⚠️ **Through `read_document`, not a bare parse**, for `arrows.py`'s
    # stated reason and one of this stage's own: `kerb_hidden_m` arrived at
    # `SURFACE_MANIFEST_SCHEMA` 5, and a manifest from before it parses fine and
    # simply reports no buried kerb anywhere — which draws 11.1% of the region's
    # railings across merged tarmac and counts them as a success.
    surface = read_document(
        out_dir / SURFACE_MANIFEST_NAME,
        SURFACE_MANIFEST_SCHEMA,
        f"python -m pipeline.surface --region {region_id}",
    )
    drawn = ribbons(graph, surface, spec, kerbed_ribbons(city, out_dir, region_id, graph, surface))

    # ⚠️ **One panel per class, and so one library mesh and one `MultiMesh` per
    # class.** They could share one — the mask that tells a bollard from a fence
    # is a material parameter, not a vertex attribute — and they deliberately do
    # not. Separate meshes are what let `railing_error.py` walk the fence's feet
    # without a bollard's in the pile, what let each class carry its own
    # `.tres`, and what make a class's triangle count a number rather than a
    # share. The cost is two extra draw calls against a `<150` budget the drive
    # scene reads 36 on — the same three the merged build paid (`P5-5`).
    by_id = {klass.id: klass for klass in spec.classes}
    stands: dict[str, list[Placement]] = {klass_id: [] for klass_id in by_id}
    cells = _assign(lines, graph, drawn, spec, city, region_id, report)
    for (edge, klass_id, side), found in sorted(cells.items()):
        ribbon = drawn[edge]
        klass = by_id[klass_id]
        for start, stop, code in merge_runs(found, spec.sample_m, klass.bridge_gap_m):
            _draw_run(
                stands[klass_id],
                ribbon,
                klass,
                side,
                start,
                stop,
                code,
                spec.sample_m,
                report,
                found,
                min_station_gap_m=spec.min_station_gap_m,
                fold_tolerance_deg=spec.fold_tolerance_deg,
                bend_report_deg=spec.bend_report_deg,
            )

    # A class that laid no panel ships no mesh: a library mesh nothing stands
    # is what `GeneratedPlacements.check_join` fails as *stood nowhere*.
    meshes: list[MeshData] = []
    stood: list[Placement] = []
    for klass in spec.classes:
        if not stands[klass.id]:
            continue
        unit = _unit(klass)
        if unit is None:
            continue
        counters = report.klass(klass.id)
        # ⚠️ **Asked of the panel, and that is the whole question.** A stand is
        # a rotation, and a rotation turns a triangle's winding and its normal
        # together, so every panel in the city agrees with its normal exactly
        # when the unit does. Asked per stand it would be the same answer 5,000
        # times over — `Q72`'s tautology in the other direction.
        counters.facing_away = facing_away(unit)
        library = stand_library([unit], stands[klass.id])
        library.publish(counters)
        library.require_every_stand(counters.panels, f"{counters.panels} {klass.id} panels")
        meshes.append(unit)
        stood.extend(library.stands)
    if meshes:
        report.bytes = write_glb(out_dir / RAILINGS_NAME, meshes)
        write_placements(
            out_dir / RAILINGS_PLACEMENTS_NAME, city.id, region_id, RAILINGS_NAME, stood
        )

    _write_manifest(out_dir, city, region_id, report)
    return report


def _assign(
    lines: list[tuple[np.ndarray, str]],
    graph: dict,
    drawn: dict[int, Ribbon],
    spec: Railings,
    city: Config,
    region_id: str,
    report: RailingReport,
) -> dict[tuple[int, str, str], dict[int, dict[str, int]]]:
    """Sample every feature, put each sample on an edge, a class and a side.

    ⚠️ **The shift bar is applied per sample, not per run.** A run whose middle
    hugs the kerb and whose tail wanders into a plaza would otherwise be drawn
    whole or refused whole; judged per sample, the wandering tail simply stops
    being part of the run and `merge_runs` closes over what is left.

    ⚠️ **The class is part of the cell key, and it has to be.** A bollard row and
    a railing can be published along the same kerb — they are different objects
    in the same place — and pooled into one cell they would merge into a single
    run, drawn once, at whichever class's height won. Keyed apart they stay two
    runs and each is drawn as itself.
    """
    cells: dict[tuple[int, str, str], dict[int, dict[str, int]]] = {}
    if not lines or not drawn:
        return cells

    points, kinds = resample(lines, spec.sample_m)
    report.samples = len(points)
    report.metres_sampled = len(points) * spec.sample_m
    high = city.region_high(region_id)
    inside = (
        (points[:, 0] >= 0.0)
        & (points[:, 1] >= 0.0)
        & (points[:, 0] <= high[0])
        & (points[:, 1] <= high[1])
    )
    report.samples_outside_region = int((~inside).sum())

    index = SideIndex(_tracks(graph, drawn), spec.max_offset_m)
    assigned, unassigned = index.nearest(points[inside], kinds[inside])
    report.samples_unassigned += unassigned

    for item in assigned:
        klass = spec.class_of(item.kind)
        if klass is None:
            # Unreachable: `read_lines` admits nothing outside the table. Held
            # rather than asserted because a silently-dropped sample is exactly
            # the kind of loss this stage's counters exist to make impossible,
            # and `None` would otherwise surface as an unrelated KeyError below.
            raise ValueError(f"sample of {item.kind!r} belongs to no class; read_lines admitted it")
        counters = report.klass(klass.id)
        ribbon = drawn[item.edge]
        near_m, off_m = _kerbs_at(ribbon, item.along_m - ribbon.trim_start_m)
        # 🔴 **The side is the nearer KERB's, asked about the road's middle and
        # never about the centreline** (`Ribbon.kerb_target`'s rule, `P3-35d`):
        # a fence surveyed between the centreline and the middle of a road lying
        # to one side of it belongs to the kerb behind it, and `item.side` sends
        # it across the carriageway. The two agree wherever the road is
        # symmetric — `SideIndex` reads an `offset_m` of exactly 0 as offside,
        # and so does `>`.
        across_m = item.offset_m if item.side == NEARSIDE else -item.offset_m
        side = NEARSIDE if across_m - 0.5 * (near_m + off_m) > 0.0 else OFFSIDE
        target_m = near_m + klass.outset_m if side == NEARSIDE else off_m - klass.outset_m
        shift_m = abs(target_m - across_m)
        # Recorded before the refusal, so `n` past what was drawn is the proof
        # this distribution can read outside its own filter (`Q58`).
        counters.shift_m.append(shift_m)
        if shift_m > spec.max_shift_m:
            counters.samples_over_shift += 1
            continue
        cell = cells.setdefault((item.edge, klass.id, side), {}).setdefault(
            int(item.along_m // spec.sample_m), {}
        )
        cell[item.kind] = cell.get(item.kind, 0) + 1

    for (_edge, klass_id, _side), found in cells.items():
        report.klass(klass_id).metres_deduped += len(found) * spec.sample_m
    return cells


def _tracks(graph: dict, drawn: dict[int, Ribbon]) -> list[tuple[int, np.ndarray]]:
    """`(edge id, published polyline)` for every edge that drew a ribbon.

    ⚠️ **The published polyline, not the ribbon's trimmed one.** `SideIndex`
    measures `along_m` in `roadgraph.json`'s own frame — that is the frame
    `kerbside.py` publishes its runs in and the only one the graph has — and
    `Ribbon.trim_start_m` is what converts it. Handing it the trimmed line
    instead would shift every run by a junction trim, silently, and a fence
    3.3 m along from where it belongs still looks like a fence.
    """
    return [
        (int(edge["id"]), np.asarray(edge["polyline"], dtype=np.float64))
        for edge in graph["edges"]
        if int(edge["id"]) in drawn
    ]


def _class_document(report: ClassReport) -> dict:
    """One class's counters, in the order the chain runs.

    ⚠️ **The metres are a chain, not a partition, and the docstring on
    `ClassReport` is the one that explains why.** Read top to bottom: what was
    admitted, what the join priced and refused, what the ribbon and the buried
    kerbs took, what was drawn, and how much of what was drawn the stage
    invented.
    """
    return {
        "read": report.read,
        "read_m": round(report.read_m, 2),
        # ⚠️ **The price of the registration.** Recorded over every assigned
        # sample including the ones `max_shift_m` then refused, so `n` exceeding
        # the drawn metres is the proof it reads outside its own filter (`Q58`).
        # A shift creeping upward across builds is the widening and the survey
        # drifting apart — a finding about the ribbon, not a bar to retune.
        "shift_m": report.measured(report.shift_m),
        "samples_over_shift": report.samples_over_shift,
        "metres_deduped": round(report.metres_deduped, 2),
        "runs": report.runs,
        "runs_dropped": report.runs_dropped,
        # ⚠️ Two frames, and they are not addable. A short run is refused in
        # *published* metres before the ribbon clip; a sliver is refused in
        # *ribbon* metres after it and after the buried-kerb cut.
        "metres_dropped_short": round(report.metres_dropped_short, 2),
        "metres_dropped_sliver": round(report.metres_dropped_sliver, 2),
        # ⚠️ A third frame-mate, not a sliver: a piece with no extent on the
        # drawn rail at all (`Q112`).
        "metres_dropped_collapsed": round(report.metres_dropped_collapsed, 2),
        "metres_outside_ribbon": round(report.metres_outside_ribbon, 2),
        # ⚠️ Metres on a kerb the surface stage does not draw, because another
        # ribbon covers it. Drawn, this is a fence standing in merged tarmac.
        "metres_on_buried_kerb": round(report.metres_on_buried_kerb, 2),
        "drawn_m": round(report.drawn_m, 2),
        # ⚠️ **The one part of `drawn_m` the stage invents.** `merge_runs`
        # bridges gaps up to the class's `bridge_gap_m`, so these metres are
        # drawn where the source published nothing. Watch it hardest on
        # `bollards`, whose features have a median published length of 1.00 m.
        "metres_bridged": round(report.metres_bridged, 2),
        "drawn_m_by_type": {
            code: round(metres, 2) for code, metres in sorted(report.drawn_m_by_type.items())
        },
        "drawn_m_nearside": round(report.drawn_m_nearside, 2),
        # ⚠️ **Must be 0.** Every quad is wound to look at the carriageway;
        # `cull_disabled` means a flipped one still draws, lit from behind, as a
        # black panel rather than as an absence (`Q58`).
        "facing_away": report.facing_away,
        # 🔴 **What the two `Q112` repairs did.** Stations merged because they
        # stood at one point, and stations whose facing was taken from along the
        # run because the offset rail had folded. `stations_folded` is what the
        # bar found; `stations_unfolded` is what it repaired, and a gap between
        # them is a run with no unfolded station to donate a facing. ⚠️ Neither
        # is keyed on `facing_away`'s own predicate, which is what keeps that
        # counter a measurement rather than a construction (`Q58`).
        "stations_merged": report.stations_merged,
        "stations_folded": report.stations_folded,
        "stations_unfolded": report.stations_unfolded,
        # 🔴 **What tiling costs (`P5-5`)** — see `ClassReport.metres_snapped`.
        # `drawn_m` above is the tiled metres; this is what snapping the run
        # ends to a panel multiple moved, and the wedge every joint opens.
        # `joint_gap_m` is over every joint, so a straight region reads all
        # zeros with a large `n`; `bends` is the tail named.
        "panels": report.panels,
        "metres_snapped": round(report.metres_snapped, 2),
        "joints": report.joints,
        "joint_gap_m": report.measured(report.joint_gap_m),
        "bends": report.bends,
        "triangles": report.triangles,
        "vertices": report.vertices,
        "aabb": report.aabb,
        # The panel and its stands (`P5-5`); `triangles`/`vertices`/`aabb`
        # above are what those stands DRAW.
        "placements": report.placements,
        "placements_refused": report.placements_refused,
        "library_meshes": report.library_meshes,
        "library_triangles": report.library_triangles,
        "library_vertices": report.library_vertices,
    }


def _write_manifest(out_dir: Path, city: Config, region_id: str, report: RailingReport) -> int:
    document = {
        "schema_version": RAILINGS_MANIFEST_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        # Gated on what was drawn, for the reason `tramway.json` records: a
        # manifest naming an asset the bundle does not hold is what `CITY_SCHEMA`
        # 11 was bumped over.
        "asset": RAILINGS_NAME if report.drawn_m > 0.0 else None,
        "placements_document": RAILINGS_PLACEMENTS_NAME if report.drawn_m > 0.0 else None,
        # The read, as four disjoint parts of `features`. One read of one layer,
        # so this half is not per class.
        # ⚠️ `features` is features; every count below it is **parts**. The
        # two differ by ten in this region, and mixing them is how a share comes
        # out over one (`kerbside.py`).
        "features": report.features,
        "parts": report.parts,
        "not_drawn_line_type": report.not_drawn_line_type,
        "on_structure": report.on_structure,
        "empty_geometry": report.empty_geometry,
        "read": report.read,
        # ⚠️ **What the class table costs, per published code.** Nothing in the
        # bundle defines `LINETYPE` and the layer's other columns are
        # cartography (`Q60`), so admitting `CRAIL1` as a fence and `bollard0`
        # as a post and neither `SOLID` nor `AMT1` as anything is an argument
        # from the code strings themselves. This is the figure that makes the
        # argument reviewable rather than assumed.
        "source_m": round(report.source_m, 2),
        "refused_m": {code: round(metres, 2) for code, metres in sorted(report.refused_m.items())},
        # ⚠️ Separate from `refused_m`, because six of this region's features put
        # 1,579 m of an *admitted* code on a flyover parapet — a `Q15` refusal,
        # not a vocabulary one.
        "on_structure_m": round(report.on_structure_m, 2),
        "read_m": round(report.read_m, 2),
        # The join. ⚠️ **Shared and unsplittable**: `SideIndex.nearest` returns
        # unassigned as a count rather than as the samples themselves, so there
        # is nothing to attribute to a class. A class that joins to nothing is
        # invisible here and visible as its own `read_m` against its `drawn_m`.
        "samples": report.samples,
        "samples_outside_region": report.samples_outside_region,
        "samples_unassigned": report.samples_unassigned,
        "metres_sampled": round(report.metres_sampled, 2),
        # ⚠️ **Everything below the join is per class, and there is deliberately
        # no total.** A top-level `drawn_m` would now mean fence plus bollard
        # plus vehicle barrier, and a reader who kept the schema-1 reading would
        # count all three as pedestrian railing with nothing to say otherwise.
        # That is what `RAILINGS_MANIFEST_SCHEMA` 2 is for: the key is removed
        # rather than broadened, so an old consumer fails loudly.
        "classes": {
            klass_id: _class_document(counters)
            for klass_id, counters in sorted(report.classes.items())
        },
        # One file, so one byte count.
        "bytes": report.bytes,
    }
    return write_document(out_dir / RAILINGS_MANIFEST_NAME, document)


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
    log.info("railings: %d features -> %.0f m read", report.features, report.read_m)
    for klass_id, counters in sorted(report.classes.items()):
        log.info(
            "  %-9s %6.0f m read -> %6.0f m drawn in %3d runs, %5d triangles",
            klass_id,
            counters.read_m,
            counters.drawn_m,
            counters.runs,
            counters.triangles,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
