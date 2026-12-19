# The sun glint, and why `SPECULAR` could not be it

**Status.** Part of `P3-11c`.

The glint is `pow(dot(bounced, sun_toward), glint_sharpness)`; raising `SPECULAR` was refused as a
wash. `sun_glint.gd` feeds `sun_toward` from the scene's real `DirectionalLight3D`, found from
`get_tree().root`. Before a second vehicle uses it, make `sun_toward` a global.
