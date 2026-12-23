"""The lofted body of a parked vehicle, part by part: the lower body and its
arches, the glasshouse, the ends, the fixtures and the wheels
(`tools/make_parked.py`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import pairwise

import numpy as np
from pipeline.gltf import MeshData
from pipeline.mesh import merge
from primitives import (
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

from _lib.parked_shape import (
    ARCH_SEGMENTS,
    BEZEL_M,
    BEZEL_PROUD_M,
    CORNER_WRAP,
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
    SIDE_LAMP_HALF_M,
    SIDE_LAMP_INBOARD_M,
    SURROUND_M,
    TOP_LIGHT_BAR_M,
    WELL_SPARE_M,
    WHEEL_SEGMENTS,
    Shape,
    _Glazing,
    _glazing,
)
from _lib.vehicle_body import (
    _wheel,
)
from _lib.vehicle_model import (
    AMBER,
    DARK,
    GLASS,
    GLINT_FOOT,
    GLINT_LEAN,
    KERB_SIDE,
    LAMP,
    RED,
    SILVER,
    _rake_run_m,
)

# --------------------------------------------------------------------------
# The body
# --------------------------------------------------------------------------


def _lower(shape: Shape) -> MeshData:
    """Sill to belt: a skirt with the wheel arches cut through its flanks, and
    the body over it, capped — the cap is the bonnet and the boot lid.

    ⚠️ The cap is what the earlier body left out (`top=None`): the glasshouse
    covers only the cabin, so a car showed the road through its bonnet.
    """
    hw = shape.body_half_width_m
    rings = [
        ring(y, hw, shape.body_front_z_m, shape.body_rear_z_m, shape.corner_cut_m)
        for y in (shape.sill_y_m, shape.waist_y_m, shape.belt_y_m)
    ]
    falling = bool(shape.nose_drop_m or shape.tail_drop_m)
    if falling:
        if not shape.arches:
            raise ValueError(f"{shape.kind}: a falling deck needs the flanks its arches draw")
        rings[1] = tuple((x, waist_y_at(shape, z), z) for x, _, z in rings[1])
    skirt = loft(
        rings[:2],
        [shape.skirt_colour],
        bottom=DARK,
        top=None,
        skip_edges=flank_edges(len(rings[0])) if shape.arches else (),
        name="skirt",
    )
    if falling:
        body = _falling_deck(shape, rings[1], rings[2])
    else:
        # A flat-sided body's wall stands on this ring: its cap would be sealed in.
        cap = None if shape.slab_sided else shape.paint
        body = loft(rings[1:], [shape.paint], bottom=None, top=cap, name="lower")
    flanks = [_flank(shape, rings[0], side) for side in (-1.0, 1.0)] if shape.arches else []
    return merge([skirt, body, *flanks], name="lower")


def deck_y_at(shape: Shape, z: float) -> float:
    """The lower body's top at `z`: the belt under the cabin, falling
    `nose_drop_m` to the nose and `tail_drop_m` to the tail."""
    scuttle = shape.front_z_m + shape.cabin_front_m
    deck = shape.front_z_m + shape.cabin_rear_m
    front, rear = shape.body_front_z_m, shape.body_rear_z_m
    y = shape.belt_y_m
    if z < scuttle:
        y -= shape.nose_drop_m * (scuttle - z) / (scuttle - front)
    elif z > deck:
        y -= shape.tail_drop_m * (z - deck) / (rear - deck)
    return y


def waist_y_at(shape: Shape, z: float) -> float:
    """The skirt's top at `z`: the waist, falling with the deck over it so the
    band between them keeps its height to the nose and the tail."""
    if not (shape.nose_drop_m or shape.tail_drop_m):
        return shape.waist_y_m
    return deck_y_at(shape, z) - (shape.belt_y_m - shape.waist_y_m)


def _deck_stations(shape: Shape) -> list[float]:
    """Where a falling deck creases: the scuttle, and the backlight's foot."""
    stations: list[float] = []
    if shape.nose_drop_m:
        stations.append(shape.front_z_m + shape.cabin_front_m)
    if shape.tail_drop_m:
        stations.append(shape.front_z_m + shape.cabin_rear_m)
    return stations


def _falling_deck(
    shape: Shape, waist: Sequence[Sequence[float]], belt: Sequence[Sequence[float]]
) -> MeshData:
    """Waist to belt with the bonnet and the boot falling away from the cabin.

    Both rings gain a station each side at the scuttle and at the backlight's
    foot, so the fall creases there, and the waist falls with the deck
    (`waist_y_at`) so the nose keeps a band of body over its skirt; the cap
    is then one strip a station, each a plane because the height depends on
    `z` alone.
    """
    if len(belt) != 8:
        raise ValueError(f"{shape.kind}: a falling deck needs chamfered corners")
    flank_front, flank_rear = belt[2][2], belt[3][2]
    stations = _deck_stations(shape)
    if not all(flank_front < z < flank_rear for z in stations):
        raise ValueError(f"{shape.kind}: the cabin's end leaves the flank; no deck can fall")

    def stationed(
        ring_: Sequence[Sequence[float]], y_at: Callable[[Shape, float], float]
    ) -> list[Point]:
        hw = ring_[2][0]
        points: list[Point] = [
            *ring_[:3],
            *((hw, 0.0, z) for z in stations),
            *ring_[3:7],
            *((-hw, 0.0, z) for z in reversed(stations)),
            ring_[7],
        ]
        return [(x, y_at(shape, z), z) for x, _, z in points]

    low, high = stationed(waist, waist_y_at), stationed(belt, deck_y_at)
    sides = loft([low, high], [shape.paint], bottom=None, top=None, name="lower")
    # The cap, a strip between each pair of sections nose to tail: the right
    # flank runs up the ring's indices from 1, the left down them from 0.
    count = len(high)
    right = list(range(1, count // 2 + 1))
    left = [0, *range(count - 1, count // 2, -1)]
    caps = [
        polygon_facing(
            [high[left[i]], high[right[i]], high[right[i + 1]], high[left[i + 1]]],
            shape.paint,
            (0.0, 1.0, 0.0),
            name=f"lower_cap_{i}",
        )
        for i in range(len(right) - 1)
    ]
    return merge([sides, *caps], name="lower")


def _arch(shape: Shape, axle_z: float) -> list[tuple[float, float]]:
    """The arch over one wheel as (z, y) knots, sill to sill over the crown."""
    hub = shape.wheel_radius_m
    radius = shape.arch_radius_m
    start = math.asin(max(-1.0, min(1.0, (shape.sill_y_m - hub) / radius)))
    knots = [
        (axle_z - radius * math.cos(a), hub + radius * math.sin(a))
        for a in np.linspace(start, math.pi - start, ARCH_SEGMENTS + 1)
    ]
    # Exactly on the sill, so the run beside it meets it without a sliver.
    knots[0] = (knots[0][0], shape.sill_y_m)
    knots[-1] = (knots[-1][0], shape.sill_y_m)
    return knots


def _axle_zs(shape: Shape) -> list[float]:
    return sorted(shape.front_z_m + axle for axle in shape.axles_m)


def _flank(shape: Shape, sill_ring: Sequence[Sequence[float]], side: float) -> MeshData:
    """One flank of the skirt, a column per knot so the arches are open.

    Spans the ring's own flank edge, so it meets the chamfers the loft drew.
    """
    # Either flank edge: the ring is symmetric, so both span the same z.
    edge = flank_edges(len(sill_ring))[0]
    z_ends = sorted((sill_ring[edge][2], sill_ring[(edge + 1) % len(sill_ring)][2]))
    x = side * shape.body_half_width_m
    sill = shape.sill_y_m
    bottom: list[tuple[float, float]] = [(z_ends[0], sill)]
    for axle_z in _axle_zs(shape):
        arch = _arch(shape, axle_z)
        if arch[0][0] <= bottom[-1][0] or arch[-1][0] >= z_ends[1]:
            raise ValueError(f"{shape.kind}: the arch at z {axle_z:+.2f} leaves its flank")
        if any(y >= waist_y_at(shape, z) for z, y in arch):
            raise ValueError(f"{shape.kind}: the arch at z {axle_z:+.2f} rises past the waist")
        bottom.extend(arch)
    bottom.append((z_ends[1], sill))
    # A falling deck's creases, so no column's top cuts one.
    for station in _deck_stations(shape):
        for i, ((z0, y0), (z1, y1)) in enumerate(pairwise(bottom)):
            if z0 < station < z1:
                bottom.insert(i + 1, (station, y0 + (y1 - y0) * (station - z0) / (z1 - z0)))
                break
    tag = "l" if side < 0 else "r"
    return merge(
        [
            polygon_facing(
                [
                    (x, y0, z0),
                    (x, y1, z1),
                    (x, waist_y_at(shape, z1), z1),
                    (x, waist_y_at(shape, z0), z0),
                ],
                shape.skirt_colour,
                (side, 0.0, 0.0),
                name=f"flank_{tag}_{i}",
            )
            for i, ((z0, y0), (z1, y1)) in enumerate(pairwise(bottom))
        ],
        name=f"flank_{tag}",
    )


def _wells(shape: Shape) -> list[MeshData]:
    """What the arches open onto: a dark liner round the tyre and a wall
    inboard of it, so an arch shows a wheel in a well and not the body's
    inside, which back-face culling would show as a hole through the car."""
    hub = shape.wheel_radius_m
    hw = shape.body_half_width_m
    depth = shape.wheel_width_m + WELL_SPARE_M
    parts: list[MeshData] = []
    for side in (-1.0, 1.0):
        x_out, x_in = side * hw, side * (hw - depth)
        for index, axle_z in enumerate(_axle_zs(shape)):
            arch = _arch(shape, axle_z)
            name = f"well_{index}_{'l' if side < 0 else 'r'}"
            for i, ((z0, y0), (z1, y1)) in enumerate(pairwise(arch)):
                mid_y, mid_z = (y0 + y1) / 2.0, (z0 + z1) / 2.0
                parts.append(
                    polygon_facing(
                        [(x_out, y0, z0), (x_out, y1, z1), (x_in, y1, z1), (x_in, y0, z0)],
                        DARK,
                        (0.0, hub - mid_y, axle_z - mid_z),
                        name=f"{name}_liner_{i}",
                    )
                )
            parts.append(
                polygon_facing(
                    [(x_in, y, z) for z, y in arch], DARK, (side, 0.0, 0.0), name=f"{name}_wall"
                )
            )
    return parts


def _glasshouse(
    shape: Shape,
    belt_y: float,
    top_y: float,
    roof: Colour,
    *,
    name: str,
    cap: bool,
    floor: Colour | None = None,
) -> MeshData:
    """Belt to roof: a glass band under a painted cant rail, raked at both ends.

    `floor` closes the underside — the upper deck's, which overhangs the
    lower deck's drawn-in top by `roof_inset_m`.
    """
    g = _glazing(shape, belt_y, top_y)
    panel = (
        []
        if shape.panel_share <= 0.0
        else [ring(belt_y, g.belt_half_w, g.front_z, g.rear_z, g.cut)]
    )
    rings = [
        *panel,
        ring(g.panel_y, g.belt_half_w, g.front_z, g.rear_z, g.cut),
        ring(
            g.glass_y,
            g.glass_half_w,
            g.front_z + g.front_run,
            g.rear_z - g.rear_run,
            g.cut,
        ),
        ring(
            top_y,
            g.belt_half_w - g.inset,
            g.roof_end_z(rear=False),
            g.roof_end_z(rear=True),
            g.cut,
        ),
    ]
    bands = [shape.paint] * len(panel) + [GLASS, roof]
    return loft(rings, bands, bottom=floor, top=roof if cap else None, name=name)


@dataclass(frozen=True)
class _Slab:
    """A flat-sided body's wall and roof as `_slab_upper` lofts them."""

    belt_y: float
    shoulder_y: float
    roof_y: float
    half_w: float
    front_z: float
    rear_z: float
    front_run: float
    rear_run: float
    cut: float
    inset: float

    def end_z(self, y: float, *, rear: bool) -> float:
        """The end face's z at height `y`: upright to the belt, raked above."""
        t = min(1.0, max(0.0, (y - self.belt_y) / (self.shoulder_y - self.belt_y)))
        return self.rear_z - self.rear_run * t if rear else self.front_z + self.front_run * t

    def roof_end_z(self, *, rear: bool) -> float:
        """Where the roof's flat ends."""
        z = self.end_z(self.shoulder_y, rear=rear)
        return z - self.inset if rear else z + self.inset

    def flank_z(self, y: float) -> tuple[float, float]:
        """The flat flank's ends at height `y`, inside the corner cuts."""
        return self.end_z(y, rear=False) + self.cut, self.end_z(y, rear=True) - self.cut


def _slab(shape: Shape) -> _Slab:
    shoulder = shape.roof_y_m - shape.crown_m
    rise = shoulder - shape.belt_y_m
    return _Slab(
        belt_y=shape.belt_y_m,
        shoulder_y=shoulder,
        roof_y=shape.roof_y_m,
        half_w=shape.body_half_width_m,
        front_z=shape.body_front_z_m,
        rear_z=shape.body_rear_z_m,
        front_run=_rake_run_m(shape.windscreen_rake_deg, rise),
        rear_run=_rake_run_m(shape.backlight_rake_deg, rise),
        cut=shape.corner_cut_m,
        inset=shape.roof_inset_m,
    )


def _slab_upper(shape: Shape) -> MeshData:
    """Belt to roof as one wall: flat flanks, raked ends, and a crown that
    turns in to the roof — the roof's colour from the shoulder up."""
    b = _slab(shape)
    front, rear = b.end_z(b.shoulder_y, rear=False), b.end_z(b.shoulder_y, rear=True)
    rings = [
        ring(b.belt_y, b.half_w, b.front_z, b.rear_z, b.cut),
        ring(b.shoulder_y, b.half_w, front, rear, b.cut),
        ring(b.roof_y, b.half_w - b.inset, front + b.inset, rear - b.inset, b.cut),
    ]
    return loft(rings, [shape.paint, shape.roof], bottom=None, top=shape.roof, name="wall")


def _slab_glass(shape: Shape) -> list[MeshData]:
    """Every run of side windows, a pane a bay, proud of the flat flank."""
    b = _slab(shape)
    parts: list[MeshData] = []
    for index, run in enumerate(shape.side_glass):
        z0, z1 = shape.front_z_m + run.start_m, shape.front_z_m + run.end_m
        flank0, flank1 = b.flank_z(run.y1_m)
        if not (b.belt_y <= run.y0_m < run.y1_m < b.shoulder_y):
            raise ValueError(f"{shape.kind}: glass run {index} leaves the wall")
        if z0 < flank0 or z1 > flank1:
            raise ValueError(f"{shape.kind}: glass run {index} runs off the flank")
        bay = (z1 - z0 - run.pillar_m * (run.bays - 1)) / run.bays
        head = run.y1_m - run.top_light_m - TOP_LIGHT_BAR_M if run.top_light_m else run.y1_m
        # Over its surround where it has one, still inside the skin.
        proud = FLANK_PROUD_M * 2.0 if run.surround is not None else FLANK_PROUD_M
        for side in run.sides:
            if run.surround is not None:
                parts.append(
                    _flank_quad(
                        shape,
                        side,
                        run.y0_m - SURROUND_M,
                        run.y1_m + SURROUND_M,
                        z0 - SURROUND_M,
                        z1 + SURROUND_M,
                        run.surround,
                        f"surround_{index}",
                    )
                )
            for k in range(run.bays):
                za = z0 + k * (bay + run.pillar_m)
                name = f"glass_{index}_{k}"
                parts.append(
                    _flank_quad(shape, side, run.y0_m, head, za, za + bay, GLASS, name, proud=proud)
                )
                if shape.glint is not None:
                    lean = min(bay * GLINT_LEAN, (head - run.y0_m) * 0.5)
                    x = side * (shape.body_half_width_m + GLINT_PROUD_M)
                    foot0, foot1 = (za + bay * share for share in GLINT_FOOT)
                    parts.append(
                        polygon_facing(
                            [
                                (x, run.y0_m, foot0),
                                (x, run.y0_m, foot1),
                                (x, head, foot1 - lean),
                                (x, head, foot0 - lean),
                            ],
                            shape.glint,
                            (side, 0.0, 0.0),
                            name=f"glint_{index}_{k}_{'l' if side < 0 else 'r'}",
                        )
                    )
                if run.top_light_m:
                    light_y = run.y1_m - run.top_light_m
                    parts.append(
                        _flank_quad(
                            shape,
                            side,
                            light_y,
                            run.y1_m,
                            za,
                            za + bay,
                            GLASS,
                            f"{name}_top",
                            proud=proud,
                        )
                    )
    return parts


def _end_quad(
    b: _Slab,
    y0: float,
    y1: float,
    half_w: float,
    *,
    rear: bool,
    proud: float,
    colour: Colour,
    name: str,
) -> MeshData:
    """A quad on a flat-sided body's end face, following its rake."""
    out = 1.0 if rear else -1.0
    corners = [
        (x, y, b.end_z(y, rear=rear) + out * proud)
        for x, y in ((-half_w, y0), (half_w, y0), (half_w, y1), (-half_w, y1))
    ]
    return polygon_facing(corners, colour, (0.0, 0.0, out), name=name)


def _end_panes(shape: Shape) -> list[MeshData]:
    """The end faces' windows and panels, and their wraps round the corners."""
    b = _slab(shape)
    face_hw = b.half_w - b.cut
    parts: list[MeshData] = []
    for index, pane in enumerate(shape.end_panes):
        if pane.y1_m >= b.shoulder_y or pane.inset_m >= face_hw:
            raise ValueError(f"{shape.kind}: end pane {index} leaves its end face")
        tag = f"pane_{index}_{'rear' if pane.rear else 'front'}"
        parts.append(
            _end_quad(
                b,
                pane.y0_m,
                pane.y1_m,
                face_hw - pane.inset_m,
                rear=pane.rear,
                proud=FLANK_PROUD_M,
                colour=pane.colour,
                name=tag,
            )
        )
        if not pane.corners:
            continue
        out = 1.0 if pane.rear else -1.0
        # Across a chamfer, from the end face's edge to the flank's.
        lean = FLANK_PROUD_M / math.sqrt(2.0)
        near, far = CORNER_WRAP
        for side, side_tag in ((-1.0, "l"), (1.0, "r")):
            corners = []
            for share, y in (
                (near, pane.y0_m),
                (far, pane.y0_m),
                (far, pane.y1_m),
                (near, pane.y1_m),
            ):
                face_z = b.end_z(y, rear=pane.rear)
                corners.append(
                    (
                        side * (face_hw + b.cut * share + lean),
                        y,
                        face_z - out * b.cut * share + out * lean,
                    )
                )
            parts.append(
                polygon_facing(corners, pane.colour, (side, 0.0, out), name=f"{tag}_{side_tag}")
            )
    return parts


def _pillars(shape: Shape, belt_y: float, top_y: float, *, name: str) -> list[MeshData]:
    """The pillars between the side windows, laid on the leaning glass."""
    if shape.window_bays < 2:
        return []
    g = _glazing(shape, belt_y, top_y)
    z0, z1 = g.glass_top_z()
    half = 0.045
    colour = shape.pillar or shape.roof
    parts: list[MeshData] = []
    for side in (-1.0, 1.0):
        for k in range(1, shape.window_bays):
            z = z0 + (z1 - z0) * k / shape.window_bays
            tag = f"{name}_pillar_{k}_{'l' if side < 0 else 'r'}"
            parts.append(_leaning_strip(g, side, z, half, colour, tag))
    return parts


def _roof_box(
    shape: Shape, top_y: float, z_face: float, *, rear: bool, half: tuple[float, float, float]
) -> list[MeshData]:
    """A destination box standing on the roof's end, its face lettered amber."""
    out = 1.0 if rear else -1.0
    hx, hy, hz = half
    centre_z = z_face - out * hz
    face_z = z_face + out * 0.004
    tag = "rear" if rear else "front"
    lo, hi = top_y + hy * 0.6, top_y + hy * 1.4
    line = [
        (-hx * 0.8, lo, face_z),
        (hx * 0.8, lo, face_z),
        (hx * 0.8, hi, face_z),
        (-hx * 0.8, hi, face_z),
    ]
    return [
        box_at((0.0, top_y + hy, centre_z), half, DARK, name=f"roof_box_{tag}"),
        polygon_facing(line, AMBER, (0.0, 0.0, out), name=f"roof_box_{tag}_line"),
    ]


def _ends(shape: Shape) -> list[MeshData]:
    """Bumpers, lamps, indicators, the grille and the plates.

    The bumpers are the footprint's ends; the body stands `bumper_m` behind
    them, and every lens on its end face stands in that margin.
    """
    hw = shape.body_half_width_m
    lamp_y = shape.sill_y_m + (shape.belt_y_m - shape.sill_y_m) * 0.65
    bumper_top = shape.sill_y_m + shape.bumper_height_m
    if lamp_y + 0.06 > shape.belt_y_m - max(shape.nose_drop_m, shape.tail_drop_m):
        raise ValueError(f"{shape.kind}: the deck falls below its own lamps")
    bumper_inset = shape.bumper_inset_m
    bumper_hw = hw - (shape.corner_cut_m * 0.5 if bumper_inset is None else bumper_inset)
    parts: list[MeshData] = []
    for rear in (False, True):
        out = 1.0 if rear else -1.0
        end = shape.rear_z_m if rear else shape.front_z_m
        face = shape.body_rear_z_m if rear else shape.body_front_z_m
        tag = "rear" if rear else "front"
        # The bumper reaches the footprint's end bar the plate's own depth.
        z_bumper = sorted((end - out * FIXTURE_PROUD_M, face - out * 0.02))
        parts.append(
            box(
                (-bumper_hw, shape.sill_y_m, z_bumper[0]),
                (bumper_hw, bumper_top, z_bumper[1]),
                shape.bumper,
                name=f"bumper_{tag}",
            )
        )
        if shape.plates:
            z_plate = sorted((end, end - out * (FIXTURE_PROUD_M + 0.01)))
            y_plate = (shape.sill_y_m + bumper_top) / 2.0
            parts.append(
                box(
                    (-0.26, y_plate - 0.06, z_plate[0]),
                    (0.26, y_plate + 0.06, z_plate[1]),
                    AMBER if rear else LAMP,
                    name=f"plate_{tag}",
                )
            )
        z_lens = sorted((face - 0.01 * out, face + FIXTURE_PROUD_M * out))

        # A lens: the plain box, or its face drawn in to facets.
        lens = partial(_lens, out=out, bevel_m=shape.lens_bevel_m)
        for side, side_tag in ((-1.0, "l"), (1.0, "r")):
            x = side * (hw - shape.lamp_inset_m)
            lens_half = (0.08, 0.05) if rear else (0.11, 0.05)
            if shape.bezels and not rear and shape.head_lamps == 2:
                z_bezel = face + out * BEZEL_PROUD_M
                parts.append(
                    polygon_facing(
                        [
                            (x - lens_half[0] - BEZEL_M, lamp_y - 0.105 - BEZEL_M, z_bezel),
                            (x + lens_half[0] + BEZEL_M, lamp_y - 0.105 - BEZEL_M, z_bezel),
                            (x + lens_half[0] + BEZEL_M, lamp_y + lens_half[1] + BEZEL_M, z_bezel),
                            (x - lens_half[0] - BEZEL_M, lamp_y + lens_half[1] + BEZEL_M, z_bezel),
                        ],
                        SILVER,
                        (0.0, 0.0, out),
                        name=f"bezel_{side_tag}",
                    )
                )
            if rear or shape.head_lamps == 2:
                parts.append(
                    lens(
                        (x - lens_half[0], lamp_y - lens_half[1], z_lens[0]),
                        (x + lens_half[0], lamp_y + lens_half[1], z_lens[1]),
                        RED if rear else LAMP,
                        # The tail lens on the taxi's BRAKE circuit, the head
                        # lens on its head lamps: lit only where a moving car
                        # writes them (`TrafficSystem`, `P3-3c`) — a parked
                        # car's instance data leaves every circuit dark.
                        name=f"taillamp_{side_tag}_brake" if rear else f"headlamp_{side_tag}",
                    )
                )
            # On the taxi's indicator circuits, a side each: lit only where a
            # moving car winks or a stopping one flashes its hazards (`P3-3f`) —
            # a switched-off car's instance data leaves them dark.
            parts.append(
                lens(
                    (x - 0.06, lamp_y - 0.105, z_lens[0]),
                    (x + 0.06, lamp_y - 0.06, z_lens[1]),
                    AMBER,
                    name=f"taillamp_{side_tag}_indicator" if rear else f"indicator_{side_tag}",
                )
            )
            if shape.side_lamps:
                x_lamp, y_lamp = x, lamp_y
                if rear:
                    x_lamp -= side * SIDE_LAMP_INBOARD_M
                    y_lamp -= 0.0825
                half_x, half_y = SIDE_LAMP_HALF_M
                parts.append(
                    lens(
                        (x_lamp - half_x, y_lamp - half_y, z_lens[0]),
                        (x_lamp + half_x, y_lamp + half_y, z_lens[1]),
                        RED if rear else LAMP,
                        name=f"foglamp_{side_tag}",
                    )
                )
        if shape.head_lamps == 1 and not rear:
            parts.append(
                lens(
                    (-0.09, lamp_y - 0.09, z_lens[0]),
                    (0.09, lamp_y + 0.09, z_lens[1]),
                    LAMP,
                    # The head-lamp circuit's name, so a running tram lights it;
                    # the motorcycle's `headlamp_c` is on no circuit.
                    name="headlamp_l",
                )
            )
        if shape.grille is not None and not rear:
            grille_hw = hw - 0.37
            parts.append(
                box(
                    (-grille_hw, lamp_y - 0.055, z_lens[0]),
                    (grille_hw, lamp_y + 0.055, z_lens[1]),
                    shape.grille,
                    name="grille",
                )
            )
    return parts


def _lens(
    low: Point,
    high: Point,
    colour: Colour,
    *,
    out: float,
    bevel_m: float,
    name: str,
) -> MeshData:
    """A lens on an end face: a box, or with a bevel its outer face drawn in
    by it on every side — four facets round a smaller face, inside the box's
    own extent. The bevel is held to a third of the lens's lesser side."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    if bevel_m <= 0.0:
        return box(low, high, colour, name=name)
    b = min(bevel_m, (x1 - x0) / 3.0, (y1 - y0) / 3.0)
    seat, crown = (z0, z1) if out > 0.0 else (z1, z0)

    def ring_(z: float, inset: float) -> list[tuple[float, float, float]]:
        xa, xb, ya, yb = x0 + inset, x1 - inset, y0 + inset, y1 - inset
        corners = [(xa, ya, z), (xa, yb, z), (xb, yb, z), (xb, ya, z)]
        # `hexahedron` wants its rings anticlockwise seen from the far ring.
        return corners if out > 0.0 else corners[::-1]

    return hexahedron(ring_(seat, 0.0), ring_(crown, b), colour, name=name)


def _side_fixtures(shape: Shape) -> list[MeshData]:
    """Folded mirrors and door handles, in the flanks' skin."""
    if not (shape.mirrors or shape.handles or shape.rub_strip is not None):
        return []
    g = _glazing(shape, shape.belt_y_m, shape.roof_y_m)
    hw = shape.half_width_m
    parts: list[MeshData] = []
    for side, tag in ((-1.0, "l"), (1.0, "r")):
        if shape.mirrors:
            # Folded back along the glass at the windscreen's foot.
            z = g.front_z + g.front_run * 0.6 + 0.12
            x = sorted((side * (hw - 0.065), side * hw))
            parts.append(
                box(
                    (x[0], g.belt_y + 0.05, z - 0.11),
                    (x[1], g.belt_y + 0.17, z + 0.11),
                    DARK,
                    name=f"mirror_{tag}",
                )
            )
        if shape.handles:
            z0, z1 = g.glass_top_z()
            doors = [z0 + (z1 - z0) * k / shape.window_bays for k in range(1, shape.window_bays)]
            x = sorted((side * (shape.body_half_width_m - 0.004), side * (hw - 0.002)))
            for k, z in enumerate([*doors, z1]):
                parts.append(
                    box(
                        (x[0], shape.belt_y_m - 0.12, z - 0.23),
                        (x[1], shape.belt_y_m - 0.08, z - 0.08),
                        DARK,
                        name=f"handle_{k}_{tag}",
                    )
                )
    if shape.shut_lines:
        z0, z1 = g.glass_top_z()
        edges = [
            g.front_z + 0.04,
            *(z0 + (z1 - z0) * k / shape.window_bays for k in range(1, shape.window_bays)),
            z1,
        ]
        for k, z in enumerate(edges):
            foot = _over_arch(shape, z, shape.sill_y_m + 0.04)
            for part in _seams(shape, (z,), foot, shape.belt_y_m):
                parts.append(replace(part, name=f"shut_{k}_{part.name[-1]}"))
    if shape.rub_strip is not None:
        parts.extend(_rub_strips(shape, shape.rub_strip))
    return parts


def _flank_quad(
    shape: Shape,
    side: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    colour: Colour,
    name: str,
    *,
    proud: float = FLANK_PROUD_M,
) -> MeshData:
    """A quad on one flank's plane, `proud` off it, named by its side."""
    x = side * (shape.body_half_width_m + proud)
    return polygon_facing(
        [(x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0)],
        colour,
        (side, 0.0, 0.0),
        name=f"{name}_{'l' if side < 0 else 'r'}",
    )


def _leaning_strip(
    g: _Glazing, side: float, z: float, half: float, colour: Colour, name: str
) -> MeshData:
    """An upright strip on one side's glass at `z`, leaning in with it."""
    x_low = side * (g.side_x(g.panel_y) + FLANK_PROUD_M)
    x_high = side * (g.side_x(g.glass_y) + FLANK_PROUD_M)
    return polygon_facing(
        [
            (x_low, g.panel_y, z - half),
            (x_low, g.panel_y, z + half),
            (x_high, g.glass_y, z + half),
            (x_high, g.glass_y, z - half),
        ],
        colour,
        (side, 0.0, 0.0),
        name=name,
    )


def _rub_strips(shape: Shape, colour: Colour) -> list[MeshData]:
    """A strip along each flank between the arches, at the bumper's height."""
    axles = _axle_zs(shape)
    reach = shape.arch_radius_m + 0.04
    y0 = shape.sill_y_m + shape.bumper_height_m - 0.05
    return [
        _flank_quad(shape, side, y0, y0 + 0.05, axles[0] + reach, axles[-1] - reach, colour, "rub")
        for side in (-1.0, 1.0)
    ]


def _wipers(shape: Shape) -> list[MeshData]:
    """Two wiper arms lying along the windscreen's foot: on the raked glass of
    a lofted body, over the applied screen of a flat-sided one."""
    if shape.slab_sided:
        slab = _slab(shape)
        screens = [pane for pane in shape.end_panes if not pane.rear and pane.colour == GLASS]
        if not screens:
            raise ValueError(f"{shape.kind}: wipers need a windscreen among `end_panes`")
        screen = min(screens, key=lambda pane: pane.y0_m)
        foot, reach, end_z = screen.y0_m, slab.half_w - slab.cut - screen.inset_m - 0.12, slab.end_z
    else:
        g = _glazing(shape, shape.belt_y_m, shape.roof_y_m)
        foot, reach, end_z = g.panel_y, g.belt_half_w - g.cut - 0.12, g.end_z
    y0, y1 = foot + 0.03, foot + 0.06
    # Over a flat side's applied screen as over a lofted one.
    proud = 0.006 + (FLANK_PROUD_M if shape.slab_sided else 0.0)
    parts: list[MeshData] = []
    for k, (xa, xb) in enumerate(((-reach, -0.06), (0.04, reach - 0.1))):
        corners = [
            (x, y, end_z(y, rear=False) - proud)
            for x, y in ((xa, y0), (xb, y0), (xb, y1), (xa, y1))
        ]
        parts.append(polygon_facing(corners, DARK, (0.0, 0.0, -1.0), name=f"wiper_{k}"))
    return parts


def _doors(shape: Shape) -> list[MeshData]:
    """The kerb-side passenger doors: a dark frame from the step with two
    glazed leaves in it — to the door's head on a flat side; on a lofted body
    to the glass's foot, its posts carried up the leaning glass."""
    if not shape.doors_m:
        return []
    side = KERB_SIDE
    # A flat side takes the whole door to its head; a lofted one the door to
    # the glass's foot, and its posts up the leaning glass.
    g = None if shape.slab_sided else _glazing(shape, shape.belt_y_m, shape.roof_y_m)
    head = shape.door_head_m if g is None else g.panel_y
    assert head is not None
    x = side * (shape.body_half_width_m + FLANK_PROUD_M)
    step_y = shape.sill_y_m + 0.05
    parts: list[MeshData] = []

    def pane(
        z0: float, z1: float, y0: float, y1: float, proud: float, colour: Colour, name: str
    ) -> MeshData:
        xp = x + side * proud
        return polygon_facing(
            [(xp, y0, z0), (xp, y0, z1), (xp, y1, z1), (xp, y1, z0)],
            colour,
            (side, 0.0, 0.0),
            name=name,
        )

    for k, (start, end) in enumerate(shape.doors_m):
        z0, z1 = shape.front_z_m + start, shape.front_z_m + end
        if shape.arches and any(
            abs(z - axle) < shape.arch_radius_m for axle in _axle_zs(shape) for z in (z0, z1)
        ):
            raise ValueError(f"{shape.kind}: door {k} stands in a wheel arch")
        parts.append(pane(z0, z1, step_y, head, 0.0, DARK, f"door_{k}_frame"))
        if shape.door_glass:
            mid, post = (z0 + z1) / 2.0, DOOR_POST_M
            for leaf, (za, zb) in enumerate(
                ((z0 + post, mid - post / 2.0), (mid + post / 2.0, z1 - post))
            ):
                parts.append(
                    pane(
                        za,
                        zb,
                        step_y + 0.25,
                        head - 0.02,
                        0.003,
                        GLASS,
                        f"door_{k}_leaf_{leaf}",
                    )
                )
        if shape.door_leaves:
            parts.extend(_door_leaves(shape, k, z0, z1, step_y, head, pane))
        if g is None:
            continue
        # The posts over the side glass, leaning with it.
        posts = (z0, (z0 + z1) / 2.0, z1) if shape.door_glass else (z0, z1)
        parts.extend(
            _leaning_strip(g, side, z, 0.03, DARK, f"door_{k}_post_{j}")
            for j, z in enumerate(posts)
        )
    return parts


def _door_leaves(
    shape: Shape,
    k: int,
    z0: float,
    z1: float,
    step_y: float,
    head: float,
    pane: Callable[[float, float, float, float, float, Colour, str], MeshData],
) -> list[MeshData]:
    """Door `k`'s folding leaves, in its frame: each the body's paint with a
    pressed panel below and a pane above, at the saloon windows' own foot and
    head, and a notice on the outer two. Three steps of the skin over the
    frame, each far enough off the last to take a line and a seat."""
    runs = [run for run in shape.side_glass if KERB_SIDE in run.sides and run.y0_m < head]
    if not runs:
        raise ValueError(f"{shape.kind}: a leaf's pane stands at the saloon's windows")
    foot, top = step_y + DOOR_LEAF_CLEAR_M, head - DOOR_LEAF_CLEAR_M
    sill = min(run.y0_m for run in runs)
    lintel = min(max(run.y1_m for run in runs), top - DOOR_LEAF_STILE_M)
    count = shape.door_leaves[k]
    width = (z1 - z0 - 2.0 * DOOR_POST_M - DOOR_LEAF_GAP_M * (count - 1)) / count
    panel_foot, panel_top = foot + DOOR_LEAF_STILE_M, sill - DOOR_LEAF_STILE_M
    notice_top = panel_top - DOOR_NOTICE_MARGIN_M
    if (
        width <= 2.0 * (DOOR_LEAF_STILE_M + DOOR_NOTICE_MARGIN_M)
        or not panel_foot < notice_top - DOOR_NOTICE_HEIGHT_M
        or not sill < lintel
    ):
        raise ValueError(f"{shape.kind}: door {k}'s {count} leaves leave no panel")
    proud_leaf, proud_inner, proud_notice = DOOR_LEAF_PROUD_M
    parts: list[MeshData] = []
    for leaf in range(count):
        za = z0 + DOOR_POST_M + leaf * (width + DOOR_LEAF_GAP_M)
        zb = za + width
        inner = (za + DOOR_LEAF_STILE_M, zb - DOOR_LEAF_STILE_M)
        name = f"door_{k}_leaf_{leaf}"
        parts.extend(
            (
                pane(za, zb, foot, top, proud_leaf, shape.paint, name),
                pane(*inner, panel_foot, panel_top, proud_inner, shape.paint, f"{name}_panel"),
                pane(*inner, sill, lintel, proud_inner, GLASS, f"{name}_pane"),
            )
        )
        if leaf in (0, count - 1):
            parts.append(
                pane(
                    inner[0] + DOOR_NOTICE_MARGIN_M,
                    inner[1] - DOOR_NOTICE_MARGIN_M,
                    notice_top - DOOR_NOTICE_HEIGHT_M,
                    notice_top,
                    proud_notice,
                    DOOR_NOTICE,
                    f"{name}_notice",
                )
            )
    return parts


def _blind_rear(shape: Shape, belt_y: float, top_y: float, *, name: str) -> list[MeshData]:
    """The panel over the rear of each flank's glass, leaning with it."""
    if shape.blind_rear_share <= 0.0:
        return []
    g = _glazing(shape, belt_y, top_y)
    z0, z1 = g.glass_top_z()
    half = (z1 - z0) * shape.blind_rear_share / 2.0
    return [
        _leaning_strip(g, side, z1 - half, half, shape.paint, f"{name}_blind_{tag}")
        for side, tag in ((-1.0, "l"), (1.0, "r"))
    ]


def _window_bars(shape: Shape, belt_y: float, top_y: float, *, name: str) -> list[MeshData]:
    """The bar across one deck's side glass, on both sides."""
    if shape.window_bar is None:
        return []
    share, height = shape.window_bar
    g = _glazing(shape, belt_y, top_y)
    z0, z1 = g.glass_top_z()
    centre = g.panel_y + (g.glass_y - g.panel_y) * share
    y0, y1 = centre - height / 2.0, centre + height / 2.0
    colour = shape.pillar or shape.roof
    return [
        polygon_facing(
            [
                (side * (g.side_x(y0) + FLANK_PROUD_M), y0, z0),
                (side * (g.side_x(y0) + FLANK_PROUD_M), y0, z1),
                (side * (g.side_x(y1) + FLANK_PROUD_M), y1, z1),
                (side * (g.side_x(y1) + FLANK_PROUD_M), y1, z0),
            ],
            colour,
            (side, 0.0, 0.0),
            name=f"{name}_bar_{'l' if side < 0 else 'r'}",
        )
        for side in (-1.0, 1.0)
    ]


def _over_arch(shape: Shape, z: float, y: float, reach: float = 0.03) -> float:
    """`y`, or the waist there where `z` stands over a wheel arch: a line down a
    flank stops at the arch's crown instead of crossing the opening."""
    if not shape.arches:
        return y
    span = shape.arch_radius_m + reach
    over = any(abs(z - axle) <= span for axle in _axle_zs(shape))
    return max(y, waist_y_at(shape, z)) if over else y


def _seams(shape: Shape, zs: Sequence[float], y0: float, y1: float) -> list[MeshData]:
    """Dark lines on both flanks at `zs` — a sliding door's, a luggage bay's."""
    return [
        _flank_quad(shape, side, y0, y1, z - 0.012, z + 0.012, DARK, f"seam_{i}")
        for side in (-1.0, 1.0)
        for i, z in enumerate(zs)
    ]


def _wheels(shape: Shape) -> list[MeshData]:
    """The wheels, baked in. A flank wheel has its outer face only: the inner
    one looks at its well's wall (`_wells`), so a car is 144 triangles lighter."""

    def wheel(faces: Sequence[float]) -> MeshData:
        return _wheel(
            shape.wheel_radius_m,
            shape.wheel_width_m,
            WHEEL_SEGMENTS,
            rim_fraction=0.5,
            faces=faces,
            hub_slots=shape.hub_slots,
            name="wheel",
        )

    outer = {-1.0: wheel((-1.0,)), 1.0: wheel((1.0,)), 0.0: wheel((1.0, -1.0))}
    parts: list[MeshData] = []
    xs = (
        (0.0,)
        if shape.single_track
        else (
            -(shape.half_width_m - shape.wheel_width_m / 2.0 - 0.02),
            shape.half_width_m - shape.wheel_width_m / 2.0 - 0.02,
        )
    )
    for index, axle in enumerate(shape.axles_m):
        z = shape.front_z_m + axle
        for x in xs:
            parts.append(
                replace(
                    outer[float(np.sign(x))],
                    name=f"wheel_{index}_{'l' if x < 0 else 'r' if x > 0 else 'c'}",
                ).translated((x, shape.wheel_radius_m, z))
            )
    return parts


def _underframe(shape: Shape) -> MeshData:
    """The trucks under a whole skirt, as one dark block from the ground to
    the sill: in shadow from any street, what reads is the gap, not wheels."""
    axles = _axle_zs(shape)
    # A truck's half-length either side of its axle.
    reach = shape.wheel_radius_m * 2.5
    hw = shape.body_half_width_m - 0.2
    return box(
        (-hw, 0.0, axles[0] - reach), (hw, shape.sill_y_m, axles[-1] + reach), DARK, name="trucks"
    )
