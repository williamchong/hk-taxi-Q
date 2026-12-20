# gyro.tres — the handset's motion as steering and as a look

Rationale for `game/tuning/gyro.tres` (`Q321`). `GyroProfile`, read by `InputRouter` where the
player switches on TILT TO STEER or TILT TO LOOK (OPTIONS → CONTROLS; `--gyro-steer=`,
`--gyro-look=`). Three motions on three axes of the screen, at right angles, so with both switches
on none moves another: the roll steers, the turn about the screen's upright looks left and right,
and the tip of the top edge looks up and down. Since `Q330` the steering reads the turn instead
(`steer_by_turn`), so one motion steers and looks.

Steer by roll, from gravity (absolute, no drift), where `steer_by_turn` is off:

- `steer_lock_deg` 35.0: the roll that is full lock. Past about 45° the picture is hard to read;
  under about 25° a hand's tremor is a tenth of the lock.
- `steer_dead_deg` 2.0: hands are never level.
- `steer_curve` 1.0: linear, as a stick is; the car's assists are tuned against a linear input.
- `flat_deg` 15.0, `flat_fade_deg` 10.0: a screen within 15° of lying flat has no roll to read, so
  the steering and the left-right look are nothing there and come in over the next 10°.

Steer by turn, from the gyroscope's rate about the screen's upright (`Q330`, a trial on the
user's ask: the look's own motion):

- `steer_by_turn` true: the turn steers. False is the roll above, whole.
- `steer_turn_lock_deg` 20.0, `steer_turn_lock_low_deg` 30.0, `steer_turn_lock_high_deg` 12.0:
  the summed turn that is full lock at NORMAL, LOW and HIGH. Less than the roll's, since a turn
  takes the screen off the eyes and a roll does not.
- `steer_turn_dead_dps` 0.5: under this is the sensor's drift. Far below the look's 4°/s: a slow
  turn the wheel does not count leaves it off the hand.
- `steer_turn_return_s` 20.0: the sum's way back to centre. A 3 s bend keeps 86% of its lock; a
  drift of 0.05°/s settles at 1°, inside `steer_dead_deg`. The look's 0.5 s would drop the wheel
  mid-corner, which is why the steering has a sum of its own.
- `steer_dead_deg` and `steer_curve` are the roll's, read on the summed turn.

Look left and right, from the gyroscope's rate about the screen's upright:

- `look_gain` 3.0: 30° of handset is 90° of view, so the screen stays in front of the eyes.
- `look_dead_dps` 4.0: a slower turn is a hand's shake and is not summed.
- `look_return_s` 0.5: the view is back ahead in about a second and a half, on every tick and not
  only while the handset is still (`Q329`: hands in a corner are never under 4°/s, so a return
  that waited for stillness left the view off centre). The sum of a rate drifts; this is what
  removes the drift, and it is why the handset gives a glance and never a held look to a side. A
  steady turn settles at rate × gain × this.
- `look_max_deg` 120.0: the handset alone stops short of the rear; behind is a press.

Look up and down, from gravity against a resting tip:

- `pitch_gain` 1.0, `pitch_dead_deg` 4.0.
- `pitch_up_max_deg` 20.0, `pitch_down_max_deg` 10.0 (the user's call, 2026-12-20): up to the
  towers, a little down to the road.
- `pitch_rest_s` 6.0: the resting tip follows the handset over six seconds, so a look up holds for
  a few seconds and however the handset is held becomes level.

Sensitivity (`Q329`; CONTROLS → TILT STEERING, TILT LOOK, each LOW / NORMAL / HIGH, NORMAL being
the keys above):

- `steer_lock_low_deg` 50.0, `steer_lock_high_deg` 25.0: the roll that is full lock. 50° is near
  where the picture gets hard to read, 25° where a tremor is a tenth of the lock.
- `look_low_scale` 0.6, `look_high_scale` 1.5: both look gains times this; the limits are kept.

Every number is a desk pick, and the signs are read off the engine's documented frame, not a
device: a handset grades both (`P0-3b`). On iOS the engine hands the sensors over in the device's
portrait frame and the router turns them (`Q321`).
