"""Where the drawn road stands like a wall: a slab between two heights (`Q338`).

A road triangle steeper than `GRADE_BAR` and taller than `RISE_BAR_M` is not a
road. `surface_region.areas` lays flat the ones hung from a structure: an area
filled between a ramp on its deck and the street beside it, and the sides of a
tunnel approach's cutting (`Q349`). What still stands
is two roads on the ground at two heights and a ribbon whose own centreline
steps, which nothing answers yet; laying those flat too was built and withdrawn,
because it cut cliffs under road paint and stood the paint on edge.

| | the pipeline | this tool |
|---|---|---|
| What is measured | the area triangles, undrawn | **every triangle of the shipped road** |
| What it counts | triangles laid flat | **places still standing** |

Vertical faces are left out: a kerb's riser and an island's ring stand on edge
by design. A place is a `PLACE_M` cell, so one slab cut in four is one finding.

🔴 **Gated by a ratchet, per region.** `EXPECT` is the count of places still
standing as built; more than that fails, and fewer asks for the ratchet to move.

Run:  .venv/bin/python tools/road_slabs.py [--generated <bundle dir>]
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "etl"))
sys.path.insert(0, str(ROOT / "tools"))

from _lib.bundle import bundle_arguments, load_bundle, log_bundle  # noqa: E402
from pipeline.surface_codec import read_surface  # noqa: E402

log = logging.getLogger(__name__)

# No road in the region climbs at 30%; the steepest published street is under 20%.
GRADE_BAR = 0.30
# Under a metre a steep triangle is a bump the car rides; over it, a wall.
RISE_BAR_M = 1.0
# A face this close to standing on edge is a kerb riser or an island ring.
EDGE_ON = 0.02
PLACE_M = 25.0

# Places still standing, as built 2026-12-22, none of them hung from a
# structure: two roads on the ground at two heights (Wan Chai's CROSS HARBOUR
# TUNNEL approach in its cutting, Causeway Bay's hillside) and ribbons whose own
# centreline steps (KA NING PATH), and one 1.1 m kerb at Tung Lo Wan Drive that
# climbs from the ground under the ramp back to its deck. Before the hung areas
# were laid flat: 28 and 26.
# `central` as first built, 2026-12-25: 61, the tallest 13.55 m at (67.6, 404.0).
# It is the hillside region — Garden Road, Cotton Tree Drive and the streets
# climbing off Queen's Road Central — and none of the 61 has been looked at
# (`Q346`): the number is the baseline a fix moves, not a list accepted.
# The sides of a cutting laid flat at the street (`Q349`): 10 to 9 and 61 to 50.
# Two more left when the bores open at both ends took a floor (`Q351`): 48. The
# ten largest looked at (`Q353`): interchange levels on the hillside, a dead end
# climbing an embankment and the height rules' own refusals; none fixed.
# 9 / 25 / 48 before the north line moved (`Q360`, 2026-12-31): 2, 34 and 14
# of the places now counted lie in the strip it added.
# `central` 63 to 64 when an area kerb's cut end took the area's own height
# (`Q377`): one kerb triangle, 1.3 m2 and 1.19 m, at HARCOURT ROAD's ramp foot
# (909.9, 1009.7), where the kerb had hung level over ground that climbs.
EXPECT = {
    "wan_chai": 10,
    "causeway_bay": 67,
    "central": 64,
}


def slabs(triangles: np.ndarray) -> np.ndarray:
    """Which `(n, 3, 3)` triangles stand steeper than `GRADE_BAR`, taller than
    `RISE_BAR_M`, and not on edge."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1)
    up = np.abs(normal[:, 1]) / np.maximum(length, 1e-12)
    grade = np.sqrt(np.maximum(1.0 - up**2, 0.0)) / np.maximum(up, 1e-12)
    rise = np.ptp(triangles[:, :, 1], axis=1)
    return (up >= EDGE_ON) & (grade > GRADE_BAR) & (rise > RISE_BAR_M) & (length > 0.0)


def places(triangles: np.ndarray) -> dict[tuple[int, int], np.ndarray]:
    """The slabs among `triangles`, grouped by the `PLACE_M` cell they stand in."""
    found = triangles[slabs(triangles)]
    cells: dict[tuple[int, int], list[np.ndarray]] = defaultdict(list)
    for triangle in found:
        centre = triangle.mean(axis=0)
        cells[(round(centre[0] / PLACE_M), round(centre[2] / PLACE_M))].append(triangle)
    return {cell: np.asarray(group) for cell, group in cells.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0], parents=[bundle_arguments()]
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    manifest, _ = load_bundle(args.generated, args.lod)
    log_bundle(manifest, args.lod)
    mesh = read_surface(args.generated, manifest["road_surface"])
    triangles = mesh.positions[mesh.triangles].astype(np.float64)
    found = places(triangles)

    def area(group: np.ndarray) -> float:
        cross = np.cross(group[:, 1] - group[:, 0], group[:, 2] - group[:, 0])
        return float(np.linalg.norm(cross, axis=1).sum() / 2.0)

    log.info(
        "  %d road triangles; %d stand steeper than %.0f%% and taller than %.1f m, in %d places",
        len(triangles),
        sum(len(group) for group in found.values()),
        100.0 * GRADE_BAR,
        RISE_BAR_M,
        len(found),
    )
    log.info("")
    log.info("  %-20s %6s %9s %9s", "place (x, z)", "tris", "tallest m", "area m2")
    for group in sorted(found.values(), key=lambda g: -area(g)):
        centre = group.reshape(-1, 3).mean(axis=0)
        log.info(
            "  (%7.1f, %7.1f) %8d %9.2f %9.1f",
            centre[0],
            centre[2],
            len(group),
            float(np.ptp(group[:, :, 1], axis=1).max()),
            area(group),
        )

    expected = EXPECT.get(manifest["region_id"])
    log.info("")
    if expected is None:
        log.info("  no ratchet for '%s': reported, not graded", manifest["region_id"])
        return 0
    if len(found) > expected:
        log.error("  FAIL  %d places, where %d are recorded", len(found), expected)
        return 1
    if len(found) < expected:
        log.info("  %d places against %d recorded: move the ratchet down", len(found), expected)
    else:
        log.info("  PASS: the %d recorded places and no more", expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
