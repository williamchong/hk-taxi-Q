# bore_pools.tres

Rationale for `game/tuning/bore_pools.tres` (`Q119`, `Q352`).

The light under each fitting in a bore open at both ends, drawn by `bore_pool.gdshader`: a
street lamp's cylinder of air (`lamp_pools.md`), lighting what the depth buffer puts inside it.
Stood by `scripts/city/bore_lights.gd` on the lamps' cells, from the points
`lamps_placements.json` lists under `bore_lights`. Not a light, for `lamp_pools.md`'s reason.

Lit by day as by night and never hidden: a bore has no sky over it, and without the pools it is
the sky's ambient share alone, flat and dark. That is why it has a shader of its own. A street
lamp's adds back a multiple of the frame, which reads the screen texture, and any drawn surface
declaring one costs a full-frame colour copy; the daylight frame has paid none since `Q248`.
`central`'s 43 pools are in range of 49 % of its road length, so this one adds its own colour
and reads the depth alone, which the outline already does.

- `render_priority` -1: `lamp_pools.tres`' reason.
- `pool_colour`: a cooler white than a street lantern's.
- `pool_strength` 0.12: what the pool adds at the fitting's foot. The middle of three rendered
  on `e358` by day and at night (0.07, 0.12, 0.2; frames under `build/driver/lights_pick/`). The
  user's pick is owed. It is added whatever stands there, so raised it turns to fog on the
  paint.
- `radius_m` 8.0, `drop_m` 5.5: the fitting hangs 4.65 m over the floor (`bore_headroom_m` less
  `lamps.bore_lights.below_roof_m`), so the drop reaches the floor with 0.85 m to spare on a
  grade. The radius over a 12 m bay leaves a darker band between two pools: the row reads as a
  row. A 6.4 m bore's walls stand inside the cone's foot and take the scallops.
