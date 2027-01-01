# railings.tres

Pedestrian railings (`P3-19`, `Q60`). `tools/generated_scene_import.gd` maps the ETL's `railings`
material name to this file.

The fence is split across two files. Mesh (height, station pitch, kerb outset, foot sink) is
`pipeline/railings.py` from `hong_kong.yaml`'s `railings:` block. Mask (balusters, posts, rail
bands) is here, drawn by `railings.gdshader`. Both are authored: no dataset gives a railing
dimension (`Q60`). The mask's members are authored after the Highways Department's standard
drawing of the Type 2 railing, H2130I with H2131D (`Q372`), read and not shipped.

- `rail_colour = 0.569` grey: `hong_kong.yaml`'s `galvanised_steel` (`#919191`, 28% reflectance),
  the lamp columns' colour (`Q215`). Copied, not read through `materials:` (`Q53`, in the shader),
  so change both together. Dead neutral: Hong Kong's railings are galvanised grey, not green, and
  the cool cast in shade is the ambient's (`clean_daylight.md`).
- `rail_roughness = 0.55`.
- `rail_metallic = 0.0`: metal reflects its environment and the mobile tier has only sky, so the
  tram rails at 0.65 came out sky blue (`P3-14`). Painted steel is a dielectric anyway.
- `sky_zenith`, `sky_horizon`, `ground_reflection`, `rail_reflect = 0.25`, `rail_face_on = 0.05`,
  `fresnel_power = 5.0`: the car's painted-sky sheen (`Q168`), dimmed and warmed by the rig's
  `sky_light`. Same values as `bollards.tres` and `barriers.tres`. On a fence it darkens by a few
  codes: a vertical face's reflection lands half in `ground_reflection`, which is under the
  albedo. Shipped on the user's call.
- `baluster_width_m = 0.016`: H2130I's 16 mm round bar. `baluster_pitch_m = 0.11`: inside its
  125 mm centres, left as it was.
- `post_width_m = 0.07`: H2131D's 40 mm square post with a panel's 15 mm flat bolted each side.
- `post_pitch_m = 2.0`: the panel, and `railings.panel_m` by test. H2130I's panel is 1.5 m at
  most. Not moved: at 1.5 the frame reads the same for a third more triangles (`Q372`).
- `top_rail_m = (1.06, 1.1)`, `bottom_rail_m = (0.25, 0.29)`: metres above the ribbon deck
  (`UV.y`'s frame; 0 is the ground line, not the mesh bottom). The drawing's top rail is 1.0 m
  over the footway and its bottom rail 0.1 m; the kerb's lip is 0.15 m over the deck, so 1.1 and
  0.25 here. The rail is a 40 x 15 mm flat seen on its 15 mm edge; it is drawn 40 mm, authored,
  because 15 mm is under a pixel a few panels away.
- `skirt_top_m = 0.0`: below the deck the fence is solid, so no daylight shows under the sunk
  foot.

`ALPHA` is coverage, not opacity: the fraction of a fragment the members cover. There is no
opacity dial and there should not be one.
