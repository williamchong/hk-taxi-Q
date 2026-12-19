"""What a region's bundle is called and which of its files ship.

`export.py` writes `city.json` from these names and keys, and `export_checks.py`
validates a bundle against them. `CITY_SCHEMA` stays in `export.py`, the writer.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

CITY_NAME = "city.json"

# The hero-building placement document (`P3-6`), written by this stage from the
# city config — ~2 entries derived from `landmarks:` plus one CRS conversion,
# which is why it is assembled here rather than by a stage of its own. The
# contract is in `docs/ARCHITECTURE.md`. The `.glb`s it points at are either
# committed under `res://assets/authored/landmarks/` and deliberately outside
# `shipped()` (they are not build output), or — for mesh-sourced heroes —
# built by `pipeline/landmarks.py` into the out tree, named in the manifest
# under `landmark_assets`, and shipped like any tile.
# Schema 2 with the HKCEC repaint: entries carry `triangle_budget`, and the
# asset set a v1 document describes (all-authored, all-committed) is gone —
# same argument as `CITY_SCHEMA` 8.
# Still 2 with `afloat` (`Q254`): a reader that ignores it stands the hull still
# at its water level, which is placed right, only not rocked.
LANDMARKS_NAME = "landmarks.json"
LANDMARKS_SCHEMA = 2

# Manifest keys naming a document that ships. One tuple rather than a literal
# at each use, because `shipped` reads them and `REQUIRED_KEYS` guards them:
# a fourth document added to one and not the other is a `KeyError` raised from
# inside the validator instead of a finding reported by it.
#
# ⚠️ `road_surface` left this tuple at `P5-6`: it is a LIST of chunk entries
# now, on `tiles`' pattern, and `shipped()` walks it the way it walks the tiles.
DOCUMENT_KEYS = ("road_graph", "fares", "landmarks", "fence", "basemap")

# Manifest keys naming an asset that ships **when the region has one**, in the
# order `shipped()` lists them. Optional and nullable every one: a city whose
# estate publishes no tramway, no marking symbols, no box polygons, no lamp
# posts, no railing layer, no sign layer, no transverse markings or no sign
# lettering ships none.
#
# ⚠️ **A tuple because this was seven hand-written copies of one `if`**, and the
# repo's own trigger — `mesh_contract.gd`'s "a third copy should force it"
# (`Q58`) — had been quoted in the commit that added the seventh. A new asset is
# now one row here and one in `game/scripts/city/city_manifest.gd`'s
# `OPTIONAL_ASSET_KEYS`, which `test_export.py` holds to the same names in the
# same order.
OPTIONAL_ASSET_KEYS = (
    "tramway",
    "arrows",
    "arrows_placements",
    "boxjunctions",
    "crossings",
    "stopmarks",
    "roadtext",
    "stops",
    "stops_placements",
    "planters",
    "paths",
    "signboards",
    "signboards_text_atlas",
    "direction_signs",
    "direction_signs_text_atlas",
    "backdrop",
    "lamps",
    "lamps_placements",
    "railings",
    "railings_placements",
    "signs",
    "signs_text_atlas",
    "signs_placements",
    "roadmarks",
    "water",
    "parked_placements",
    "trees",
    "trees_placements",
    "signals_plan",
    "signal_heads_placements",
    "tram_lines",
    "bus_routes",
)
REQUIRED_KEYS = (*DOCUMENT_KEYS, "tiles", "road_surface", "landmark_assets", "bounds_game")


def shipped(manifest: dict) -> list[str]:
    """Every file `city.json` names, relative to the region's out directory.

    `city.json` itself is not in the list — it names the others, not itself —
    so a caller copying a region wants this plus the manifest.

    The definition of "what a build copies into the game", and the reason the
    intermediates can sit in the same directory without being shipped by
    accident: this list is derived from the manifest, never from a directory
    listing.
    """
    paths = [str(manifest[key]) for key in DOCUMENT_KEYS]
    paths.extend(str(chunk["file"]) for chunk in manifest.get("road_surface", []))
    for tile in manifest.get("tiles", []):
        paths.extend(str(lod) for lod in tile.get("lods", []))
    paths.extend(str(path) for path in manifest.get("landmark_assets", []))
    # ⚠️ **Key by key, and `signs_text_atlas` independently of `signs`.** The two
    # are written together and a bundle with one and not the other is broken, but
    # this list is the definition of what a build copies — treating the pair as
    # one would hide the asymmetric case from the only thing that could show it.
    paths.extend(str(manifest[key]) for key in OPTIONAL_ASSET_KEYS if manifest.get(key))
    return paths


def _graph_points(graph: dict) -> Iterable[Sequence[float]]:
    for node in graph.get("nodes", []):
        yield node["pos"]
    for edge in graph.get("edges", []):
        yield from edge["polyline"]
