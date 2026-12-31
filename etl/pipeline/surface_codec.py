"""The drawn road's names, its `TEXCOORD_1` marking codec and its station columns.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

from pipeline.config import BOTH, FORWARD, KERB_DOUBLE, KERB_SINGLE
from pipeline.gltf import COLLISION_ONLY_SUFFIX, MeshData, read_render
from pipeline.mesh import merge

# The drawn road ships as one `.glb` per tile of the building grid, under this
# directory (`P5-6`). There is no region-wide `roads.glb` any more: the one
# there was could not be culled or streamed, because Godot culls per
# `MeshInstance3D` by AABB and a region-wide ribbon is one AABB spanning
# ~1,660 m in three of four measured regions (`Q120`). `read_surface` merges the
# chunks back into that one mesh for anything that wants to measure the road
# whole, which is every grader and most tests.
SURFACE_DIR = "roads"
SURFACE_MANIFEST_NAME = "roadsurface.json"
# 8 since `P5-6`: the mesh is CHUNKED. `mesh` is gone and `chunks[]` names one
# file per tile — `id` (the building tile's own id), `file`, `triangles`,
# `vertices`, `bytes`, `aabb` — with `cut_vertices` saying how many vertices the
# cut duplicated. A reader that keeps opening `mesh` opens a file that no longer
# exists, which is the loud half; the quiet half is a reader summing `vertices`
# over the chunks and calling it the mesh's, which is `cut_vertices` too high.
# 7 since `Q107`: `carriageway[].offset_m` is a **list**, one value per station
# of that edge's published polyline, saying where the drawn ribbon is centred in
# `mitres`' LEFT-of-travel frame. 🔴 **A reader that keeps taking
# `half_width_m` as a half-width about the centreline is wrong about every
# off-grade edge** — the two rails are now cut to the deck independently, so the
# ribbon is asymmetric and `half_width_m` is half the distance *between the
# rails*. That is hard rule 5's test, and `Q106` is what it costs: four tools
# reconstructed the road from a half-width alone and all four were wrong.
# 3 since `Q23`: `carriageway[].half_width_m` is a **list**, one value per
# station of that edge's published polyline, where it used to be one number for
# the whole edge. A reader that keeps the old interpretation gets a list where
# it wanted a float, which is the loud half — the quiet half is that a reader
# taking `[0]` would be right on 769 of 797 edges and 0.96 m out on the rest.
# 4 since `Q51`: `carriageway[].trim_m` says how far back each end of the ribbon
# was held for its junction cap. Only this stage knows it, and `clearance.py`
# cannot judge a cross-section without it — the nominal corridor still has a
# width where the ribbon stops, and reading that as a starved one is exactly the
# trap that condemned 18 innocent edges in `Q19`.
# 5 since `P3-19`: `carriageway[].kerb_hidden_m` says where each side of the
# ribbon draws **no kerb**, because a neighbouring ribbon or cap already covers
# it. Only this stage knows it — `_hide_buried_kerbs` decides it per quad and
# the answer depends on every other ribbon in the region — and `railings.py`
# cannot place a fence without it: 11.1% of the region's railing metres join to
# a kerb that is buried under the opposing carriageway, where a fence drawn on
# the drawn kerb stands in the middle of merged tarmac. Intermediate, like
# `trim_m`; the game reads neither.
# 6 since `Q92`: `caps` publishes each junction cap's hull ring, in x/y/z, so a
# marking stage can ask **how high the road it is painting on actually is**.
# Only this stage knows it — the ring is the convex hull of every arriving
# ribbon's end corners, and `_Builder.fan` interpolates it from the ring's own
# centroid — and until now the markings guessed instead: `blended_height` blended
# level-0 *centreline* heights, which is a different function, and **23.2% of
# `boxjunctions.glb` shipped below the road it is painted on**. A reader that
# keeps the old interpretation gets no caps at all and rebuilds that defect
# silently, which is the case hard rule 5 exists for. An intermediate like every
# field above it; the game reads none of them.
# 9 since `P5-12`: every chunk `.glb` holds TWO primitives — the render mesh,
# no longer suffixed `-col`, and a `road_surface_collision-colonly` collider —
# and each chunk row carries `collision_triangles`. A v8 reader taking the
# file's meshes as the drawn road measures every quad twice.
# 10 since `P3-32`'s residue: `ribbons` publishes every drawn carriageway
# strip's two rails, in the order `_Builder.strip` received them, and
# `DrawnSurface` reads the strip's own triangles instead of the nearest
# centreline's station height. A v9 reader keeps a ribbon that is flat across,
# infinitely wide and owned by whichever centreline is nearest — all three
# false, and eleven box-junction triangles under the road for it.
# 11 since `Q125`: `opposed_pairs` publishes which two edges are the halves of
# one dual carriageway and how far apart they run. A v10 reader has no way to
# know where the two flows meet, so it draws the centre line only where TD
# surveyed one — which is the defect `Q125` closes, on 58 of this region's 95
# pairs.
SURFACE_MANIFEST_SCHEMA = 12

# The drawn road's primitive, in every chunk. ⚠️ **No `-col` since `P5-12`**:
# the collider is its own `-colonly` primitive beside it (`SURFACE_COLLIDER_NAME`),
# built by `_road_collider` from the same triangles less a kerb's outer face
# (`Q362`) — the seam `Q121` asked for. Naming the collider in the asset rather than
# building the shape in GDScript at load keeps the collision part of the asset,
# which is what `P1-4` is asked to deliver.
SURFACE_MESH_NAME = "road_surface"
SURFACE_COLLIDER_NAME = f"road_surface_collision{COLLISION_ONLY_SUFFIX}"


def chunk_path(tile: str) -> str:
    """Where a tile's road chunk is written, relative to the region's out dir."""
    return f"{SURFACE_DIR}/{tile}.glb"


def read_surface(bundle: Path, chunks: Iterable[dict[str, Any]]) -> MeshData:
    """The drawn road as ONE mesh, merged back from its chunks.

    `chunks` is either `roadsurface.json`'s `chunks` or `city.json`'s
    `road_surface`; both carry `file` relative to `bundle`. The merge is a plain
    concatenation, so every triangle, attribute and winding is the chunk's own
    and only the vertex numbering changes — a station the cut duplicated is two
    vertices here where the un-chunked build had one, and `cut_vertices` in the
    manifest is exactly that difference.

    Sorted by file so the merged vertex order does not depend on the order a
    manifest happened to list its chunks in.
    """
    meshes = [
        read_render(bundle / str(chunk["file"]))[0]
        for chunk in sorted(chunks, key=lambda c: str(c["file"]))
    ]
    if not meshes:
        raise ValueError(f"{bundle}: the manifest names no road chunks")
    return replace(merge(meshes, name=SURFACE_MESH_NAME), material=SURFACE_MATERIAL)


# The glTF material name, and the name is the contract: glTF cannot say "use
# this shader", so `tools/generated_scene_import.gd` dispatches on it and hands
# the surface `tuning/road_markings.tres`. The same channel `FACADE_MATERIAL`
# uses, and it fails the same way — silently, in the engine, where only
# `verify_road_surface.gd` can see it.
SURFACE_MATERIAL = "road_markings"

# --------------------------------------------------------------------------
# The `TEXCOORD_1` marking codec (`P3-12`).
#
# ⚠️ **Contract, not tuning.** These multipliers are mirrored in
# `assets/shaders/road_markings.gdshader` (`MARKING_*`) and in
# `tools/verify_road_surface.gd`, and `docs/ARCHITECTURE.md` is the tiebreak.
# They do not belong in the city yaml: a codec has no per-city meaning.
#
# The layout followed the tiles' `facade_state` codec, for the same reasons —
# one non-negative integer per vertex and the whole code exact in float32, so a
# consumer decodes it with `floor(x + 0.5)`. ⚠️ That codec is gone with the
# vision reader (`Q102`), which leaves this one the surviving example.
#
# ⚠️ **The "every field's 0 means absent" half did NOT carry over, and the
# difference is load-bearing.** It held for every field of `facade_state`; here
# it holds for `direction`, `bus_lane`, `tram`, `offside_kerb`, `centre` and
# both kerb fields — but `class` 0 is `MARKING_CLASS_CARRIAGEWAY`, a real value
# and the one the shader cannot do without, and `lanes` refuses 0 outright.
#
#   code = surface_class + 4*lanes + 64*direction + 256*bus_lane + 512*tram
#        + 1024*offside_kerb + 2048*centre + 131072*kerb_near + 524288*kerb_off
#        + 2097152*lanes_forward
#
# 🔴 **Max legal code is 8,388,607, and that is the channel FULL** (`Q126`).
# The promise is not that a code is exact in float32 — integers are, up to
# 2^24 — but that the consumer's `floor(x + 0.5)` is: halves are exact only
# below 2^23, and above it an odd code plus a half rounds to even and decodes
# as its neighbour, class and all. `lanes_forward` is the two bits between the
# old ceiling and that one, so the next field needs another channel.
#
# `surface_class` is the field the shader cannot do without. The kerbs run off
# *both* ends of the lane range — the nearside lip spans U in [-outside, 0] and
# the offside riser and lip sit at [lanes, lanes + outside] — so `fract(U)`
# alone would paint a lane line down a kerb. `lanes` is the second: a fragment
# at U = 3.0 is the offside kerb on a three-lane road and an interior lane
# boundary on a four-lane one, and nothing in `TEXCOORD_0` separates them.
#
# `TEXCOORD_1.y` is the **drawn length of this edge** in metres, constant across
# it, and 0.0 on a junction cap. The shader wants distance to the nearer end —
# to fade markings out on a junction approach — and gets it as
# `min(V, length - V)` per *fragment*.
#
# ⚠️ **Writing that distance per vertex instead is wrong, and it looks right.**
# Distance-to-nearer-end is a V with its kink at the midpoint, and a strip is
# interpolated linearly between its stations: on an edge Douglas-Peucker left
# with two, both stations *are* ends, both read 0, and the whole street
# interpolates to 0 — every marking on it faded out as though it were all
# junction. **204 of this region's 797 edges carry two stations**, so it is the
# common case rather than a corner. The length is constant, so it survives any
# station spacing.
MARKING_CLASS_CARRIAGEWAY = 0
MARKING_CLASS_KERB = 1
MARKING_CLASS_CAP = 2
MARKING_LANES = 4
MARKING_DIRECTION = 64
MARKING_BUS_LANE = 256
MARKING_TRAM = 512
# Set where the **offside** boundary of this edge is a real kerb rather than the
# middle of a road. 0 is "not known to be", which is the conservative reading and
# the one a consumer should draw nothing on: `U = lanes` is a kerb on an ordinary
# street and the centre of a dual carriageway drawn as an opposed pair, and a
# kerbside marking put down the middle of a road is the loudest way to be wrong.
# Answered by `_hide_buried_kerbs`, which already has to decide it.
MARKING_OFFSIDE_KERB = 1024
# Where the two flows of an opposed pair meet, in **sixteenths of a lane beyond
# the edge's own centreline**, `k - 1` steps, with 0 meaning "this edge is not
# half of a merged pair". Six bits, so it reaches 3.94 lanes at 0.2 m resolution
# on this region's 3.2 m lane.
#
# It has to be published rather than derived: the two ribbons overlap, so the
# line belongs midway between the two *centrelines*, and an edge's own lane
# coordinate cannot see where its partner runs.
MARKING_CENTRE = 2048
MARKING_CENTRE_MAX = 63
# What kind of kerbside line each side of this edge carries (`P3-13`, `Q54`).
# Two bits each, and the vocabulary is the same on both: `KERB_ABSENT` for a
# surface that says nothing, `KERB_NONE` for a kerb the source was consulted
# about and does not restrict, then the two lines it can carry.
#
# ⚠️ **The codec says what kind of line; `COLOR_0.a` says where it applies.**
# The kind is constant per edge side and the *extent* is not — 87% of covered
# sides carry one contiguous run and the rest carry two or more — so the two
# halves ride in different channels. Putting the extent here as well would mean
# one code per run, and a code is `flat` across a whole strip.
#
# ⚠️ **`ABSENT` and `NONE` draw the same thing and mean different
# things.** A city whose sources carry no no-stopping layer publishes `ABSENT`
# everywhere and gets no kerbside lines, which is the honest answer rather than
# `P3-12`'s invented one. `NONE` is a positive statement, and `P3-3`'s traffic
# will want it — a kerb known to be unrestricted is where a car may pull over.
MARKING_KERB_NEAR = 131072
MARKING_KERB_OFF = 524288
MARKING_KERB_SPAN = 4
MARKING_KERB_ABSENT = 0
MARKING_KERB_NONE = 1
MARKING_KERB_SINGLE = 2
MARKING_KERB_DOUBLE = 3
# The pipeline's kerbside vocabulary as the codec spells it. Keyed on the names
# `config.py` validates against rather than on literals, for the reason
# `MARKING_DIRECTIONS` gives: the stage that acts on a vocabulary must not drift
# from the set that is accepted.
MARKING_KERB_KINDS = {KERB_SINGLE: MARKING_KERB_SINGLE, KERB_DOUBLE: MARKING_KERB_DOUBLE}
# How many of `lanes` carry the edge's own direction (`Q126`), so the shader
# draws a two-way road's centre line where its two flows actually part rather
# than at `lanes / 2` — which, on the three-lane street a row of arrows
# resolves WAN CHAI ROAD to, is the middle of the right-turn lane. 0 is "not
# said": a one-way edge, or a two-way count nobody split, and the shader keeps
# the middle it always drew. Two bits, because two is what the decode leaves —
# see the block above — and 3 forward lanes on a two-way single carriageway is
# already past anything TPDM lets one be. ⚠️ **A split past that is written
# as 0 and counted (`lanes_forward_unsaid`), not raised over**: the road still
# draws, at its old middle, and the count says how often the field was short.
MARKING_LANES_FORWARD = 2097152
MARKING_LANES_FORWARD_MAX = 3
# Derived rather than written down: adding a field means moving one line, not
# remembering to move two. `lanes_forward` is the top field and holds two bits.
MARKING_CODE_MAX = MARKING_LANES_FORWARD * (MARKING_LANES_FORWARD_MAX + 1) - 1
# The widest lane count the codec can say, from the field above it. `lanes = 16`
# packs to 64 and collides with `direction` while leaving the *total* under the
# ceiling — so the ceiling is not the guard, this is.
MARKING_LANES_MAX = MARKING_DIRECTION // MARKING_LANES - 1

# `direction` as the codec spells it, keyed by the vocabulary `config.py`
# validates against rather than by literals — that module names them "next to
# the validation, so the stage that acts on them cannot drift from the set that
# is accepted", and this is that stage. 0 is kept free so an unrecognised value
# degrades to "absent" rather than to a wrong marking.
MARKING_DIRECTIONS = {BOTH: 1, FORWARD: 2}


# How far a movement may deviate from straight and still be mitred through its
# junction cap, in degrees. Two limits because the corner between two arms means
# two different things: with only two arms the node is one street bending and the
# corner is carriageway, while with three or more a sharp corner is the pavement
# between two streets and filling it would pave the footpath.
_BEND_TURN_DEG = 90.0
_THROUGH_TURN_DEG = 45.0

# Side of the grid cell that narrows the overlap search from every-pair to
# every-neighbour, in metres. Comfortably wider than the widest carriageway in
# the region, so a ribbon lands in a handful of cells rather than in one each.
_OVERLAP_CELL_M = 60.0

# Half the gap between the two stations `P3-13` inserts at each end of a
# restriction, in metres. Not a tuning value: it is how sharply `COLOR_0.a` can
# turn on, and 0.5 m of ramp is under the width of the line it ends.
#
# It is also the floor on how close an inserted station may come to one the
# polyline already has, which is what keeps the extra quads out of
# `MIN_TWICE_AREA_M2`'s way.
_KERB_STATION_M = 0.25

# The collapse bar is shared: see `meshbuild.MIN_TWICE_AREA_M2`.

# Column of `_Edge.points` carrying that station's half-width in metres, beside
# the x/y/z it is measured at.
#
# Carried *with* the geometry rather than in an array beside it, because `Q23`
# makes the width vary along an edge and both `dedupe` and `trim` change which
# stations exist: one drops them, the other interpolates two new ones at the
# cuts. A parallel array has to be put through both by hand and stays right
# until someone adds a third operation. As a column it simply travels — `_at`
# interpolates every column it is handed, so a trimmed end gets the correct
# width without this module saying anything about it.
_WIDTH = 3

# Column of `_Edge.points` marking the stations `_add_kerb_stations` inserted,
# 1.0 where it did and 0.0 where the polyline already had one.
#
# A column for the same reason `_WIDTH` is one, and the reason bites harder
# here: `trim` interpolates two new stations at the cuts and `dedupe` drops
# stations, and this has to survive both to be worth anything. As a column it
# travels.
#
# ⚠️ **Read it as `== 1.0`, not as truthy.** `_at` lerps every column, so a trim
# cut landing between an original station and an inserted one arrives carrying a
# *fraction* — 316 of this region's ribbons start or end on one. That station is
# neither original nor inserted: it is a ribbon end, it is pinned regardless of
# what this column says, and counting it as inserted would overstate `P3-13`'s
# residue by a quarter. Only the two cuts can be fractional, so every interior
# station is exactly 0.0 or 1.0 and the equality is doing no float work.
_INSERTED = 4

# Columns of `_Edge.points` holding the deck's two edges at that station, in
# `mitres`' LEFT-of-travel frame and measured from the published centreline — so
# the structure occupies `[-points[_RIM_RIGHT], +points[_RIM_LEFT]]`. From
# `roadgraph.json`'s `deck_rim_m` (schema 10, `Q107`).
#
# Columns for `_WIDTH`'s reason, and the reason bites hardest here: the clamp
# below is per station, so a rim that failed to follow a trim or an inserted
# station would cut the ribbon at the wrong place — which draws a perfectly
# good carriageway one station to the side of where the deck is.
#
# 🔴 **Absence is `inf`, never 0.0, and that is what makes the clamp inert.**
# Every level-0 edge and every off-grade edge the deck walk could not measure
# publishes no rims; an infinite reach is "no constraint", so `min(shift + half,
# inf)` is exactly the unclamped ribbon and the whole at-grade network is
# untouched by construction rather than by a branch. A 0.0 default would collapse
# every one of them to nothing.
_RIM_LEFT = 5
_RIM_RIGHT = 6

# Columns of `_Edge.points` saying whether that side of the station ends at a
# KERB — 1.0 — or in another centreline's share of the same asphalt, which takes
# no kerb (`Q129`, `P3-33c`). From `carriageway_region.json`'s end kinds; 1.0
# throughout on an edge with no territory, which is the kerb every ribbon had.
#
# Columns for `_WIDTH`'s reason. ⚠️ Read as `>= 0.5`: `_at` lerps every column, so
# a station inserted between a kerb and a share arrives carrying a fraction.
_KERB_LEFT = 7
_KERB_RIGHT = 8

# The percentile of a territory's span its painted lane count has to fit in.
# `carriageway.DECK_WIDTH_PERCENTILE`'s value restated rather than imported: that
# one reduces a deck to a WIDTH and this one only ever refuses a count, and a
# change to either should be a decision about that one.
_LANE_SPAN_PERCENTILE = 10.0

# How far a station may sit off the line between its neighbours and still be
# dropped from a kerb rail, in metres. 0.1 mm: a hair over float noise on
# coordinates of this magnitude, and it is a *crack* threshold rather than a
# visual one — what a dropped station moves is the kerb away from the
# carriageway it is welded to, and the pair are the same surface.
#
# ⚠️ It is a guard, not the claim, and it is load-bearing: a quarter of the
# candidates fail it, by far enough to matter. `_off_line` has the mechanism and
# the numbers; `kerb_rail_offset_m` reports the worst deviation actually taken.
_STRAIGHT_M = 1e-4
