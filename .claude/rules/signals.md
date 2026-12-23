---
paths:
  - "etl/config/hong_kong/signals.yaml"
  - "etl/pipeline/signals.py"
  - "etl/pipeline/drawnroad.py"
  - "etl/pipeline/config_blocks/signals.py"
  - "etl/tests/test_signals.py"
  - "game/scripts/traffic/signal_plan.gd"
  - "game/scripts/traffic/signal_controller.gd"
  - "game/scripts/traffic/signal_heads.gd"
  - "game/assets/shaders/signal_head.gdshader"
  - "game/tuning/signal_heads.tres"
  - "tools/make_signal_heads.py"
  - "game/scripts/traffic/signal_plan_profile.gd"
  - "game/tools/verify_signals.gd"
  - "game/tuning/signal_plan.tres"
---

# The signal plan and its controller — before marking work done

Mutation-check a new assertion; a seeded drive not meant to move stays byte-identical in both
regions (diff the whole `verify_traffic` output).

## The ETL stage — `signals.py`, the `signals` block, `surface.py`'s `junctions`, `roadmarks.transverse_host`

Paste the stage's `signals:` line for both regions, before and after (`P3-3a`, `Q173`), with
`stops by source` and `moved back`.

- **`RM1011` is the signal stop line by measurement** (115 of 120 within 15 m of a head; `RM1012`
  / `RM1013` p50 52 / 46 m): no give-way or STOP code in `stop_line_codes`.
- **The junction is `surface.py`'s stub cluster or a lone node — no radius** (`Q72`: 15 / 25 / 35 m
  give 297 / 240 / 202 junctions, no plateau).
- **The host fixes the JUNCTION, never the approach**: 68 of 120 stop lines cross no centreline, so
  the approaches are every level-0 edge entering it, stopped at `trim_m`.
- **A head is a second witness, not a second rule** (`Q173`): it signals a junction by the bar's own
  host rule. No posts floor or radius to clean up lone-head junctions.
- **A stop is held clear of another stage's straight-on flow** (`hold_clear`, `Q287`): the band
  between the rail-end curves of each straight move (`turn_curve` mirrors
  `TrafficTurns.turn_curve`: change both together). A turn and the approach's own stage are not
  swept; a flow past the edge's middle is `unclearable`, kept. Paste the `held clear` clause.
- **The stop moves BACK only** (`own_stop`): to the approach's own square bar, else a crossing's
  near edge.
- `axis_tolerance_deg` is the one free value and is authored: sweep it and paste the stages table.
- A junction a neighbour's edge reaches is refused (`at_seam`).

## The heads (`P3-3e`) — `bind_heads`, `signals.heads`, `make_signal_heads.py`, the head scripts and shader

Paste the stage's `bound` clause for both regions and `verify_signals`' `heads:` lines.

- **The binding is the kerb's side, never `ANGLE` or the code** (`Q76`, `signs.facing_from_side`).
- **Never a dark head**: an entry the plan does not hold at its junction and stage is refused and
  counted.
- **A post of `pedestrian_codes` alone is refused, and still witnesses its junction** (`Q343`):
  a code joins the list on the symbol layer's drawing or a facing-pair count, never on its
  letter. `ANGLE` is a facing by code and was measured worse than the kerb's side as the
  binding (44 of 72 against 56): do not swap them.
- **The circuit is `UV.x`** (`Q226`: Compatibility read `COLOR_0` alpha as 0; a batch with custom
  data owes a white instance colour). A shader change owes a frame on BOTH renderers (`GODOT=` a
  wrapper adding `--rendering-method gl_compatibility`) and `grep -i "shader error"`.
- Lit by day: the emission does not multiply `night_lights`.
- A drawing change is `python tools/make_signal_heads.py`, `test_make_signal_heads.py`
  (byte-identical) and a forced reimport before any frame.

## The plan and controller

`tools/check.sh`, and `verify_signals`' `plan:` line for both regions.

- **The timeline is a pure function of the clock** (`light_at`).
- The conflict check is graded on a junction built to fail it (`_check_the_checker`).
  `CONFLICT_DEG` checks the ETL's result and is not its tolerance; do not tie them.
- Every timing is authored (`signal_plan.md`): TD publishes none.
- **The player's red** (`P3-3d`: `SignalController.observe`, `StopLine.crossed_by`, `watch:`) is
  counted, never paid or docked until the user says which. The taxi's MIDDLE crosses; the line is
  `width_of` wide.

The traffic that obeys the plan (`traffic_system.gd`, `traffic.tres`, `verify_traffic.gd`) has its
own rule, `traffic`.
