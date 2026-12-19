# The vertex stream carries both ground and building colour

**Status.** Standing.

Colour rides `COLOR_0` on untextured meshes merged per tile. Refused: shipping the terrain
orthophoto (+1 draw call per tile, baked roads). Per-vertex payload goes in `TEXCOORD_0`, not
`COLOR_0.a`.
