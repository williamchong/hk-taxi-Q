"""How much of each carriageway station a car can actually get through (`Q51`).

    python -m pipeline.clearance --region wan_chai

`Q19` measured that solid geometry stands in the drawn carriageway and stopped
there, deliberately: it grades the shipped bundle and publishes nothing. But
`RoadGraph` routes on edges, and `P3-3`'s traffic has to be told which edges it
must never be sent down. That is a fact about the built city, so the pipeline
owes it as *data* — this stage measures it and `export.py` carries the result
into `city.json` beside the drawn half-width, which reaches the game by the same
route and for the same reason (`Q23`, `P2-2`).

**What is measured.** A cross-section every `ALONG_M` along every edge at
`LEVELS`, reported at the nearest station, spanning the carriageway `surface.py`
actually drew there — `[offset_m - half, offset_m + half]`, and **not** a
half-width about the published centreline, which off-grade is a different strip
of ground (`Q106`, `Q107`). A sample across
that section is blocked where an occupier's geometry stands between
`BUMPER_LOW_M` and `BUMPER_HIGH_M` above the deck, so a podium overhanging the
street six metres up is Hong Kong working as intended. The station's clearance
is the widest continuous unblocked run — not the unblocked total, because a car
needs one gap it fits through rather than two halves of one.

⚠️ **This is not an independent check of `Q19`, and must not be quoted as one.**
`tools/carriageway_occupancy.py` grades what this publishes, and the two are
independent in implementation and in inputs — this reads the graph's own
`polyline.y` for the deck and the classes the config names, where the tool
samples `roads.glb` and infers class from shipped vertex colours — but they are
not independent in *method*. They cannot be. A wall at bumper height projects to
a line in plan, so no footprint test finds it (`Q19` says the same thing about
vertical rays), while a footprint-plus-height-span test would mark the whole area
*under a flyover* as blocked, which is the bounding-box error that first read
13.71%. Asking what surfaces stand in the band is the only formulation that
survives both, so both instruments ask it.

⚠️ **The occupier subdivision is by *plan* extent, never by area.** A building
wall is one triangle a hundred metres tall and centimetres wide in plan; an
expressway ramp face is the reverse. Splitting by edge length would shatter the
first into thousands of pieces to no purpose and leave the second whole, taking
its full height range across a plan footprint it only touches at one end. A piece
is at most `SUBDIVIDE_M` across in plan and as tall as it likes, which is what
makes taking its whole height range over the cells it covers both cheap and
honest — ⚠️ except where `MAX_SUBDIVISIONS` caps the split, which on this region
is 9,779 triangles a run and is where this stage over-blocks hardest.

⚠️ **A station the ribbon never reached is not a starved station.** `surface.py`
holds each end back so a junction cap can fill the middle, and the nominal
corridor still has a published width there. Judging those cross-sections is what
condemned 18 innocent edges in `Q19` — 44 failures where there were 26 — so the
trims travel in `roadsurface.json` since schema 4 and the stations outside them
are published as `NOT_MEASURED` rather than as zero.

Nothing here knows a Hong Kong fact: the bar, the classes and the region all
arrive from `config/hong_kong.yaml`.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import replace
from pathlib import Path

import numpy as np

from pipeline import gltf
from pipeline.buildings import BUILDINGS_MANIFEST_NAME, BUILDINGS_MANIFEST_SCHEMA
from pipeline.clearance_corridor import (  # noqa: F401
    ACROSS_M,
    ALONG_M,
    BUMPER_HIGH_M,
    BUMPER_LOW_M,
    CELL_M,
    LEVELS,
    MAX_SUBDIVISIONS,
    NOT_MEASURED,
    PIECE_BUDGET,
    SUBDIVIDE_M,
    ClearanceReport,
    Corridor,
    _across,
    _levels_label,
    _spread,
    stubs,
    walk,
)
from pipeline.clearance_occupiers import (  # noqa: F401
    _batches,
    _plan_steps,
    _Sections,
    _subdivide,
    occupy,
    wears,
)
from pipeline.config import (
    GAME_ROOT,
    LANDMARK_ASSET_ROOT,
    LANDMARK_GENERATED_ROOT,
    Config,
    load_config,
)
from pipeline.config_blocks.landmarks import landmark_in_region
from pipeline.documents import read_document, write_document
from pipeline.roads import ROADGRAPH_NAME, read_graph
from pipeline.surface import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA

log = logging.getLogger(__name__)

CLEARANCE_NAME = "clearance.json"
CLEARANCE_SCHEMA = 1


# --------------------------------------------------------------------------
# Reading what stands beside the road
# --------------------------------------------------------------------------


def tile_meshes(out_dir: Path, buildings: dict) -> list[Path]:
    """The finest tier of every tile — the geometry a car actually collides with.

    LOD0 rather than the tier a distant camera draws: the coarser tiers exist to
    be looked at, and `Q19`'s tool reads LOD0 for the same reason.
    """
    paths = []
    for tile in buildings.get("tiles", []):
        lods = tile.get("lods", [])
        if lods:
            paths.append(out_dir / lods[0]["path"])
    return paths


def landmark_meshes(city: Config, region_id: str, out_dir: Path) -> list[gltf.MeshData]:
    """Every hero building, placed where `export.py` will publish it.

    Derived from the config rather than read from `landmarks.json`, because that
    document is written by `export.py` — which runs *after* this stage and needs
    what this stage measures. The shared predicate is `landmark_in_region`, so a
    hero cannot be measured here and placed somewhere else there.

    ⚠️ **The bearing is applied negated.** `rot_y_deg` is a compass bearing and
    `generated_landmarks.gd` places a hero with the *negative* rotation. HKCEC's
    bearing is 0.0, so getting this wrong stays invisible until Central Plaza's
    143.1 goes through it — which is exactly how `Q19` found it.
    """
    transform = city.game_transform(region_id)
    high_x, high_z = city.region_high(region_id)
    placed: list[gltf.MeshData] = []
    for landmark in city.landmarks:
        if not landmark_in_region(landmark, transform, high_x, high_z):
            continue
        offset = transform.to_game(landmark.easting, landmark.northing, landmark.elevation)
        for mesh in gltf.read_glb(_asset_path(landmark.asset, out_dir)):
            # `replace` rather than a fresh `MeshData`: spelling the fields out
            # drops whatever the dataclass grows next, silently. `colours` is
            # cleared on purpose — a hero carries none of the class palette the
            # ground test reads, and keeping them would put it up for exclusion.
            # The negated bearing is `gltf.placed_positions`' — one statement.
            placed.append(
                replace(mesh, positions=mesh.placed(offset, landmark.rot_y_deg), colours=None)
            )
    return placed


def _asset_path(asset: str, out_dir: Path) -> Path:
    """A hero's `res://` path as a file on disk.

    The generated heroes are in this region's own out tree; the authored ones are
    committed under `game/assets/authored/`. ⚠️ This is the one place the
    pipeline reads the game tree, and it is deliberate: measuring only the heroes
    the ETL happens to build would leave the committed ones standing in the road
    unmeasured, and the two instruments would then disagree by construction —
    the same different-populations mistake that left `Q19`'s 5.17% and 3.693%
    unreconciled.
    """
    if asset.startswith(LANDMARK_GENERATED_ROOT):
        return out_dir / "landmarks" / asset[len(LANDMARK_GENERATED_ROOT) :]
    if asset.startswith(LANDMARK_ASSET_ROOT):
        return GAME_ROOT / "assets" / "authored" / "landmarks" / asset[len(LANDMARK_ASSET_ROOT) :]
    raise SystemExit(f"landmark asset {asset!r} is under neither landmark root")


# --------------------------------------------------------------------------
# The answer: one width per station
# --------------------------------------------------------------------------


def _longest_clear(flags: np.ndarray) -> int:
    """Samples in the widest continuous unblocked run.

    The widest run rather than the unblocked total, and that is the whole
    criterion: a car needs one gap it fits through, not two halves of one on
    either side of a pillar.
    """
    if not flags.any():
        return len(flags)
    marked = np.flatnonzero(flags)
    bounds = np.concatenate([[-1], marked, [len(flags)]])
    return int((np.diff(bounds) - 1).max())


def measure(corridor: Corridor, blocked: np.ndarray, report: ClearanceReport) -> None:
    """Fold the per-sample verdicts into one width per cross-section, then per station.

    A station usually gathers several cross-sections — `ALONG_M` is a plan cell and
    the graph's vertices are much further apart than that — and it takes the
    **tightest** of them. Averaging would let a wall across half a station hide
    behind the clear half beside it, which is the same mistake at station scale
    that a region share makes at network scale (`Q19`).
    """
    starts = np.cumsum(corridor.section_count) - corridor.section_count
    for index, count in enumerate(corridor.section_count):
        start = int(starts[index])
        # Clamped to the carriageway that was drawn. `ACROSS_M` does not divide
        # every width, so an unobstructed 10.24 m street measures as 41 clear
        # samples — 10.25 m, and a clearance wider than the road it is measured
        # across reads as an instrument error however small it is.
        run = _longest_clear(blocked[start : start + int(count)]) * ACROSS_M
        width = round(min(run, float(corridor.section_width[index])), 3)
        widths = report.corridor_m[int(corridor.section_edge[index])]
        station = int(corridor.section_station[index])
        standing = widths[station]
        widths[station] = width if standing == NOT_MEASURED else min(standing, width)


def ground_colour(city: Config) -> tuple[tuple[int, int, int], float]:
    """The colour the ground wears, and how far it is jittered either side.

    The ground is excluded by its colour, so a city naming a `terrain_class` it
    gives no flat material to would measure its own ground as a wall down every
    street. Named here rather than raised as a `KeyError` from an index three
    frames down — and shared, so a second caller cannot skip the check.
    """
    ground_class = city.buildings.terrain_class
    if ground_class not in city.buildings.class_materials:
        raise SystemExit(
            f"{city.id} names terrain_class {ground_class!r}, which has no class_materials "
            "entry — there is no colour to exclude the ground by"
        )
    return city.buildings.class_materials[ground_class].colour, city.buildings.jitter_for(
        ground_class
    )


def open_region(
    city: Config, region_id: str, *, out_root: Path | None = None
) -> tuple[Path, dict, dict[int, dict], dict]:
    """A built region's out dir, road graph, carriageway table and tile manifest.

    Shared with `tools/narrowing.py`, which measures the same region at widths it
    was not drawn at. Four documents resolved one way, so the two cannot end up
    reading different builds and comparing the results.
    """
    out_dir = city.out_dir(region_id, out_root)
    rebuild = f"python -m pipeline --region {region_id}"
    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    surface = read_document(out_dir / SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA, rebuild)
    buildings = read_document(out_dir / BUILDINGS_MANIFEST_NAME, BUILDINGS_MANIFEST_SCHEMA, rebuild)
    drawn = {int(entry["edge"]): entry for entry in surface.get("carriageway", [])}
    return out_dir, graph, drawn, buildings


def build_region(
    city: Config,
    region_id: str,
    *,
    out_root: Path | None = None,
    along_m: float = ALONG_M,
    levels: tuple[int, ...] = LEVELS,
) -> ClearanceReport:
    """Measure the region already built in its out dir.

    ⚠️ `levels` is a measurement knob and never a shipped one; see `walk`.
    """
    out_dir, graph, drawn, buildings = open_region(city, region_id, out_root=out_root)
    corridor, report = walk(graph, drawn, along_m=along_m, levels=levels)
    log.info(
        "  %d level %s edges, %d cross-sections to judge, %d left to their junction caps"
        " at %.2f m spacing",
        report.edges,
        _levels_label(levels),
        report.sections_measured,
        report.sections_trimmed,
        report.along_m,
    )

    ground, jitter = ground_colour(city)
    sections = _Sections(corridor)

    # Streamed one tile at a time. The region's tiles are 43 MB of geometry and
    # only the slice standing near the road survives the prune, so holding them
    # all at once would cost a hundredfold what the measurement needs.
    for path in tile_meshes(out_dir, buildings):
        report.count(occupy(sections, gltf.read_render(path), ground, jitter))
        report.tiles_read += 1
    heroes = landmark_meshes(city, region_id, out_dir)
    report.count(occupy(sections, heroes, ground, jitter))
    report.landmarks_read = len(heroes)

    log.info(
        "  %d tiles and %d hero meshes read; %d triangles reach the corridor, %d pieces",
        report.tiles_read,
        report.landmarks_read,
        report.occupier_triangles,
        report.occupier_pieces,
    )
    if report.occupier_clipped:
        # Warned rather than logged: every one of these blocks by a box wider
        # than a cell carrying its whole height range, so a clearance measured
        # near one is a lower bound with no stated floor. See `_plan_steps`.
        log.warning(
            "  %d of them span over %.0f m in plan and could not be split to %.2f m — "
            "each blocks by its plan box at its full height range",
            report.occupier_clipped,
            MAX_SUBDIVISIONS * SUBDIVIDE_M,
            SUBDIVIDE_M,
        )
    measure(corridor, sections.blocked, report)
    return report


def _refuse_a_sweep(measured: str, shipped: str) -> SystemExit:
    """The refusal both publish guards make, written once.

    Shared for `config._refuse_unmapped_levels`' reason rather than to save
    lines: two copies of *"a sweep reports, it does not publish"* drift apart
    silently, and that clause is the whole distinction between a measurement and
    a failed run. What differs is the quantity, so the callers format that.
    """
    return SystemExit(
        f"{CLEARANCE_NAME} was measured {measured} rather than the shipped {shipped}"
        f" — a sweep reports, it does not publish"
    )


def _write(out_root: Path | None, city: Config, region_id: str, report: ClearanceReport) -> int:
    """An intermediate for `P1-6`, not the game-facing contract.

    Same reasoning as `roadsurface.json` and `buildings.json`: `city.json` is
    `export.py`'s to write, and this records only what this stage knows so the
    two stay independently runnable.

    ⚠️ **A swept measurement is never published**, and the refusal lives here
    rather than at the CLI because `build_region` is public and takes `along_m`
    too. A bundle measured at a spacing the stage does not ship is a document
    nobody can reproduce, and `RoadGraph.is_routable` would route on it.
    """
    if report.along_m != ALONG_M:
        raise _refuse_a_sweep(f"at {report.along_m:.2f} m", f"{ALONG_M:.2f} m")
    if report.levels != LEVELS:
        # The same refusal at the other knob. ⚠️ **It did not stop mattering
        # when `LEVELS` widened — it moved to the level below.** A bundle that
        # quietly started carrying the 15 tunnels would change what `RoadGraph`
        # answers the moment `P4-1` opens them, without the level having been
        # anybody's decision; publishing a level is a bundle change and `Q103`
        # records that it is the user's call. Level 1 was made that way, in the
        # open; level -1 has not been, but for the bores open at both ends,
        # which are named by edge on his ask (`Q351`).
        raise _refuse_a_sweep(
            f"over level(s) {_levels_label(report.levels)}",
            f"level(s) {_levels_label(LEVELS)}",
        )
    return write_document(
        city.out_dir(region_id, out_root) / CLEARANCE_NAME,
        {
            "schema_version": CLEARANCE_SCHEMA,
            "city_id": city.id,
            "region_id": region_id,
            "bumper_band_m": [BUMPER_LOW_M, BUMPER_HIGH_M],
            # The resolution of every width below, published so a consumer can
            # tell a measured 3.25 m from a bar of 3.20 m it only just clears.
            "resolution_m": ACROSS_M,
            "clearance": [
                {"edge": edge_id, "clear_width_m": widths}
                for edge_id, widths in sorted(report.corridor_m.items())
            ],
        },
    )


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _levels_argument(text: str) -> tuple[int, ...]:
    """`--levels 0,1,-1` as a tuple, refusing what would measure nothing.

    Sorted, and a repeat refused, for one reason: `walk` tests *membership*, so
    `0,0` and `1,0` and `0,1` all walk what `0,1` walks while printing
    differently — and the printed form is what `_write`'s refusal quotes and what
    a reader of the log compares against the shipped `LEVELS`. Two spellings of
    one measurement is one too many when the label's whole job is to say which
    measurement it was. ⚠️ `config._survey_levels` sorts for the same reason at
    the sibling key; this stays aligned with it deliberately.
    """
    levels: list[int] = []
    for token in text.split(","):
        stripped = token.strip()
        if not stripped:
            raise argparse.ArgumentTypeError(f"{text!r} names an empty level")
        try:
            level = int(stripped)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{stripped!r} is not an elevation level") from None
        if level in levels:
            raise argparse.ArgumentTypeError(f"level {level} is named twice")
        levels.append(level)
    return tuple(sorted(levels))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    parser.add_argument(
        "--along-m",
        type=float,
        default=ALONG_M,
        # A sweep knob for the aliasing `walk` names, and **report-only**: a
        # bundle whose clearances were measured at a spacing the stage does not
        # ship would be a document nobody could reproduce, so anything but the
        # default refuses to write. `--index-cell-m` on
        # `tools/carriageway_occupancy.py` is the same knob for the other
        # instrument's own error dimension.
        help="cross-section spacing along an edge; off the default it reports without writing",
    )
    parser.add_argument(
        "--levels",
        type=_levels_argument,
        default=LEVELS,
        # `--along-m`'s sibling and report-only for the same reason: this one
        # decides *which edges* the document covers rather than how finely, so a
        # bundle measured over a level the stage does not ship would be a
        # document nobody could reproduce from a clone. `P4-1` is what this
        # exists for — it read level 1 with this flag before the bundle carried
        # it, which is exactly what `Q103` deferred and 2026-09-04 published.
        help=(
            "comma-separated elevation levels to walk; off the default it reports without writing"
        ),
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    city = load_config()
    region = city.region(args.region)
    log.info("%s / %s", city.name, region.name)

    unmapped = sorted(set(args.levels) - set(city.elevation_levels))
    if unmapped:
        # 🔴 **An unmapped level walks no edge and reports a clear region.** With
        # `--levels 7` every counter closes, `0 edges measured` prints, and the
        # run ends "every measured edge keeps a lane clear" — the empty set
        # reading as agreement, which is the trap `config._survey_levels` refuses
        # an empty list for and `_check_survey_levels_are_mapped` covers at the
        # sibling key. ⚠️ **Not `config._refuse_unmapped_levels` itself**: that
        # one raises `ValueError` keyed by `path:key`, and this failure is a flag
        # somebody typed rather than a document somebody wrote.
        raise SystemExit(
            f"--levels names level {_levels_label(tuple(unmapped))}, which "
            f"{city.name}'s elevation_levels does not map "
            f"({_levels_label(tuple(sorted(city.elevation_levels)))})"
        )

    report = build_region(city, args.region, along_m=args.along_m, levels=args.levels)
    if report.along_m == ALONG_M and report.levels == LEVELS:
        _write(None, city, args.region, report)
    else:
        # `_write` would refuse this anyway; saying so here is what makes a sweep
        # read as a measurement rather than as a failed run.
        log.warning(
            "  measured at %.2f m over level(s) %s rather than the shipped %.2f m over %s"
            " — reporting, not writing %s",
            report.along_m,
            _levels_label(report.levels),
            ALONG_M,
            _levels_label(LEVELS),
            CLEARANCE_NAME,
        )

    bar_m = float(city.roads.lane_width_m)
    starved = report.starved(bar_m)
    log.info("  %d edges measured, bar is one lane at %.2f m", report.edges, bar_m)
    if report.closed:
        log.info(
            "  %d off-grade edges left unmeasured, so closed, stubs on nothing leading "
            "nowhere (P4-3) and decks no street leads to (Q360): %s",
            len(report.closed),
            ", ".join(f"e{i}" for i in report.closed),
        )
    if starved:
        # Reported, never refused. This stage publishes what is there; the gate
        # is `tools/carriageway_occupancy.py`, and failing the build here would
        # stop every run until the geometry itself is fixed — which is `Q19`'s
        # remaining half and nobody's to fix by rebuilding.
        log.warning("  %d edges keep less than one lane clear, worst first:", len(starved))
        for edge_id, width in starved[:8]:
            log.warning("    e%-5d %5.2f m", edge_id, width)
    else:
        log.info("  every measured edge keeps a lane clear")

    if city.clearance is not None:
        # 🔴 **The second bar, and `Q19` forbids collapsing it into the first.**
        # `is_passable` reads the lane and `fits_car` reads the car, so the two
        # counts bracket the edges a player may drive down and traffic may not be
        # routed along. Reported here because a widened `--levels` has to answer
        # *both* questions in one pass: an off-grade edge nothing routes on is
        # still one the player is handed the moment `P4-1` opens it, and the
        # lane count alone cannot say whether the car would fit.
        # ⚠️ Filtered from the lane-bar list rather than re-folding the corridor,
        # which is what makes "of those" true by construction instead of true
        # while `car_width_m < lane_width_m` — an ordering `verify_road_graph.gd`
        # enforces on the bundle and nothing enforces here.
        car_m = float(city.clearance.car_width_m)
        log.info(
            "  %d of those keep less than the car's own %.2f m",
            sum(1 for _, width in starved if width < car_m),
            car_m,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
