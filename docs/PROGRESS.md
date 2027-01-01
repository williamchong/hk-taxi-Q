# Progress

Live state only: what is in flight, what is owed, what is at risk, what was last measured.

- Task definitions and acceptance → `PLAN.md`.
- Why something is the way it is → `decisions/<ID>.md`, keyed by the `Q` or task ID.
- What happened when → git.

Keep rows to one line. A row that needs a paragraph belongs in its `decisions/` record.

---

## Current status

- **Phases 0–1:** complete.
- **Phase 2:** the gate waits on hardware, not software. `P2-4` (touch) and `P2-6` (perf) need
  `P0-3b`'s floor handsets (A13, Adreno 618). iOS is built and sent by `tools/ios.sh` (the iPhone
  Air, TestFlight, the App Store; store listing in `fastlane/`). Android is a signed AAB from
  `tools/android.sh` on Play's closed test; players' handsets have run it, with the faults in the
  risk register.
- **Phase 3:** all four builds are built ahead of their reviews.
  - `B2` (reads as Hong Kong) shipped; `P3-9a` recognised Wan Chai from geometry alone.
  - `B1` (one fare): router, TD's tariff, fare HUD, street hails, minimap with route line.
  - `B3` (streets alive): parked roster, signals, 60 AI cars by the hour, routed buses and
    minibuses, trams, horns, push on impact.
  - `B4` (a game): skills, penalties, air, the style combo, 特更 / 兜風 modes, the 成績表 and record.
  - The car is a per-wheel tyre model on a spec sheet at pace 2.0 (`Q152`, `Q153`, `Q156`). The day
    runs to night and round again (`Q160`, `Q222`, `Q225`), a clock minute a second (`Q233`).
- **Phase 4:** `P4-1` done; the 15 tunnels stay shut. **Phase 5:** all built but `P3-1b` and
  `P5-14`; `P5-8` (content) owes its drive and release. The runtime holds `wan_chai`,
  `causeway_bay` and `central` across two seams; `mong_kok` and `sha_tin` are built for
  measurement and their far versions, `tsim_sha_tsui` for its far version alone.
- **Phase 6:** `P6-1` (menu, options, credits and licences, pause, RESET CAR) built early;
  `P6-2` saves the run in play for CONTINUE (`Q253`).
- **Phase 7:** `P7-1` 🟡 the landing page in `site/` is live at `hktaxiq.williamchong.cloud`
  (`Q334`, `Q337`), counting taps and sections with campaign-tagged store links and a player's copy
  (`Q369`). The App Store button links to the live page; Google Play reads "coming soon" while it
  is in closed testing. Owed: `store_click` marked a key event in the stream; the third district
  on the page once 1.1.0 is released.
- **`central` (`P5-8`) 🟡 resident, built as 1.1.0, not released.** West of Wan Chai: 917 owned
  edges, 96 tiles, folded into the pair with 48 foreign copies matched and 0 unmatched. Its
  records are `Q346`–`Q359`; the traffic's right of way is `Q347`'s module.
  - Owed, the user's: the hand drive (TestFlight `1.1.0-2612311022`, Play internal
    `1.1.0-29978546`), the drive of the Pedder Street and LUNG WO ROAD underpasses (`Q351`) and the
    pick of their lights (`Q352`), the pick of landmarks from the frames (`Q356`).
  - Open, each the user's call: the `e749` wall (`Q355`), 48 steps in the road surface (`Q349`,
    `Q353`), 28 level-0 edges under one lane, `e651`'s 57 m merge hold (`Q347`), and `Q360`'s
    narrow edges (`central` `e457`; PAK FUK ROAD and `e89` in `causeway_bay`).
  - Surveyed: façades 709 of 746, signboards 668 of 734 drawn.
- **North to 22.289 (`P5-8`, `Q360`, 2026-12-31) 🟡 built.** All three regions reach the
  harbour's edge, each 1650 × 1440 m in 11 × 10 tiles, and every z in them is 553 m greater.
  `join.reach_m` is 901, level −2 exists and is shut, Fortress Hill is a station. The two `central`
  drives the new streets turned red are fixed (`ca1816c4`) and `check.sh` passes with the three
  resident (2027-01-01). The scripted lap starts at the Lockhart
  Road stand: 3,822 m in 378 s on the desk under a 410 s bar (`Q368`); on the iPhone Air p95
  11.01 ms, 20 frames over 16.7 ms and none over 33.3. Open: one `join_seam` node each side of
  `central` / `wan_chai`'s line. **Owed:** the user's hand drive.
- **The handset drive's six faults (`Q362`–`Q367`, 2026-12-31) 🟡 five fixed.** A kerb's lip has
  an outer face, a tram rail is eased off the lip, the minimap carries a divided road through its
  junction, a knocked car with no way on is cleared out of sight after 20 s, `central` has its sea
  and quay, and a wall or slab hanging over the pavement is stood on it (the Golden Bauhinia's
  base; `Q365`'s census 0.6 to 1.5 m up: 19 / 34 / 75 objects → 1 / 7 / 2). Owed: the user's frame
  of a Central pier (not matched). Left on purpose: Causeway Bay's 0.40 m class.

**Owed next**

- The user's drive of nearly every 🟡 row below; the largest are one fare start to finish (`B1`), a
  whole shift to 交更 (`P3-74`), a night drive (`P3-69`), and the touch scheme on a handset (`Q238`,
  `Q239`, `Q230`, `Q241`, and `Q251`'s spin or slide, the spin now raw at `spin_curve` 1.0;
  `Q255`'s wheel arrows lit amber on the side turned, from any input; `Q276`'s CONTROL SIZE). Also a look at traffic
  changing lanes: it is drawn turned 6–7° now (`Q244`), and on a slope it is drawn pitched
  (`Q258`); its wheels turn as it rolls (`Q279`); through a junction it rides the roads it crosses
  rather than sinking under a crest, as a knocked car rides the road it slides onto (`Q340`).
- `P0-3b`: FPS on an A13, an Android build, then `P2-6` and the handset re-take of `traffic.tres`
  `cars`.
- The Phase 3 gate: `P3-9` is marked passed and the user calls the driving fun (both
  2026-12-20); 60 fps on the device floor is still owed.
- Not started: `P3-1b` (with the new regions), `P4-5`, `P5-14`.
- Known gaps: signal heads at 16 of Wan Chai's 72 staged junctions and 7 of Causeway Bay's 21 (read
  before `Q360` moved the bounds) do not show every stage (`P3-3e`): 12 for want of a published post, 11 for a post refused, most
  on a stub inside the junction (`Q343`); a new driver cut (below).

**Driver artefact.** Host: <https://williamchong.itch.io/hong-kong-taxi-q>. The last named cut is
`r5` (`build/hk-taxi-q-p39a-r5-itch.zip`); it predates `P3-26` onward. Rules for any cut
(`decisions/P3-9a.md`, `Q77`):

- One new name per cut, never an overwrite.
- Re-export before packing (`tools/export.sh web`); never pack what a measurement left in
  `build/web/`. Nothing in the repo builds the itch zip.
- Re-check "0 console errors" on every cut; `check.sh` cannot see that class.
- The embed needs itch.io's "SharedArrayBuffer support" toggle.
- The console's `signs:` count minus `signs.json.triangles` must equal `text_plates × 2`.

### Task board

⬜ not started · 🟡 built, the user's drive / look / review owed · ✅ done · 🟢 closed by verdict ·
🚫 built, withdrawn · ❌ no-go. A clause names only what is owed beyond the drive, or the blocker.
A count in a row is the two regions' as read before `Q360` moved their bounds; the Metrics
table below holds the current ones.

Done tasks are listed in [`PLAN_DONE.md`](PLAN_DONE.md), not here. Still owed on them:

- Phase 3's (`P3-24` … `P3-3e`): the `B1` drive; a press of SAVE RESULT on the web build; the
  minimap's web clip frame; the outline's handset frame time; the user's calls from frames on the
  minimap's compass letters (`Q361`).
- Phase 5's: the drive across the seam (`P5-9f`).

Phase 0–2

- `P0-3b` 🟡 Mobile device build — owed: FPS on an A13, Android. The iOS simulator cannot run it
  (the 4.8 template's simulator slice is x86_64 only).
- `P2-4` 🟡 `InputRouter` — touch drives four of six actions (`Q97`), the handbrake a pad beside the
  pedals drawn as a bar (`Q291`, `Q292`); the handset's motion as steering and as a look, with
  RECENTRE and two sensitivities (`Q320`, `Q321`, `Q329`), the turn steering in place of the roll
  on trial (`Q330`); the first PLAY's setup page puts TILT in front of a new player (`Q322`). Every
  `touch.tres` value is a desk pick; needs `P0-3b`. Owed: a handset drive of all four switch
  combinations, the sensor signs on a device, the flat-handset notice on the HUD, the setup page
  seen on a handset, and a web build's sensors (the engine reads none). The router corrects the
  portrait frame the engine hands iOS, to be removed when the engine is fixed.
- `P2-6` 🟡 Performance pass — `--perf-log=<s>` built; the phone's app at 0.75 scale and MSAA 2x
  (`Q236`); the tramway in plan cells (`Q284`); the paint's shared-material cells merged at load
  (`Q285`); the traffic batches drawn only where the camera sees a car or its shadow (`Q286`);
  owed: the A13 floor, Android, the railings in motion.

Phase 3 — `B2` and the road

- `P3-9a` 🟢 Recognition round 0 — recognised; stopped by the blocked bridges (`P3-9a′`).
- `P3-6` 🟡 Hero buildings — HKCEC reviewed; Central Plaza unjudged; three not built.
- `P3-7` 🟡 Window-band shader. `P3-10` 🟡 Ground surface — buries the carriageway on hill streets
  (`Q24`).
- `P3-11c` 🟡 Body shader. `P3-11e` 🟡 Front lamps. `P3-11f` 🟡 Roof sign. `P3-48` 🟡 Hire state on
  the car.
- `P3-12` 🟡 Road markings on the ribbon — the shader's lines are off (`Q132`).
- `P3-14` 🟡 Tramway as geometry. `P3-15` 🟡 Turn arrows.
- `P3-27` 🟡 Crossing paint shipped as `P3-35g2`; footway extent and look-right glyphs are
  candidates (`Q101`).
- `P3-31` open item: lamps, signs and railings do not refuse a foot under a level-0 cap.
- `P3-32` ✅ Paint arm; the carve-wall arm is not taken (`Q104`) — never by widening the carve
  prism.
- `P3-33` 🟡 Level-0 road as the carriageway region — `a`–`c`, `e` built, `d` superseded by
  `P3-35e`; `f` (the user's drive) open.
- `P3-34` open items: no `RM1002`/`RM1003` side checked against Street View; zigzags unbuilt.
- `P3-35` ✅ `a`–`g3`, `h` built — `h`'s drive owed. `P3-35g4` 🚫 lane count hosted on the drawn
  ribbon: 82% / 75% agreement against a high-80s bar.
- `P3-67` 🟡 Lamps as a `MultiMesh` per 300 m cell. `P3-68` 🟡 Fences and railings collide.
- `P3-69` 🟡 Day to night — owed: the handset's frame time.
- `P3-70` 🟡 Light tail — owed: the look pick from `build/driver/tail_sheet/sheet.png`.
- `P3-82` 🟡 Taxi at a die-cast's detail — owed: the headlamp spots sit 16 cm above the moved
  lenses. Tail clusters, grille and front lamps redrawn against photographs and two die-casts
  (`Q245`, 2,154 triangles) — owed: the user's look.
- `P3-83` 🟡 Posts collide — owed: `phys` on the throttle route.
- `P3-108` 🟡 Posts break (`Q288`): a lamp column or sign pole hit at 25 kph or more falls with its
  faces and pool, the taxi losing a plastic hit on 140 / 25 kg — owed: the user's drive.
- Refused lamp columns keep their pool of light (`Q344`) — owed: the user's night drive, and the
  handset's frame with up to twice the pools.
- `P3-84` 🟡 Detail lines on vehicles — owed: the weight pick (1.2 / 2 / 3 cm), a night frame.
- `P3-85` 🟡 Roster at die-cast detail — owed: the box lorry's share of moving traffic (parked only).
- `P3-87` 🟡 Pressed panels. `P3-88` 🟡 Tram doors and lamps.
- `P3-100` 🟡 The far shore, a far version per region (`Q249`), floodlit at night (`Q252`) — owed:
  the handset at night.
- `P3-101` 🟡 The waterfront (`Q250`): iB1000 pedestrian lines as ribbons, the ground cut to a quay
  along the published sea wall, the land beside the harbour drawn where no tile is — owed: the
  user's pick of the line tone (`build/driver/tone_sheets/`), the handset.
- `P3-103` 🟡 Signboards (`Q260`, `Q335`): BD's registered boards coloured from their photos, lit
  and neon-edged at night, two authored LED screens; the lettering is off on the user's call
  (`text.lettered: false`) — owed: the user's look, the handset, the screens' heights.
- `P3-107` 🟡 MTR exit portals (`Q269`) — owed: the user's look, the station colours still guessed
  (`Q356` sources three by name), the handset's frame time at a station.
- `P3-106` 🟡 MTR exits as destinations (`Q268`) — owed: the user's fares driven to an exit.
- `P3-105` 🟡 Overhead direction signs (`Q265`): Wan Chai 9 of 18 drawn before `Q360` — owed: the
  user's look and drive, the PCK, the handset, the scale on more than two boards.
- `P3-104` 🟡 A pointer over every fare ring (`Q261`; `guide.tres` `pointer_*` are first guesses) —
  owed: the user's pick of size and height, the draw delta against `--hud=off`.
- `P3-102` 🟡 A Star Ferry moored at Wan Chai Ferry Pier (`Q254`) — owed: the user's look and
  amplitude pick, the PCK, a night frame.
- `P3-99` 🟡 Glossy, inked vehicles (`Q248`); the city's line draws their outline and stays black
  at night (`Q275`) — owed: the handset, the web build.
- `P3-98` 🟡 Roadside planters (`Q247`) — owed: the user's drive into one.
- `P3-93` 🟡 Stop furniture: flags at bus and minibus stops, tram shelters on solid posts
  (`Q242`; sizes the user's pick) — owed: his drive into a pole and a shelter post. `P3-96` 🟡 its
  cost (9 draws, 2.30 MB of PCK) — owed: the A13 floor and Android.
- `P3-92` 🟡 Stand signs: `TS324` taxi stand, `TS322` / `TS323` minibus stand, `TS3643` pick-up
  (`Q242`) — owed: the user's look.
- `P3-89` 🟡 Stop and stand paint, `P3-91` 🟡 its legends (`Q242`) — owed: the user's look, the
  handset.
- `P3-21` 🟡 Road lettering (`Q262`, reopening `Q65`): TD's `CENTRAL 中區` strings in Noto Sans HK
  (259 of 274 in Wan Chai before `Q360`) — owed: the user's look and weight pick, the handset, the
  PCK.
- 🚫 `P3-7a` (withdrawn, `Q102`), `P3-17` (returned as `P3-3e`, `Q173`).

Phase 3 — `B1`, `B3`, `B4`

- `P3-1a` note: four pickups are stranded by one-way exits off the map (`wan_chai/f_017`, `f_018`,
  `f_020`, `causeway_bay/f_001`); only `Q6` reopens them.
- `P3-86` 🟡 Street hails and a measured par (`Q203`).
- `P3-3` 🟡 Traffic — `a`–`c`, `e`, `f1`–`f3`, `g` built; owed: the handset re-take of `cars`,
  whether `is_routable`'s bar is a lane or a vehicle (`P3-33e`). Seeds 1, 2 and 8 meet in a
  signalled junction (`Q182`).
- `P3-3d` 🟡 The player's red — counted, never paid or docked until something enforces it (`Q181`).
- `P3-2a` 🟡 Near miss, parked and moving (`Q161`, `Q175`).
- `P3-71`–`P3-73`, `P3-75` 🟡 Parked roster — finding: the fill's lane-room bar does not count a bay
  on the far kerb.
  A vehicle stopped on its hazards runs its head lamps and tails as a moving car does (`Q325`,
  2026-12-20); night frames before and after on Wan Chai's e584 lay-by, no handset frame.
  The rear plate is lit with a car's lamps (`Q327`, 2026-12-20); owed: the user's eye on
  `plate_glow`, a handset frame, a Compatibility frame of a batched vehicle.
- `P3-4` 🟡 Trams — owed: the handset's cost. Push on impact (`Q180`) 🟡.
- `P3-8` 🟡 Taxis in the traffic — owed: minibus behaviour.
- `P3-78` 🟡 Routed buses and green minibuses — owed: the frame cost.
- `P3-79` 🟡 The taxi's sounds — owed: the user's ears, the PCK cost.
- `P3-97` 🟡 The driving music (`Q246`): four beds by the hour, six layers by the combo's count, MUSIC on SOUND — owed: the user's drive heard (`bed_db`), the web build, a handset, the PCK cost (3.01 MB imported).
- `P3-49` 🟡 Skills, the receipt, the passenger's face. `P3-50` 🟡 Penalties — owed: a crash-tier
  hit on the street.
- `P3-51` 🟡 Air and the eight jumpable ramps — the flyover parapet band stays off (`Q147`).
- `P3-53` 🟡 Drift bars — owed: the kerb slide at speed, the tap under 30 kph.
- `P3-54` 🟡 Real technique — the lifted flick stays under the threshold on the `mu` 1.0 car except
  at 63 kph; which fails to work is the user's call.
- `P3-55` 🟡 Power-on corner — `turn_drive_cut` 0.5 is provisional.
- `P3-56` 🚫 Drift assist as a setting — dropped; one car, no automatic countersteer.
- `P3-57` 🟡 Tyre marks and smoke. `P3-58` 🟡 Drift sparks — owed: the colour and tier pick.
- `P3-61` 🟡 Overspin — open: `turn@off` at 63 kph 8° over its bar.
- `P3-62`, `P3-63` 🟡 Pace 2.0 — owed: the game's bars re-read at the pace; the LSD deferred.
- `P3-65` 🟡 Outline answers the car.
- `P3-74` 🟡 Two modes — owed: a full shift. `P3-76` 🟡 成績表 and record — no red-light row.
- `P3-81` 🟡 A free drive's REPORT.
- `P3-2b` 🟡 Style combo — `combo_gap_s` 2.5 is a guess; the fare combo is unbuilt.
- `P3-5b` 🟡 Safe areas and touch layout — the one-handed layout dropped (2026-12-20).
- `P3-9` 🟢 Authenticity round 1 — marked passed on the user's call, 2026-12-20.

Phase 4–6

- `P4-1`, `P4-2` ✅ (`Q15` closed). `P4-3` 🟡 ramp traversal (`Q264`): 0 of 29 Wan Chai and 0 of 5
  Causeway Bay open level changes step over 0.15 m on the drawn road (was 10 of 30, worst 0.87 m);
  `e425` closed — owed: the user's drive over nodes 269 and 369. `P4-4` ✅ (`Q267`): every routed
  arc read off the graph alone, 60 of 1,077 off grade in Wan Chai and 9 of 314 in Causeway Bay;
  the seeded drives take 12–41 level moves each. `P4-5` ⬜ — streaming distances and LOD0's cell;
  its before and after is the scripted lap (`--autopilot=lap`, `Q328`: 3,218 m in 359 s on the
  desk, held by `verify_autopilot`).
- `P5-8` 🟡 Content — `central` is resident and built as 1.1.0; what it owes is in the summary
  above. `P3-1b` ⬜ Cross-harbour and long haul — out of Phase 3, with the new regions. `P5-14` ⬜
  Textures as an option on tiles.
- `P6-1` 🟡 Start menu, options, credits, pause; free mode's hour picked at FREE and on its pause (`Q266`); Android's back pauses, steps back, and leaves from HOME or a REPORT (`Q294`) — owed: that back on a handset (`P0-3b`).
- `P6-2` 🟡 Saved run and CONTINUE (`Q253`) — owed: a handset kill mid-fare and its resume.
- `P6-3` 🟡 Anonymous usage events to PostHog (`Q256`; `Q278`'s run and build properties, `Q326`'s
  frame rates, `Q339`'s `run_frames` every 60 s and as the app leaves) — owed: a played run's
  `run_started` / `fare_*` / `run_ended` with `Q278`'s properties seen from a stamped build on iOS,
  Android and the itch.io build; `run_frames` seen with a `run_id` (its menu-only sends were fixed
  in `FrameTally` after the 2026-12-25 read); the App Store privacy label and Play's Data Safety
  form; a privacy policy URL; the PCK delta.

---

## Questions

Every record is `decisions/<ID>.md`. A question closes here and there in the same
change. Closed questions are not listed here: see the index, `DECISIONS.md`.

### Open

- `Q6` Does the region need Central? Built and resident (`Q346`); the drivers' answer is open.
- `Q13` Nothing ramps between levels in the source. Left: the 15 bores — needs a vertical
  instrument, not a wider `levels`.
- `Q14` Stands carry operating hours `P1-5` discards. Deferred.
- `Q19` Solid geometry in the carriageway. Left: the building half, a drive of `e99` and of
  `e207` (carved 2026-11-18), the carve-wall arm (`Q104`), and a drive of Causeway Bay's Tung Lo
  Wan Drive ramps (e8, e46), re-heighted and carved 2026-12-22 on a player's report (`Q336`): a
  seam along the centre line and a ragged outer kerb are left. The slab an area drew from a
  ramp's deck to the street beside it is laid flat (`Q338`); `tools/road_slabs.py` holds what
  still stands, 10 places in Wan Chai and 25 in Causeway Bay: none a slab hung from a structure,
  one a kerb that climbs 1.1 m from under the Tung Lo Wan Drive ramp back to its deck.
- `Q21` Should level −1 be drawn at all? 11 of 30 ends clipped at the region boundary. The bores
  open at both ends are driven (`Q351`, five in `central`); the question is the rest.
- `Q22` Off-grade carriageway hangs past its structure; no width rule reaches the rest.
- `Q24` The road is a plane and the ground is not. Three mechanisms, none assigned
  (`ground_clearance.py`).
- `Q30` Shipped façade palette exceeds `ART_DESIGN.md`, on purpose; `strength` cannot fix it.
- `Q341` Causeway Bay's façades surveyed (2026-12-23, the user's question about the Central
  Library): 539 of 549 buildings carry a measured colour, was 47. Open: the user's look at the
  library, an ochre tower over an orange podium at strength 3.0; `ring_weights.py`'s warm bin
  re-derives 0.45 / 0.21 / 0.34 against the shipped 0.46 / 0.18 / 0.36, not moved.
- `Q343` The signal heads' 23 short junctions, traced (2026-12-24); posts of pedestrian codes
  alone no longer stand as vehicle heads (Wan Chai 368 to 310, Causeway Bay 64 to 59, no stage
  lost). Open: the user's call on `ANGLE` for the posts the kerb's side refuses (61 of 72
  junctions against 56, about one head in six on another stage's light), and on the 12 the
  survey leaves short.
- `Q31` The value range has an empty middle; needs a sky-visibility bake. `Q39` (`wall_sky_tint`
  uniform) is free once that exists.
- `Q35` Per-building material draw gives a salt-and-pepper skyline. Candidates: spatial hash,
  block join, accept.
- `Q62` Sign facing is derived and ungraded.
- `Q115`, `Q116` Props and the two-region seam: built; a stub across the seam joins nothing.
- `Q120` Scaling numbers extrapolated from Wan Chai (`P4-5`).
- `Q315` `sha_tin` / `mong_kok` graded by the road tools (2026-12-19). Open, each its own task:
  off-grade (`overhang` 80.0 % and 54.4 % against 11 %, 12 and 9 edges with no structure under
  the centreline, level 2 unmeasured), Sha Tin's `ground_clearance` (6.66 % against 3.5 %) and
  `node_step` (3 of 18), and 7 and 22 level-0 edges under the lane bar with no carve licence.
- `Q121` Mesh contract vs a DCC workflow: `P5-14` left.
- `Q122` Two one-line calls for the user: the far-tier occluder (culls nothing, 4.63 MB) and a
  web bundle without occluders.
- `Q126` Stacked arrows on two-way streets: C (lanes painted 2.7–2.9 m) and D (tram reserve in
  the width) each need a decision.
- `Q135` Which deck's paint where two decks cross (Sha Tin).
- `Q179` A drift holds 30 s on the pad and under 2 s on the street, so it is not capped; reopens
  on any open space.
- `Q181` Traffic-law penalties (red light, bus lane, double yellow) wait for an enforcer; no task.

### Picks owed by the user on built work

- `Q154` spark colours and tiers · `Q196` ink weight · `Q235` dawn / dusk / morning strength · `Q213`
  headlamp beam loudness · `Q229` whether RESET CAR costs anything · `Q208` a slang rank ladder ·
  `Q234` glazed or open upper tram leaves · `Q220` steering curve 2.0 against 1.5.
- `Q237` leaves the signal heads untested against junction asphalt. `Q226` is unseen in a browser.
  `Q233`: a best set on the 5-minute shift still stands.
- `Q115` was amended on 2026-11-22: the at-grade outward-only clamp is one `Ribbon.register` for signs,
  stops, signal posts and lamps off a deck, with a byte-identical rebuild. Owed: the user's yes, or a
  revert of `f34b6ec7`.

Owed or open on a built record, one line each; a built record that owes nothing is in the index
alone:

- `Q323` the meetings at node 86 and node 491: the user's call on the lane bar (`P3-33e`).
- `Q318` store builds on Godot 4.8: the user's hand drive of a 4.8 build (the iPhone Air's
  scripted lap ran on 1.1.0, `Q360`).
- `Q319` the docs and the largest files cut down: the user's read of `docs/RULES.md`; a handset look
  at the HUD and the menu in both languages; his call on the traffic tick's 4.6–4.9 % cost.
- `Q311`–`Q314` a third region's road handling: a 2×2 block of regions is refused at the roads
  stage.
- `Q310` an offside lane that is a road's coming the other way: the load on a handset (0.11 s on
  the desk).
- `Q295` joins beside parking: rows on opposite kerbs a few metres apart read as one wall, e158's
  edge-out is held by a car turning in behind, and a blocked right turn has no nearside landing.
- `Q291`–`Q294` the touch handbrake's pad, bar, enter distance and side, and Android's back: the
  handset (`P0-3b`); a new player's read of the bar.
- `Q285`, `Q286` the paint's merged cells and the traffic batches' cull: the load and the gain on a
  handset.
- `Q281`–`Q283` the menu's finger highlight, OPTIONS' pages and HOME: the user's hand on a handset,
  frames in both languages.
- `Q280` headlamp beams on the lenses: a night drive in each view, a handset frame.
- `Q274` camera views FAR, NEAR, HOOD and BUMPER, first trial values: the user's drive of each,
  handset frames.

### Residue inside closed questions

- `e257` paints 2.45 m inside its own bracket; a lane count cannot vary along an edge (`Q113`,
  `Q114`). `e333` / `e504` count three and paint two (`Q130`).
- Single stations where HyD's polygon touches the centreline at a node (`Q131`). The seam's
  0.62 m overlap strip (`Q129`). The street borrow for unread widths (`Q127`).
- 52 `RM1001` refusals need coverage-based hosting (`Q118`).
- `ISLAND EASTERN CORRIDOR`'s stub `e425` still stands +6.0 m over node 388: an uncovered edge open
  at one end keeps the flat offset (`Q257`).
- 9,779 triangles a run hit `MAX_SUBDIVISIONS` in `clearance` (`Q51`).
- Speed-limit signs (73) on hold (`Q65`); deviation boards ship on an ungraded assumption (`Q66`);
  the sign survey's plate box and `_plate_box` disagree on 10 of 21 faces (`Q68`).
- `verify_traffic`'s `drive4` is 82–100 s under `check.sh`'s pool against the 58 s its tool records;
  owed a timing alone on a quiet machine (`Q324`).

### Traffic beside parking and at junctions: residue and the plan (`Q296`–`Q310`)

As of 2026-12-19, on 18 routed seeds (`parked.md`), with `Q310`. The user's five go items are
done: `Q305` and `Q306` and `Q307` built, `Q308` and `Q309` measured and not kept.

| | metres driven | stops served | stood 30 s | signalled / unsignalled / mid-road meetings |
|---|---|---|---|---|
| Wan Chai | 1,338,903 | 117 | 0 | 2 / 0 / 4 |
| Causeway Bay | 851,990 | 61 | 0 | 1 / 1 / 0 |
| joined | 1,026,970 | 168 | 0 | 2 / 1 / 2 |

Residue:

- **Causeway Bay's waiting** ends at a red 60 %, a car under way 18 %, traffic with priority
  13 %, untraced 5 %. `cars = 60` is the user's (`Q219`).
- **Lai Yin Street's light** (Causeway Bay e196): 10 s more green drives 8.6 % more metres and
  serves 4 more stops, and puts cars inside parked vehicles on 7 seeds against 2 (`Q309`).
- **A long vehicle's turn sweeps a parked vehicle**: 23 car-ticks on 2 of 18 Causeway Bay
  seeds on e128 and e179, more and on more roads with more traffic moving. Axle steering did not
  help (`Q308`), and every vehicle swept is a published bay, which the stage does not refuse
  (`parked.md`): no refusal there.
- **Cars meeting**: 13 over 54 drives. Mid-road, each printed by `meeting:`: Wan Chai's 4 are
  e682 / e195, Wan Chai Road and Canal Road West closing on node 86 (seeds 3, 11, 13, 15); the
  joined drive's 2 are e556 / e555, Hysan Avenue and Lee Garden Road closing on node 491 (seeds
  12, 15), uncovered by `Q310`. Traced (`Q323`): neither is a merge to file up. Node 86 is a
  dead end to the traffic: its road out e53 is a real 2.67 m lane, under the 3.2 m lane bar
  (`P3-33e`). At node 491 the two roads are drawn side by side for 26 m before the node, where
  the street joins them at a give-way line; shutting e555's second position was built and
  withdrawn (Wan Chai −19 % of its metres, the pair still meeting).
- **A car turns in behind one still under way and stands in the box when that one stops**. The
  box rule was built twice and withdrawn on its cost (`Q303`).
- **A 12 m bus enters a short link only when no car waits on it**: the 32–42 m links from e7 to
  e160 leave 14–19 m between the mouth and the next line. Waiting outside is the user's no.
- **`Q182`'s signalled merges**: on hold until the residue above is read again.
- **Published bays alone under 2.4 m**: Causeway Bay e11, e10; Wan Chai e115, e44, e158. Left
  by `parked.md`'s rule.
- **The kerbside-stop gate** fails on some runs, each one that picked few kerbside stops.

Plan, in order, each graded on the 18-seed table before and after:

1. Two roads closing on one node with no signal: traced, a lane rule built and withdrawn
   (`Q323`). Left: the traffic's bar on a street narrower than a lane (`P3-33e`), and a join
   that stands before its node.
2. `Q182`'s merges into one lane at a signal.
3. Trace the 5 % `junction:` cannot follow.

---

## Risk register

- **Doesn't read as HK to locals** — Low: `P3-9a` recognised it and `P3-9` is marked passed
  (2026-12-20).
- **Building meshes blow the triangle budget** — High. `wan_chai` 128%, `mong_kok` 184% of 300k;
  LOD0 carries 84–91%. The lever is LOD0's cell and radius (`P4-5`), not the LOD1 ratio.
- **Perf misses 60 fps on the device floor** — Medium. Only an iPhone Air has run it (`P2-6`).
  A player's Galaxy Z Flip8 is reported under 60; a Sony `XQ-DE72` and a Samsung `SM-S9260` each
  ran a median of exactly 30 at cap 60, the second with the occlusion cull still on and fewer 3D
  pixels than the iPhone Air. No `run_frames` has arrived (read 2026-12-24). Likely Swappy's
  automatic rate, the engine's default `swappy_mode` 2; set to 0 on trial in 29967463 on
  Play's closed test, and owed a handset read with it (`Q339`): none had opened it by 2026-12-25.
- **A shader the desk compiles fails on a handset** — Medium. An Adreno gives a shader 13 varyings
  where Apple gives 16, and the batched vehicles' 14 drew white and fell over on a player's
  handset; packed to 8 and counted by `check.sh`'s `shaders` step (`Q332`). Owed: a start and a
  street of traffic on an Adreno. Unexplained: a null pointer in the Qualcomm driver six hours in.
- **Android draws without occlusion culling** — Medium. Off there since `Q333` for an engine fault
  that felled the game on start; a desk lap and Hennessy Road draw 4 to 8% more calls without it, and no Android
  frame time is measured. Back on with the first Godot release that carries the fix.
- **An Adreno 618 loses its Vulkan device on start** — High. A Samsung A71's one trace is the
  engine's own crash on `VK_ERROR_DEVICE_LOST` from `vkQueueSubmit`, a second fault the cull
  override does not reach; cause unknown, no event ever left the handset, and the Adreno 618 is
  `P0-3b`'s Android floor. Next: a logcat off it (`Q333`).
- **The tyre model is unpriced on the floor handsets** — Medium. ~216 µs a tick on the desk, eight
  substeps a wheel; the lever is `substeps`; there is no other car to fall back to (`Q152`).
- **Web artefact and product render differently** — Medium. The web runs Compatibility and crushes
  shadows, cause undiagnosed (`Q76`). Name the renderer in any write-up.
- **Novelty does not survive the first session** — Medium. Unmeasured; `P3-9` left no record
  of how long each driver kept going.
- **Carriageway occupied by solid geometry** — Medium. Carved and fenced (`Q19`); the building half
  is left.
- **Occluder is dead weight on the web cut** — Medium. Stock web templates omit the raycast
  module (`Q122`).
- **Open elevated network is unfinished** — Medium. The streamer is tuned without the extra area
  (`P4-5`).
- **Podium floors measure the treatment band** — Medium. `Q47`; true fill owed.
- **TAM too small** — Medium. Hong Kong only (`Q100`); scale by regions behind the IAP boundary.
- **GPLv3 forecloses the App Store** — Medium. Contributions come in under MIT
  (`CONTRIBUTING.md`); no retrofit once an outside contributor declines.
- **`facade_lab.json` is an uncommitted input** — Low. Gitignored and hand-run; it carries the
  bands and `noise_l` (`Q197`, `Q240`), so a podium change wants `facade_survey.py --regions`
  re-run. A region's photo sheets are downloaded by hand: Causeway Bay went unsurveyed from
  2026-09-07 to 2026-12-23 (`Q341`); the buildings stage's `facade hue` line now says the reach, and
  `etl/survey_fingerprints.json` records each table's hash and rows (`Q342`).
- **A test depends on the developer's fetched sources** — Low. Run the suite with
  `pipeline.fetch.SOURCES_ROOT` at an empty directory (`CONTRIBUTING.md`).
- **`tools/collider_offset.py --sweep` crashes** — Low. Its scratch build lacks `basemap.json`;
  the plain run grades.
- **3 road-mark triangles under the road at a ribbon overlap** — Low. Worst 0.0151 m (`Q125`); the
  fix is a crease in `DrawnSurface`, never `lift_m`.
- **`sha_tin`: 5 box-junction triangles inside no ring** — Low. `box_extent.py` `unattributed`
  must be 0 (`Q123`).
- **Landmark depiction IP** — Low. Legal sight-check before launch (`LICENSING.md`).

---

## Metrics

Latest values only. Layer counters are read from `etl/out/<region>/*.json` — verify there before
quoting. The bundle table is the three resident regions; every other row names its regions, and one
dated before 2026-12-31 was read in the bounds `Q360` moved.

Budget

| Metric | Target | Latest |
|---|---|---|
| FPS on device floor | 60 | — (`P0-3b`); iPhone Air, the user's 100 s drive under `--max-fps 120` (2026-12-20, `build/perf/`): 110.5 fps, p50 9.8 / p95 14.9 / p99 20.7 ms, worst 28.4; 2.4% of frames over 16.7 ms (270, 12 with a tile), none over 33.3; ten-second fps fell 119 → 97 across the run |
| Scripted lap, iPhone Air | — | `tools/ios.sh perf 120`, traffic and trams off, two runs (2026-12-20, `Q328`): 118.8 / 114.1 fps, p50 8.56 / 9.07 ms, p99 11.08 / 12.19, 13 / 20 frames over 16.7 ms, none over 33.3; 106 tiles and the same primitives in both |
| Video memory, iPhone Air | — | 411 MB median on the 2026-12-20 drive, 0.75 scale, MSAA 2x; 235.9 MB when `Q236` measured it — the rise is unexplained |
| Draw calls | < 150 | iPhone Air drive, HUD and traffic on: median 208, 106–268 (2026-12-20); throttle route 116–122 with traffic, HUD off (`Q214`) |
| Resident triangles, worst camera | < 300k | 2026-12-31 (`Q360`), with paint and far shore: `wan_chai` 190%, `causeway_bay` 154%, `central` 168%, from 188 / 121 / 152. Before: 128% / 82%; with paint 178% / 108% (the pedestrian lines are 5 and 14 points of it, `Q250`); buildings alone 110% / 73% (`tools/resident_budget.py`, 2026-11-18). `mong_kok` 184%, `sha_tin` 47% (2026-09) |
| Texture memory | < 128 MB | one 1536 x 256 atlas, 119,611 B (`signs_text.png`) |
| Bundle size (PCK) | < 200 MB | web 100,260,504 B (`build/web/index.pck`, 2026-11-22), from 110,760,456 B before the 2026-11-22 size pass: shadow meshes dropped on non-casting layers −5.73 MB (`Q271`), synced JSON compacted −4.70 MB (`Q272`), the road, lettering and stop furniture welded −0.32 MB, planters cut into cells, the glyph atlases lossless +0.25 MB (`Q273`); the app icon (`Q277`) +305,960 B, by `--export-pack` A/B, 2026-12-08; iOS app 116,032,712 B (`build/ios/app`, 2026-11-17). Re-export before quoting |
| First load, web, cold shader cache | — | 14.0–14.8 s boot, then the cover ~6 s (`Q184`) |
| First frame, iOS fresh install | — | ~12 s with baked shaders; relaunch ~4 s (`Q207`) |
| Traffic tick, 60 cars | — | 1.67 ms bench, 2.59 ms p50 in game (`Q219`) |
| Checks, wall time (14 cores) | — | `check.sh` 3:04, 54 s under `VERIFY_TRAFFIC=0`; `pytest -n auto` 9 s, 3,632 tests (`Q324`, 2026-12-20) |

Scaling (`Q120`, four regions)

- Tiles 27.7 KB a building (1.8× spread); thin layers ~66 KB a road-km; 200 MB buys ~5–15 km².
- Library meshes are region-invariant, so draw calls are too; only bytes and triangles scale.

Bundle, from `etl/out`, read 2027-01-01 (schemas: `city.json` 56, `roadgraph.json` 15,
`roadsurface.json` 12, `carriageway_region.json` 4, `basemap.json` 3)

| Counter | `wan_chai` / `causeway_bay` / `central` |
|---|---|
| Road graph | 778 edges, 611 nodes, 217 turn restrictions / 401, 315, 82 / 917, 718, 202; joined 2,096 edges |
| Tiles, road chunks | 97, 76 / 110, 72 / 96, 83 |
| Road surface | 117,922 triangles, 142,237 vertices / 76,663, 90,636 / 149,445, 178,035 |
| Measured width, level 0 | not on disk (the roads stage logs it); before `Q360`: 393 of 734 (53.5%) / 124 of 196 (63.3%) |
| Signs drawn | 929 of 3,308 published, 671 poles, 195 text plates / 532 of 2,070, 420, 96 / 951 of 3,149, 663, 239 |
| Lamps drawn | 993 of 1,281 candidates, `on_deck` 95, `min_kerb_clearance_m` 0.0397 / 738 of 975, 54, 0.1 / 1,128 of 1,463, 70, 0.1 |
| Railings read | 16,987 of 20,306 m / 12,120 of 14,827 m / 21,479 of 23,152 m |
| Arrows drawn | 726 of 1,366 symbols, `stacked_disagreeing` 18, `placed_by_slot` 18 / 339 of 784, 6, 10 / 773 of 1,447, 27, 21 |
| Road marks drawn | 2,251 of 2,598 candidates, `host_off_carriageway` 287 / 1,279 of 1,422, 111 / 2,326 of 2,675, 270 |
| Crossings drawn | 120 of 121, 762 stripes / 31 of 40, 172 / 114 of 122, 766 |
| Box junctions | 20 of 20, 15,000 triangles / 10 of 10, 2,249 / 12 of 12, 8,202 |
| Tramway | 132 rails (9,086 m), 63 tracks, `off_gauge_stations` 62 of 1,897 / 54 (5,249 m), 25, 21 of 784 / 110 (7,920 m), 57, 24 of 1,302 |
| Tram lines | 60 directed tracks (4,393 m), 19 stops / 23 (2,535 m), 9 / 54 (3,877 m), 14 |
| Signals | 73 junctions, 70 staged, 171 approaches, 514 head posts / 39, 38, 79, 199 / 88, 85, 193, 459 |
| Parked placed | 681 of 1,320 candidates / 624 of 1,441 / 557 of 1,307; no parked trams |
| Trees drawn | 2,360 of 2,438 / 5,859 of 5,969 / 2,201 of 2,277 |
| Planters | 19 beds of 22 rings, 30 walls, 894 m² planted, 11,524 triangles / 7 of 12, 6, 258 m², 2,409 / 21 of 24, 79, 2,180 m², 24,828 |
| Signboards | 2,031 of 2,038 read, 1,768 coloured from their photos / 387 of 396, 334 / 734 of 765, 668 |
| Bus route directions kept | 467 of 490 / 258 of 269 / 475 of 499 |
| Fare nodes, street spots | 64, 214 / 20, 332 / 59, 243 |
| Harbour | 2,704,884 m² of sea / 1,277,996 m² / 2,497,914 m² |
| Parks | 142 polygons, 140,487 ground vertices painted / 99, 257,847 / 96, 294,989 |
| Player fence | 13 components, 14 mouths, 3 touchdowns, 29 clipped ends / 6, 12, 2, 22 / 7, 9, 8, 48 |

Graders (last battery readings; report-only unless a target is shown)

| Metric | Target | Latest |
|---|---|---|
| Deck error, \|error\| p90 vs shipped tiles | ≤ 0.50 m | 0.094 / 0.182 m |
| Off-grade carriageway past its structure (`Q22`) | — | 5.0% / 25.3% (`overhang.py`; Causeway Bay's is the seam's far halves) |
| Off-grade stations under the 3.20 m lane bar | — | 0 |
| Paint below the road by > 10 mm | ≤ 0.5% of triangles | passes; 3 of 24,023 road-mark triangles deep (`Q125`) |
| `lane_paint` edges painting a lane under 3.00 m | — | 76 / 18 |
| Occupancy share at bumper height | `BUILDING` ≤ 1.72%, `INFRA` ≤ 1.60% | 0.214% / 0.560% · 0.309% / 0.338%; the corridor gate fails, 27 / 11 edges under one lane |
| Ground proud of the carriageway (`Q24`) | — | 38 of 734 / 49 of 196 level-0 edges past 0.18 m |
| Railing to-source distance, p50 | — | 0.22 / 0.21 m |
| Reachability lost to the fence | 0 at the car's bar | 0 / 170 ordered pairs; at the one-lane bar 3,989 (2.17%) / 173 |
| `RoadRouter` against `reachability.py` | within 0.001 m | worst 0.000000 m on every pair, and across the join |
| `RoadRouter.prepare`, max | ≤ 16 ms | legal 0.70 / 0.13 ms, player 1.86 / 0.59 ms |
| `RoadRouter.route`, prepared, p99 | ≤ 1 ms | 8 / 7 µs |

Handling

- The car is `TyreVehicleController` on `tuning/cars/crown_comfort.tres`, `tyre.tres` (`mu` 1.0)
  and `tuning/systems/`, at `pace.tres` `pace_scale` 2.0. Run `tools/skidpad.sh` before and after
  any change; the pad is fixed-step and byte-repeatable.
- Player taxi: 2,130 triangles against a 2,200 ceiling (`Q202`).
- Drag and brake coefficients are measured on the pad, never in `city_drive.tscn` (a 0.14°
  gradient is the size of the quantity under test).
