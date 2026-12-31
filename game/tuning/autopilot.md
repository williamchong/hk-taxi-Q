# autopilot.tres

The scripted driver's numbers (`Q328`, `Autopilot`): a test driver for a repeatable lap, never the
traffic's and never a player's aid. Nothing reads this file unless `--autopilot=` is on the
command line. `--autopilot=fares` drives on the same numbers, and ends a route at `min_kph`
where a lap passes its stop at `arrive_kph`.

Every key is required: `autopilot_profile.gd` declares no defaults and `usable()` refuses a zero.
The values were set on the desk lap `verify_autopilot` drove before `central` — 3,218 m in 359 s
with the traffic off, to Times Square — and are first numbers, not a tuned driver: that lap
averaged 32 kph.

- `lap`: the Convention Centre's line (`wan_chai/f_004`, where a run starts) and the Lockhart
  Road stand (`wan_chai/f_005`): 3,822 m in 418 s with `central` resident (`Q347`), 378 s since the driver passes a post in its
  lane (`Q368`). It was Times
  Square (`wan_chai/f_012`) until then, 1,501 m each way on the player's network for want of a
  legal route. `central` carries Expo Drive round to the line, so a legal way back exists
  (2,606 m), and it runs LEIGHTON ROAD e263 into a pier of the Canal Road flyover at (941, 828),
  where the driver backed and rammed until the bar. ⚠️ A new lap is a new frame-rate reference:
  a handset log from the old one does not compare.
- `sample_m = 2.0`: the route's points. Shorter than a parked car, so one in the lane is never
  stepped over.
- `lookahead_s = 0.8`, `lookahead_min_m = 6.0`, `lookahead_max_m = 18.0`: the point steered at.
  Under 6 m the car hunts across the lane at a crawl; past 18 m it cuts a junction's corner into
  the kerb.
- `steer_gain = 2.5`: full lock at 23° of bearing.
- `lateral_g = 0.35`, `brake_g = 0.3`: well under the tyre's `mu` 1.0 on purpose. The driver is
  there to complete a lap, not to slide, and a slide is what moves a frame log between two runs.
- `top_kph = 60.0`, `min_kph = 12.0`, `arrive_kph = 30.0`: street pace, a walking-pace floor
  through the tightest bend, and a stop passed without stopping.
- `curve_span = 3`: a bend's radius read over 6 m either side. One sample either side read the
  lane's own jitter as a bend.
- `throttle_gain = 0.5`, `brake_gain = 0.5`: full pedal at 2 m/s off the speed wanted.
- `sharp_deg = 50.0`: past this the point ahead is beside the car, and it creeps round.
- `track_m = 30.0`, `replan_off_m = 12.0`, `arrive_m = 10.0`: how far ahead its own place is
  looked for, how far off the route means a new one, and how near a stop counts.
- `stuck_s = 6.0`, `stuck_move_m = 3.0`, `back_up_s = 1.5`: six seconds inside three metres is
  stuck; it backs up once, and is reset on the second.
- `stuck_tries = 3`: on the fares route, a customer the car has stuck on three times is left for
  another, since the same route would be planned a fourth time. Seed 3 stood 600 s without it.
- `parked_clear_m = 2.4`, `pass_lead_m = 12.0`: a parked vehicle within 2.4 m of the lane's
  centre is in it (half the taxi, half a van and a margin); the move a lane out is eased over
  12 m either side. The first lap without it ended behind a parked car on Marsh Road.
- `post_clear_m = 1.3`: a post within 1.3 m of the lane's centre is in it too (half the taxi and
  a margin), and is passed the same way (`Q368`). The lap is 378.4 s at 1.0 and 1.3 and 379.3 at
  1.6, against 419.3 without: the signal post on the kerb build-out where STEWART ROAD e512
  meets Hennessy Road stood the car four times.
- `follow_look_m = 30.0`, `follow_half_m = 1.5`, `follow_gap_m = 7.0`, `wait_max_s = 25.0`: the
  moving vehicle ahead. 7 m is centre to centre, a bus's half length and the taxi's. After 25 s
  the vehicle is taken for one that will not move — a knocked car never does — and is passed like
  a parked one. With traffic on the lap takes 542 s and one reset.
- `follow_every_s = 0.1`, `replan_every_s = 1.0`: how often the road ahead is read (the near
  miss's own query), and the least between two plans for a car off its route: each is two
  searches and the route's every point asked of the parked layers, a long frame in a frame log.
