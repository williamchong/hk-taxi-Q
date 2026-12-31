# Progress

Live state only: what is in flight, what is owed, what is at risk, what was last measured.

- Task definitions and acceptance → `PLAN.md`.
- Why something is the way it is → `DECISIONS.md`, keyed by the `Q` or task ID.
- What happened when → git.

Keep rows to one line. A row that needs a paragraph belongs in `DECISIONS.md`.

---

## Current status

- **Phases 0–1:** complete.
- **Phase 2:** the gate waits on hardware, not software. `P2-4` (touch) and `P2-6` (perf) need
  `P0-3b`'s floor handsets (A13, Adreno 618). A signed build runs on an iPhone Air and 1.0.0 (1) is
  on TestFlight (`tools/ios.sh`; store listing in `fastlane/`). Android builds a signed AAB
  (`tools/android.sh`, 116 MB, target SDK 36), not yet run on a handset or uploaded to Play.
- **Phase 3:** all four builds are built ahead of their reviews.
  - `B2` (reads as Hong Kong) shipped; `P3-9a` recognised Wan Chai from geometry alone.
  - `B1` (one fare): router, TD's tariff, fare HUD, street hails, minimap with route line.
  - `B3` (streets alive): parked roster, signals, 60 AI cars by the hour, routed buses and
    minibuses, trams, horns, push on impact.
  - `B4` (a game): skills, penalties, air, the style combo, 特更 / 兜風 modes, the 成績表 and record.
  - The car is a per-wheel tyre model on a spec sheet at pace 2.0 (`Q152`, `Q153`, `Q156`). The day
    runs to night and round again (`Q160`, `Q222`, `Q225`), a clock minute a second (`Q233`).
- **Phase 6:** `P6-1` (menu, options, credits and licences, pause, RESET CAR) built early;
  `P6-2` saves the run in play for CONTINUE (`Q253`).
- **Phase 7:** `P7-1` 🟡 the landing page in `site/` is live at `hktaxiq.williamchong.cloud`
  (`Q334`), counting taps and sections with campaign-tagged store links and a player's copy
  since 2027-01-01 (`Q369`; owed: `store_click` marked a key event in the stream); the App Store button links to the live page, and Google Play reads "coming
  soon" while it is in closed testing. Nuxt SEO writes its `robots.txt`, sitemap and Schema.org
  graph (`Q337`).
- **Phase 4:** `P4-1` done; the 15 tunnels stay shut. **Phase 5:** all built but `P5-8` (content)
  and `P5-14`. The runtime holds `wan_chai` + `causeway_bay` across a seam; `mong_kok` and
  `sha_tin` are built for measurement only.
- **`central` (`P5-8`, `Q346`–`Q349`) 🟡 declared, drives with the pair, not yet shipped:**
  west of Wan Chai, it builds (768 edges, 66 tiles, 85.9 MB), folds into the pair (1,751 edges,
  39 foreign copies matched, 0 unmatched) and drives from `central/f_004`. `join.reach_m` 133 →
  570. Its traffic is closed by `Q347`'s right-of-way module: signalled overlaps 159 → 0
  car-ticks on its six drives and 78 → 0 joined, no ring, the routed drive serving stops from
  junction 62. The scripted lap moved to the Lockhart Road stand (3,822 m, 418 s; 378 s
  since the driver passes a post in its lane, `Q368`, 2027-01-01): a new
  frame-rate reference each time. The rules cost a tick about a third more (Wan Chai, 60 cars in
  view, 1.9 → 2.5 ms on the desk; no handset run yet). The slab across Connaught Road Central is carved out of six roads (`Q348`): 2,356 routed pairs lost at the car → 0. A tunnel's open approach is cut off its bore and drawn as a street to a barrier at the headwall (`Q359`: the Bypass's slip road to EXPO DRIVE, `central` `e782`, 145 m, where a pit stood). A structure wall hanging 0.3 to 1.5 m over the drawn road is stood on it (`Q358`: 162, 355 and 3 m of foot, HARCOURT ROAD's ramp first). Ground standing above a drawn road is pressed under it in all three regions (`Q350`): more than 0.15 m proud over 0.061 % of central's carriageway where it was 1.353 %. The Pedder Street underpass and LUNG WO ROAD's are open and driven, five bores each with both mouths in the region (`Q351`; the user's drive is owed), with the lines their mouths end carried through them, a row of lights under each roof and the occluder cleared out of them (`Q352`; his pick of the lights' strength is owed). LUNG WO ROAD `e390` opened with it, and a re-planning car now keeps the move nearest its lane. The sides of its underpass cuttings are laid flat at the street (`Q349`): 61 → 50 steps, Wan Chai 10 → 9. GLOUCESTER ROAD's ramp `e355` is carved out of its own structure and its barrier gone, with the two traffic faults its traffic uncovered fixed (a give-way ring on UPPER ALBERT ROAD, a meeting at LOWER ALBERT ROAD's hairpin); the other narrow edges and the ten largest steps were looked at and left (`Q353`). The census reads its 11 stations and 2 detectors (`Q354`: 08:00 runs 0.645 of the fleet, was 0.720), and the two faults the new mix uncovered are fixed, a head-on on LOWER ALBERT ROAD and a minibus's corner in a bay on SCHOOL STREET. The six unfenced stepped edges are driven (`Q355`): the car is stopped on the `e749` link and on COTTON TREE DRIVE itself at node 84, where the deck `e235` leaves 1.81 m over the street `e45`, met at 73 kph. A ring the new mix stood on Wan Chai's seed 15, two cars abreast before CANAL ROAD FLYOVER's merge, is fixed too (`Q354`). Node 84's wall is gone (`Q357`): `e235` is named to come down to its street at 11.4 %, the car takes the node at 81 kph, and Wan Chai and Causeway Bay build byte-identical. Open, each the user's call: the `e749` wall, 48 steps in the road surface, 28 level-0
  edges under one lane, his pick of landmarks from the frames (`Q356`, where the three MTR colours are sourced by name), `e651`'s 57 m merge hold (`Q347`). Surveyed: façades 709 of 746, signboards 624 of 689.
- **The handset drive's six faults (`Q362`–`Q366`, 2026-12-31) 🟡 four fixed, one in part:**
  a kerb's lip has an outer face (it stood 0.35 m or more in the air on 44% of `central`'s
  lip area; road triangles +25%), a tram rail is eased and no longer steps onto a kerb's lip
  (drawn rail steeper than 30%: 389 / 146 / 230 m → 0), the minimap carries a divided road
  through its junction, a knocked car with no way on is cleared out of sight after 20 s, and
  `central` has its sea and quay (the shoreline is open 158 m at the Macau Ferry Terminal).
  The square by the Convention Centre was the Golden Bauhinia's base, a `STRUCTURE` slab 1.0
  to 1.2 m over the pavement: a wall or slab edge beside the road is stood on the tile's own
  ground (`Q366`; 2,182 / 1,643 / 3,382 m of foot), and a building's wall 0.6 to 1.5 m over
  it the same (`Q367`, 2027-01-01; 2,663 / 4,624 / 10,285 m, finest tier +0.4 / +0.5 / +1.4 %;
  `Q365`'s census 0.6 to 1.5 m up: 19 / 34 / 75 objects → 1 / 7 / 2). `ground_clearance.py`
  moves no line across `Q366` or `Q367`. Owed: the user's frame of a Central pier (not
  matched). Left on purpose: Causeway Bay's 0.40 m class.
- **North to 22.289 (`P5-8`, `Q360`, 2026-12-31) 🟡 built, two of `central`'s drives red:**
  all three regions reach the harbour's edge, each 1650 × 1440 m in 11 × 10 tiles, and every z
  in them is 553 m greater. EXPO DRIVE EAST's turnaround and the loop at the Convention
  Centre's west corner are whole and on ground; `central` holds the IFC and pier streets (769
  → 917 owned edges) and `causeway_bay` Fortress Hill and Braemar Hill (207 → 401). Level −2
  exists and is shut, `join.reach_m` is 901, Fortress Hill is a station. Three traffic rules
  came of the new streets (a one-way pair between two junctions, a join position kept to the
  car's own side, no spawn in the way of a car out over the line), and a fourth of the
  rolls they moved (two lanes bound for two roads turn in file where their ways cross or
  their lanes leave under two bodies apart). The press cuts a piece finer where it stood over the road between its corners
  (`ground_press.cell_m`): the Bypass's exit ramp had ground on its lanes, and edges past
  the car's travel are 6, 18 and 29 from 7, 25 and 39. The lap on the iPhone Air reads p95 11.01 ms, 20 frames over
  16.7 ms and none over 33.3. **Owed:** the user's hand drive (TestFlight `1.1.0-2612311022`,
  Play internal `1.1.0-29978546`).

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
- Known gaps: signal heads at 16 of Wan Chai's 72 staged junctions and 7 of Causeway Bay's 21 do
  not show every stage (`P3-3e`): 12 for want of a published post, 11 for a post refused, most
  on a stub inside the junction (`Q343`); a new driver cut (below).

**Driver artefact.** Host: <https://williamchong.itch.io/hong-kong-taxi-q>. The last named cut is
`r5` (`build/hk-taxi-q-p39a-r5-itch.zip`); it predates `P3-26` onward. Rules for any cut
(`DECISIONS.md` `P3-9a`, `Q77`):

- One new name per cut, never an overwrite.
- Re-export before packing (`tools/export.sh web`); never pack what a measurement left in
  `build/web/`. Nothing in the repo builds the itch zip.
- Re-check "0 console errors" on every cut; `check.sh` cannot see that class.
- The embed needs itch.io's "SharedArrayBuffer support" toggle.
- The console's `signs:` count minus `signs.json.triangles` must equal `text_plates × 2`.

### Task board

⬜ not started · 🟡 built, the user's drive / look / review owed · ✅ done · 🟢 closed by verdict ·
🚫 built, withdrawn · ❌ no-go. A clause names only what is owed beyond the drive, or the blocker.

Done tasks are listed in [`PLAN_DONE.md`](PLAN_DONE.md), not here. Still owed on them:

- Phase 3's (`P3-24` … `P3-3e`): the `B1` drive; a press of SAVE RESULT on the web build; the
  minimap's web clip frame; the outline's handset frame time; the user's calls from frames on the
  minimap's compass letters (`Q361`).
- Phase 5's: the drive across the seam (`P5-9f`).

Phase 0–2

- `P0-3b` 🟡 Mobile device build — owed: FPS on an A13, Android. The iOS simulator cannot run it
  (the 4.8 template's simulator slice is x86_64 only).
- `P2-4` 🟡 `InputRouter` — touch drives four of six actions (`Q97`), the handbrake a pad beside the
  pedals (`Q291`), drawn as a bar (`Q292`); every `touch.tres` value is a desk pick; needs `P0-3b`.
  A look on every device (`Q320`) and the handset's motion as steering and as a look (`Q321`),
  built 2026-12-20: the user's first iPhone drive found the engine hands iOS the sensors in the
  portrait frame (a Godot bug since 4.6, corrected in the router, to be removed when the engine is
  fixed) and the look left off centre; the return on every tick, RECENTRE and the two
  sensitivities are `Q329`; the turn steers in place of the roll, on trial (`Q330`). Owed a handset drive of all four switch combinations again with
  those, the sensor signs on a
  device, the flat-handset notice on the HUD, and a web build's sensors (the engine reads none).
  The first PLAY's setup page (`Q322`, built 2026-12-20) puts TILT in front of every new player
  on a phone's own build: the handset drive is owed before a store build, with a sight of the
  page on a handset.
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
- Refused lamp columns keep their pool of light (`Q344`, 2026-12-24): 226 / 64 / 320 / 515 pools
  with no column in Wan Chai / Causeway Bay / Mong Kok / Sha Tin, 18 / 14 / 12 / 55 lamps still
  dark — owed: the user's night drive, and the handset's frame with up to twice the pools.
- `P3-84` 🟡 Detail lines on vehicles — owed: the weight pick (1.2 / 2 / 3 cm), a night frame.
- `P3-85` 🟡 Roster at die-cast detail — owed: the box lorry's share of moving traffic (parked only).
- `P3-87` 🟡 Pressed panels. `P3-88` 🟡 Tram doors and lamps.
- `P3-100` 🟡 The far shore (`Q249`): 278 Kowloon blocks down to 56.0 m in 5,626 triangles and 2
  draws, +130 KB of PCK, the camera's `far` still 400 m — density 5,000 and the dark night
  skyline the user's picks; iPhone Air at its 120 fps cap with it and without; the skyline
  is hidden when the camera faces away. Floodlit at night at Wan Chai's 0.55 (`Q252`, reversing
  the dark skyline) — owed: the handset at night. **A far version per region** (`Q249` amended):
  every region ships its own, Kowloon is the far-only `tsim_sha_tsui`, a far version is skipped
  inside 400 m and hidden past 8 km (`far_view.tres`); facing the harbour from Expo Drive East
  +15,834 primitives and +7 draws, facing away +5,264 and +2, +333 KB of web PCK; the iPhone Air
  at its 120 fps cap with them and without.
- `P3-101` 🟡 The waterfront (`Q250`): iB1000 pedestrian lines as ribbons on the ground (20.6 km
  in Wan Chai, 38.9 km in Causeway Bay; +3,576 primitives and +4 draws on the throttle route), the
  ground cut to a vertical quay along 2,776 m of published sea wall and breakwater, and the land
  beside the harbour drawn where no tile is (24.7 ha) — owed: the user's pick of the line tone
  (`build/driver/tone_sheets/`), the handset.
- `P3-103` 🟡 Signboards, steps 1–3 (`Q260`): BD's registered boards as coloured boxes on
  the walls — Wan Chai 2,031 of 2,038 drawn (snap p50 0.27 m), Causeway Bay 131 of 132; 1,886
  coloured from their photos, the rest a palette; the faces lit at night; every board lettered
  with a generic shop name in the brush face, weighted by mount, FEHD licences and street. Street
  viewpoint +20,438 primitives and +10 draws for both, the lettering since switched off
  (`text.lettered: false`, colour only, the user's call 2026-11-20); two authored LED screens (East Point Centre,
  Times Square) on a generic animated shader; a neon tube round every board's face but a screen's at night
  in the board's own hue (+4,874 triangles in Wan Chai, 2026-11-22); a wall or roof board longer
  than its wall is slid along it or cut to it (277 and 121 in Wan Chai, `Q335`, on a player's report
  of one over Yee Wo Street) — owed: the user's look, the handset, the screens' heights.
- `P3-107` 🟡 MTR exit portals (`Q269`): each `station_exit` is drawn as a street entrance on the
  shipped wall nearest it facing its road — a black fascia `灣仔站 Wan Chai Station`, jambs in the
  station's colour round a dark doorway, the exit letter white on blue beside it, no logo; Wan
  Chai 17 and Causeway Bay 3, all on a wall (max 4.4 m), ~13,300 triangles in Wan Chai — owed:
  the user's look and the nine station colours (guesses but Mong Kok's and Wan Chai's), the
  handset's frame time at a station.
- `P3-106` 🟡 MTR exits as destinations (`Q268`): iB1000's `RailwayEntrance` exits, each named by
  the one station of `fares.stations.table` within 250 m ("Causeway Bay Station Exit F1" /
  "銅鑼灣站F1出口"), drop-off only, within 25 m of a road; Wan Chai 17 of 20, Causeway Bay 3, Mong Kok 14, Sha Tin 4 of 5 —
  owed: the user's fares driven to an exit.
- `P3-105` 🟡 Overhead direction signs (`Q265`): TD's gantry boards filled from
  `DTAD_DS_PLATE_LINE`'s line-work (Chinese bold +1 cm at 4× AA) and hung on their `GS` beams on
  authored legs; Wan Chai 9 of 18 drawn (5 no leader, 3 off road, 1 under a deck), 3 moved ≤ 0.6 m
  clear of a footbridge, atlas 2048 × 1024; +3 draws, +2.4k prims at G57A; Causeway Bay none —
  owed: the user's look and drive, the PCK, the handset, the scale on more than two boards.
- `P3-104` 🟡 A pointer over every fare ring (`Q261`): a solid four-sided spike 3 m over each
  ring, bobbing 0.4 m and turning once in 4 s, in the ring's colour (`guide.tres` `pointer_*`,
  first guesses) — owed: the user's pick of size and height, the draw delta against `--hud=off`.
- `P3-102` 🟡 A Star Ferry moored at Wan Chai Ferry Pier (`Q254`): 2,246 triangles modelled on the
  user's photos, alongside the pier's west face, at the basemap's water level, rocking 0.08 m /
  1.2° / 0.35°; +6,738 primitives and +2 draws in view, 0 facing away — owed: the user's look and
  amplitude pick, the PCK, a night frame.
- `P3-99` 🟡 Glossy, inked vehicles (`Q248`): red `C*` 68.7 → 64.7 in sun. The city's line is black and
  draws the vehicles' outline too, their own pass off (`prims` 988,372 → 709,510 at the start
  line), and stays black at night (`Q275`, 2026-12-08: a player found the pale rim a white
  outline). Window glass takes none of the crown, so it parts from the hull (`glass_crown` 0) — owed:
  the handset, the web build.
- `P3-98` 🟡 Roadside planters (`Q247`): 19 beds and 30 walls in Wan Chai, 1 and 5 in Causeway Bay —
  owed: the user's drive into one. Cut into 300 m plan cells 2026-11-22 (web PCK −10,160 B).
- `P3-93` 🟡 Stop furniture: flags at bus and minibus stops, tram shelters on solid posts
  (`Q242`; sizes the user's pick) — owed: his drive into a pole and a shelter post. `P3-96` 🟡 cost: 9 draws, 2.30 MB of PCK, desktop frame time unmoved, the iPhone Air at its 120 fps cap with and without.
- `P3-92` 🟡 Stand signs: `TS324` taxi stand, `TS322` / `TS323` minibus stand, `TS3643` pick-up
  (`Q242`) — owed: the user's look.
- `P3-89` 🟡 Stop and stand paint, `P3-91` 🟡 its legends (`Q242`) — owed: the user's look, the
  handset.
- `P3-21` 🟡 Road lettering (`Q262`, reopening `Q65`): TD's `CENTRAL 中區` strings in Noto Sans HK,
  259 of 274 in Wan Chai and 14 of 17 in Causeway Bay — owed: the user's look and weight pick, the
  handset, the PCK.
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
- `P3-97` 🟡 The driving music (`Q246`): four beds by the hour, a street groove at 84 bpm since the user found the first beds "too spacy", six layers by the combo's count, MUSIC on / off and a slider on SOUND — owed: the user's drive heard (`bed_db`), the web build, a handset, the PCK cost (3.01 MB imported).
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
- `P5-8` 🟡 Content — `central` is resident (`Q346`, `Q347`, `Q348`); its open items are in the summary above. `P3-1b` ⬜ Cross-harbour and long haul — out of Phase 3, with
  the new regions. `P5-14` ⬜ Textures as an option on tiles.
- `P6-1` 🟡 Start menu, options, credits, pause; free mode's hour picked at FREE and on its pause (`Q266`); Android's back pauses, steps back, and leaves from HOME or a REPORT (`Q294`) — owed: that back on a handset (`P0-3b`).
- `P6-2` 🟡 Saved run and CONTINUE (`Q253`) — owed: a handset kill mid-fare and its resume.
- `P6-3` 🟡 Anonymous usage events to PostHog (`Q256`) — owed: a played run's `run_started` /
  `fare_*` / `run_ended` seen in PostHog, a device run on iOS, Android and the itch.io build, the
  App Store privacy label and Play's Data Safety form, a privacy policy URL, and the PCK delta.
  `Q326` adds `fps_p50` / `fps_p05` to `run_ended` and Performance Data to the privacy manifest;
  the App Store label has the row and Play's Data Safety form already had it (2026-12-20).
  `Q339` adds `run_frames` as the app leaves the screen and the window, 3D scale and refresh rate
  to `run_started`; the second is seen from two handsets (2026-12-24), owed: `run_frames` seen.
  It is sent every 60 s of a run too, an event at the leaving arriving late half the time.
  Read 2026-12-25: no handset has opened 29967463 or 29967486, the emulator alone; its
  `run_frames` came from the menu with no `run_id`, fixed in `FrameTally` and owed a build.
  `Q278` adds `run_id`, run and fare lengths, options, `menu_ready` and `$app_build`; owed: those
  properties seen in PostHog from a played run and a stamped build.

---

## Questions

Every record is `decisions/<ID>.md`. A question closes here and there in the same
change. Closed questions are not listed here: see the index, `DECISIONS.md`.

### Open

- `Q6` Does the region need Central? `P3-9` is passed, so it is no longer deferred.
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

- `Q323` the meetings at node 86 and node 491, traced, a lane rule built and withdrawn
  (2026-12-20): e53 is a real 2.67 m street the lane bar shuts to the traffic, and Lee Garden
  Road joins Hysan Avenue 26 m before their node. Owed: the user's call on the bar (`P3-33e`).
- `Q318` store builds are made with Godot 4.8 from 1.0.3 (2026-12-19): TestFlight 2612191109
  and Play internal 29961312 from `d23ea568`. CI's pin and `config/features` followed on
  2026-12-20, and the records and the plan were read against 4.8's notes: nothing reverses.
  Owed: a handset drive of the 4.8 build and its frame rate.
- `Q345` the splits' unread names cut and their copies made one (2026-12-24): dead re-exports,
  forwarders and 26 manifest getters gone, seven shared homes for copied code, the driver's
  record out of `Settings`, and 18 behaviour numbers moved to their `.tres` at the same values.
  Every output byte-identical; the traffic's tick within 1 %.
- `Q319` the docs and the largest files cut to what one reader can hold (2026-12-20): the
  decisions log is a record a file, `CLAUDE.md` 24k → 13.5k characters, the city config a block a
  file, eight more Python files and five verify tools split by verbatim moves, every output
  byte-identical, and `test_file_sizes.py` holds a file to 60 kB. The four files `Q316` left
  whole are split too, on the user's instruction: `surface.py` 203 → 26 kB, `traffic_system.gd`
  140 → 48 kB, `start_menu.gd` 67 → 22 kB, `hud.gd` 59 → 13 kB. Owed: the user's read of
  `docs/RULES.md`; a handset look at the HUD and the menu in both languages; his call on the
  traffic tick's 4.6–4.9 % cost. `verify_hud` builds a `Hud` now: 14 of 14 mutations of its
  painters fail it where 4 of 4 passed, and `check.sh` runs it again under `--touch=on`,
  `--minimap=off` and `--hud=off`.
- `Q317` the thirteen verify tools that ended by hand end through `verify_tool.gd`
  (2026-12-19): one `_report`, no check changed, thirteen of thirteen caught an injected failure.
- `Q316` the largest stage, grader and test files split by verbatim moves (2026-12-19): eleven new
  modules, every output byte-identical. Left whole: `surface.py`, `traffic_system.gd`,
  `start_menu.gd`, `hud.gd`.
- `Q311`–`Q314` the road handling made ready for a third region (2026-12-19): the graph merge
  is a fold that carries a copy whose owner has not arrived (6 nodes → 4 at the fixture's seam),
  an owned run past the read box stops the build, TD's `A02` is off-grade and an unmeasured
  level is refused, and `carve.edges` names roads by `[source_id, run]`. Wan Chai and Causeway
  Bay byte-identical. Open: no three regions are resident, so the fold is proved on fixtures; a
  2×2 block is refused at the roads stage.
- `Q310` an offside lane that is a road's coming the other way is not driven (2026-12-19): Hysan
  Avenue's e556 / e618 met mid-road 4 times in the joined drive's 18 seeds, now 0. Six one-way
  roads drive one lane; Causeway Bay drives 2.8 % fewer metres and joined 2.3 %. Open: the load on
  a handset (0.11 s on the desk), the merge it uncovers at node 491.
- `Q309` 10 or 20 s more green on Causeway Bay's e196, trialled and not kept (2026-12-19): metres
  +8.6 % and +13 %, cars inside parked vehicles on 7 and 6 seeds against 2.
- `Q308` steering a car by its axles through a turn, built and withdrawn (2026-12-19): meetings
  19 → 19 over 54 drives, and the e254/e678 case it was for is gone since `Q306`.
- `Q307` a bend beside a parked vehicle is read half the passing vehicle's own length away, not
  the longest's (2026-12-19): a car on Wan Chai's e158 stood all drive on 3 of 18 seeds for a
  corner only a bus's box reaches. Cars stood 30 s 3 → 0, stops served 108 → 117, Causeway Bay's
  57 → 67.
- `Q306` a deck under two opposed roads is each road's to the middle, not the whole slab to both
  (2026-12-18): cars on Canal Road Flyover drove through the ones coming. Over 18 routed seeds
  cars meeting mid-road fall 138 → 9 in Wan Chai, 15 → 1 in Causeway Bay, 21 → 4 joined. 18 decks
  are narrower and six lose a lane.
- `Q305` a car never gives way to one stood for it, and `verify_traffic` fails on any ring of
  cars stood 20 s (2026-12-18): found three more pairs, 47, 77 and 129 s, now none in 69 drives.
- `Q304` a car in the junction by its tail alone is given way to for that tail, not its next
  turn (2026-12-16): four cars on Causeway Bay's e196 gave way to each other in a ring, on
  green, all drive, and 71 % of the region's waiting at a red stood there. Over 18 routed seeds
  Causeway Bay drives 536,611 → 873,035 m and serves 33 → 56 stops, Wan Chai 1,345,088 →
  1,352,837, joined 959,783 → 1,040,598. Greens by lanes dropped: the reds were the ring.
- `Q303` a car never gives way to one turning into its own lane behind it (2026-12-14): a bus
  on Causeway Bay's e155 gave way for four minutes to the car stood in the junction behind
  its tail. Over 18 routed seeds Causeway Bay drives 514,238 → 536,611 m, Wan Chai 1,216,571 →
  1,345,088, joined 937,619 → 959,783; Causeway Bay's waiting behind a car stood in the box
  falls 2.11 M → 0.41 M car-ticks. The box rule over a car under way was built twice and
  withdrawn (3–11 % of the distance, a third of Causeway Bay's stops served).
- `Q302` where Causeway Bay's junction waiting ends (2026-12-14, measured, nothing built): over
  18 routed seeds 37 % at a red, 27 % at moving traffic with priority, 19 % at a car stood in
  the box of a junction with no signal, 11 % untraced, no rings. `verify_traffic`'s routed
  drive prints it as `junction:` lines.
- `Q301` a car passes a parked vehicle abreast of one coming that leaves it room, and a car
  turning in behind it is not beside it (2026-12-14, the user's call): the bus on Causeway
  Bay's e7 had 0.43 m to spare past the queue coming and stood all drive. Over 18 routed seeds
  Causeway Bay's cars stood 30 s fall 13 → 0, held behind parking 175,094 → 22,034 car-ticks,
  metres 459,302 → 514,238, stops served 27 → 32. Open: a car still enters a junction it cannot
  clear behind one under way; the wandering bus's tail, 2 of 54 runs; Causeway Bay drives 20 %
  under `Q296`'s before.
- `Q300` two lanes bound for one lane file up, and a merge is waited for off a car's own road
  too (2026-12-13): two cars abreast on Wan Chai's e618 met in e341's signalled junction on the
  joined drive's seed 4 once `Q299` moved the traffic. Open: `Q182`'s other merges; Causeway Bay
  drives 12 % less with it.
- `Q299` a parked vehicle on a bend is passed half the passing vehicle's length wider
  (2026-12-13): the room rule reads the traffic's own `bend`, Causeway Bay 309 → 305 placed and
  Wan Chai 697 → 685. Over 18 routed seeds with `Q296`, `Q298` and `Q300`, cars held behind
  parking fall 1,047,381 → 175,094 car-ticks in Causeway Bay and 544,610 → 17,639 in Wan Chai,
  cars stood 30 s 74 → 13 and 49 → 2, stops served 34 → 27, 115 → 109 and joined 168 → 161.
  Open: Causeway Bay drives 28 % less as the freed cars queue at its junctions (`cars` is the
  dial); e7's bus beside a published bay; a wandering bus's tail swings over the last bay as it
  turns out of a back street (1 of 54 runs).
- `Q298` a join with no lane centre clear lands beside the parked row (2026-12-13), measured
  under `Q299`.
- `Q297` a stop's own vehicle owing the traffic's room (2026-12-13): built and withdrawn. Opening
  Wan Chai's e349 and e247 cut the joined drive's stops served 168 → 114 over 18 seeds, the
  routed minibuses standing at the give-way lines beyond; the vehicles stand.
- `Q296` the room a parked vehicle leaves is measured against what stands (2026-12-13): a fill
  car across from a bay walled four one-way streets to 1.8–2.0 m; `narrow_for_traffic` refuses 8
  fill in Causeway Bay and 2 in Wan Chai, and `tools/parked_room.py` grades it. Open: published
  bays alone pinch Causeway Bay's e11 and e10 and Wan Chai's e115, e44 and e158.
- `Q295` a turn's join reaches no further than the road's bend (the chord's swing dropped since
  `Q289`), a turn back is to the side its road lies, and a junction walk takes each stub move once
  (2026-12-13): held behind parking in Causeway Bay's routed drive 103,918 → 61,515 car-ticks,
  stops served 0 → 2. Open: rows on opposite kerbs a few
  metres apart read as one wall, e158's edge-out held by a car turning in behind, and the nearside
  landing for a blocked right turn. A join over the centre line was built and withdrawn (no gain,
  or three gates failed). On the user's call `parked` refuses fill or a frontage leaving a route's
  stop road less than its bus's room (`narrow_for_route`): Causeway Bay serves stops on all six
  seeds (7 → 14) and is gated; driven by day and night on Tung Lo Wan Road.
- `Q294` Android's back does what the cancel key does and quits only from HOME or a REPORT
  (2026-12-13); Godot's own quit is off while a menu is up. Open: the handset.
- `Q293` the touch handbrake's side is a CONTROLS pick, LEFT or RIGHT, default the steering
  thumb's side (2026-12-12). Open: the handset.
- `Q292` the touch handbrake is drawn as a bar the pedals' height, their slide arrows on the
  other side only (2026-12-12). Open: a new player's read, and the enter distance now the arrows
  are gone from that side (`P0-3b`).
- `Q291` the touch handbrake is a pad beside the pedals, slid onto by the driving thumb or held by
  a second finger (2026-12-10). Open: its enter distance and side on the handset (`P0-3b`).
- `Q290` a straight-on join takes the half-lane between two when no whole lane is clear
  (2026-12-10): Causeway Bay's e30 pinch is open, Wan Chai and joined byte-identical. Its other
  back-street pinches went on to `Q295`.
- `Q289` the turn is a cubic that leaves along its road and arrives along the next (2026-12-10):
  758 of 1,659 lane-moves had snapped their heading at the mouth, by up to 133°; seed 4 joined
  goes 3 → 0 signalled car-ticks. `check.sh` drives traffic on the two regions joined, 118 →
  153 s.
- `Q287` signal stops held clear of other stages' straight-on flows (2026-12-10): Wan Chai 6 and
  Causeway Bay 1 moved back, Percival Street 5.1 m; joined, 117 / 132 signalled car-ticks to 0.
- `Q286` the traffic batches culled to the camera and the sun's shadows (2026-12-09): −97k to
  −118k primitives a frame at `f_045`, −11k to −104k on the start line, 45–59 µs a frame. Owed: the
  gain on a handset, whose shorter shadow reach leaves more cars out.
- `Q285` the paint's cells sharing a material and a cell drawn as one mesh (2026-12-09): 46 + 16
  meshes fewer, 0 to −5 draws a frame for +2k to +7k primitives and 58 ms of load. Owed: the
  load on a handset.
- `Q284` the tramway in the paint's 300 m cells (2026-12-09): −16,768 primitives and −1 draw on
  the throttle route, frames pixel-identical.
- `Q283` HOME's one shift number (the best off it) and CONTINUE a full-width choice over PLAY
  (2026-12-09); free mode's hour back on its own page after a line on PLAY confused. Owed: the
  user's hand on a handset.
- `Q282` OPTIONS pages one line an option, the cameras one row, CONTROLS from the wheel down, and
  PAUSE's END asking again so BACK tapped down from a group never ends the run (2026-12-09). Owed:
  the user's hand on a handset.
- `Q281` the menu's highlight is the finger's on a touch screen (2026-12-09), held by a finger
  test in `verify_menu` since 2026-12-20. Owed: handset frames in both languages.
- `Q280` headlamp beams on the lenses (2026-12-09): 9° half-angle cones 9.5° down, 4° out. Owed:
  a night drive in each view, and a handset frame.
- `Q274` camera views: FAR, NEAR, HOOD and BUMPER on OPTIONS → DISPLAY (2026-12-09, after GT7 and
  Forza), first trial values. Owed: the user's drive of each, and handset frames.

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
quoting. Two values are `wan_chai` / `causeway_bay`.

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

Bundle, from `etl/out` (schemas: `city.json` 46, `roadgraph.json` 15, `roadsurface.json` 12,
`carriageway_region.json` 4, `basemap.json` 2)

| Counter | `wan_chai` / `causeway_bay` |
|---|---|
| Road graph | 792 edges, 614 nodes, 217 turn restrictions / 207, 166, 35 |
| Road surface triangles | 92,611 / 31,355; welded to 111,312 / 37,098 vertices (from 155,590 / 54,435, 2026-11-22) |
| Measured width, level 0 | 393 of 734 (53.5%) / 124 of 196 (63.3%) |
| Signs drawn | 840 of 3,276 published, 614 poles, 110 text plates / 279 of 1,009, 213, 51 |
| Lamps drawn | 997 of 1,263 candidates, `on_deck` 92, `min_kerb_clearance_m` 0.0397 / 361 of 441, 16, 0.1 |
| Railings read | 16,954 of 20,273 m / 6,356 of 7,169 m |
| Arrows drawn | 741 of 1,365 symbols, `stacked_disagreeing` 18, `placed_by_slot` 16 / 158 of 367, 0, 6 |
| Road marks drawn | 2,279 of 2,593 candidates, `host_off_carriageway` 267 / 568 of 626, 47 |
| Crossings drawn | 120 of 121, 762 stripes / 16 of 17, 80 |
| Box junctions | 20 of 20, 14,931 triangles / 4 of 4, 1,318 |
| Tramway | 132 rails (9,086 m), 63 tracks, `off_gauge_stations` 62 of 1,978 / 34 (2,854 m), 15, 11 of 433 |
| Tram lines | 60 directed tracks (4,393 m), 19 stops / 13 (1,371 m), 5 |
| Signals | 73 junctions, 72 staged, 178 approaches, 514 head posts / 22, 21, 41, 89 |
| Parked placed | 716 of 1,346 candidates / 340 of 705; no parked trams |
| Trees drawn | 2,254 of 2,331 / 3,317 of 3,427 |
| Planters | 19 beds of 22 rings, 30 walls, 897 m² planted, 10,166 triangles in 10 plan cells, 19,331 vertices (from 25,370) / 1 of 1, 5, 26 m², 374 in 3 |
| Welded paint and props (2026-11-22) | road lettering 70,129 → 48,857 vertices, stop library 39,993 → 16,121 / 1,224, 1,845; every written triangle unchanged |
| Bus route directions kept | 464 of 486 / 241 of 251 |
| Fare nodes, street spots | 48, 221 / 7, 166 |
| Harbour | 748,723 m² of sea / 177,055 m² |
| Parks | 86 polygons, 131,534 ground vertices painted / 57, 122,157 |
| Player fence | 14 components, 15 mouths, 5 touchdowns, 67 clipped ends / 2, 4, 0, 19 |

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
