# camera_far.tres — the FAR camera

`ChaseProfile` for OPTIONS → DISPLAY → CAMERA → FAR (`ControlOptions.CAMERA_FAR`, `--camera-view=far`),
the user's ask on 2026-11-24 to compare three framings. `camera.tres` stays the CLOSE one and the
default.

- `distance` 10.0 m and `height` 2.0 m against close's 6.0 and 1.0: the car reads smaller and the
  road ahead shows over its roof.
- `pitch_deg` -12.0 against -6.0, so the car stays at about the same height in the frame from the
  higher anchor.
- Everything else is `camera.tres`'s, so the two differ only in where the rig hangs: the same
  follow and yaw response, the same FOV and its boost.

First trial values, set to be compared by driving, not measured.
