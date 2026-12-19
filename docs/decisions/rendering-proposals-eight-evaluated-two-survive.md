# Rendering proposals: eight evaluated, two survive

**Status.** Standing — the refusals are measured shut.

Surviving: `Q31`'s ambient fill, then a sky-visibility bake (`Q39`). Refused:

- Real-time GI, planar reflections, SSR: absent from the Mobile renderer.
- Wet-material overlay: anti-goal.
- An unclustered LOD0 for UVs: 30.5 MB and 40% of visible triangles (`Q16`).
- Low-res terrain orthophoto: baked illumination, +53 draw calls.
- `VEGETATION(TB)` / `GENERIC`: 1.52 M and 3.95 M triangles, one welded blob per sheet.
- Glazed-vs-solid from imagery: 14.3% of wall area is photographed (`Q37`).
