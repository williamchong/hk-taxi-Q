"""The taxi's flank and its passenger door, for `make_vehicle.py`.

The flank's faces round the wheel openings, the door lines and handles, the
doorway the body leaves open, and the leaf that fills it.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from pipeline.gltf import MeshData
from pipeline.mesh import merge
from primitives import Colour, box, box_at, polygon_facing

from _lib.vehicle_markers import _marked
from _lib.vehicle_model import (
    BODY_MATERIAL,
    DARK,
    KERB_SIDE,
    RED,
    SILVER,
    Chassis,
    Proportions,
    opening_radius_m,
)


def _flank(
    chassis: Chassis,
    shape: Proportions,
    *,
    side: float,
    ends: tuple[float, float],
    name: str,
    door: tuple[float, float] | None = None,
) -> list[MeshData]:
    """One side of the lower body, with an arch cut out over each wheel.

    `door`, where given, is the (front, rear) z of a doorway cut through the
    stretch between the arches — the passenger door's, which is a part of its
    own (`taxi_door`) and fills the hole when shut. See `_doorway`.

    ⚠️ This replaced a body narrower than its own track with a lip perched on
    top. That arrangement put the tyres and their arches *outside* the flank,
    which reads as separate standing fenders — a pre-war car, not the 1990s
    saloon this is meant to be. A Crown Comfort's flank is flush and the wheel
    sits in a hole in it, so the flank has to be built around the hole.

    Everything above the arc is bodywork; everything below is the opening. The
    rim then turns inward to an inner wall, so an eye at the kerb sees a dark
    wheel well rather than straight through the car.

    The flank is red from the rocker to the belt line and dark below it — see
    `panels` for what that band is and, just as importantly, what it is not.
    `_flank_detail` keeps the running list of what else does *not* go here.
    """
    x_out = side * shape.half_width_m
    x_in = side * (shape.half_width_m - shape.well_depth_m)
    opening_r = opening_radius_m(chassis, shape)
    hub_y = chassis.hub_y_m
    wheels_z = chassis.axle_z_m
    front_z, rear_z = ends

    def arc_y(z: float, wheel_z: float) -> float:
        """Top of the opening at this z — the circle over the wheel."""
        offset = abs(z - wheel_z)
        if offset >= opening_r:
            return shape.sill_y_m
        # Clamped, not just guarded: the circle dips below the sill for the
        # last 2.5 cm of the opening, which no column samples at seven
        # segments but would hang bodywork under the floor from 37 up.
        return max(shape.sill_y_m, hub_y + float(np.sqrt(opening_r**2 - offset**2)))

    def panels(z0: float, z1: float, y0: float, y1: float, *, tag: str) -> list[MeshData]:
        """One stretch of flank, from the arc (or the sill) up to the belt line.

        The two z and the two y are positional and interchangeable by mistake —
        transposing the pairs compiles and builds a silently wrong quad — so
        `tag` is keyword-only to keep the four coordinates adjacent and ordered.

        Two bands, split at `rocker_top_y_m`: dark below, red above. ⚠️ **This
        is the third dark strip tried down this flank and the first two were
        both rejected**, so the form matters more than the fact of it. It is
        *paint*, so it adds nothing to the silhouette — the first attempt was a
        box standing 2-3 cm proud, and it read as a stick. And it is at the
        **sill**, 10% of a 0.58 m flank — the second attempt continued the
        bumper band down from `bumper_top_y_m`, which is 38% of it, and read as
        a stripe painted on a toy. The line it starts at is the one the nose and
        tail already break at, so the two meet at the corner chamfers with no
        jog; what differs is only which side of it is dark.

        ⚠️ **The stretch is cut where the arc crosses the rocker line, and
        clamping to the line instead is wrong in a way that preserves area.**
        Clamped, the dark band's outer corner is dragged up to the line while
        its inner corner stays on the arc, which fills a sliver of the wheel
        opening and leaves an identical sliver of bodywork uncovered — two
        triangles on the same base, so the flank measures the same size and the
        silhouette is quietly a different shape. Cutting at the crossing makes
        the dark band sit exactly between the arc and the line, everywhere.
        """
        rocker = shape.rocker_top_y_m
        # ⚠️ Snapped to the line before the sign test below, because that test
        # has no tolerance and `rocker_top_y_m` is a dial. Land it within a
        # rounding error of an arch sample and the straddle reads as genuine,
        # the cut lands at `across ~ 0`, and the stretch either side is a sliver
        # — measured down to **1.4e-30 m²**, and nothing catches it: `polygon`
        # refuses only an *exactly* zero cross product, so a 1e-30 normal
        # normalises to unit length and passes every winding and degeneracy
        # check the suite has.
        y0 = rocker if abs(y0 - rocker) < 1e-9 else y0
        y1 = rocker if abs(y1 - rocker) < 1e-9 else y1

        def band(
            za: float, zb: float, ya: float, yb: float, *, top: float, colour: Colour, suffix: str
        ) -> MeshData | None:
            """One quad of flank, floor `ya`->`yb` to a flat ceiling at `top`.

            Keyword-only past the coordinates for the reason `panels` is: four
            interchangeable floats in a row transpose silently into a valid,
            wrong quad, and a bare fifth one immediately after them is the same
            hazard again.
            """
            ring = [
                (x_out, ya, za),
                (x_out, top, za),
                (x_out, top, zb),
                (x_out, yb, zb),
            ]
            # Where the arc meets the band's own ceiling an edge collapses, and a
            # quad with two coincident corners has no normal — `polygon` says so
            # rather than emitting one, so the duplicates go before it sees them.
            # Below three corners there is no face left to draw at all.
            ring = [corner for i, corner in enumerate(ring) if corner != ring[i - 1]]
            if len(ring) < 3:
                return None
            return polygon_facing(ring, colour, (side, 0.0, 0.0), name=f"{name}_{tag}{suffix}")

        stretches = [(z0, z1, y0, y1)]
        if (y0 - rocker) * (y1 - rocker) < 0.0:
            across = (rocker - y0) / (y1 - y0)
            stretches = [
                (z0, z0 + across * (z1 - z0), y0, rocker),
                (z0 + across * (z1 - z0), z1, rocker, y1),
            ]

        faces: list[MeshData] = []
        for i, (za, zb, ya, yb) in enumerate(stretches):
            suffix = f"_{i}" if len(stretches) > 1 else ""
            # Each stretch now lies wholly on one side of the line, so the dark
            # band is present or absent rather than clipped.
            wanted = [(max(ya, rocker), max(yb, rocker), shape.belt_y_m, RED, suffix)]
            if min(ya, yb) < rocker:
                wanted.insert(0, (ya, yb, rocker, DARK, f"_rocker{suffix}"))
            for floor_a, floor_b, ceiling, colour, label in wanted:
                face = band(za, zb, floor_a, floor_b, top=ceiling, colour=colour, suffix=label)
                if face is not None:
                    faces.append(face)
        return faces

    parts: list[MeshData] = []
    # Solid stretches: nose to front arch, between the arches, rear arch to tail.
    spans: tuple[tuple[float, float], ...] = (
        (front_z, wheels_z[0] - opening_r),
        (wheels_z[0] + opening_r, wheels_z[1] - opening_r),
        (wheels_z[1] + opening_r, rear_z),
    )
    # ⚠️ Refused rather than clamped: a nose or tail too short for its wheel
    # opening puts the opening's edge inside the corner chamfer, and the first
    # stretch runs backwards — a sliver of panel standing down through the
    # opening to the sill. Clamping it away leaves the arch's first column
    # standing proud of the chamfer as a fin instead.
    for end, (z0, z1) in (("nose", spans[0]), ("tail", spans[-1])):
        if z1 < z0 - 1e-9:
            raise ValueError(
                f"the {end} is {abs(z1 - z0) * 1000:.1f} mm too short for its wheel "
                "opening and corner chamfer"
            )
    if door is not None:
        # Split round the doorway rather than drawn under it: a panel left
        # behind the leaf would be coplanar with the shut door and fight it,
        # and would stand in the opening once the door swings.
        between = spans[1]
        if not between[0] < door[0] < door[1] <= between[1]:
            raise ValueError(
                f"the door {door[0]:+.3f}..{door[1]:+.3f} does not fit between the wheel "
                f"openings at {between[0]:+.3f}..{between[1]:+.3f}"
            )
        spans = (spans[0], (between[0], door[0]), (door[1], between[1]), spans[2])
    # A stretch of no length is not drawn — the nose's, where the opening
    # starts exactly at the chamfer, is one by design (`body_offset_z_m`).
    spans = tuple((z0, z1) for z0, z1 in spans if z1 - z0 > 1e-9)
    for i, (z0, z1) in enumerate(spans):
        parts.extend(panels(z0, z1, shape.sill_y_m, shape.sill_y_m, tag=f"span_{i}"))

    for w, wheel_z in enumerate(wheels_z):
        columns = np.linspace(wheel_z - opening_r, wheel_z + opening_r, shape.arch_segments + 1)
        for c in range(shape.arch_segments):
            z0, z1 = float(columns[c]), float(columns[c + 1])
            y0, y1 = arc_y(z0, wheel_z), arc_y(z1, wheel_z)
            # Bodywork above the arc.
            parts.extend(panels(z0, z1, y0, y1, tag=f"arch_{w}_{c}"))
            # The rim, turning inward into the well.
            parts.append(
                polygon_facing(
                    [(x_out, y0, z0), (x_out, y1, z1), (x_in, y1, z1), (x_in, y0, z0)],
                    DARK,
                    (0.0, float(np.sin((c + 0.5) / shape.arch_segments * np.pi)), 0.0),
                    name=f"{name}_rim_{w}_{c}",
                )
            )
        # Inner wall, so the well has a back to it.
        parts.append(
            polygon_facing(
                [
                    (x_in, shape.sill_y_m, wheel_z - opening_r),
                    (x_in, hub_y + opening_r, wheel_z - opening_r),
                    (x_in, hub_y + opening_r, wheel_z + opening_r),
                    (x_in, shape.sill_y_m, wheel_z + opening_r),
                ],
                DARK,
                (side, 0.0, 0.0),
                name=f"{name}_well_{w}",
            )
        )
    return parts


def _rear_door_z_m(chassis: Chassis, shape: Proportions) -> float:
    """Trailing edge of the rear door — the cabin's back, or the arch before it.

    ⚠️ **Refused rather than clamped when it lands ahead of the front door.** A
    wide enough opening, or a cabin pushed far enough back, drags the arch ahead
    of `cabin_mid_z_m` and puts the "rear" handle on the *front* door — measured
    at `well_clearance_m = 0.65`, the two boxes overlap by 135 mm and z-fight.
    Reachable rather than theoretical: `cabin_rear_z_m` moved 1.00 -> 1.25 to buy
    the backlight its rake, and rake is paid for out of cabin length, so it will
    move again. Clamping was tried and is worse — pushing the edge back far
    enough to separate the boxes carries the rear handle *onto the arch*, which
    trades a defect for a different one and reports neither. This is the same
    answer `greenhouse_profile` gives: a `Proportions` that cannot be built
    refuses, rather than building something quietly wrong.

    A function rather than a line inside `_flank_detail` because the test that
    checks handle placement was re-deriving this expression verbatim, which made
    it assert the formula against itself.
    """
    behind_the_arch = chassis.axle_z_m[1] - opening_radius_m(chassis, shape)
    rear_door_z = min(shape.cabin_rear_z_m, behind_the_arch)
    if rear_door_z - shape.cabin_mid_z_m <= 2.0 * shape.handle_half_length_m:
        raise ValueError(
            f"the rear door ends at {rear_door_z:+.3f}, which leaves no room for a handle "
            f"behind the front door's at {shape.cabin_mid_z_m:+.3f} — the wheel opening "
            f"({opening_radius_m(chassis, shape):.3f} m) has reached the middle of the cabin"
        )
    return rear_door_z


def _flank_detail(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Door handles, and the running list of what the flank does *not* carry.

    They are proud of the surface rather than cut into it. Flat shading reads a
    raised edge and a recessed one identically, and a raised handle costs one box
    where a recess costs a re-tiled flank.

    ⚠️ Placed from the doors' **trailing edges**, which is why this needs the
    chassis. It used to be `cabin_mid_z_m` +/- a flat 0.42, and that survived
    only as long as the cabin did not change length: lengthening it to reach the
    rear axle carried the rear handle 130 mm out over the wheel opening, where a
    handle floating above a tyre is not a handle. The front door's trailing edge
    is the cabin's middle; the rear door's is its back — or the arch, whichever
    comes first, because the arch is where a real rear door stops.
    """
    parts: list[MeshData] = []
    rear_door_z = _rear_door_z_m(chassis, shape)

    for tag, side in (("l", -1.0), ("r", 1.0)):
        # ⚠️ No modelled A/B/C pillars. They were straight boxes against a
        # greenhouse that tapers inward as it rises, so each one stood 0.14 m
        # proud of the glass at the roofline and read as a black stick growing
        # out of the roof. A box cannot sit flush on a tapering face at more
        # than one height, so this is structural rather than a number to tune:
        # the silver-over-glass reading comes from `loft`'s cant rail instead,
        # and painting the pillars is not something this model does at all.
        #
        # ⚠️ No rub strip. It was a dark bar running most of the flank's length
        # and standing 2-3 cm proud of it, put there because a review called the
        # flank flat — and at any distance the car is actually played at it read
        # as a black stripe painted down the side of a toy, not as trim.
        #
        # ⚠️ The sill skirt came back, on the user's call, and it is **not** that
        # bar. It is paint at the sill rather than a box at the belt, and it is
        # `panels`' business, not this function's — see the ⚠️ there for the two
        # forms that failed and why this one is neither. It is still on trial:
        # 60 mm at review distance is inside the band this file keeps calling
        # sub-pixel, and the argument for it — that a long high-contrast line
        # survives where an isolated small shape does not — is an argument and
        # not a measurement. `rocker_top_y_m = sill_y_m` switches it off.
        #
        # ⚠️ No modelled door shut lines. They were 1 cm wide, 52 cm tall and
        # stood 1 cm PROUD of the flank — so instead of the recessed shadow a
        # real door gap is, they were four raised black ribs on a red body, and
        # the review read them as sticks. Flat shading cannot express a groove:
        # a recess and a rib light identically, and only the silhouette differs.
        # A panel line is a texture, and that is where this one goes.
        for door, trailing_z in (("front", shape.cabin_mid_z_m), ("rear", rear_door_z)):
            # The passenger door carries its own handle, so it swings with it.
            if door == "rear" and side == KERB_SIDE:
                continue
            parts.append(
                _handle(shape, side=side, trailing_z=trailing_z, name=f"handle_{door}_{tag}")
            )

    # ⚠️ No grille slats. Three silver blocks sat in the middle of the dark
    # grille, and at the size the nose is ever drawn they read as three white
    # squares floating on the front of the car rather than as chrome. The grille
    # is one flat dark rectangle now, which is what every other flat-shaded
    # surface in the city is.
    return parts


def _handle(shape: Proportions, *, side: float, trailing_z: float, name: str) -> MeshData:
    """A door handle, `handle_inset_m` ahead of the door's trailing edge."""
    return box_at(
        (side * (shape.half_width_m + 0.02), 0.30, trailing_z - shape.handle_inset_m),
        (0.02, 0.025, shape.handle_half_length_m),
        SILVER,
        name=name,
    )


def door_span_m(chassis: Chassis, shape: Proportions) -> tuple[float, float]:
    """(front z, rear z) of the passenger door: the rear door, hinged at the front.

    The same two edges `_flank_detail` places the handles from — the cabin's
    middle, and `_rear_door_z_m` — so the door that opens is the door the
    handle was always on.
    """
    return shape.cabin_mid_z_m, _rear_door_z_m(chassis, shape)


def _doorway(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The recess behind the passenger door: what the open door shows.

    Five dark faces, open to the kerb — a back wall, a sill, a head and the two
    jambs. Without them the hole `_flank` cuts would look straight through the
    shell, because every face of it is culled from inside.

    ⚠️ **As deep as the bevel, and no deeper.** The back wall stands at the
    greenhouse's own half-width, `cabin_half_width_m`, because the greenhouse's
    down-facing bottom cap spans exactly that far out at the belt line: a head
    reaching further in would lie in the same plane, facing the same way, and
    z-fight it in the one place an open door invites the eye. The leaf is
    `door_thickness_m` deep and must fit inside, which `taxi_door` refuses
    rather than clamps.
    """
    side = KERB_SIDE
    z0, z1 = door_span_m(chassis, shape)
    x_out = side * shape.half_width_m
    x_back = side * shape.cabin_half_width_m
    y0, y1 = shape.sill_y_m, shape.belt_y_m
    return [
        polygon_facing(
            [(x_back, y0, z0), (x_back, y1, z0), (x_back, y1, z1), (x_back, y0, z1)],
            DARK,
            (side, 0.0, 0.0),
            name="doorway_back",
        ),
        polygon_facing(
            [(x_out, y0, z0), (x_back, y0, z0), (x_back, y0, z1), (x_out, y0, z1)],
            DARK,
            (0.0, 1.0, 0.0),
            name="doorway_sill",
        ),
        polygon_facing(
            [(x_out, y1, z0), (x_back, y1, z0), (x_back, y1, z1), (x_out, y1, z1)],
            DARK,
            (0.0, -1.0, 0.0),
            name="doorway_head",
        ),
        polygon_facing(
            [(x_out, y0, z0), (x_back, y0, z0), (x_back, y1, z0), (x_out, y1, z0)],
            DARK,
            (0.0, 0.0, 1.0),
            name="doorway_front",
        ),
        polygon_facing(
            [(x_out, y0, z1), (x_back, y0, z1), (x_back, y1, z1), (x_out, y1, z1)],
            DARK,
            (0.0, 0.0, -1.0),
            name="doorway_rear",
        ),
    ]


def door_hinge(chassis: Chassis, shape: Proportions) -> tuple[float, float, float]:
    """Where `taxi.tscn` hangs the door: the doorway's front edge, on the flank.

    ⚠️ **Mirrored by hand in the scene**, like every hardpoint in `Chassis`, and
    `test_make_vehicle.py` binds the two — nothing carries a coordinate across
    the Python/Godot seam, so a moved door would otherwise swing about a hinge
    standing in mid-air.
    """
    return (KERB_SIDE * shape.half_width_m, 0.0, door_span_m(chassis, shape)[0])


def taxi_door(chassis: Chassis, shape: Proportions) -> MeshData:
    """The passenger door leaf, in its hinge's frame (`P3-48`).

    Built where it sits on the car and then moved so `door_hinge` is the
    origin: the scene places the node at the hinge, and a rotation about the
    node's own `y` is then the swing. Shut, its outer face is the flank's plane
    and fills the hole `_flank` cut, painted as the flank is — dark below
    `rocker_top_y_m`, red above — and it carries the rear handle.

    Only the lower door, sill to belt line. The window above stays the
    greenhouse's, because the glass is one lofted band round the whole cabin
    and cutting a pane out of it would re-tile every ring above the belt. On a
    toy, a door that swings below a window that stays reads as a door.
    """
    side = KERB_SIDE
    z0, z1 = door_span_m(chassis, shape)
    # Within a micrometre: the depth is a difference of two floats, and a leaf
    # exactly as deep as the doorway must still be refused.
    if shape.door_thickness_m >= shape.half_width_m - shape.cabin_half_width_m - 1e-6:
        raise ValueError(
            f"door_thickness_m={shape.door_thickness_m} does not fit the doorway's "
            f"{shape.half_width_m - shape.cabin_half_width_m:.3f} m depth"
        )
    x_out = side * shape.half_width_m
    x_in = side * (shape.half_width_m - shape.door_thickness_m)
    y0, y1 = shape.sill_y_m, shape.belt_y_m
    rocker = shape.rocker_top_y_m
    parts: list[MeshData] = []
    # The outer skin, in the flank's two bands. `rocker_top_y_m = sill_y_m`
    # switches the dark band off on the flank, and so here.
    if rocker > y0:
        parts.append(
            polygon_facing(
                [(x_out, y0, z0), (x_out, rocker, z0), (x_out, rocker, z1), (x_out, y0, z1)],
                DARK,
                (side, 0.0, 0.0),
                name="door_rocker",
            )
        )
    parts.append(
        polygon_facing(
            [
                (x_out, max(y0, rocker), z0),
                (x_out, y1, z0),
                (x_out, y1, z1),
                (x_out, max(y0, rocker), z1),
            ],
            RED,
            (side, 0.0, 0.0),
            name="door_skin",
        )
    )
    # The door card, and the four edges. Dark, as the doorway is, except the
    # top: shut, it lies in the plane of the lower body's red top cap and faces
    # the same way, and two coplanar faces with one colour, one normal and one
    # material shade to the same pixel whichever wins the depth test.
    parts.append(
        polygon_facing(
            [(x_in, y0, z0), (x_in, y1, z0), (x_in, y1, z1), (x_in, y0, z1)],
            DARK,
            (-side, 0.0, 0.0),
            name="door_card",
        )
    )
    parts.append(
        polygon_facing(
            [(x_out, y1, z0), (x_in, y1, z0), (x_in, y1, z1), (x_out, y1, z1)],
            RED,
            (0.0, 1.0, 0.0),
            name="door_top",
        )
    )
    parts.append(
        polygon_facing(
            [(x_out, y0, z0), (x_in, y0, z0), (x_in, y0, z1), (x_out, y0, z1)],
            DARK,
            (0.0, -1.0, 0.0),
            name="door_bottom",
        )
    )
    for z, facing, edge in ((z0, -1.0, "front"), (z1, 1.0, "rear")):
        parts.append(
            polygon_facing(
                [(x_out, y0, z), (x_in, y0, z), (x_in, y1, z), (x_out, y1, z)],
                DARK,
                (0.0, 0.0, facing),
                name=f"door_{edge}",
            )
        )
    tag = "l" if side < 0.0 else "r"
    parts.append(_handle(shape, side=side, trailing_z=z1, name=f"handle_rear_{tag}"))
    # The rub strip's run across this door, so it swings with the leaf.
    strip_bottom, strip_top = shape.rub_strip_y_m
    xa, xb = sorted((x_out - side * 0.005, x_out + side * shape.rub_strip_proud_m))
    parts.append(
        box(
            (xa, strip_bottom, z0 + 0.004),
            (xb, strip_top, z1 - 0.004),
            DARK,
            name="door_rub",
        )
    )

    door = merge([_marked(part) for part in parts], name="taxi_door")
    hinge = np.asarray(door_hinge(chassis, shape), dtype=np.float64)
    return replace(door.translated(-hinge), material=BODY_MATERIAL)
