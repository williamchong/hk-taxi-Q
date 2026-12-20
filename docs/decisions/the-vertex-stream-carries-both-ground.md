# The vertex stream carries both ground and building colour

**Status.** Standing.

Colour rides `COLOR_0` on untextured meshes merged per tile. Refused: shipping the terrain
orthophoto (+1 draw call per tile, baked roads). Which channel carries which per-vertex payload
is `CONTRACT.md`'s table; `COLOR_0.a` is in use (`Q54`, `Q160`, `Q195`). On a batch
Compatibility multiplies it by the instance colour, which `Q226` keeps white.
