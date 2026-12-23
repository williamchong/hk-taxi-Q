"""What makes each parked kind itself, and a kind as one marked mesh: `vehicle`,
`motorcycle`, the saloon's `_car` and the licence `taxi`
(`tools/make_parked.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
from pipeline.gltf import MeshData
from pipeline.mesh import merge
from primitives import Colour, box_at, hexahedron, loft, polygon_facing, ring

from _lib.parked_body import (
    _axle_zs,
    _blind_rear,
    _doors,
    _end_panes,
    _end_quad,
    _ends,
    _flank_quad,
    _glasshouse,
    _lower,
    _pillars,
    _roof_box,
    _seams,
    _side_fixtures,
    _slab,
    _slab_glass,
    _slab_upper,
    _underframe,
    _wells,
    _wheels,
    _window_bars,
    _wipers,
)
from _lib.parked_shape import FLANK_PROUD_M, STEEL, WHEEL_SEGMENTS, Shape, _glazing
from _lib.vehicle_body import (
    _wheel,
    taxi_parts,
)
from _lib.vehicle_flank import (
    door_hinge,
    taxi_door,
)
from _lib.vehicle_markers import (
    _marked,
    embossed,
)
from _lib.vehicle_model import (
    AMBER,
    BODY_MATERIAL,
    DARK,
    GLASS,
    LAMP,
    MARKER_GLASS,
    MARKER_LIVERY,
    MARKER_PAINT,
    RED,
    SILVER,
    WHEEL,
    Chassis,
    Proportions,
)

# --------------------------------------------------------------------------
# What makes each kind itself (`P3-75`), read off photographs of the real ones
# --------------------------------------------------------------------------


def _minibus(shape: Shape) -> list[MeshData]:
    """The route board standing on the roof's front edge."""
    g = _glazing(shape, shape.belt_y_m, shape.roof_y_m)
    roof_front = g.roof_end_z(rear=False)
    return _roof_box(shape, shape.roof_y_m, roof_front + 0.02, rear=False, half=(0.6, 0.14, 0.18))


def _bus(shape: Shape) -> list[MeshData]:
    """The blind's amber line, on the dark panel between the two screens."""
    b = _slab(shape)
    blind = next((pane for pane in shape.end_panes if not pane.rear and pane.colour == DARK), None)
    if blind is None:
        raise ValueError(f"{shape.kind}: the blind needs a dark front pane among `end_panes`")
    margin = (blind.y1_m - blind.y0_m) * 0.22
    return [
        _end_quad(
            b,
            blind.y0_m + margin,
            blind.y1_m - margin,
            b.half_w - b.cut - blind.inset_m - margin,
            rear=False,
            proud=FLANK_PROUD_M + 0.004,
            colour=AMBER,
            name="blind_line",
        )
    ]


def _tram(shape: Shape) -> list[MeshData]:
    """A route board on the roof at each end, and the trolley pole raised
    from its base amidships to the wire behind."""
    b = _slab(shape)
    ends = (b.roof_end_z(rear=False), b.roof_end_z(rear=True))
    top = shape.roof_y_m
    # Raised, but not far: the mesh's box is the tram's collider.
    pole_len, rise, half = shape.length_m * 0.36, 0.3, 0.025
    return [
        *_roof_box(shape, top, ends[0] + 0.02, rear=False, half=(0.5, 0.12, 0.1)),
        *_roof_box(shape, top, ends[1] - 0.02, rear=True, half=(0.5, 0.12, 0.1)),
        box_at((0.0, top + 0.06, 0.0), (0.16, 0.06, 0.22), DARK, name="pole_base"),
        hexahedron(
            [
                (-half, top + 0.12, 0.0),
                (half, top + 0.12, 0.0),
                (half, top + 0.12 + rise, pole_len),
                (-half, top + 0.12 + rise, pole_len),
            ],
            [
                (-half, top + 0.17, 0.0),
                (half, top + 0.17, 0.0),
                (half, top + 0.17 + rise, pole_len),
                (-half, top + 0.17 + rise, pole_len),
            ],
            DARK,
            name="pole",
        ),
    ]


def _van(shape: Shape) -> list[MeshData]:
    """The sliding door's seam and a roof rack."""
    g = _glazing(shape, shape.belt_y_m, shape.roof_y_m)
    rail_x = shape.body_half_width_m - g.inset - 0.12
    z0 = g.front_z + g.front_run + 0.5
    z1 = g.rear_z - g.rear_run - 0.2
    rack: list[MeshData] = [
        box_at(
            (side * rail_x, shape.roof_y_m + 0.03, (z0 + z1) / 2.0),
            (0.02, 0.03, (z1 - z0) / 2.0),
            SILVER,
            name=f"rail_{'l' if side < 0 else 'r'}",
        )
        for side in (-1.0, 1.0)
    ]
    rack.extend(
        box_at((0.0, shape.roof_y_m + 0.07, z), (rail_x, 0.012, 0.02), SILVER, name=f"bar_{i}")
        for i, z in enumerate(np.linspace(z0 + 0.1, z1 - 0.1, 3))
    )
    door = shape.front_z_m + 1.55
    return [*rack, *_seams(shape, (door, door + 0.95), shape.sill_y_m + 0.04, shape.belt_y_m)]


def _coach(shape: Shape) -> list[MeshData]:
    """The luggage bays' doors between the axles."""
    axles = _axle_zs(shape)
    front, rear = axles[0], axles[-1]
    reach = shape.arch_radius_m + 0.15
    zs = np.linspace(front + reach, rear - reach, 4)
    return _seams(shape, [float(z) for z in zs], shape.sill_y_m + 0.08, shape.waist_y_m)


# How far a box lorry's body stands behind its cab.
CARGO_GAP_M = 0.08


def _lorry(shape: Shape) -> list[MeshData]:
    """The box body behind the cab, on the chassis the lower body draws: its
    two rear doors' seam and hinge posts, and a rail along each lower edge.

    Lofted on the chassis's own chamfered ring: a square box overhung the cut
    corners under it by their whole depth.
    """
    if shape.cargo_top_m is None:
        raise ValueError(f"{shape.kind}: a box body needs `cargo_top_m`")
    hw, cut = shape.body_half_width_m, shape.corner_cut_m
    z0 = shape.front_z_m + shape.cabin_rear_m + CARGO_GAP_M
    z1 = shape.body_rear_z_m
    floor, top = shape.belt_y_m, shape.cargo_top_m
    tail = z1 + FLANK_PROUD_M
    low, high = floor + 0.05, top - 0.05
    # The rear face, inside the chamfers, and a hinge post's width and inset.
    face_hw, post, inset = hw - cut, 0.03, 0.04

    def on_tail(x0: float, x1: float, name: str) -> MeshData:
        return polygon_facing(
            [(x0, low, tail), (x1, low, tail), (x1, high, tail), (x0, high, tail)],
            DARK,
            (0.0, 0.0, 1.0),
            name=name,
        )

    cargo = loft(
        [ring(floor, hw, z0, z1, cut), ring(top, hw, z0, z1, cut)],
        [shape.paint],
        bottom=shape.paint,
        top=shape.paint,
        name="cargo",
    )
    if shape.box_ribs_m is not None:
        cargo = embossed(cargo, joints_m=shape.box_ribs_m)
    return [
        cargo,
        on_tail(-0.012, 0.012, "cargo_door_seam"),
        on_tail(-face_hw + inset, -face_hw + inset + post, "cargo_hinge_l"),
        on_tail(face_hw - inset - post, face_hw - inset, "cargo_hinge_r"),
        *(
            _flank_quad(shape, side, floor, floor + 0.07, z0 + cut, z1 - cut, SILVER, "cargo_rail")
            for side in (-1.0, 1.0)
        ),
    ]


DETAILS: dict[str, Callable[[Shape], list[MeshData]]] = {
    "lorry": _lorry,
    "minibus": _minibus,
    "bus": _bus,
    "tram": _tram,
    "van": _van,
    "coach": _coach,
}


def vehicle(shape: Shape) -> MeshData:
    """One kind as one marked mesh, ready for `material_parts`."""
    panels = (shape.paint, shape.roof, shape.skirt_colour)

    def pressed(part: MeshData, *, crease: bool) -> MeshData:
        if shape.joints_m is not None:
            return embossed(part, joints_m=shape.joints_m, colours=panels)
        if crease and shape.crease_y_m is not None:
            return embossed(part, crease_y_m=shape.crease_y_m, colours=panels)
        return part

    parts: list[MeshData] = [pressed(_lower(shape), crease=True)]
    if shape.arches:
        parts.extend(_wells(shape))
    if shape.slab_sided:
        parts.append(pressed(_slab_upper(shape), crease=False))
        parts.extend(_slab_glass(shape))
        parts.extend(_end_panes(shape))
    else:
        parts.append(
            pressed(
                _glasshouse(
                    shape, shape.belt_y_m, shape.roof_y_m, shape.roof, name="glasshouse", cap=True
                ),
                crease=False,
            )
        )
        parts.extend(_pillars(shape, shape.belt_y_m, shape.roof_y_m, name="glasshouse"))
        parts.extend(_window_bars(shape, shape.belt_y_m, shape.roof_y_m, name="glasshouse"))
        parts.extend(_blind_rear(shape, shape.belt_y_m, shape.roof_y_m, name="glasshouse"))
    if shape.band is not None:
        parts.append(
            box_at(
                (0.0, shape.belt_y_m, 0.0),
                (
                    # In the skin's margin, proud of the flank: drawn inside
                    # the body, as it first was, it never showed.
                    shape.half_width_m - 0.002,
                    0.06,
                    (shape.body_rear_z_m - shape.body_front_z_m) / 2.0 - shape.corner_cut_m,
                ),
                shape.band,
                name="band",
            )
        )
    parts.extend(_ends(shape))
    parts.extend(_side_fixtures(shape))
    parts.extend(_doors(shape))
    if shape.wipers:
        parts.extend(_wipers(shape))
    parts.extend(DETAILS.get(shape.kind, lambda _: [])(shape))
    parts.extend(_wheels(shape) if shape.arches else [_underframe(shape)])
    body = _liveried(merge([_marked(part) for part in parts], name=shape.kind), shape)
    return replace(_cabin_lit(body, shape), material=BODY_MATERIAL)


def _liveried(body: MeshData, shape: Shape) -> MeshData:
    """Restamp the paint in the kind's livery colour as `MARKER_LIVERY`.

    Only paint-marked vertices: a lens wearing the same swatch (the bike's red
    tail lamp) keeps its lamp marker. A livery that marks nothing is refused,
    since the palette would then repaint nothing without a word.
    """
    if shape.livery is None:
        return body
    assert body.colours is not None and body.uvs is not None
    hit = np.all(body.colours[:, :3] == np.array(shape.livery, dtype=np.uint8), axis=1)
    hit &= body.uvs[:, 1] == MARKER_PAINT
    # A wheel rolls in its own slot (`WHEEL`) and wears no livery.
    hit &= body.uvs[:, 0] != WHEEL
    if not hit.any():
        raise ValueError(f"{shape.kind}: livery {shape.livery} is on no painted vertex")
    uvs = body.uvs.copy()
    uvs[hit, 1] = MARKER_LIVERY
    return replace(body, uvs=uvs)


def _cabin_lit(body: MeshData, shape: Shape) -> MeshData:
    """Restamp a lit saloon's glass as its cabin marker, the whole of it."""
    if shape.cabin is None:
        return body
    assert body.uvs is not None
    uvs = body.uvs.copy()
    uvs[uvs[:, 1] == MARKER_GLASS, 1] = shape.cabin
    return replace(body, uvs=uvs)


def motorcycle(shape: Shape) -> MeshData:
    """A delivery bike: two wheels in line under a fairing, a tank, a saddle
    and the top box Hong Kong's couriers ride with — the one kind that is not
    a lofted body."""
    front, rear = shape.front_z_m, shape.rear_z_m
    r = shape.wheel_radius_m
    z_front, z_rear = front + shape.axles_m[0], front + shape.axles_m[1]
    fairing_low = r + 0.28
    fairing_high = r + 0.68
    parts: list[MeshData] = [
        # The frame, from the headstock down to the rear axle.
        box_at((0.0, r + 0.18, 0.0), (0.07, 0.12, shape.length_m * 0.3), DARK, name="frame"),
        box_at((0.0, r + 0.02, 0.05), (0.13, 0.14, 0.22), STEEL, name="engine"),
        # Tank and the side cover under the saddle, in the livery.
        box_at((0.0, r + 0.42, front + 0.75), (0.17, 0.12, 0.28), shape.paint, name="tank"),
        box_at((0.0, r + 0.3, z_rear - 0.5), (0.14, 0.1, 0.24), shape.paint, name="side_cover"),
        # Saddle.
        box_at((0.0, r + 0.44, rear - 0.6), (0.16, 0.05, 0.34), DARK, name="saddle"),
        # The fairing round the headstock, narrowing to the screen.
        hexahedron(
            [
                (-0.18, fairing_low, z_front + 0.08),
                (0.18, fairing_low, z_front + 0.08),
                (0.18, fairing_low, z_front + 0.42),
                (-0.18, fairing_low, z_front + 0.42),
            ],
            [
                (-0.12, fairing_high, z_front + 0.2),
                (0.12, fairing_high, z_front + 0.2),
                (0.12, fairing_high, z_front + 0.4),
                (-0.12, fairing_high, z_front + 0.4),
            ],
            shape.paint,
            name="fairing",
        ),
        box_at((0.0, fairing_high + 0.1, z_front + 0.27), (0.1, 0.1, 0.01), GLASS, name="screen"),
        # Handlebar, across the headstock.
        box_at((0.0, r + 0.62, front + 0.42), (0.4, 0.02, 0.02), SILVER, name="bar"),
        box_at((0.0, r + 0.3, front + 0.4), (0.03, 0.3, 0.03), SILVER, name="fork"),
        box_at((0.0, 2.0 * r + 0.03, z_front), (0.06, 0.02, 0.2), shape.paint, name="fender"),
        # Named with the taxi's lamp prefixes, so `_marked` reads them as lenses.
        box_at((0.0, r + 0.47, z_front + 0.1), (0.06, 0.04, 0.03), LAMP, name="headlamp_c"),
        box_at((0.0, r + 0.42, rear - 0.12), (0.05, 0.03, 0.02), RED, name="taillamp_c"),
        # The top box on its rack behind the saddle, and the plate under it.
        box_at((0.0, r + 0.66, rear - 0.3), (0.19, 0.15, 0.2), DARK, name="top_box"),
        box_at((0.0, r + 0.3, rear - 0.1), (0.1, 0.06, 0.006), AMBER, name="plate_rear"),
        # Exhaust, low on the right.
        box_at((0.14, r - 0.05, rear - 0.55), (0.04, 0.04, 0.3), STEEL, name="exhaust"),
    ]
    parts.extend(_wheels(shape))
    body = _liveried(merge([_marked(part) for part in parts], name=shape.kind), shape)
    return replace(body, material=BODY_MATERIAL)


def _car(kind: str, paint: Colour, roof: Colour) -> Shape:
    """A saloon: three boxes, a boot behind the cabin."""
    return Shape(
        kind=kind,
        length_m=4.5,
        width_m=1.8,
        paint=paint,
        roof=roof,
        sill_y_m=0.22,
        belt_y_m=0.78,
        roof_y_m=1.42,
        cabin_front_m=1.25,
        cabin_rear_m=3.65,
        windscreen_rake_deg=32.0,
        backlight_rake_deg=30.0,
        corner_cut_m=0.16,
        roof_inset_m=0.14,
        wheel_radius_m=0.32,
        wheel_width_m=0.2,
        axles_m=(0.85, 3.55),
        handles=True,
        nose_drop_m=0.1,
        tail_drop_m=0.06,
        crease_y_m=0.52,
        hub_slots=6,
        bezels=True,
        shut_lines=True,
        rub_strip=DARK,
        wipers=True,
    )


@dataclass(frozen=True)
class Taxi:
    """One licence's taxi: the player's die-cast body (`make_vehicle`, `Q190`)
    in the licence's paint, its door shut and its wheels baked in (`P3-85`).

    Not a `Shape`: nothing here is a proportion. The body is the one the
    player drives, so the taxi in the next lane is the same car.
    """

    kind: str
    paint: Colour
    # The cant rail, roof and pillars: silver on the urban taxi, white on the
    # other two licences.
    roof: Colour


# How far a taxi's door mirror stands off the flank. The player's stand
# `Proportions.mirror_reach_m` out on their stalks; a roster vehicle's box is
# its collider, so these are tucked to the door handles' depth.
TAXI_MIRROR_REACH_M = -0.04
# The greenhouse parts whose silver is the roof's paint, not chrome.
_TAXI_ROOF_PARTS = ("glass_", "greenhouse")


def taxi(licence: Taxi) -> MeshData:
    """A licence's taxi as one marked mesh, in the roster's frame."""
    chassis = Chassis()
    shape = replace(Proportions(), mirror_reach_m=TAXI_MIRROR_REACH_M)
    parts = []
    roofed = 0
    for part in taxi_parts(chassis, shape):
        if part.name.startswith(_TAXI_ROOF_PARTS):
            part, hit = _repainted(part, SILVER, licence.roof)
            roofed += hit
        parts.append(_marked(part))
    # The names are `make_vehicle`'s: renamed there, the roof would stay silver
    # on a green taxi without a word.
    if not roofed:
        raise ValueError(f"{licence.kind}: no part in {_TAXI_ROOF_PARTS} wears the roof's silver")
    hinge = np.asarray(door_hinge(chassis, shape), dtype=np.float64)
    parts.append(taxi_door(chassis, shape).translated(hinge))
    half_track = chassis.track_m / 2.0
    for index, axle_z in enumerate(chassis.axle_z_m):
        for side, tag in ((-1.0, "l"), (1.0, "r")):
            wheel = _wheel(
                chassis.wheel_radius_m,
                shape.wheel_width_m,
                WHEEL_SEGMENTS,
                faces=(side,),
                hub_slots=shape.hub_slots,
                name=f"wheel_{index}_{tag}",
            )
            parts.append(_marked(wheel).translated((side * half_track, chassis.hub_y_m, axle_z)))
    body = merge(parts, name=licence.kind)
    assert body.colours is not None and body.uvs is not None
    # The licence's paint on every painted red vertex; a red lens keeps its red.
    painted = np.all(body.colours[:, :3] == np.array(RED, dtype=np.uint8), axis=1)
    painted &= body.uvs[:, 1] == MARKER_PAINT
    colours = body.colours.copy()
    colours[painted, :3] = licence.paint
    low, high = body.aabb()
    centred = replace(body, colours=colours).translated(
        (0.0, -chassis.ground_y_m, -(low[2] + high[2]) / 2.0)
    )
    return replace(centred, material=BODY_MATERIAL)


def _repainted(part: MeshData, old: Colour, new: Colour) -> tuple[MeshData, int]:
    """`part` with every vertex wearing `old` in `new`, and how many did."""
    assert part.colours is not None
    hit = np.all(part.colours[:, :3] == np.array(old, dtype=np.uint8), axis=1)
    colours = part.colours.copy()
    colours[hit, :3] = new
    return replace(part, colours=colours), int(hit.sum())
