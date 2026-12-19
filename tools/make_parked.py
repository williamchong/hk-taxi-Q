"""Generate the parked roster's library (`P3-72`, `Q161`).

    python tools/make_parked.py
    python tools/make_parked.py --out-dir /tmp/vehicles --report

One `.glb`, `parked.glb`, holding one node per roster kind — `car_a`, `car_b`,
`taxi` and its two other licences, `minibus`, `bus`, `coach`, `van`, `tram`,
`lorry`, `motorcycle` — which
`pipeline/parked.py` stands by a placements document, the shape every prop
library takes (`P5-2`). Each node is a MeshGroup of `vehicle_*` material parts
(`make_vehicle.material_parts`), so `generated_scene_import.gd` merges it into
one `vehicle_body` surface on `vehicle_body.tres`: the glass, the lamps and the
paint shade as the player's taxi does, and every lens stays dark because no
`vehicle_lamps.gd` drives a parked car.

**Real footprints, but the taxi's.** A parked car sits beside the player's
Crown Comfort, and a toy beside it reads as a toy: the lofted kinds' lengths
and widths are the real vehicles'. The taxis are the exception since `P3-85`
— they ARE the player's die-cast body (`Taxi`, `Q190`), so the taxi in the
next lane is the car being driven. Every footprint here is the one
`hong_kong.yaml`'s `parked.vehicles:` places by, and
`tests/test_make_parked.py` pins the two tables to each other.

**Detailed inside the footprint** (`P3-75`). The engine sizes each parked
vehicle's collider from this mesh's own box (`parked_layer.gd`), so nothing
may stand proud of it: the body is drawn `SKIN_M` inside the flanks and a
bumper's depth inside the ends, and the mirrors, handles, plates and bumpers
stand in that margin. A parked car's mirrors are folded, as they are on the
street, which is what lets them fit.

**Frame.** Nose at `-Z` (north, the library convention `placed_positions`
stands at a bearing), `+Y` up, the ground at `y = 0` — a placement's `pos` is
the road's own height. Wheels are baked in: a parked car's wheels never turn.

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

from _lib.parked_body import (  # noqa: E402, F401
    _arch,
    _axle_zs,
    _blind_rear,
    _deck_stations,
    _door_leaves,
    _doors,
    _end_panes,
    _end_quad,
    _ends,
    _falling_deck,
    _flank,
    _flank_quad,
    _glasshouse,
    _leaning_strip,
    _lens,
    _lower,
    _over_arch,
    _pillars,
    _roof_box,
    _rub_strips,
    _seams,
    _side_fixtures,
    _Slab,
    _slab,
    _slab_glass,
    _slab_upper,
    _underframe,
    _wells,
    _wheels,
    _window_bars,
    _wipers,
    deck_y_at,
    waist_y_at,
)
from _lib.parked_kinds import (  # noqa: E402, F401
    _TAXI_ROOF_PARTS,
    CARGO_GAP_M,
    DETAILS,
    TAXI_MIRROR_REACH_M,
    Taxi,
    _bus,
    _cabin_lit,
    _car,
    _coach,
    _liveried,
    _lorry,
    _minibus,
    _repainted,
    _tram,
    _van,
    motorcycle,
    taxi,
    vehicle,
)
from _lib.parked_shape import (  # noqa: E402, F401
    ARCH_CLEARANCE_M,
    ARCH_SEGMENTS,
    BEZEL_M,
    BEZEL_PROUD_M,
    CITYBUS_BLUE,
    CITYBUS_YELLOW,
    CORNER_WRAP,
    CREAM,
    DOOR_LEAF_CLEAR_M,
    DOOR_LEAF_GAP_M,
    DOOR_LEAF_PROUD_M,
    DOOR_LEAF_STILE_M,
    DOOR_NOTICE,
    DOOR_NOTICE_HEIGHT_M,
    DOOR_NOTICE_MARGIN_M,
    DOOR_POST_M,
    FIXTURE_PROUD_M,
    FLANK_PROUD_M,
    GLINT_PROUD_M,
    LANTAU_TAXI_BLUE,
    MINIBUS_GREEN,
    NAVY,
    NT_TAXI_GREEN,
    SIDE_LAMP_HALF_M,
    SIDE_LAMP_INBOARD_M,
    SKIN_M,
    STEEL,
    SURROUND_M,
    TOP_LIGHT_BAR_M,
    TRAM_GREEN,
    TRAM_ROOF,
    WAIST_OVER_ARCH_M,
    WELL_SPARE_M,
    WHEEL_SEGMENTS,
    WHITE,
    EndPane,
    Glass,
    Shape,
    _Glazing,
    _glazing,
)
from make_vehicle import (  # noqa: E402, F401
    AMBER,
    BODY_MATERIAL,
    DARK,
    GLASS,
    GLINT,
    GLINT_FOOT,
    GLINT_LEAN,
    KERB_SIDE,
    LAMP,
    MARKER_CABIN,
    MARKER_CABIN_DIM,
    MARKER_GLASS,
    MARKER_LIVERY,
    MARKER_PAINT,
    RED,
    SILVER,
    WHEEL,
    Chassis,
    Proportions,
    _marked,
    _rake_run_m,
    _wheel,
    door_hinge,
    embossed,
    material_parts,
    taxi_door,
    taxi_parts,
)
from pipeline.gltf import MeshData, MeshGroup, write_glb  # noqa: E402
from pipeline.mesh import merge  # noqa: E402, F401
from primitives import (  # noqa: E402, F401
    Colour,
    Point,
    box,
    box_at,
    flank_edges,
    hexahedron,
    loft,
    polygon_facing,
    ring,
)
from vehicle_ink import inked  # noqa: E402

LOG = logging.getLogger("make_parked")

DEFAULT_OUT_DIR = ROOT / "game" / "assets" / "authored" / "vehicles"
LIBRARY_FILE = "parked.glb"

RosterEntry = Shape | Taxi

ROSTER: tuple[RosterEntry, ...] = (
    replace(_car("car_a", WHITE, WHITE), livery=WHITE),
    # A people-carrier on the saloon's footprint — an Alphard, the private
    # car a Hong Kong street carries most after the saloon: tall, the cabin
    # running to the tail, three windows a side and a chrome face.
    Shape(
        kind="car_b",
        length_m=4.5,
        width_m=1.8,
        paint=NAVY,
        roof=NAVY,
        sill_y_m=0.22,
        belt_y_m=0.92,
        roof_y_m=1.86,
        cabin_front_m=0.95,
        cabin_rear_m=4.38,
        windscreen_rake_deg=40.0,
        backlight_rake_deg=8.0,
        corner_cut_m=0.18,
        roof_inset_m=0.1,
        wheel_radius_m=0.33,
        wheel_width_m=0.21,
        axles_m=(0.85, 3.65),
        window_bays=3,
        grille=SILVER,
        handles=True,
        livery=NAVY,
        nose_drop_m=0.14,
        hub_slots=4,
        crease_y_m=0.62,
        bezels=True,
        shut_lines=True,
        wipers=True,
    ),
    # The urban licence's red under silver, and the New Territories' and
    # Lantau's (`Q183`): the same Crown Comfort, green or blue under white.
    Taxi("taxi", RED, SILVER),
    Taxi("taxi_nt", NT_TAXI_GREEN, WHITE),
    Taxi("taxi_lantau", LANTAU_TAXI_BLUE, WHITE),
    # The green minibus: a Toyota Coaster, cream with the green roof.
    Shape(
        kind="minibus",
        length_m=7.0,
        width_m=2.1,
        paint=CREAM,
        roof=MINIBUS_GREEN,
        sill_y_m=0.35,
        belt_y_m=1.25,
        roof_y_m=2.6,
        cabin_front_m=0.35,
        cabin_rear_m=6.9,
        windscreen_rake_deg=14.0,
        backlight_rake_deg=6.0,
        corner_cut_m=0.14,
        roof_inset_m=0.12,
        wheel_radius_m=0.38,
        wheel_width_m=0.22,
        axles_m=(1.6, 5.3),
        pillar=CREAM,
        # The Coaster's four big windows a side and its solid rear corner.
        window_bays=4,
        blind_rear_share=0.07,
        mirrors=False,
        livery=MINIBUS_GREEN,
        cabin=MARKER_CABIN_DIM,
        hub_slots=6,
        bezels=True,
        wipers=True,
        # The Coaster's folding door, behind the front wheel.
        doors_m=((2.15, 2.95),),
        # The sliding lights' rail across each window.
        window_bar=(0.5, 0.03),
        crease_y_m=0.85,
    ),
    # The double-decker, in Citybus yellow over its blue skirt: an Enviro500
    # MMC's flat sides, read off Tiny's model of one — the lower deck's
    # windows in groups between the doors, a blank offside where the stairs
    # climb, one long band upstairs, the blind dark between two raked screens.
    Shape(
        kind="bus",
        length_m=12.0,
        width_m=2.5,
        paint=CITYBUS_YELLOW,
        roof=CITYBUS_YELLOW,
        sill_y_m=0.35,
        belt_y_m=1.3,
        roof_y_m=4.4,
        cabin_front_m=0.2,
        cabin_rear_m=11.9,
        windscreen_rake_deg=6.0,
        backlight_rake_deg=2.0,
        corner_cut_m=0.16,
        roof_inset_m=0.12,
        wheel_radius_m=0.5,
        wheel_width_m=0.3,
        axles_m=(2.6, 8.2, 9.8),
        skirt=CITYBUS_BLUE,
        mirrors=False,
        cabin=MARKER_CABIN,
        wipers=True,
        # The entrance ahead of the front axle and the exit amidships.
        doors_m=((0.55, 1.75), (5.3, 6.5)),
        door_head_m=2.34,
        # Inside the end face: at the default the lenses hung past its corners.
        lamp_inset_m=0.3,
        slab_sided=True,
        crown_m=0.2,
        glint=GLINT,
        # A panel to an upstairs window: 10.7 m over 8 bays.
        joints_m=1.35,
        side_glass=(
            Glass(1.34, 2.3, 1.9, 5.2, 2, sides=(KERB_SIDE,), pillar_m=0.04, surround=DARK),
            Glass(1.34, 2.3, 6.6, 10.6, 3, sides=(KERB_SIDE,), pillar_m=0.04, surround=DARK),
            # The driver's window, then the staircase's blank panel.
            Glass(1.34, 2.3, 0.55, 1.75, 1, sides=(-KERB_SIDE,), surround=DARK),
            Glass(1.34, 2.3, 3.3, 10.6, 5, sides=(-KERB_SIDE,), pillar_m=0.04, surround=DARK),
            Glass(2.85, 3.85, 0.7, 11.4, 8, pillar_m=0.04, surround=DARK),
        ),
        end_panes=(
            EndPane(1.35, 2.3, corners=True),
            EndPane(2.34, 2.81, colour=DARK),
            EndPane(2.85, 3.85, corners=True),
            EndPane(2.85, 3.85, rear=True),
            # The engine's cover under the rear window.
            EndPane(1.15, 2.1, rear=True, inset_m=0.25, colour=DARK),
        ),
    ),
    # A tour coach: single deck, high floor, white.
    Shape(
        kind="coach",
        length_m=12.0,
        width_m=2.5,
        paint=WHITE,
        roof=WHITE,
        sill_y_m=0.4,
        belt_y_m=1.7,
        roof_y_m=3.6,
        cabin_front_m=0.3,
        cabin_rear_m=11.6,
        windscreen_rake_deg=10.0,
        backlight_rake_deg=4.0,
        corner_cut_m=0.18,
        roof_inset_m=0.14,
        wheel_radius_m=0.5,
        wheel_width_m=0.3,
        axles_m=(2.6, 8.6),
        band=NAVY,
        window_bays=7,
        mirrors=False,
        livery=NAVY,
        wipers=True,
        doors_m=((0.6, 1.5),),
    ),
    # The Hiace: a van's box, tall, short-nosed.
    Shape(
        kind="van",
        length_m=4.7,
        width_m=1.8,
        paint=WHITE,
        roof=WHITE,
        sill_y_m=0.25,
        belt_y_m=1.0,
        roof_y_m=1.95,
        cabin_front_m=0.8,
        cabin_rear_m=4.6,
        windscreen_rake_deg=36.0,
        backlight_rake_deg=4.0,
        corner_cut_m=0.12,
        roof_inset_m=0.1,
        wheel_radius_m=0.32,
        wheel_width_m=0.2,
        axles_m=(0.95, 3.55),
        window_bays=3,
        livery=WHITE,
        # The H300's short bonnet under a steep screen, and a panel van's
        # blind rear quarter, off Tiny's model of one.
        nose_drop_m=0.18,
        blind_rear_share=0.36,
        crease_y_m=0.65,
        hub_slots=6,
        bezels=True,
        wipers=True,
    ),
    # The tram, read off Tiny's model of one: flat sides from the skirt to a
    # dark crowned roof, rounded ends with the screens wrapping them, a top
    # light over each upstairs window, five windows between two folding doors (`Q234`)
    # downstairs, one lamp on the dash. Plain green — the model wears no band.
    # Its skirt still runs down to the rails, the trucks hidden under it (the
    # user's call, `Q166`), where the model shows its truck.
    Shape(
        kind="tram",
        length_m=8.89,
        width_m=2.0,
        paint=TRAM_GREEN,
        roof=TRAM_ROOF,
        sill_y_m=0.12,
        belt_y_m=1.3,
        roof_y_m=4.7,
        cabin_front_m=0.25,
        cabin_rear_m=8.64,
        windscreen_rake_deg=1.0,
        backlight_rake_deg=1.0,
        corner_cut_m=0.3,
        roof_inset_m=0.1,
        wheel_radius_m=0.3,
        wheel_width_m=0.12,
        axles_m=(1.75, 7.14),
        bumper_m=0.04,
        grille=None,
        plates=False,
        arches=False,
        head_lamps=1,
        mirrors=False,
        side_lamps=True,
        lens_bevel_m=0.02,
        cabin=MARKER_CABIN,
        # The exit beside the driver, two folding leaves, and the entrance
        # at the tail, four (Commons' photographs of 2 at Sheung Wan and of
        # the ECCO and Marco Bicego cars, `build/reference/vehicles/tram/`).
        doors_m=((0.45, 1.25), (7.2, 8.44)),
        door_glass=False,
        door_leaves=(2, 4),
        door_head_m=2.45,
        slab_sided=True,
        crown_m=0.22,
        glint=GLINT,
        lamp_inset_m=0.42,
        bumper_inset_m=0.3,
        side_glass=(
            Glass(3.0, 4.05, 0.5, 8.39, 8, top_light_m=0.16),
            Glass(1.45, 2.4, 2.0, 6.3, 5, sides=(KERB_SIDE,)),
            Glass(1.45, 2.4, 1.3, 7.6, 7, sides=(-KERB_SIDE,)),
        ),
        end_panes=(
            EndPane(1.45, 2.4, corners=True),
            EndPane(3.0, 4.05, corners=True),
            EndPane(1.45, 2.4, rear=True, corners=True),
            EndPane(3.0, 4.05, rear=True, corners=True),
        ),
    ),
    # The 5.5-tonne box lorry, an Isuzu N: a cab over the front axle, a box
    # body on a dark chassis behind it (`_lorry`). The cab is the glasshouse;
    # the lower body's top behind it is the chassis deck the box stands on.
    Shape(
        kind="lorry",
        length_m=6.0,
        width_m=2.1,
        paint=WHITE,
        roof=WHITE,
        sill_y_m=0.45,
        belt_y_m=1.2,
        roof_y_m=2.3,
        cabin_front_m=0.1,
        cabin_rear_m=1.7,
        windscreen_rake_deg=8.0,
        backlight_rake_deg=1.0,
        corner_cut_m=0.1,
        roof_inset_m=0.08,
        wheel_radius_m=0.38,
        wheel_width_m=0.24,
        axles_m=(1.05, 4.35),
        skirt=DARK,
        window_bays=1,
        mirrors=False,
        livery=WHITE,
        # The cab's doors under its windows: the glass starts a third up.
        panel_share=0.32,
        glass_share=0.5,
        cargo_top_m=3.0,
        box_ribs_m=0.6,
        hub_slots=6,
        bezels=True,
        wipers=True,
    ),
    Shape(
        kind="motorcycle",
        length_m=2.1,
        width_m=0.8,
        paint=RED,
        roof=DARK,
        sill_y_m=0.0,
        belt_y_m=0.0,
        roof_y_m=0.0,
        cabin_front_m=0.0,
        cabin_rear_m=0.0,
        windscreen_rake_deg=0.0,
        backlight_rake_deg=0.0,
        corner_cut_m=0.0,
        roof_inset_m=0.0,
        wheel_radius_m=0.3,
        wheel_width_m=0.12,
        axles_m=(0.3, 1.8),
        single_track=True,
        livery=RED,
    ),
)


# The lofted kinds, every one but the taxis.
SHAPES: tuple[Shape, ...] = tuple(entry for entry in ROSTER if isinstance(entry, Shape))


def build_roster(roster: Sequence[RosterEntry] = ROSTER) -> list[MeshData]:
    """Every kind as one marked mesh, in roster order."""
    meshes: list[MeshData] = []
    for entry in roster:
        if isinstance(entry, Taxi):
            meshes.append(taxi(entry))
        else:
            meshes.append(motorcycle(entry) if entry.single_track else vehicle(entry))
    return meshes


def write_roster(
    out_dir: Path, roster: Sequence[RosterEntry] = ROSTER
) -> tuple[Path, int, list[MeshData]]:
    """The library, one node per kind; returns where it went and its bytes."""
    meshes = build_roster(roster)
    path = out_dir / LIBRARY_FILE
    groups: list[MeshGroup] = [material_parts(inked(mesh)) for mesh in meshes]
    return path, write_glb(path, groups), meshes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="output directory")
    parser.add_argument("--report", action="store_true", help="print the geometry it produced")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    path, written, meshes = write_roster(args.out_dir)
    LOG.info("wrote %s (%d bytes, %d kinds)", path, written, len(meshes))
    if args.report:
        for mesh in meshes:
            low, high = mesh.aabb()
            colours = len({tuple(int(v) for v in row[:3]) for row in mesh.colours})
            LOG.info(
                "  %-10s %5d triangles  %.2f x %.2f x %.2f m  %d colours",
                mesh.name,
                mesh.triangle_count,
                high[0] - low[0],
                high[1] - low[1],
                high[2] - low[2],
                colours,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
