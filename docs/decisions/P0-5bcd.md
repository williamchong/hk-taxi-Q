# `P0-5b/c/d` — Five handling bugs no linter catches

**Status.** Done · numbers superseded by `Q50`

- `rolling_resistance_mps2` is capped at the deceleration that lands on zero this tick.
- A `Node3D`-typed `@export` does not resolve from a hand-authored `.tscn`; it reads null.
- Measure drag and braking on `skidpad.tscn`, never on the city: a 0.14° gradient is the whole
  quantity under test.
