# camera_bumper.tres — the BUMPER camera

`ChaseProfile` for OPTIONS → DISPLAY → CAMERA → BUMPER (`ControlOptions.CAMERA_BUMPER`,
`--camera-view=bumper`), Forza's bumper view (`Q274`): a camera at the car's nose with the car out of
the frame.

- `mounted` true: fixed to the body, so it pitches and rolls with the car and the two response dials
  are unused (set only because `ChaseCamera` asserts every dial non-zero).
- `forward_m` 2.15 m: 0.10 m past the nose, which `make_vehicle.py` puts at z −2.05 (length 4.54 m,
  `body_offset_z_m` 0.2175). `height` 0.0 m is the car's origin, about 0.5 m over the road on a
  0.31 m wheel and 0.39 m of suspension.
- `look_back_m` 2.6 m: looking back cuts to the same lens on the rear bumper, 0.11 m past the tail
  (z 2.49).
- `look_max_deg` 90.0 (`Q320`): the lens turns square to a side where it stands; with the car
  out of the frame nothing of it comes in.
- `hide_target` true: `ChaseCamera` puts the car's meshes on `TARGET_LAYER` and leaves that layer
  out of the camera's cull mask, so no lamp or bumper edge pokes into the frame when the body pitches.
  The car still casts its shadow and its lamps still light the road; skid marks, smoke, sparks and
  the light streak are top-level and stay in the frame.
- `distance` 0.05 m: the spring arm must not be zero, and the rig excludes the car's own body from
  its cast.
- `pitch_deg` −2.0: nearly level, with a strip of road under the horizon.
- `fov_base` 60.0 with `fov_boost` 8.0, wider than the chase's 50 + 4: without the car in the frame,
  the FOV is the only cue for speed.

First trial values, to be compared by driving, not measured.
