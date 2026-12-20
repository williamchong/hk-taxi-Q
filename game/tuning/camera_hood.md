# camera_hood.tres — the HOOD camera

`ChaseProfile` for OPTIONS → DISPLAY → CAMERA → HOOD (`ControlOptions.CAMERA_HOOD`,
`--camera-view=hood`), Forza's hood view (`Q274`): a camera on the bonnet, looking over it.

- `mounted` true: fixed to the body, so the bonnet holds still in the lower frame while the city
  pitches and rolls with the car. A trailing anchor would slide the bonnet 0.7 m through the frame at
  104 kph (`follow_response` 40's `v / k`). The response dials are unused but non-zero for the assert.
- `forward_m` 0.95 m and `height` 0.58 m: 0.12 m ahead of the windscreen base (z −0.83 in
  `make_vehicle.py`) and 0.29 m over the belt line the bonnet sits at, so the cabin is behind the
  camera and 1.1 m of bonnet runs ahead of it to the nose at z −2.05.
- `pitch_deg` −4.0: the nose sits about 15° under the lens axis, inside the 58° FOV's 29° half
  angle, so the bonnet fills the bottom of the frame without crowding the road.
- `look_back_m` 2.6 m: looking back cuts to a lens 0.11 m past the tail (z 2.49) at the same
  height, facing the road behind. Turned round on the hood instead, the frame was the inside of the
  windscreen and roof.
- `look_max_deg` 60.0 (`Q320`): the lens turns where it stands as the driver looks to a side. At
  90 the windscreen and its pillar were half the frame, at 70 a corner of it; at 60 only the
  mirror's edge is in, and at 45 nothing was (frames at each, 2026-12-20).
- `hide_target` false: the bonnet is the point of the view.
- `fov_base` 58.0 with `fov_boost` 6.0, between the chase's and the bumper's: the bonnet in frame
  already says speed.

First trial values, to be compared by driving, not measured.
