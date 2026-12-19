"""The cross-document checks `export.validate` runs over a written bundle.

Each takes the manifest and the documents it names and returns its findings;
`validate` in `export.py` reads the files and calls them in order.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

from pipeline.buildings import BUILDINGS_MANIFEST_NAME
from pipeline.config import LANDMARK_ASSET_ROOT, LANDMARK_GENERATED_ROOT
from pipeline.export_shipped import CITY_NAME, LANDMARKS_NAME, _graph_points, shipped
from pipeline.fares import FARES_NAME
from pipeline.landmarks import ASSETS_NAME
from pipeline.roads import ROADGRAPH_NAME
from pipeline.surface import SURFACE_MANIFEST_NAME

# Positions are written at millimetre precision, and `bounds_game` is rounded
# from the same values. Rounding both can push a coordinate a hair outside its
# own bounding box, so the containment checks allow exactly that much.
_TOLERANCE_M = 0.001


def _check_identity(manifest: dict, documents: dict[str, dict]) -> list[str]:
    """Every document names the same city and region.

    The cheapest detector of a half-rebuilt directory: run the road stage
    against a second region without clearing the first, and the graph disagrees
    with everything around it while remaining perfectly valid on its own.
    """
    expected = (manifest.get("city_id"), manifest.get("region_id"))
    return [
        f"{name} is for {document.get('city_id')}/{document.get('region_id')}, "
        f"{CITY_NAME} for {expected[0]}/{expected[1]}"
        for name, document in documents.items()
        if (document.get("city_id"), document.get("region_id")) != expected
    ]


def _check_files(out_dir: Path, manifest: dict) -> list[str]:
    problems: list[str] = []
    for relative in shipped(manifest):
        try:
            size = (out_dir / relative).stat().st_size
        except FileNotFoundError:
            problems.append(f"{CITY_NAME} names {relative}, which does not exist")
            continue
        if size == 0:
            problems.append(f"{relative} is empty")
    return problems


def _check_tiles(manifest: dict, buildings: dict) -> list[str]:
    """The manifest lists exactly the tiles the building stage built.

    Compared against `buildings.json` rather than checked for internal
    consistency, because a manifest left over from a previous run is perfectly
    consistent with itself — it simply describes a region that no longer
    exists, and its tile list is the part of it a rebuild is most likely to
    change.
    """
    problems: list[str] = []
    listed: set[str] = set()
    for tile in manifest["tiles"]:
        tile_id = str(tile.get("id"))
        if tile_id in listed:
            problems.append(f"two tiles share the id {tile_id}")
        listed.add(tile_id)
        if not tile.get("lods"):
            problems.append(f"tile {tile_id} has no LOD files")
        low, high = tile["aabb"]
        if any(high[axis] < low[axis] for axis in range(3)):
            problems.append(f"tile {tile_id} has an inverted aabb")

    built = {str(tile.get("id")) for tile in buildings.get("tiles", [])}
    if missing := sorted(built - listed):
        problems.append(
            f"{len(missing)} tiles in {BUILDINGS_MANIFEST_NAME} are not in {CITY_NAME}: "
            f"{missing[:5]}"
        )
    if extra := sorted(listed - built):
        problems.append(
            f"{len(extra)} tiles in {CITY_NAME} were not built by "
            f"{BUILDINGS_MANIFEST_NAME}: {extra[:5]}"
        )
    return problems


def _check_landmarks(manifest: dict, landmarks: dict, buildings: dict, assets: dict) -> list[str]:
    """The heroes and the exclusions agree, in both directions (`P3-6`).

    One direction catches a typo'd stem — a landmark claiming a building the
    stage never saw, which would z-fight the moment the model lands on the
    still-present source. The other catches an orphaned exclusion — a hole in
    the city with no hero over it. Neither side can see the mismatch alone:
    the config is internally fine, and so is `buildings.json`.

    The *authored* `.glb` assets are `res://` paths into the committed game
    tree, so they are deliberately **not** checked as files here — `shipped()`
    never lists them, and this stage's out-tree does not contain them. The
    *mesh-sourced* ones are build output like any tile: `landmark_assets.json`
    names them, the manifest carries them under `landmark_assets`, and
    `_check_files` stats them; this check holds the three spellings of each
    path — config asset, built path, manifest list — to one another.
    """
    problems: list[str] = []
    entries = landmarks.get("landmarks", [])
    built = {str(asset.get("id")): str(asset.get("path")) for asset in assets.get("assets", [])}
    listed = {str(path) for path in manifest.get("landmark_assets", [])}
    if stale := sorted(set(built.values()) - listed):
        problems.append(
            f"{len(stale)} built landmark assets are not in {CITY_NAME}'s "
            f"landmark_assets: {stale[:5]}"
        )
    if unbuilt := sorted(listed - set(built.values())):
        problems.append(
            f"{len(unbuilt)} manifest landmark_assets were not built by "
            f"{ASSETS_NAME}: {unbuilt[:5]}"
        )

    claimed = {stem for entry in entries for stem in entry.get("replaces_source_ids", [])}
    dropped = set(buildings.get("excluded", {}))
    if missing := sorted(claimed - dropped):
        problems.append(
            f"{len(missing)} landmark stems were never excluded by the building stage "
            f"(typo'd id? wrong variant suffix?): {missing[:5]}"
        )
    if stray := sorted(dropped - claimed):
        problems.append(
            f"{len(stray)} excluded stems belong to no landmark in {LANDMARKS_NAME}: {stray[:5]}"
        )

    bounds = manifest["bounds_game"]
    low, high = bounds["min"], bounds["max"]
    for entry in entries:
        landmark_id = str(entry.get("id"))
        pos = entry.get("transform", {}).get("pos", [])
        if len(pos) != 3:
            problems.append(f"landmark {landmark_id} has no usable position")
            continue
        outside, _ = _outside([pos], low, high)
        if outside:
            problems.append(f"landmark {landmark_id} sits outside bounds_game: {pos}")
        footprint = entry.get("excluded_bounds")
        if footprint is None:
            # An authored asset that claims no stems replaces nothing and has
            # no footprint to stand on (`P5-10`); one that claims stems and
            # excluded nothing is the mismatch this exists to report.
            if entry.get("replaces_source_ids"):
                problems.append(
                    f"landmark {landmark_id} has no excluded_bounds — none of its stems "
                    "matched a source mesh"
                )
        else:
            # The authored position should stand on the footprint it replaced.
            # One metre of slack: a centroid is not a centre, not misregistration.
            (flow, fhigh) = footprint
            if not (
                flow[0] - 1.0 <= pos[0] <= fhigh[0] + 1.0
                and flow[2] - 1.0 <= pos[2] <= fhigh[2] + 1.0
            ):
                problems.append(
                    f"landmark {landmark_id} at {pos} stands off the footprint it "
                    f"replaced: {footprint}"
                )
        asset = str(entry.get("asset", ""))
        if landmark_id in built:
            # `sync_generated.sh` mirrors the out tree under
            # `res://assets/generated/<region>/`, and the game reads this prefix
            # as that directory (`CityManifest.resolve_asset`, `P5-9b`), which is
            # what makes this equality the statement "the config's asset path is
            # the built file".
            expected = f"{LANDMARK_GENERATED_ROOT}{PurePosixPath(built[landmark_id]).name}"
            if asset != expected:
                problems.append(
                    f"landmark {landmark_id} asset {asset!r} does not match its built "
                    f"model at {built[landmark_id]!r}"
                )
        elif not asset.startswith(LANDMARK_ASSET_ROOT):
            problems.append(
                f"landmark {landmark_id} asset {asset!r} is outside {LANDMARK_ASSET_ROOT}"
            )
    return problems


def _check_fares(fares: dict, graph: dict) -> list[str]:
    """Fare nodes point at edges that exist, at a position along them, at grade.

    The check the fare stage cannot do for itself once its output is on disk:
    re-running the road stage renumbers edges, and every `nearest_edge` written
    before that quietly names a different street.

    ⚠️ **The level check is about a stale artefact, not about a stale graph.**
    `fares.py` has restricted its snap to `elevation_level == 0` since `Q15`, so
    nothing it writes today can fail this — what fails it is a `fares.json`
    written *before* that, still sitting in the output directory when
    `sync_generated.sh` runs. `__main__.py` takes `--from`, so a partial rebuild
    is an ordinary thing to do, and this is the only guard that sees the result:
    the unit tests grade the code and `FareReport.off_grade_nearer` is a
    stage-time log that a skipped stage never prints. It refuses the sync before
    a byte is copied, which is where a bundle 8.6 m in the air should stop.
    """
    # ⚠️ **Subscripted rather than defaulted, unlike `clearance.py`'s read of the
    # same field.** A default would make a roadgraph missing `elevation_level`
    # pass this check rather than fail it, and a validator that silently agrees
    # with a document it cannot read is worse than one that crashes on it — the
    # whole job here is refusing a bundle nothing else would catch. `roads.py`
    # writes the field on every edge and `read_document` refuses any roadgraph at
    # another `schema_version`, so the strict read is also the accurate one.
    levels = {int(edge["id"]): int(edge["elevation_level"]) for edge in graph.get("edges", [])}
    # The street spots (`StreetSpots`) name edges the same way and go stale the
    # same way, so they are held to the same three checks.
    nodes = fares.get("nodes", []) + fares.get("street", [])
    # Counted, like every other check here. This is the one failure that fires
    # on every node at once — renumber the edges and none of them resolve — so
    # listing them would bury the other findings under the region's node count.
    lost = [node["id"] for node in nodes if int(node["nearest_edge"]) not in levels]
    adrift = [node["id"] for node in nodes if not 0.0 <= float(node["edge_t"]) <= 1.0]
    # `None` for an unknown id rather than a level, so `lost` and `aloft` cannot
    # both name a node: an edge that resolves to nothing has no level to be wrong
    # about, and `lost` above already says so. ⚠️ `adrift` is orthogonal to both
    # and may fire alongside either — which edge and where along it are separate
    # faults, and a node carrying both should be told about both.
    aloft = [
        node["id"]
        for node in nodes
        if (level := levels.get(int(node["nearest_edge"]))) is not None and level != 0
    ]

    problems: list[str] = []
    if lost:
        problems.append(
            f"{len(lost)} fare nodes name an edge {ROADGRAPH_NAME} does not have: {lost[:5]}"
        )
    if adrift:
        problems.append(f"{len(adrift)} fare nodes have an edge_t outside [0, 1]: {adrift[:5]}")
    if aloft:
        problems.append(
            f"{len(aloft)} fare nodes name an off-grade edge, so their height came off a deck "
            f"or a tunnel rather than the street (`Q15`): {aloft[:5]}"
        )
    return problems


def _check_graph(graph: dict) -> list[str]:
    nodes = {int(node["id"]) for node in graph.get("nodes", [])}
    # A turn may name a foreign arm (`P5-7e`): the region owning the pivot
    # publishes the movement, and the crossing road is the neighbour's.
    every_edge = graph.get("edges", []) + graph.get("foreign_edges", [])
    edges = {int(edge["id"]) for edge in every_edge}

    dangling = [
        edge["id"]
        for edge in every_edge
        if int(edge["from"]) not in nodes or int(edge["to"]) not in nodes
    ]
    broken = [
        turn
        for turn in graph.get("turn_restrictions", [])
        if int(turn["from_edge"]) not in edges
        or int(turn["to_edge"]) not in edges
        or int(turn["via_node"]) not in nodes
    ]

    problems: list[str] = []
    if dangling:
        problems.append(
            f"{len(dangling)} edges reference a node that does not exist: {dangling[:5]}"
        )
    if broken:
        problems.append(f"{len(broken)} turn restrictions reference something that does not exist")
    return problems


def _check_bounds(manifest: dict, documents: dict[str, dict]) -> list[str]:
    """Nothing sits outside the bounds the manifest declares.

    Counted rather than listed. Bounds are wrong in bulk or not at all — a
    manifest carried over from a previous run puts every position outside it,
    and 600 identical lines say nothing 1 line does not.
    """
    low = manifest["bounds_game"]["min"]
    high = manifest["bounds_game"]["max"]

    # Tile corners come from `buildings.json`, not from the manifest's own copy
    # of them: `bounds_game` is derived from those corners, so checking it
    # against itself can only ever pass.
    buildings = documents[BUILDINGS_MANIFEST_NAME]
    groups: list[tuple[str, Iterable[Sequence[float]]]] = [
        (
            "tile corners",
            (corner for tile in buildings.get("tiles", []) for corner in tile["aabb"]),
        ),
        ("road graph positions", _graph_points(documents[ROADGRAPH_NAME])),
        ("fare node positions", (node["pos"] for node in documents[FARES_NAME].get("nodes", []))),
        ("road surface corners", documents[SURFACE_MANIFEST_NAME]["aabb"]),
    ]

    problems: list[str] = []
    for label, points in groups:
        outside, worst = _outside(points, low, high)
        if outside:
            problems.append(f"{outside} {label} lie outside bounds_game, by up to {worst:.3f} m")
    return problems


def _outside(
    points: Iterable[Sequence[float]], low: Sequence[float], high: Sequence[float]
) -> tuple[int, float]:
    count = 0
    worst = 0.0
    for point in points:
        overshoot = max(
            max(low[axis] - float(point[axis]), float(point[axis]) - high[axis])
            for axis in range(3)
        )
        if overshoot > _TOLERANCE_M:
            count += 1
            worst = max(worst, overshoot)
    return (count, worst)
