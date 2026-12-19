"""The railing's geometry: the builder, a class's library panel and its winding.

`railings.py` draws one `_unit` a class and counts `facing_away` on it;
the other furniture stages import `facing_away` through `railings.py`.
"""

from __future__ import annotations

import numpy as np

from pipeline.config import RailingClass
from pipeline.gltf import MeshData
from pipeline.mesh import select_triangles
from pipeline.meshbuild import MIN_TWICE_AREA_M2
from pipeline.polyline import plan_lengths_2d


def _run_uvs(plan: np.ndarray, *, low_m: float, high_m: float) -> np.ndarray:
    """`(metres along the fence, metres above the deck)` for one strip's vertices.

    ⚠️ **`plan` is the NEAR face's line for every face of the slab** (`Q112`),
    which is why this takes a polyline and a pair of heights rather than a
    class. `u` has to be the *same* on the road-side face, the far face and the
    cap, or the two sheets of balusters fall out of phase and a fence 50 mm
    thick draws a picket twice. The far face's own arc length differs from the
    near face's around every bend — by the ratio of their radii, the same
    quantity the warning below is about — so it is deliberately not measured
    there.

    Ordered to match `_Builder.strip`'s own `[bottom, top]` stack, so the two
    stay in step by construction rather than by a comment.

    ⚠️ **`u` is the *fence line's* arc length, not the centreline's.** `_station`
    interpolates each station in the centreline's parameter — deliberately, and
    its docstring says why — so on a bend the two parameterisations differ by
    the ratio of their radii. Spacing balusters along the centreline's distance
    would stretch the pitch around the outside of every corner and pinch it
    around the inside, and it would render as a perfectly good fence with a
    limp. Measured here, on the line the balusters actually stand on.

    ⚠️ **`u` restarts at zero for every run**, so two runs never share a phase.
    That is deliberate and it is invisible: `merge_runs` has already closed
    every gap shorter than `bridge_gap_m`, so what separates two runs is a real
    break in the published fence, and a baluster rhythm has nothing to carry
    across it.

    `v` is measured from the **ribbon deck**, not from the fence's own foot, so
    `v = 0` is the ground line wherever the fence stands: `-sink_m` at the
    buried foot, `height_m` at the top. That is what lets a rail band be
    authored as "0.95 m up" and mean it, rather than meaning a fraction of a
    height that a second class will change. The cap passes `height_m` for
    **both** rows, because it is the top of the fence along its whole width.
    """
    along = plan_lengths_2d(plan)
    return np.column_stack(
        [
            np.concatenate([along, along]),
            np.concatenate([np.full(len(plan), low_m), np.full(len(plan), high_m)]),
        ]
    )


class _Builder:
    """Vertical strips accumulated into one primitive, and so one draw call."""

    def __init__(self) -> None:
        self._positions: list[np.ndarray] = []
        self._normals: list[np.ndarray] = []
        self._uvs: list[np.ndarray] = []
        self._triangles: list[np.ndarray] = []
        self._count = 0

    def _face(
        self,
        foot: np.ndarray,
        head: np.ndarray,
        normals: np.ndarray,
        uvs: np.ndarray,
        *,
        flip: bool,
    ) -> int:
        """One two-row quad strip, wound once. The slab's three faces share it.

        Kept as one function rather than written out per face so the index
        arithmetic below exists once: three copies of it is three places for a
        winding to be got right twice and wrong once, and a face wound backwards
        is a black panel rather than a missing one.
        """
        stations = len(foot)
        base = self._count
        self._positions.append(np.vstack([foot, head]))
        self._normals.append(normals)
        self._uvs.append(uvs)

        low = base + np.arange(stations - 1)
        high = base + stations + np.arange(stations - 1)
        # `[b0, t0, t1] + [b0, t1, b1]` winds the front face to the **left of
        # travel**: the cross of `(t0 - b0)` and `(t1 - b0)` reduces to
        # `up x along`, which is `mitres`'s own normal. So the near-side fence,
        # which stands to the left, has to be flipped to look back at the road.
        first = np.column_stack([low, low + stations, high + 1])
        second = np.column_stack([low, high + 1, low + 1])
        quads = np.vstack([first, second])
        self._triangles.append(quads[:, ::-1] if flip else quads)
        self._count += 2 * stations
        return 2 * (stations - 1)

    def strip(
        self,
        plan: np.ndarray,
        deck: np.ndarray,
        *,
        height_m: float,
        sink_m: float,
        thickness_m: float,
        facing: np.ndarray,
        flip: bool,
    ) -> int:
        """One run of fence, as a slab: road-side face, far face, and a cap.

        `facing` is the unit direction each station's front face looks in, which
        is toward the carriageway. It is passed rather than derived from the
        winding because a strip's own direction says nothing about which side of
        it the road is on.

        🔴 **Extruded OUTWARD only** (`Q112`). The road-side face stands exactly
        where `_station` registered it, so `outset_m` still means what it says
        and no thickness can push steel toward the traffic — `Q78`'s one-way
        correction, at a second layer. The far face is the same strip translated
        `thickness_m` along `-facing`, and the cap joins their two tops.

        ⚠️ **The three windings are derived from one convention, never chosen per
        quad.** The near face takes `flip`, because that is what makes it look at
        the road. The far face takes `not flip`, because a translation cannot
        change a winding and it has to look the other way. The cap takes `flip`
        again: its own cross reduces to `-thickness x length x (facing x along)`,
        whose `y` is positive exactly when `facing` is the unflipped `up x along`
        — so the side that flips the panel is the side that flips the cap. That
        is why `facing_away` still measures something here: nothing is wound to
        whatever normal it was handed (`Q58`).

        Every vertex also carries `TEXCOORD_0` as **`(metres along this run,
        metres above the ribbon deck)`** — the coordinate `railings.gdshader`
        cuts the balusters out of. Not a texture coordinate: nothing samples an
        image, and `mesh_contract.gd` would refuse the bundle if anything did.
        It is the same channel and the same kind of payload a tile's storey
        height travels in (`P3-7`).
        """
        if len(plan) < 2:
            return 0
        far = plan - facing[:, [0, 2]].astype(plan.dtype) * thickness_m
        near_foot = np.column_stack([plan[:, 0], deck - sink_m, plan[:, 1]])
        near_head = np.column_stack([plan[:, 0], deck + height_m, plan[:, 1]])
        # ⚠️ The far face takes the **near** face's deck, so the panel stays flat
        # and the cap stays horizontal. Re-sampling the ribbon 50 mm outward
        # would tilt every cap by the camber and buy nothing: the fence is one
        # rigid object, not two independently planted sheets.
        far_foot = np.column_stack([far[:, 0], deck - sink_m, far[:, 1]])
        far_head = np.column_stack([far[:, 0], deck + height_m, far[:, 1]])
        panel = _run_uvs(plan, low_m=-sink_m, high_m=height_m)
        cap = _run_uvs(plan, low_m=height_m, high_m=height_m)
        up = np.zeros_like(facing)
        up[:, 1] = 1.0

        drawn = self._face(near_foot, near_head, np.vstack([facing, facing]), panel, flip=flip)
        drawn += self._face(far_foot, far_head, np.vstack([-facing, -facing]), panel, flip=not flip)
        drawn += self._face(near_head, far_head, np.vstack([up, up]), cap, flip=flip)
        return drawn

    def build(self, name: str) -> MeshData | None:
        """The mesh, minus collapsed triangles.

        `name` is the class `id`, and it is the mesh name **and** the glTF
        material name — one string for one identity, so the engine's material
        dispatch and the graders' mesh lookup cannot drift apart.
        """
        if not self._triangles:
            return None
        mesh = MeshData(
            name=name,
            positions=np.vstack(self._positions),
            normals=np.vstack(self._normals).astype(np.float32),
            uvs=np.vstack(self._uvs).astype(np.float32),
            triangles=np.vstack(self._triangles).astype(np.uint32),
            material=name,
        )
        twice_area = np.linalg.norm(mesh.triangle_cross(), axis=1)
        return select_triangles(mesh, twice_area > MIN_TWICE_AREA_M2)


def facing_away(mesh: MeshData) -> int:
    """Triangles whose winding disagrees with the normal they were given.

    The fence's own version of `surface.downward_facing`, and it asks the
    question that matters for a vertical surface: not "does this face the sky"
    but "does this face the road it was built to face". `railings.gdshader` is
    `cull_disabled`, so a flipped quad still draws — it draws lit from behind,
    which reads as a black panel and not as a missing one.
    """
    cross = mesh.triangle_cross()
    length = np.linalg.norm(cross, axis=1)
    intended = mesh.normals[mesh.triangles[:, 0]]
    agreement = (cross * intended).sum(axis=1) / np.where(length > 0.0, length, 1.0)
    return int((agreement < 0.0).sum())


# Where a class's panel is drawn: at the origin, running along north (`-Z`)
# from `z = +panel_m / 2` to `z = -panel_m / 2`, with the ROAD to its east
# (`+X`) — so a stand is `bearing_deg` of the chord about `Y`, a `pitch_deg`
# about the panel's own `X`, and a move: the frame `gltf.placed_positions` and
# `GeneratedPlacements.placement_of` both undo.
_UNIT_FACING = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]], dtype=np.float32)


def _unit(klass: RailingClass) -> MeshData | None:
    """One class's panel: `_Builder.strip` over a straight two-station plan.

    Drawn with the stage's own slab so the three windings, the outward-only
    thickness and the `(u, v)` payload are exactly the merged build's per
    station — a run tiled from this is that run's strip cut at every
    `panel_m`. `flip=True` because `_face`'s unflipped front looks *left* of
    travel, which for a panel running north is west, and the road is east.
    """
    half = 0.5 * klass.panel_m
    builder = _Builder()
    builder.strip(
        np.array([[0.0, half], [0.0, -half]]),
        np.zeros(2),
        height_m=klass.height_m,
        sink_m=klass.base_sink_m,
        thickness_m=klass.thickness_m,
        facing=_UNIT_FACING,
        flip=True,
    )
    return builder.build(klass.id)
