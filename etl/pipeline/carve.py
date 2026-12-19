"""Cut road structure back to the surveyed carriageway (`P3-28`, `Q19`).

`P3-9a′` put the build in front of three Hong Kong drivers and all three stopped
because the bridges are blocked: solid `INFRASTRUCTURE` massing stands in the
published carriageway on the Wan Chai Interchange ramps, and a car meets it as an
invisible wall. `Q19` priced the fix at **143.2 m** over the seven edges a
publisher surveyed a width for, and called it — a *sourced procedural* carve, the
flank cut back to the span a publisher drew, never by-eye authoring.

🔴 **The prism is the surveyed `width_m` and never the drawn floor.** Cutting at
the 10.24/12.48 m widening floor would remove published structure on the
authority of an invented width, which is `Q54` inverted. The seven edges carry
3.84-7.20 m; the floor is wider than every one of them.

🔴 **The cut face is CONSTRUCTED, not derived, and that is a measurement rather
than a preference.** The obvious implementation caps the cut from its own
boundary loops — an edge walked by one triangle after slicing is an edge the
removal opened. That presumes a watertight source, and the estate is not one:
**5.38%** of edge slots are open across the 74 source `INFRASTRUCTURE` meshes
(one sheet reaches 26.2%), and 14-26% in the decimated tiles. Derived capping was
built and returned **zero** closed loops on `e233`. So the cut face here is a
retaining wall built per station, its height measured from the structure actually
removed at that station — `PLAN.md`'s "the cap *is* the retaining wall", read
literally. ⚠️ **It publishes a face no publisher drew**, which is the honest debit
on this stage; what keeps it sourced is that its *height* and *extent* come from
removed geometry rather than from a number anyone chose.

⚠️ **Runs after `roads`, which is what makes it a re-emit rather than a build.**
The surveyed width is `roads`' output and `buildings` runs before it, so the
tiles already exist. Carving inside `buildings` would need the width a stage
later, and reordering buys nothing: the sources are no more watertight than the
tiles.

⚠️ **The class survives into a written tile only as `TEXCOORD_0.y`.** A tile is
one merged primitive, so `INFRASTRUCTURE` and `BUILDING` arrive at the shader
through one material with nothing else to tell them apart. `SurfaceClass.STRUCTURE`
is that something, and this stage cuts on it — nothing else here may.

**The parapet band is a SECOND population in the same pass** (`P3-51`, `Q147`):
a carved ramp's edge is jumpable, on the user's call. Where the carriageway
carve removes what stands IN a surveyed width on a listed edge, the band removes
what stands ABOVE the deck beside that same ribbon — the parapet — on the listed
edges, and by rule on any level or run of on-structure stations the config names
(none as shipped: a band over every flyover edge was built, measured and
withdrawn the same day, `Q147`). 🔴 **It keeps
the deck and removes the wall by the triangle's normal** (`_band_split`), and
**takes a wall whole by its centroid, with no prism at all** (`_band_candidates`):
a prism floored at the ribbon's own height would take the deck top beside the
ribbon along with the parapet, and a car leaving the road would fall THROUGH the
deck rather than off it, and a prism's side and end planes slice every wall they
straddle into slivers the tiles then ship. `deck_top_kept` on the row is the
counter a mutation there moves. The band draws no wall — a parapet is a sheet,
and what it leaves is the deck's own edge. ⚠️ **One pass for both populations**:
the retaining walls stand on the carriageway prisms' side planes, and a second
pass eats them.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pipeline.buildings import (
    BUILDINGS_MANIFEST_NAME,
    BUILDINGS_MANIFEST_SCHEMA,
    CARVED_EDGES_KEY,
)
from pipeline.carve_prisms import (  # noqa: F401
    _FIELD_CELL_M,
    _NEAREST_CHUNK_ELEMENTS,
    CarveReport,
    EdgeCarve,
    EdgePlan,
    Population,
    _band_plans,
    _frame,
    _nearest,
    _nearest_in_plan,
    _plan_edge,
    _prisms,
    _rim_reach,
    _stations,
    _structure,
    _structure_field,
    _structure_runs,
)
from pipeline.carve_tiles import (  # noqa: F401
    _BAND_WALL_COS,
    _account,
    _band_candidates,
    _band_split,
    _Candidates,
    _carve_mesh,
    _carve_plan,
    _carve_tile,
    _Carved,
    _Cut,
    _double_side,
    _facing_away,
    _merged,
    _named,
    _prisms_met,
    _register,
    _retaining_wall,
    _retile_aabb,
    _snap_rows,
    _station_of,
    _tiles_for,
    _wall_rows,
    _within_band,
)
from pipeline.config import Config, load_config
from pipeline.documents import read_document, write_document
from pipeline.roads import ROADGRAPH_NAME, read_graph

log = logging.getLogger(__name__)

CARVE_NAME = "carve.json"
# 2: `population` and `deck_top_kept` per row (`P3-51`); a reader summing rows
# as carriageway carves would be wrong about half of them.
CARVE_SCHEMA = 2


def _log(report: CarveReport) -> None:
    carved = report.carved
    band = [row for row in report.edges if row.population == Population.PARAPET]
    log.info(
        "  carve: %d edges planned (%d listed, %d banded), %d cut, %d tiers re-emitted",
        len(report.edges),
        len(report.edges) - len(band),
        len(band),
        len(carved),
        len(report.tiles_written),
    )
    for row in report.edges:
        log.info(
            "    e%-4d %-24s %-11s w=%5.2f  %4d stations, %3d soffit-bounded  "
            "%6d tris, %8.1f m2, wall %6.1f m, deck kept %5d",
            row.edge,
            row.road_name[:24],
            row.population,
            row.width_m,
            row.stations,
            row.soffit_bounded,
            row.triangles_removed,
            row.carved_area_m2,
            row.wall_m,
            row.deck_top_kept,
        )
    if report.widest_tier_vertices > 65535:
        log.info(
            "    \u26a0 widest tier now %d vertices — past 65,535, so its index buffer widened",
            report.widest_tier_vertices,
        )


def _row(row: EdgeCarve) -> dict:
    """One edge's row, floats rounded to millimetres."""
    out = asdict(row)
    out["tiles_considered"] = sorted(out["tiles_considered"])
    for key, value in out.items():
        if isinstance(value, float):
            out[key] = round(value, 3)
    return out


def _document(city: Config, region_id: str, report: CarveReport) -> dict:
    """Written unconditionally, `landmark_assets.json`'s precedent: a missing
    file means the stage never ran, not that there was nothing to do."""
    return {
        "schema_version": CARVE_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        "tiles_written": sorted(report.tiles_written),
        "facing_away": report.facing_away,
        "widest_tier_vertices": report.widest_tier_vertices,
        # `asdict` rather than a second list of the field names, on
        # `buildings._write_manifest`'s precedent: a field added to `EdgeCarve`
        # and forgotten here would be a counter that exists and is never published.
        "edges": [_row(row) for row in report.edges],
    }


def resolve_runs(
    runs: tuple[tuple[int, int], ...], edges: list[dict[str, Any]], region_id: str
) -> list[dict[str, Any]]:
    """The owned edge each listed `(source_id, run)` names, in the list's order.

    🔴 **Refused, never skipped.** The list names each road by the identity its
    edge publishes (`Q314`), which a wider clip box or a neighbour does not
    renumber the way it does an edge id — as ids, 7 of `wan_chai`'s 8 resolved
    in `mong_kok`, naming six roads including ARGYLE STREET and WATERLOO ROAD.
    A run this region no longer owns is a road that moved, and carving the rest
    would ship a city with one ramp walled in and every counter closed.
    """
    by_run = {(int(edge["source_id"]), int(edge["run"])): edge for edge in edges}
    found = []
    for run in runs:
        edge = by_run.get(run)
        if edge is None:
            raise ValueError(
                f"carve names run {list(run)} for region {region_id}, which no edge "
                f"{region_id} owns in {ROADGRAPH_NAME} — a list written for another "
                f"region, a run a neighbour now owns, or a source refresh?"
            )
        found.append(edge)
    return found


def build_region(
    city: Config,
    region_id: str,
    *,
    out_root: Path | None = None,
) -> CarveReport:
    """Carve every configured edge out of the tiles it touches, and re-emit them.

    ⚠️ **Only the touched tiles are re-emitted.** The untouched ones are not
    rewritten and not compared — which is what makes them byte-identical, rather
    than a `cmp` afterwards saying they happen to be. ⚠️ They are **read**,
    though: `_structure_field` opens every tile's LOD0 for the soffit, 66 against
    the 14 touched, so this is a claim about writes and never about reads.

    🔴 **No `sources_root` and no `buildings.Placement`** — the shape `surface`,
    `clearance` and `fence` already have, for the same reason. This opened with
    one for its `out_dir` alone, and of the four other fields `sheets` reads the
    tile index a *fetch* leaves on disk. That coupled a bundle-only stage to
    `etl/sources/`, which CI never populates, and left it red for eight runs on
    a test about a file in `etl/out/` (`Q19`).
    """
    out_dir = city.out_dir(region_id, out_root)
    report = CarveReport()
    spec = city.carve
    # ⚠️ **A region with no edges takes the absent block's path**, deliberately:
    # `Q19`'s population is a measurement run over `wan_chai`, so a region nobody
    # has measured has nothing to carve rather than a list gone missing. Both
    # arrive here as "no-op, and the bundle is byte-identical" (`Q95`).
    carved_runs = () if spec is None else spec.edges_for(region_id)
    banded = spec is not None and spec.parapets is not None
    if not carved_runs and not banded:
        log.info("  no carve configured for %s; the bundle is unchanged", region_id)
        write_document(out_dir / CARVE_NAME, _document(city, region_id, report))
        return report

    manifest = read_document(
        out_dir / BUILDINGS_MANIFEST_NAME,
        BUILDINGS_MANIFEST_SCHEMA,
        f"python -m pipeline --region {region_id} --from buildings",
    )
    # 🔴 Presence, never truth. The value is the edges charged with a cut, and
    # `_account` only charges on LOD0 — so a tile met only on its coarser tier
    # writes an empty list, which a truth test reads as "never carved" and the
    # guard fails open into exactly the degradation it exists to prevent.
    if CARVED_EDGES_KEY in manifest:
        # 🔴 **Refused rather than repeated, because a second pass DEGRADES the
        # first.** The retaining wall is built on the prism's own side planes,
        # so a re-run classifies it as wholly inside the prism, removes it, and
        # rebuilds a shorter one from what is left — measured at `e327` 141.8 →
        # 75.8 m of wall on one repeat, with every counter still closing. That
        # is silent loss, so this is the one thing the stage will not do.
        # ⚠️ Reached by `--from carve` twice, and by `--from roads`, which is the
        # plausible one: the tiles on disk are already carved.
        raise ValueError(
            f"{BUILDINGS_MANIFEST_NAME} says its tiles are already carved. Carving them "
            f"again would eat the retaining wall and rebuild it shorter — rebuild the "
            f"tiles first: python -m pipeline --region {region_id} --from buildings"
        )

    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    tiles = {tile["id"]: tile for tile in manifest["tiles"]}
    overhead = _structure_field(out_dir, manifest)

    plans: dict[str, list[EdgePlan]] = {}
    carved_edges: list[int] = []
    for edge in resolve_runs(carved_runs, graph["edges"], region_id):
        carved_edges.append(int(edge["id"]))
        plan = _plan_edge(edge, spec, overhead)
        report.edges.append(plan.row)
        _register(plan, tiles, plans)

    # The parapet band (`P3-51`): the listed edges, and by rule whatever else
    # the block names, after the listed edges so their retaining walls are
    # built from what the carriageway prisms removed and the band's rows
    # follow theirs.
    if banded:
        for edge in graph["edges"]:
            band = _band_plans(edge, spec, overhead, tuple(carved_edges))
            if not band:
                continue
            report.edges.append(band[0].row)
            for plan in band:
                _register(plan, tiles, plans)

    for tile_id in sorted(plans):
        _carve_tile(out_dir, tiles[tile_id], plans[tile_id], report)

    _log(report)
    if report.tiles_written:
        manifest[CARVED_EDGES_KEY] = sorted(row.edge for row in report.carved)

    write_document(out_dir / BUILDINGS_MANIFEST_NAME, manifest)
    write_document(out_dir / CARVE_NAME, _document(city, region_id, report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    city = load_config()
    region = city.region(args.region)
    log.info("%s / %s", city.name, region.name)

    build_region(city, args.region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
