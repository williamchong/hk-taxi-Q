"""Candidate rows for `facade_materials.yaml`, and the check that its stems exist (`Q371`).

The list of which towers are glass or metal is **hand-confirmed**: precision is
its only bar, and no dataset meets it (`Q40` measured the imagery shut, `Q102`
withdrew the vision reader). This tool does the clerical half — it proposes, a
person strikes and adds — and it never writes the config.

**Where the candidates come from.** OpenStreetMap tags `building:material` on a
few dozen towers here, mostly as stacked `building:part` outlines (One IFC is
42 of them). Each tagged element's centre point is dropped on the government
footprints (`podiums.mesh_footprints`, the stems the list is keyed by), so the
parts of one tower collapse onto its stem for free.

⚠️ **A centre point ignores height, so a tower's tag also lands on the podium
under it** — a third of the stems hit in Central. `TOWER_SHARE` drops them: of
the stems one element hits, only those at least that share of the tallest are
kept. A podium that is itself glass is a `whole: true` row a person writes.

⚠️ **The OSM file is not fetched by the pipeline and never shipped.** Download
it by hand (the query is `OVERPASS_QUERY`, the box is the resident regions')
to `etl/sources/osm_buildings/buildings.json`. OSM is ODbL: a row taken from it
says `source: osm` and `LICENSING.md` carries the credit.

Run:  .venv/bin/python tools/facade_materials.py --regions central wan_chai \
          --osm etl/sources/osm_buildings/buildings.json
      .venv/bin/python tools/facade_materials.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "etl"))

from pipeline.buildings import BUILDINGS_MANIFEST_NAME  # noqa: E402
from pipeline.config import Config, load_config  # noqa: E402
from pipeline.crs import transformer  # noqa: E402

# What to paste into Overpass for a `south,west,north,east` box.
OVERPASS_QUERY = (
    '[out:json][timeout:90];(way["building"]({box});relation["building"]({box});'
    'way["building:part"]({box});relation["building:part"]({box}););out tags center;'
)
# OSM's word for each class the list knows. `mirror` is one element in Central
# and means mirrored glass.
OSM_CLASS = {"glass": "glass", "mirror": "glass", "metal": "metal"}
# A stem is a tagged element's tower when it is at least this share of the
# tallest stem the element lands on: One IFC's tower is 181 m over a 31 m
# block, Lippo's 166 m over 44 m.
TOWER_SHARE = 0.5


@dataclass(frozen=True)
class Plan:
    """One stem in plan: its footprint triangles and how tall it stands."""

    triangles: np.ndarray  # (m, 3, 2) easting/northing
    height_m: float

    def holds(self, x: float, y: float) -> bool:
        a, b, c = self.triangles[:, 0], self.triangles[:, 1], self.triangles[:, 2]

        def side(p: np.ndarray, q: np.ndarray) -> np.ndarray:
            return (q[:, 0] - p[:, 0]) * (y - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x - p[:, 0])

        d1, d2, d3 = side(a, b), side(b, c), side(c, a)
        inside = ((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0))
        return bool(inside.any())


@dataclass
class Candidate:
    """What OSM says about one stem."""

    height_m: float
    classes: dict[str, int] = field(default_factory=dict)
    names: set[str] = field(default_factory=set)
    under_construction: bool = False


def _name(tags: Mapping[str, str]) -> str | None:
    return tags.get("name:en") or tags.get("name")


def candidates(
    elements: Iterable[Mapping[str, Any]],
    plans: Mapping[str, Plan],
    to_plan: Callable[[float, float], tuple[float, float]],
) -> dict[str, Candidate]:
    """Every stem a material-tagged element lands on as its tower, by stem.

    Names come from the tagged element or from any OSM building outline on the
    same stem: the parts of a tower are mostly unnamed and its outline is not.
    """
    boxes = {
        stem: (plan.triangles.min(axis=(0, 1)), plan.triangles.max(axis=(0, 1)))
        for stem, plan in plans.items()
        if len(plan.triangles)
    }

    def stems_at(x: float, y: float) -> list[str]:
        return [
            stem
            for stem, (low, high) in boxes.items()
            if low[0] <= x <= high[0] and low[1] <= y <= high[1] and plans[stem].holds(x, y)
        ]

    found: dict[str, Candidate] = {}
    names: dict[str, set[str]] = defaultdict(set)
    for element in elements:
        tags, centre = element.get("tags", {}), element.get("center")
        if centre is None:
            continue
        hit = stems_at(*to_plan(centre["lon"], centre["lat"]))
        name = _name(tags)
        if name and "building" in tags:
            for stem in hit:
                names[stem].add(name)
        material = OSM_CLASS.get(tags.get("building:material", ""))
        if material is None or not hit:
            continue
        tallest = max(plans[stem].height_m for stem in hit)
        for stem in hit:
            if plans[stem].height_m < TOWER_SHARE * tallest:
                continue
            row = found.setdefault(stem, Candidate(height_m=plans[stem].height_m))
            row.classes[material] = row.classes.get(material, 0) + 1
            row.under_construction |= tags.get("building") == "construction"
            if name:
                row.names.add(name)
    for stem, row in found.items():
        row.names |= names[stem]
    return found


def unmatched(city: Config, out_root: Path | None = None) -> list[str]:
    """The listed stems no built region ships as a material, sorted.

    A stem is one building in one place, so a region that does not hold it is
    no fault; a stem no region holds is a typo, and a typo'd row draws nothing
    with no frame to say so. Read from each built region's `buildings.json`.
    """
    shipped: set[str] = set()
    for region_id in city.regions:
        manifest = city.out_dir(region_id, out_root) / BUILDINGS_MANIFEST_NAME
        if manifest.is_file():
            document = json.loads(manifest.read_text(encoding="utf-8"))
            shipped |= set(document.get("facade_materials", {}).get("stems", []))
    return sorted(set(city.facade_materials) - shipped)


def _plans(city: Config, region_id: str) -> dict[str, Plan]:
    from pipeline.podiums import mesh_footprints

    return {
        stem: Plan(triangles=footprint.triangles, height_m=footprint.top_mpd - footprint.base_mpd)
        for stem, footprint in mesh_footprints(city, region_id).items()
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--osm", type=Path, help="an Overpass JSON of the regions' buildings")
    parser.add_argument("--regions", nargs="+", help="the regions whose stems to match")
    parser.add_argument(
        "--check", action="store_true", help="fail on a listed stem no region ships"
    )
    args = parser.parse_args(argv)
    city = load_config()

    if args.check:
        missing = unmatched(city)
        for stem in missing:
            print(f"facade_materials: {stem} is in no built region's buildings.json")
        return 1 if missing else 0
    if args.osm is None or not args.regions:
        parser.error("give --osm with --regions, or --check")

    from pipeline.hongkong import GEODETIC_CRS, PROJECTED_CRS

    to_plan = transformer(GEODETIC_CRS, PROJECTED_CRS).transform
    elements = json.loads(args.osm.read_text(encoding="utf-8"))["elements"]
    listed = city.facade_materials
    seen: set[str] = set()
    for region_id in args.regions:
        print(f"# {region_id}")
        found = candidates(elements, _plans(city, region_id), to_plan)
        for stem, row in sorted(found.items(), key=lambda item: -item[1].height_m):
            if stem in seen:
                continue
            seen.add(stem)
            tagged = ", ".join(f"{name} x{count}" for name, count in sorted(row.classes.items()))
            state = "listed" if stem in listed else "NEW"
            if row.under_construction:
                state += " under-construction"
            print(
                f"{stem}  {row.height_m:5.0f} m  {tagged:<18} {state:<8} "
                f"{' / '.join(sorted(row.names)) or '?'}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
