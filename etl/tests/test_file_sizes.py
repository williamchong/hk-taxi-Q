"""No source or doc file outgrows what one reader can hold (`Q319`).

A reader here is an agent with a context budget: a file over the ceiling is
opened in pieces or not at all, and the log of decisions reached 401 kB that
way, a record at a time. A new file stays under `CEILING`. A file that was
over it when this was written is in `GRANDFATHERED` at a ceiling of its own,
which is lowered when the file shrinks and raised only on purpose, in a diff
somebody reads.
"""

from __future__ import annotations

from pathlib import Path

from tests.helpers import tracked_files

ROOT = Path(__file__).resolve().parents[2]
CEILING = 60_000
TEXT = (".py", ".gd", ".md", ".gdshader", ".gdshaderinc", ".sh", ".yaml")
# Written by a tool and read by one: no reader opens a lockfile, so it has no
# ceiling. The site's is 400 kB of resolved versions.
MACHINE_WRITTEN = ("site/pnpm-lock.yaml",)
# Each file's own ceiling in bytes, its size rounded up to 10 kB when listed.
# `Q316` says why the largest stay whole.
GRANDFATHERED: dict[str, int] = {
    "etl/pipeline/signs.py": 110_000,
    "etl/pipeline/carriageway.py": 110_000,
    "tools/skidpad_ablation.gd": 110_000,
    "etl/tests/test_surface.py": 90_000,
    "etl/pipeline/roads.py": 90_000,
    "etl/tests/test_roads.py": 80_000,
    "etl/tests/test_carriageway.py": 80_000,
    "game/scripts/city/road_graph.gd": 80_000,
    "etl/pipeline/buildings.py": 80_000,
    "tools/_lib/margin.py": 80_000,
    "tools/deck_margin.py": 70_000,
    "etl/tests/test_roadmarks.py": 70_000,
    "etl/pipeline/config.py": 70_000,
    "tools/width_evidence.py": 70_000,
    "tools/ground_clearance.py": 70_000,
    "etl/tests/test_make_vehicle.py": 70_000,
    "tools/_lib/occupancy.py": 70_000,
    "game/tools/verify_vehicle.gd": 70_000,
    "etl/pipeline/parked.py": 70_000,
}


def _sizes() -> dict[str, int]:
    paths = [path for path in tracked_files(TEXT) if path.is_file()]
    sizes = {str(path.relative_to(ROOT)): path.stat().st_size for path in paths}
    return {name: size for name, size in sizes.items() if name not in MACHINE_WRITTEN}


def test_no_file_outgrows_its_ceiling() -> None:
    over = [
        f"{name}: {size:,} bytes, over {GRANDFATHERED.get(name, CEILING):,}"
        for name, size in sorted(_sizes().items())
        if size > GRANDFATHERED.get(name, CEILING)
    ]
    assert not over, "split it, or move what it argues to its record:\n" + "\n".join(over)


def test_a_grandfathered_file_is_still_over_the_ceiling() -> None:
    """An entry for a file since split or deleted is a ceiling nothing is under."""
    sizes = _sizes()
    stale = [name for name in GRANDFATHERED if sizes.get(name, 0) <= CEILING]
    assert not stale, "now under the ceiling, drop from GRANDFATHERED:\n" + "\n".join(stale)
