class_name HandlingProfile
extends Resource
## Arcade vehicle feel, as data: how the game answers the player, whatever car
## is under it. The car's own numbers — mass, drive, brakes, suspension — are
## `CarSpec`'s, one table per car.
##
## CLAUDE.md hard rule 4: tuning values are data, never constants in code.
## This script declares the schema and nothing else — the numbers live only in
## game/tuning/handling.tres. Deliberately no defaults here: a profile that was
## never assigned reads as all-zeroes and fails loudly, rather than quietly
## driving on values buried in a script.

## The model is Godot's VehicleBody3D/VehicleWheel3D, driven from these numbers,
## with the engine's tyre force replaced by `TyreVehicleController`'s per-wheel
## model, whose numbers are `TyreProfile`'s (`Q152`). The engine-tyre grip and
## drift dials went with the engine-tyre control car (2026-10-05); `Q50` to
## `Q89` record them. See also docs/GAME_DESIGN.md "Controls".

## Path to the shipped table, so a tool that needs one of its design targets
## (`verify_fares.gd`, for `drift_slip_threshold_deg`) cannot load a second
## file.
const PATH: String = "res://tuning/handling.tres"

@export_group("Steering")
## Steering angle at the car's `max_speed_kph`; its lock at rest is the car's
## (`CarSpec.steer_angle_max_deg`). Lower keeps the car stable at speed.
@export_range(0.0, 60.0, 0.5, "suffix:°") var steer_angle_at_top_deg: float
## Seconds to reach full lock from centre: the rack, the same at every speed
## and for every input method. A key's ramp is the input's, not the car's
## (`KeyboardSteerProfile`, `Q210`): the car is tuned against a linear input.
@export_range(0.01, 1.0, 0.01, "suffix:s") var steer_attack_s: float
## Seconds to return to centre when input is released.
@export_range(0.01, 1.0, 0.01, "suffix:s") var steer_release_s: float

@export_group("Drive")
## The car's own speed (`_car_kph`, so the pace's root times this on the road)
## above which the drive eases off toward the limiter: full under it, none at
## `CarSpec.max_speed_kph`. The game's, not the car's: the Crown Comfort's
## power would carry it from 60 to 120 kph on the road in three seconds at
## pace 2, and a city street is over in that time. Godot has no limiter of its
## own, and a hard one flips the drive between full and nothing tick to tick.
@export_range(0.0, 200.0, 1.0, "suffix:kph") var drive_fade_from_kph: float
## The fade's shape: the drive left is the share of that band still ahead, to
## this power. 1 is a straight line; 2 sheds the drive early, so the last of
## the speed comes slowly.
@export_range(0.5, 4.0, 0.1) var drive_fade_curve: float

@export_group("Drift")
## Seconds for the drift to reach full engagement while the button is held.
##
## Short: the tail should step out when the player asks, not a moment later.
@export_range(0.01, 1.0, 0.01, "suffix:s") var drift_attack_s: float
## Seconds for the drift to let go after the button is released. The tyre
## model's rear side cut fades with it (`TyreVehicleController`, `Q153`).
##
## Built for the engine-tyre car's tap (`Q84`), which it did not fix, and kept for
## Q83's touch scheme, which holds drift past a thumb threshold and needs the
## engagement to exist for its hysteresis.
##
## ⚠️ **Asymmetric with drift_attack_s on purpose, and the asymmetry is the
## feature.** Same shape as steer_attack_s / steer_release_s above, and for the
## same reason — the car should answer the input immediately and let go slowly.
## Do not collapse the two into one number to "restore consistency".
##
## ⚠️ **`InputRouter.handbrake` stays a bool and this duration lives here** (Q83): the
## router is the single source of player *intent* and the intent is binary. A ramp
## there would report held while nothing is held and lie about the button.
@export_range(0.01, 3.0, 0.01, "suffix:s") var drift_release_s: float
## Slip angle above which the drift scores style points. Since `P3-49` it is
## read: `FareSystem`'s drift skill pays per `SkillProfile.drift_s` (past `drift_min_s`) the slip
## holds at or over it, each award a step more, so it is a design target the skidpad grades dwell
## against (`Q84`), never a knob turned to make a slide pay.
@export_range(0.0, 90.0, 1.0, "suffix:°") var drift_slip_threshold_deg: float
## Fraction of rolling speed shed per second when coasting — engine braking.
## Small values glide, large values stop the car the moment you lift off.
##
## ⚠️ **0.15 since 2026-10-05, the whole of the coast's viscous term.** Until
## then it was 0.05 and Godot's `default_linear_damp` (0.1) supplied the rest —
## measured on the pad, 0.100/s with this at zero — but that damping acted with
## the throttle down too, about 2,900 N at 75 kph against a real car's 200 N of
## air, and held the real taxi under 80 kph. `taxi.tscn` replaces the body's
## damping with 0 and this took its share, so a coast decays as before (`Q153`).
@export_range(0.0, 1.0, 0.01) var coast_drag_per_s: float
## Speed-independent share of the coasting deceleration — rolling resistance.
##
## ⚠️ **The term that actually stops the car.** Viscous drag is an exponential
## decay with no zero: every halving of speed halves the force meant to remove
## it. With this at 0.0 a skidpad coast from 30.6 km/h was **still rolling at
## 3.9 km/h 13.8 s later**, and the same pedal that would have braked it
## reverses below STATIONARY_KPH — so there was no way to bring it to rest at
## all. At the shipped 0.8 the same coast reaches a dead stop in 6.5 s, and
## 5 km/h takes 1.5 s.
##
## This is what makes coasting shed a similar speed per second at 5 km/h as at
## 50, which is how a driver expects a car to behave.
@export_range(0.0, 5.0, 0.05, "suffix:m/s²") var rolling_resistance_mps2: float

@export_group("Collision and recovery")
## 0 = head-on stop, 1 = full glancing deflection. Glancing hits deflect;
## head-on hits cost speed, never control.
@export_range(0.0, 1.0, 0.01) var collision_deflection: float
## Fraction of speed retained after a head-on impact.
@export_range(0.0, 1.0, 0.01) var collision_speed_retained: float
## How much of the closing speed a hit on a moving car or a tram gives back
## (`Q180`): the coefficient of restitution, 0 a crash that sticks, 1 a bounce
## that loses nothing. Crash reconstruction's, cited in `Q180`; a wall never reads
## it — it stays the arcade response above.
@export_range(0.0, 1.0, 0.01) var collision_restitution: float
## Seconds over which a wall turns the nose along it. The slide above turns
## the car's TRAVEL along a face it clips and leaves the nose pointing into
## it, so a 30° clip was 35–45° of slip on the next tick: the tyres scrubbed
## the speed off against the wall and the car came to rest on it. While a wall
## is touched the car is yawed toward its own travel at the angle between the
## two over this many seconds. A wall only: a car or a tram that gives is left
## to the push. 0 is off, the spin halved as it was.
@export_range(0.0, 2.0, 0.01, "suffix:s") var collision_align_s: float
## Seconds before an upside-down car auto-rights itself.
@export_range(0.0, 5.0, 0.05, "suffix:s") var auto_right_delay_s: float
## Clearance given to a righted car so it does not respawn inside whatever it
## came to rest against (1.5; `Q345` moved these three here unchanged).
@export_range(0.0, 5.0, 0.05, "suffix:m") var righting_lift_m: float
## Spin retained after a wall scrape (0.5). A glancing hit must never take control.
@export_range(0.0, 1.0, 0.01) var scrape_spin_retained: float
## Fraction of top speed over which the limiter eases the drive to zero where
## the fade above does not (0.15): the limiter's own shape, not a feel dial —
## the feel is `drive_fade_*`. ⚠️ Divided by: never zero.
@export_range(0.01, 1.0, 0.01) var limiter_taper: float
