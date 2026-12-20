"""Generate the roster's low-poly toy vehicles (`P3-11`).

    python tools/make_vehicle.py
    python tools/make_vehicle.py --out-dir /tmp/vehicles --report

`ART_DESIGN.md` specifies the vehicles as *proportions* — "shortened wheelbase,
tall greenhouse, exaggerated wheel arches" — rather than as detail. Proportions
are three numbers, so they are worth tuning in a diff instead of guessing in a
mesh, and the roster is six vehicles that differ mostly by those numbers. Hence
a generator rather than a modelled asset.

⚠️ **The chassis is an input, not an output.** `P0-5` tuned handling against the
wheel hardpoints in `game/scenes/vehicle/taxi.tscn` — `WheelMount` markers then,
`VehicleWheel3D` nodes since `Q50`, at the same positions. Either way those
points are authored rather than inferred from a mesh, and the physics never reads
this file's output, so a model built to a different wheelbase would look correct
and silently drive to the old tuning. `Chassis` below therefore mirrors the scene, and
`etl/tests/test_make_vehicle.py` fails if the two ever disagree.

Output goes to `game/assets/authored/vehicles/`, which is **committed** — these
are hand-authored assets under CC BY-SA 4.0, not build output. See LICENSING.md.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _lib.vehicle_body import (  # noqa: E402, F401
    _badge,
    _bar_depth_m,
    _bar_seat_z,
    _bumpers,
    _corner_fill,
    _die_cast_flank,
    _facing_or_none,
    _flank_span_m,
    _flush_fixture,
    _front_end,
    _greenhouse,
    _high_brake_lamp,
    _inset_span,
    _mirrors,
    _on_bar,
    _rear_end,
    _seated_depth,
    _tail_lenses,
    _wheel,
    taxi_parts,
)
from _lib.vehicle_detail import (  # noqa: E402, F401
    _W,
    GLYPHS,
    _boot_seam,
    _stroke,
    _text,
    player_detail,
)
from _lib.vehicle_flank import (  # noqa: E402, F401
    _doorway,
    _flank,
    _flank_detail,
    _handle,
    _rear_door_z_m,
    door_hinge,
    door_span_m,
    taxi_door,
)
from _lib.vehicle_markers import (  # noqa: E402, F401
    _RELIEF_ACROSS,
    MATERIAL_OF_PAYLOAD,
    RELIEF_COURSES,
    RELIEF_UNIT_M,
    _check_wiring,
    _marked,
    embossed,
    material_parts,
)
from _lib.vehicle_model import (  # noqa: E402, F401
    AMBER,
    BADGE_GREEN,
    BODY_FILE,
    BODY_MATERIAL,
    CIRCUIT_BRAKE,
    CIRCUIT_HEADLAMP,
    CIRCUIT_INDICATOR_L,
    CIRCUIT_INDICATOR_R,
    CIRCUIT_NONE,
    CIRCUIT_REVERSE,
    CIRCUIT_ROOFSIGN,
    CIRCUIT_SIDELAMP,
    CLEAR,
    COLOUR_MARKERS,
    DARK,
    DEEP_RED,
    DOOR_FILE,
    FIXTURE_PROUD_M,
    GLASS,
    GLINT,
    GLINT_FOOT,
    GLINT_LEAN,
    GLINT_PROUD_M,
    KERB_SIDE,
    LAMP,
    LAMP_CIRCUITS,
    LAMP_PARTS,
    MARKER_CABIN,
    MARKER_CABIN_DIM,
    MARKER_GLASS,
    MARKER_LAMP,
    MARKER_LIVERY,
    MARKER_PAINT,
    MARKER_PLATE,
    MARKER_TRIM,
    RED,
    SILVER,
    WHEEL,
    WHEEL_FILE,
    WHEEL_PARTS,
    CabinRing,
    Chassis,
    Proportions,
    _rake_run_m,
    opening_radius_m,
)
from pipeline.gltf import MeshData, write_glb  # noqa: E402
from pipeline.mesh import merge  # noqa: E402
from vehicle_ink import inked  # noqa: E402

LOG = logging.getLogger("make_vehicle")

DEFAULT_OUT_DIR = ROOT / "game" / "assets" / "authored" / "vehicles"


def taxi_body(chassis: Chassis, shape: Proportions) -> MeshData:
    """The body as one mesh, and so one draw call and one material."""
    parts = taxi_parts(chassis, shape)
    parts = [*parts, *player_detail(parts, shape)]
    body = merge([_marked(part) for part in parts], name="taxi_body")
    # `merge` deliberately does not carry `material` — many meshes in, one out,
    # and inheriting whichever was first would be a coin toss. The caller names
    # the result, exactly as `buildings._write_tile` does for a tile.
    return replace(body, material=BODY_MATERIAL)


def build_taxi(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Body and tyre, in that order — one material each.

    Two meshes, where there were three. The third was a textured decal sheet
    carrying the roof lettering, the plate characters and the 4 SEATS badge,
    and its own docstring called it "the exception, taken deliberately" against
    `ART_DESIGN.md`'s 1-2 materials per vehicle. With the characters gone there
    is nothing on it a flat-coloured quad cannot say, so the exception is
    closed and the car is untextured all the way through — like the city.
    """
    wheel = _wheel(
        chassis.wheel_radius_m,
        shape.wheel_width_m,
        shape.wheel_segments,
        hub_slots=shape.hub_slots,
        name="taxi_tyre",
    )
    return [taxi_body(chassis, shape), wheel]


def write_taxi(
    out_dir: Path, chassis: Chassis, shape: Proportions
) -> list[tuple[Path, int, MeshData]]:
    """Write one `.glb` per mesh and return what went where."""
    body, wheel = build_taxi(chassis, shape)
    door = taxi_door(chassis, shape)
    body_path = out_dir / BODY_FILE
    wheel_path = out_dir / WHEEL_FILE
    door_path = out_dir / DOOR_FILE
    return [
        (body_path, write_glb(body_path, [material_parts(inked(body))]), body),
        (wheel_path, write_glb(wheel_path, [wheel]), wheel),
        # Through the same material-name door as the body, so the import hook
        # hands it `vehicle_body.tres` and it shades as the flank it fills.
        (door_path, write_glb(door_path, [material_parts(inked(door))]), door),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="output directory")
    parser.add_argument("--report", action="store_true", help="print the geometry it produced")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    chassis = Chassis()
    shape = Proportions()

    written = write_taxi(args.out_dir, chassis, shape)
    for path, size, mesh in written:
        LOG.info("%s — %d bytes, %d triangles", path, size, mesh.triangle_count)
    if args.report:
        for _, _, mesh in written:
            (low, high) = mesh.aabb()
            LOG.info(
                "  %-12s x %+.2f..%+.2f  y %+.2f..%+.2f  z %+.2f..%+.2f",
                mesh.name,
                low[0],
                high[0],
                low[1],
                high[1],
                low[2],
                high[2],
            )
        body, wheel, door = (mesh for _, _, mesh in written)
        LOG.info(
            "  as the scene builds it: %d body + 4 x %d tyre + %d door = %d triangles",
            body.triangle_count,
            wheel.triangle_count,
            door.triangle_count,
            body.triangle_count + 4 * wheel.triangle_count + door.triangle_count,
        )
        LOG.info("  ground plane at y %+.2f, hub at y %+.2f", chassis.ground_y_m, chassis.hub_y_m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
