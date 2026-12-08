# camera_first.tres — the FIRST PERSON camera

`ChaseProfile` for OPTIONS → DISPLAY → CAMERA → FIRST PERSON (`ControlOptions.CAMERA_FIRST`,
`--camera-view=first`), the user's ask on 2026-11-24: a camera at the car's front, with the car out of
the frame.

- `forward_m` 2.0 m ahead of the car's origin along its heading, against a body box 4.575 m long
  (`taxi.tscn`), so the anchor sits just inside the nose. `height` 1.1 m is about a driver's eye.
- `hide_target` true: `ChaseCamera` puts the car's meshes on `TARGET_LAYER` and leaves that layer
  out of the camera's cull mask. The car still casts its shadow and its lamps still light the road;
  skid marks, smoke, sparks and the light streak are top-level and stay in the frame.
- `distance` 0.05 m: the spring arm must not be zero (`ChaseCamera` asserts it), and the rig
  excludes the car's own body from its cast.
- `yaw_response` 30.0 against close's 6.0: a view from the nose that lags the heading looks like the
  head turning on its own. `follow_response` stays 40.0, so the anchor trails by 0.7 m at 104 kph,
  still inside the hidden body.
- `pitch_deg` -3.0: close to level, with a little road under the horizon.
- `fov_base` 60.0 with `fov_boost` 8.0, wider than the chase's 50 + 4: without the car in the frame,
  the FOV is the only cue for speed.

First trial values, set to be compared by driving, not measured.
