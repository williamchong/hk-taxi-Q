---
paths:
  - "game/scripts/traffic/traffic_system.gd"
  - "game/scripts/traffic/traffic_car.gd"
  - "game/scripts/traffic/traffic_parked.gd"
  - "game/scripts/traffic/traffic_knocks.gd"
  - "game/scripts/traffic/traffic_draw.gd"
  - "game/scripts/traffic/traffic_view.gd"
  - "game/scripts/traffic/traffic_kinds.gd"
  - "game/scripts/traffic/traffic_spawn.gd"
  - "game/scripts/traffic/traffic_parked_index.gd"
  - "game/scripts/traffic/traffic_plan.gd"
  - "game/scripts/traffic/traffic_lane_change.gd"
  - "game/scripts/traffic/traffic_follow.gd"
  - "game/scripts/traffic/traffic_give_way.gd"
  - "game/scripts/traffic/traffic_priority.gd"
  - "game/scripts/traffic/traffic_pose.gd"
  - "game/scripts/traffic/traffic_shared.gd"
  - "game/scripts/traffic/traffic_profile.gd"
  - "game/tools/verify_traffic*.gd"
  - "game/tuning/traffic.tres"
---

# The traffic — before marking work done

Moved whole out of the `signals` rule (`Q319`); the plan and the heads it obeys are there.

`tools/check.sh`, whole: never under `VERIFY_TRAFFIC=0`, which is for work elsewhere (`Q324`).
Paste the `verify_traffic` lines named below for both regions and joined, and a
throttle-route `draws` / `phys` with and without `--traffic=off`. A fleet-size or thinning change
also owes `game/tools/bench_traffic.gd --cars=40,60,80` with and without `--view=on` (a
measurement, not a gate).

- **A car moves only by `RoadRouter.moves_from` under `Profile.legal()`.**
- **RNG discipline**: one more roll on the traffic's `_rng` moves every later car and staged case.
  A taxi's licence and roof sign, a respawn's kind (`TrafficFleetMix.kind_for`) and a horn's pitch
  come off the id; `TrafficHorns`, `TrafficRouted` and `TrafficKerbside` roll their own `_rng`. A
  refactor across the parts is gated on byte-identical output.
- **Seeds**: `SEEDS` 7 / 4 / 23 drive the wandering fleet alone at `PEAK_HOUR`; it meets in a
  signalled junction on seeds 1, 2 and 8 (`Q182`). The camera drive is seed 7, the routed drive
  seed 23 over `ROUTED_RUNS` (`busroutes.md`).
- **A drive is centred on the mean of the region's signalled junctions**, or on the junction
  `RING_JUNCTION` (every signal drive) or `ROUTED_JUNCTION` (the routed one) names where the
  region is resident alone (`Q360`). A junction's id is its first node's and moves with any
  build that renumbers the nodes: a name no junction answers to fails the part.
- **Do not retune to clear a stand or an overlap**: not `give_way_look_m` or the keep-clear room
  (a Causeway Bay stand is a keep-clear chain ending at a parked pinch), not `side_clear_m`, not
  `INSIDE_M` (measured on one right-angle corner, 0.086 / 0.13 m), not `spawn_clear_m`. Probe the
  car's lane, the footprint's corners and the bend. `cars = 80` fails Causeway Bay: lower `cars`.

By `verify_traffic` line:

- `lights:` — amber is judged at `brake_max_mps2`, TO THE LINE (`to_stop + STOP_SHORT_M`).
- `crossing: mid-road` is two cars overlapping on two roads, neither turning. Two decks drawn over
  each other are the ETL's (`deck`, `Q306`). Two one-way roads at grade with no kerb between are
  `TrafficLanes` (`Q310`): the offside lane of each is not driven, `lanes_on` is the count every
  rule reads and the spawn's weight keeps `graph.lanes_each_way` (one roll). Its bar is two of the
  commonest kind abreast, on a plateau (1.8–2.4 m): do not move it to the fleet's widest (12 roads
  for 6, Causeway Bay's cars inside parked vehicles 23 → 297). `lanes:` names the roads and gates
  a car making for a shut lane; `meeting:` names each meeting's roads, lanes and kinds. A pair
  between the same two junctions, one each way, is read like two roads sharing no node (`Q360`,
  TIN HAU TEMPLE ROAD); a join position beside a bay is taken before the junction only where
  it keeps the car out of a shut lane and on its side of a two-way road (`_keeps_its_side`). A change
  owes the 18-seed table and the `setup` time. Gated at `MID_ROAD_MEETINGS` a drive. What is
  left is not a merge to file up (`Q323`): node 86 is a dead end to the traffic (e53, a real
  2.67 m street under the lane bar), and e555 and e556 are drawn side by side before node 491.
  Shutting a floor position beside a joining road was built and withdrawn there (Wan Chai −19 %,
  a car stood at e256's join every seed). Read a `meeting:`'s next road and lane before a rule.
- `crossing:`, `give way:` (`_give_way_gap`, `Q173`) — keep clear, then a car in the junction, then
  a free car coming that ranks first. A car in the junction never gives way, and a wait on a coming
  car is only on one held by nothing: keep both (the deadlock argument). A car turning into
  the car's own lane behind it is never waited on (`_joins_behind`, `Q303`), and the box rule
  counts only a HELD car past the join: over a car under way it cost 3–11 % of the distance.
  A car in by its TAIL alone is given way to for that tail, never for a turn it has not begun
  (`TAIL_STRETCHES`, `Q304`: a ring of four stood Causeway Bay's e196 all drive). Signalled is gated at 0,
  unsignalled printed. A car clearing the last junction is not excused its next line
  (`_past_stopping`) and carries BOTH turns in `_turn_path`. Over the centre line only on a
  give-way, which the line stages (`_oncoming_clear`, `_coming_over`): past a car coming
  where it keeps its own lane and leaves both half widths and `side_clear_m` (`Q301`). Asking
  for an empty lane stood a bus all drive on Causeway Bay's e7, 10 m wide.
  No wandering car is placed in the way of one already out (`_faces_one_out`, `Q360`). ⚠️ Open
  in `central` (`Q360`): GARDEN ROAD's two lanes in 3.41 m and HARCOURT ROAD's two exits side
  by side meet on seed 7; filing the latter stood a ring on JOHNSTON ROAD and was withdrawn.
- `lane:` — `lane_at` and `Hit.lane_centre` share `RoadGraph._lane_centre` (`_bent_dir` rounds an
  interior vertex). A lane change is DRAWN turned (`Q244`, `Car.steer`, `drawn_pose`): the body,
  the instance and the beam take it, `car.pose` and every rule keep the road's heading, so the
  seeded drives do not move. Do not fold the steer into `pose`. A grade is drawn the same way
  (`Q258`, `Car.pitch`), and a knock never folds it in: `_centre_of` reads the upright pose.
- `graph:` — a turn runs mouth to mouth (`trim_m`); a stub is crossed, never driven. The second
  witness (`_witness_move`, `Q267`) reads the graph, never the router: a check that asks
  `system.router` passes whatever the router dropped. `levels:` and `arcs:` say how much was off
  grade; the signal drives must take a ramp.
- **A turn is `TrafficTurns.turn_curve`, a cubic leaving along its road and arriving along the
  next** (`Q289`): never the chord, whose heading snapped at the mouth and swung a tail into the
  lane beside. A straight-on join with no whole lane clear takes the half-lane between two
  (`Q290`). A turn landing in another lane than its own was built and withdrawn (no gain).
  Past the join the car lies along its lane, so a parked vehicle there is reached by the road's
  `bend` alone, never a swing for the turn (`Q295`). Within `straight_deg` of turning back, the
  side is where the road out lies, never the angle's sign; a junction walk takes each stub move
  once. A join with no lane centre clear lands beside the parked row (`_join_out`, `Q298`): in
  its own way's lanes, never over the centre line, and only after the whole lanes and `Q290`'s
  halves. Paste the routed drive's `pinch:` lines for both regions and joined, and for a join or
  parking change the 18-seed table (`parked.md`, `Q299`).
- `queue:` — the lane is the turn's (left nearside, right offside); a lane change needs room to
  stop from the closing speed (`_lane_blocked`, `_moving_onto`); a car ahead on its own edge is as
  far as the road says (`_leads_on_edge`).
  A replan keeps a move only from exactly its lane (`Q270`): never `same_lane` there. Where no
  try is, the move nearest the car's lane stands, the first plan on a tie (`Q350`).
  Two lanes of one road bound for one lane of the next file up (`_bound_for_one_lane`), and
  `_merging` waits for a car off another lane of its own road (`Q300`). Filing up only near the
  mouth was built and withdrawn.
  A car STOOD in its turn into the mover's own lane is behind it, not beside it; one under way
  still blocks the move (`_lane_blocked`, `Q301`, `Q303`).
- `junction:` (`Q302`, the routed drive) — every wait followed to what it ends at
  (`_wait_root`), printed and never gated. ⚠️ A ring at a signal reads as a red while the light
  is red: check cars CROSS on the green before touching a timing (`Q304`). A junction change owes Causeway Bay's 18-seed table
  before and after.
- `_met_past_join` reads cars ON the road joined: `_cars_on` hands the cars bound for it too, and
  one behind the car on its own road, out past the same parked vehicle, stood the pair 82 s
  (`Q353`). It reads the car's whole row (`row_ahead`): where it is back in its lane and its
  farthest out on the way, never as it stands (`Q354`, a head-on on `central`'s e1).
- A move whose own box on its own curve crosses a vehicle standing past the join is not
  `join_clear` (`_turn_clips`, `Q354`: a minibus longer than its turn, Causeway Bay's e19 into
  e188). No margin and no hold: a wandering car re-picks, and `Q295`'s swing stays out.
- `ring:` (`Q305`, every drive) — no ring of stood cars lasts 20 s, read off `Car.waits_on`, which
  no light hides. A new reason to wait sets `_blocker`, or its rings are not seen. Never raise
  `RING_S` to pass: the ring's line names the cars and the roads. The 18-seed table runs
  `drive4` alone: run the other parts too, e75's ring stood only on the back streets.
- **Right of way between roads that share asphalt and no node is `TrafficPriority`'s** (`Q347`),
  six rules in one file, each but the last failing a gate when switched off alone:
  a turn is not begun across a vehicle (`in_the_way`); two lanes turn in file where their turns
  touch (`turns_brush`; bound for two roads only where the ways CROSS or the lanes leave nearer
  than the two bodies are wide, and then behind one already in its turn, `Q360`: following
  wherever two parting ways come close stood a ring 35 s on JOHNSTON ROAD); a queue at a merge waits behind where the other stream comes alongside
  (`merge_holds`, the `holds:` line: 6 / 1 / 13 for Wan Chai, Causeway Bay and `central`); no
  wait closes a circle (`waits_back`); a turn is not begun across the lane a car leaving the
  road joined turns into (`joins_across`, `Q353`: a hairpin's legs, LOWER ALBERT ROAD e213 into
  e214; asked of every committed car near, it moved Causeway Bay's drive2 onto a meeting on e46);
  of two stood abreast before a merge, each in the other's cone, the nearer its mouth goes
  (`leads_abreast`, `Q354`: CANAL ROAD FLYOVER e337 and e306 into e304; ⚠️ its gate is Wan
  Chai's seed 15 of the 18-seed table, no part of `check.sh` stands that ring). A new rule goes there, asks `waits_back` before it waits
  on a car, and owes the 24-drive table: every part of every region and the join, since each
  rule here first stood a ring or an overlap on a part the 18-seed table does not run. ⚠️ A
  hold moves where cars stand, never the painted line. What a rule reads every tick for a stood
  car is kept on the car behind a box test (2.5 to 3 times the tick without). Built and cut: a
  lane held back from a turn's path across it (no gate needed it, Wan Chai's mid-road
  overlaps 185 → 1,418 with it). Not built: zip order, major over minor.
- `parked:` — a parked vehicle is a car ahead that never moves, read off `ParkedLayer.is_standing`.
  A car with no way on ends its drive short of one lying across its own length
  (`shuts_the_end`, `Q359`): a cul-de-sac's lanes curl back over a kerb already passed, where
  a span along the road reads the vehicle as behind.
- `near:` — `near_cars` is what the near miss reads (`Q175`). `FareSystem` finds the system by
  `GROUP`, so `--traffic=off` leaves none.
- `wink:` — lamp bits ride `INSTANCE_CUSTOM.a` (8 / 16 indicators, 32 `ROOF_SIGN`, 64–256 the
  fade); the beat is `vehicle_lamps.tres`' through `wire_blink`. A shader change owes a day and a
  night frame and the `shader error` grep.
- `beams:` (`Q213`, `TrafficBeams`) — never a spot light (the 8-slot list is the taxi's,
  `beams.md`). A live car throws one beam, a parked vehicle none. A shader change owes a night
  frame against an oncoming car and a day frame.
- `view:` (`Q214`) — with no camera nothing is in view. Only the city hides a car
  (`CITY_COLLIDER_SUFFIX`). `spawn_seen_min_m` stays over the beams' `draw_m`. The `discard` is in
  the batched shader variant only; a change owes the forced dither frame (`fade_bits(0.5)`) on
  Mobile AND Compatibility.
- `thin:`, `spawn:` (`Q219`) — with no camera no car is thinned; a thinned car still moves and
  stops for a red; `thin_every = 1` is off. `_ids_near` hands cars in fleet order. The spawn's
  pick is one `_rng` roll over cumulative lane-metres (`_pick_spawn_edge`); a placement leaves the
  car behind room to stop (`_room_behind`).
- `licence:` (`Q183`, `Q200`) — a batch is sized once in `setup` and draws its first
  `visible_instance_count` (`_take_slot` / `_drop_slot`). Never hide a car at no size: it still
  costs its triangles.
- `hours:` (`Q186`, `Q198`) — `kinds` by hour and `fleet_by_hour` are TD's census, printed by
  `tools/traffic_census.py` (`traffic_census:` in the yaml): rerun it, never edit by hand. The
  fleet changes only by the ring; `cars` is the ceiling.
- `horn:`, `react:` (`Q178`, `Q185`) — a new kind owes a `horn_<kind>.wav`
  (`test_make_sounds.py`). A red does not count towards the wait. `react_to` answers a close call
  by `Award.passed` and a docked hit by `_taxi_gap`. Silent while the taxi is `parked`, which
  `verify_traffic` cannot see: owes a `--menu=on` run.
- `knock:` (`Q180`) — a knocked car is an obstacle at any heading and is skipped by every rule that
  reads a car's lane; once still it is a `Parked` footprint (`_stand_wreck`). It never reverses to
  recover. Stood `strand_clear_s` with no way on, it is retired where the camera does not see
  it (`Q364`), never in sight and never with no camera.
- **A car's height is the graph's** (`Q340`): on its edge `lane_at`'s, in a turn the roads it
  crosses (`_turn_heights`: the curve carries only its mouths' and sank a car 0.65 m at node
  172), knocked the nearest road's on its level. The curve and `turn_len` stay as they were.
- A staged `TrafficSystem` in a verify tool leaves with `free()`, not `queue_free()`.
