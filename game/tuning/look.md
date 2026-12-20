# look.tres — looking round while driving

Rationale for `game/tuning/look.tres` (`Q320`). `LookProfile`, read by `InputRouter` (what a key, a
stick or a drag asks for) and by `ChaseCamera` (how fast it follows). One look on every device;
steering stays the car's whatever the camera shows. Behind is `look_back`, never an angle here.

- `key_deg` 90.0: a held look key (`Q` / `E`) or the right stick at its end looks square to the
  side. A key is all or nothing, so this is a snap that `response` eases (the user's call,
  2026-12-20: an eased snap, not a sweep while held).
- `drag_deg` 150.0 over `drag_travel_px` 240.0: a drag from the taxi reaches the rear quarter in a
  thumb's sweep, 0.63° a canvas unit. The same drag on a desk's left mouse button.
- `back_enter_px` 140.0, `back_leave_px` 100.0: dragged that far DOWN it looks behind, on two bars
  like the handbrake pad's, so a thumb resting on one does not flicker.
- `max_deg` 150.0: the most any of them, summed with the handset's turn (`gyro.tres`), asks for.
  Each view then holds it to its own `ChaseProfile.look_max_deg`.
- `response` 10.0 /s: the camera closes on the look with a 0.1 s time constant, so a key's snap
  to 90° is most of the way in a quarter of a second. Apart from `yaw_response` (6.0), which is
  tuned for the lag of a chase through a corner.

Every number is a desk pick: the handset and a drive grade them (`P0-3b`).
