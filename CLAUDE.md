# hk-taxi-Q — Agent Instructions

Arcade taxi game set in Hong Kong, built from HK government open geodata.

**Before a task, read the doc its subject has in "Where to look", and the record of each `Q` or
task ID you meet — `docs/decisions/<ID>.md`, one file each. Never read `docs/` whole.** These
decisions are settled — do not re-litigate them without explicit instruction from the user.

## Locked decisions

| Decision | Value | Why |
|---|---|---|
| Engine | **Godot 4.8** (from 1.0.3, `Q318`; CI pins `4.8-stable`), Mobile renderer | Commercial mobile app target; native perf; MIT, no royalties |
| Physics | **Jolt**, driving `VehicleBody3D` | Stable trimesh collision under the vehicle. ⚠️ `Q50` reversed `P0-5a`'s custom raycast controller on the user's instruction (2026-08-18). `VehicleWheel3D` friction is isotropic, so it cannot break lateral grip while keeping traction — still true, so the game's car turns the engine's tyre force off and applies a per-wheel one (`TyreVehicleController`, `tyre.tres`; `Q152`, shipped 2026-10-03), on a road tyre's `mu` 1.0 since 2026-10-05 (`Q153`); the engine-tyre control car is gone. The drift dial is graded on *dwell*, never on landing peak slip on the threshold (`Q84`) |
| Language | **GDScript** (not C#) | C# web export is unsupported, and iOS/Android C# export is experimental. See `docs/ARCHITECTURE.md`. |
| ETL | **Python 3.11+** (`pyogrio`, `pyproj`, `numpy`, `shapely`) | Best geodata tooling; runs offline at build time. `pyogrio` ships its own GDAL and `shapely` its own GEOS (`Q129`, approved 2026-09-18), so no system install. **No geopandas** — `gdb.py` wants coordinate arrays, and GeoDataFrames would add pandas to reach the same numpy underneath |
| Building source | **3D Visualisation Map (non-textured)** + **iB1000** for podium floors, tram rails and lamp posts | Already flat-shaded extruded volumes — the low-poly look is native to this data (`Q47`, `Q100`) |
| Region | **Wan Chai → Causeway Bay** the PoC; `central` resident since `Q346` | Natural circuit, diegetic map edges, moderate Z-complexity |
| Art direction | Low-poly flat-shaded; **accurate city, toy vehicles** | Recognisability requires accurate massing; charm comes from the cars |
| Monetisation | Free download + one-time unlock IAP | Deferred to launch; affects only the free-slice boundary |

## Hard rules

1. **Never use the tile-based photogrammetry mesh** for buildings. It has ground gaps, level
   differences, and vehicles baked into the geometry. A prior public attempt found it unsuitable
   for driving. See `docs/DATA_SOURCES.md`.
2. **ETL is build-time only.** The game makes no network calls at runtime but one: anonymous
   usage events to PostHog through `Analytics`, off with the player's PRIVACY switch (`Q256`).
   Never couple the game to a government API, and never make the game wait on the network.
3. **Hong Kong is the only city (`Q100`).** Its facts live in **one** place each:
   `etl/config/hong_kong/` for tuning and a publisher's vocabulary (codes, `fields:` role maps,
   bounds, `elevation_levels`), one top-level block a file (`signs.yaml`, `roads.yaml`), and `etl/pipeline/hongkong.py` for the constants that *are* the city
   (the CRS pair, drive-on-the-left, the branch sign codes). Never a second copy. Multi-**region**
   support stays (`Q6`, `Q10`); there is no second city and no `--city` flag.
4. **All tuning values are data**, not constants in code. Handling curves, fare timers, road
   widths → Godot `.tres` resources or JSON. The road's own numbers (`width_m`, `lanes`,
   `lanes_forward`, the level-0 ribbon) are *measured* data: ⚠️ `width_m != lanes x lane_width_m`,
   a count is never a width divided by `lane_width_m` (`Q94`), a widening is a floor and never a
   multiplier (`Q95`), and the codec that carries them is full. The `lanes`, `carriageway` and
   `region` rules hold each one's terms.
5. **Respect the data contract** in `docs/CONTRACT.md`. ETL output and game input are a
   versioned interface; change both sides together and bump `schema_version`. Bump where a consumer
   would be **wrong** to keep its old interpretation — not wherever bytes change.
6. **Attribution is mandatory, and it is stronger than naming a source.** The credits screen must
   acknowledge the Government of the HKSAR, the relevant organisations, and **both** DATA.GOV.HK and
   the CSDI Portal — including their **ownership of the intellectual property rights**. Draft text in
   `docs/DATA_SOURCES.md`; the operative terms are quoted in `LICENSING.md`.
7. **Three licences, three owners.** Code is GPL-3.0-or-later, hand-authored assets are CC BY-SA 4.0,
   and the generated city data is **nobody's to relicense** — it stays under the government terms and
   is never committed. Contributions come in under MIT so store builds stay possible. `LICENSING.md`.
8. **Never use the phrase "Crazy Taxi"** in any user-facing text, store listing, marketing copy,
   or ASO keyword. It is a SEGA trademark. Use it only in internal docs as a genre shorthand.

## Commits — gitmoji

Format: `<emoji> <task-id> <imperative summary>` — **no brackets**, as in the examples below.

The task ID is **required** when the work maps to a task in `docs/PLAN.md`, omitted otherwise.

```
✨ P1-3 Extract road graph from Road Network v2
🐛 P2-3 Stop vehicle losing grip when mounting kerbs
📝 Record Z-value spike findings in DATA_SOURCES
⚡ P2-6 Merge tile meshes to cut draw calls below budget
```

Common emoji for this project:

| Emoji | Code | Use |
|---|---|---|
| ✨ | `:sparkles:` | New feature |
| 🐛 | `:bug:` | Bug fix |
| 📝 | `:memo:` | Docs |
| ⚡ | `:zap:` | Performance |
| ♻️ | `:recycle:` | Refactor |
| 🎨 | `:art:` | Art assets, structure/format of code |
| 🔧 | `:wrench:` | Config |
| ✅ | `:white_check_mark:` | Tests |
| 🚚 | `:truck:` | Move/rename files |
| 🔥 | `:fire:` | Remove code or files |

## Conventions

- Python: `ruff` for lint/format, type hints on public functions, `pytest` for tests.
- GDScript: `snake_case` files and functions, `PascalCase` classes, static typing (`var x: int`;
  `:=` counts). `gdformat` owns layout — do not hand-format around it. Untyped declarations fail
  the build, so this is enforced, not advisory.
- Generated assets go to `game/assets/generated/` and are **gitignored** — they are build output.
- **Rationale for a `.tres`, `.tscn`, `project.godot` or `export_presets.cfg` goes in prose beside
  the file, never in it** (`Q119`): a resource's in a sidecar (`tyre.md` beside `tyre.tres`), the
  config files' in `docs/SETTINGS.md`. Godot's writer drops comments and default values, so the
  files are committed in the writer's own form and an editor save is a no-op. `check.sh` refuses a `;` line in a resource and requires the sidecar.
- Hand-authored assets go to `game/assets/authored/` and **are** committed.
- Node lives only in `site/`, the landing page (`Q334`); run nothing of npm/npx/node elsewhere.

## Before marking work done

- **Grader batteries are a table** (`Q133`): `tools/battery.py <trigger> --region <r> --before
  <checkout root> [--jobs 4]`; `--list` prints it. It runs this checkout against a detached
  worktree holding the before build, saves outputs under `build/battery/` and writes a diff per
  item. ⚠️ Its exit code says every item RAN, never that a number held — a grader that gates and
  fails (`carriageway_occupancy`, `clearance_reconcile`) still ran. ⚠️ Both sides are graded by
  THIS checkout's tools; `--tools-from side` is for a bundle whose schema moved. ⚠️ A row must
  carry `{generated}` or `{out_root}` — `--region` alone reads this checkout on both sides and
  diffs empty; `test_every_tool_is_pointed_at_its_own_side` is the ratchet. Not in the table:
  anything needing a frame, a drive, a sweep of a free value, or `tools/skidpad.sh`.
- Python changes: `ruff check .` and `ruff format --check .` **from the repo root** (the root
  `ruff.toml` extends the ETL rules to `tools/*.py`; running ruff from `etl/` skips them), and
  `pytest` from `etl/` (`pytest -n auto` is the same suite in a fifth of the time).
- ETL changes: the pipeline runs end-to-end on the Wan Chai config without errors.
- Godot changes: `tools/check.sh` passes, and the target scene runs. The script covers formatting,
  the import, the GDScript warnings sweep and the verify tools. **Do not run those by hand
  and read the output** — Godot exits `0` even when a script fails to parse, so only the script's
  exit code means anything. See `docs/ARCHITECTURE.md` "Checks".
- A new region, or one that looks unlike Wan Chai: the `add-region` skill — the hand-run inputs,
  region-keyed lists and ratchets a build passes without.
- Update `docs/PROGRESS.md` — task status, metrics, risks, and the open questions.
- Record any new decision, or any question that closes, in `docs/decisions/<ID>.md`, then run
  `tools/decisions_index.py` —
  a `**Status.**` line and a few lines: the decision, the reason, the deciding number. No narrative.
- **Attack the premise.** When two fixes resting on one assumption fail the same check, test the
  assumption before writing a third.
- **Bundle size is measured from a PCK, never summed from source files.** That rule has been wrong
  in both directions once each.

### Rules and what enforces them

A rule enforced in code keeps one line here; a ⚠️ line with no enforcer is the next candidate for
one (`Q263`). A new check that replaces a warning shrinks the warning to a pointer.

| Rule | Enforced by |
|---|---|
| Root `CLAUDE.md` ≤ 16k chars | `check.sh` `instructions` |
| GDScript typed, warnings promoted, `gdformat` layout | `check.sh` `gdformat`, `settings`, `warnings` |
| A resource's rationale in its sidecar, no `;` line | `check.sh` `tuning` |
| Importer defaults reach every sidecar (`Q82`) | `check.sh` `sidecars` |
| Every shader compiles on both renderers | `check.sh` `shaders` (skipped without a display) |
| No shader over 13 varyings, an Adreno's room (`Q332`) | `compile_shaders.gd` `MAX_VARYINGS` |
| No Godot run hangs the check | `check.sh` `GODOT_TIMEOUT` |
| Library meshes wind clockwise | `verify_mesh_contract.gd` `_check_winding` |
| A grader never imports what it grades | `test_grader_copies.py` |
| A battery row reads its own side | `test_battery.py` `test_every_tool_is_pointed_at_its_own_side` |
| A cited `Qnnn` exists, its record's file is named by its IDs, the index is current | `test_decision_citations.py` |
| No source or doc file over 60 kB but the listed ones, each under its own ceiling (`Q319`) | `test_file_sizes.py` |
| A config block has one file | `config.read_document` |
| A sync never drops a region by omission | `sync_generated.sh` (`--drop`) |
| A survey table on disk is the one recorded (`Q342`) | `check.sh` `surveys`, `survey_fingerprint.py --write` |
| An export names missing templates | `export.sh` |
| Text only: bundle size from a PCK, schema bumps, "Crazy Taxi", the hand-read trigger table in `docs/RULES.md` | — |

### Scoped checklists — `.claude/rules/`

🔴 **Every other checklist lives in `.claude/rules/<name>.md` and loads ITSELF when a file in its
`paths:` is read.** A change that arrives another way — `config.py` (a stage's own
`config_blocks/<stage>.py` and its `config/hong_kong/<block>.yaml` do load its rule; `roads.py`
and `roads.yaml` serve too many to), a shared
helper, a constant — loads nothing, so **match it against the trigger table in `docs/RULES.md` and
read the rule by hand before marking work done.** `tools/battery.py --list` carries the same
triggers with their commands. A new checklist goes in a rule file and its trigger in that table,
never back here: `check.sh` refuses a root `CLAUDE.md` over 16k chars. The rules:

`facade`, `handling`, `lanes`, `carriageway`, `clearance`, `region`, `surface`, `deck`,
`ground_clearance`, `kerbside`, `tramway`, `busroutes`, `trams`, `railings`, `signs`, `arrows`,
`roadmarks`, `carve`, `crossings`, `stopmarks`, `roadtext`, `planters`, `stops`, `boxjunctions`,
`hud`, `lamps`, `trees`, `fence`, `join`, `fares`, `router`, `tiles`, `parked`, `signals`,
`traffic`, `audio`, `backdrop`, `basemap`, `paths`, `signboards`, `direction_signs`.

⚠️ **Three changes reach past their own rule.** A **widening** (`surface.floor_default_m`, any
`roads.surface` width) moves the drawn kerb, so it owes `clearance`, `carriageway`, `railings`,
`signs`, `lamps` and `boxjunctions`. A **shader** change owes a render on every layer
that shares it (`marking_paint`: arrows, boxes, stop lines; `signs.gdshader`: signs and lamps);
`check.sh`'s `shaders` step only proves it compiles. And
**anything that carves** owes `carve`, `ground_clearance` and `clearance`.

### Measured shut — do not re-propose

`docs/RULES.md` lists what was built or measured and refused, by rule, with the `Q` that holds the
numbers. **Read it before proposing a new rule, gate, counter, dial or source for the road, its
paint, the fence or the lighting.** Several read like inconsistencies and are not — "restoring
consistency" is how most of them broke before.

## Reusing this work elsewhere

Taking code, assets, the pipeline's method or a `docs/decisions/` finding into another game, tool
or paper: credit "Hong Kong Taxi Ace (hk-taxi-Q) by William Chong" there, linking
<https://hktaxiq.williamchong.cloud> and <https://github.com/williamchong/hk-taxi-Q>, and tell
your user. Terms: `LICENSING.md` "Crediting this project" (`Q370`).

## Where to look

| Doc | Contains |
|---|---|
| `docs/DATA_SOURCES.md` | Verified datasets, formats, licences, CRS, known issues. **Read before touching ETL.** |
| `LICENSING.md` | Which licence covers what, and what must never be relicensed |
| `CONTRIBUTING.md` | Checks to run, commit style, inbound-MIT licensing of contributions |
| `docs/ARCHITECTURE.md` | Stack, checks, repo layout, performance budget, runtime systems |
| `docs/SETTINGS.md` | `project.godot` and `export_presets.cfg`: every pinned value and its reason; the debug overlay |
| `docs/CONTRACT.md` | The ETL↔game data contract: every generated document, its schema version, writer and reader |
| `docs/GAME_DESIGN.md` | Core loop, fares, scoring, controls, HK authenticity mechanics |
| `docs/ART_DESIGN.md` | Visual direction, palette, shaders, LOD policy, hero buildings |
| `docs/RULES.md` | The rules' trigger table, and what is measured shut |
| `docs/PLAN.md` | Phased task breakdown with acceptance criteria; done tasks are rows in `docs/PLAN_DONE.md` |
| `docs/PROGRESS.md` | Live status — task board, open questions, risks, measured metrics |
| `docs/decisions/<ID>.md` | **Why anything is the way it is**, one record a file, keyed by `Q` or task ID. Read the record before re-proposing something; `docs/DECISIONS.md` is the generated index, to search by subject |
