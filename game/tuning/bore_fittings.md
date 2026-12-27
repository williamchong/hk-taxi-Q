# bore_fittings.tres

Rationale for `game/tuning/bore_fittings.tres` (`Q119`, `Q352`).

The fitting hung at each light of a bore open at both ends: a box, unshaded, so it reads as lit
by day and at night with no light in the scene. `scripts/city/bore_lights.gd` stands one per
point of `lamps_placements.json`'s `bore_lights`. The point is the fitting's underside: the box
rises from it towards the roof.

- `size` 0.9 x 0.08 x 0.9 m: square, so it needs no bearing along the bore. 0.08 m deep against
  `lamps.bore_lights.below_roof_m` 0.15, so its top stays under the roof.
- `shading_mode` 0 (unshaded) and `albedo_color`: `bore_pools.tres`' `pool_colour`, a little
  warmer, at full value.
