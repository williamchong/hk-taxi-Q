// The body of `city_facade_clean.gdshader`, which carries its header: why the
// look is drawn this way, and what each trick costs. Moved here verbatim so
// `city_facade_cel.gdshader` (`P3-64`, `Q158`) draws the same surface under a
// banded sun, and so the two can never drift apart.

#include "res://assets/shaders/colour.gdshaderinc"

// The rig's exposure (`Q38`): `colour.gdshaderinc` has the account. After
// `vertex_srgb_to_linear`, on `COLOR_0` only.
global uniform float exposure_anchor;
// The rig's hour (`Q160`; `scripts/world/lighting_rig.gd` sets both). `sky_light`
// multiplies every painted sky reflection below — the glazing's mirror and the
// wall's bounce are colours authored for noon, and a pane that mirrors a blue
// sky at midnight is the tell. `night_lights` is 0 by day and 1 at full night
// and scales the floodlights. ⚠️ The project defaults are white and 0, so a
// scene with no rig, and a rig that never moves, draw what they always drew.
global uniform vec3 sky_light;
global uniform float night_lights;
// The unit vector toward the key light (`Q371`), written by the rig beside the
// two above. The project default is straight up: no rig, no glint at street
// level.
global uniform vec3 sun_toward;

// ⚠️ **Read at BOTH sites `COLOR` is consumed here, and that is not a
// convenience.** The vertex stage takes the building's colour into CIELAB to
// pull the pane's chromaticity toward it (`Q45`), and the fragment stage uses it
// as albedo. Lab is not a linear space, so scaling before the conversion and
// scaling after it are different pulls — and the pull the `A‴` frames were
// accepted on is the one taken on the *exposed* colour, because that is what the
// ETL baked. Anchor first, then convert.

// Marker values, matching `SurfaceClass` in `etl/pipeline/config.py`.
const float MARKER_FACADE = 0.0;
const float MARKER_GROUND = 1.0;
const float MARKER_STRUCTURE = 2.0;

// `floor(UV2.x)` is `marker + MATERIAL_BASE * material` (`Q371`,
// `facade.material_code`): class in two bits, then `whole`; 0 off the list.
// ⚠️ A wire format, like the markers: `FacadeClass` in the ETL.
const float MATERIAL_BASE = 8.0;
const float LISTED_GLASS = 1.0;
const float LISTED_METAL = 2.0;

// The ETL quantises the phase to `k / 256` (`_PHASES` in `buildings.py`), so the
// integer seed round-trips exactly. Hashing the integer rather than the fraction
// keeps neighbouring seeds far apart in every derived decision.
const float PHASE_STEPS = 256.0;

// The podium line on `COLOR_0.a` (`Q195`), `PODIUM_STEP_M` in `buildings.py`:
// codes 1-254 are the line in half metres above the object's own base, the
// `UV.y` frame. 255 is no line — the byte every vertex carried before — and so
// is 0, so a renderer that drops vertex alpha draws no cornice rather than one
// at the foot of every wall.
const float PODIUM_STEP_M = 0.5;

// Which draw each per-building decision takes from `draw()`. Named so that two
// decisions cannot share a slot unnoticed: a shared slot is one draw read twice,
// and it would tie — say — every glazed building to the accent colour with
// nothing in a frame to say why. ⚠️ **The numbers are the look**: renumber one
// and every building redraws that decision. A new decision takes the next free
// number.
const float DRAW_GLAZED = 1.0;
const float DRAW_ACCENTED = 2.0;
const float DRAW_VALUE = 3.0;
const float DRAW_ACCENT_PICK = 4.0;
const float DRAW_GRAMMAR = 5.0;
const float DRAW_BAY_SCALE = 6.0;
const float DRAW_TWO_STOREY = 7.0;
const float DRAW_PANE_TINT = 8.0;
const float DRAW_PANE_BOW = 9.0;
const float DRAW_SHOPFRONT = 10.0;
const float DRAW_SHOP_HEIGHT = 11.0;
const float DRAW_WARM_COOL = 12.0;
const float DRAW_PANE_L = 13.0;
const float DRAW_PANE_B = 14.0;
const float DRAW_FLOODLIT = 15.0;

// The CIELAB constants `lab_to_linear` and `linear_to_lab` share — D65 white,
// the (6/29)³ knee and the 24389/27 linear-segment slope, exactly as
// `etl/pipeline/colour.py`'s `_WHITE` / `_EPSILON` / `_KAPPA`. Named once so
// the forward and inverse conversions cannot drift apart: a disagreement
// between them is a colour shift on every jittered pane.
const vec3 LAB_WHITE = vec3(0.95047, 1.0, 1.08883);
const float LAB_EPSILON = 0.0088564517;
const float LAB_KAPPA = 903.2962963;

group_uniforms massing;
// How far the ETL's vertex colour is pulled toward `base_colour`. Not 1.0: the
// vertex colour carries the city's per-building variation and washing it out
// entirely throws away real information for no gain.
//
// ⚠️ **It is *not* an old-below / new-above grain, which is what this comment
// claimed until `Q34`.** That reading was tested and refused: height explains
// 0.9% of measured facade lightness. What the colour does carry is the measured
// hue from `facade_hue`, the per-building jitter, and a material drawn from that
// hue — see `etl/config/cities/hong_kong.yaml`'s `material_assignment`.
//
// ⚠️ **A trial home for the palette, not its home.** The palette lives in the
// city config (CLAUDE.md hard rule 4); this exists so a level can be judged
// before anyone pays for a rebuild, and is expected to sit at 0 once whatever it
// proved has been written back into the bands. The `.tres` has the verdict.
uniform vec3 base_colour : source_color = vec3(0.91, 0.92, 0.93);
uniform float base_wash : hint_range(0.0, 1.0) = 0.82;
// Per-building brightness spread, from the phase seed. `colour_jitter` in the
// city config does the same job in vertex colour; this one exists because it can
// be judged without a rebuild. Seeded, so it is stable frame to frame.
// ⚠️ **Measured, not chosen** — see the 2026-08-06 probe in `docs/PROGRESS.md`.
// Across 140 buildings of one sheet the between-building spread is ΔE 17, and it
// is lopsided: **L\* sd 18.05 against b\* 7.44 and a\* 3.50**. So the fabric
// varies a lot in *lightness*, a little along **warm-cool**, and almost not at
// all in hue — 69% of buildings are perceptually near-neutral. ±7% was roughly
// ±3 L\*, several times smaller than what the photographs show, which is why a
// block read as one mass.
//
// ⚠️ That photographic spread is an *upper* bound and this stays well under it:
// a quarter of the survey's `L*` variance tracks nothing but how many pixels the
// building covered, so it overstates how much real albedo varies.
uniform float value_jitter : hint_range(0.0, 0.6) = 0.2;
// The warm-cool axis, per building. `b*` varies twice as much as `a*` in the
// photographs, which is cream against grey-blue — so this shifts red against
// blue and leaves green alone rather than rotating hue properly.
uniform float warm_cool_jitter : hint_range(0.0, 0.3) = 0.07;

group_uniforms panels;
// The measured storey height, still: the massing is real and the floor rhythm
// should be. What changes is that glazing spans a *group* of storeys.
uniform float floor_height_m : hint_range(2.0, 6.0) = 2.8;
uniform float band_storeys : hint_range(1.0, 6.0) = 2.0;
// Share of each band the glazing ribbon occupies.
uniform float glass_ratio : hint_range(0.0, 1.0) = 0.52;
// Structural bay, not a window column. ~9 m is a real curtain-wall module and,
// unlike a 2.4 m one, it is still several pixels wide at the far plane — which
// is why the fade below can run four times further out than the sibling's.
uniform float bay_width_m : hint_range(2.0, 24.0) = 9.0;
uniform float mullion_ratio : hint_range(0.0, 0.5) = 0.08;
uniform float mullion_darkness : hint_range(0.0, 1.0) = 0.35;
// Where the tower grid starts. A podium is shopfront and plant, not flats.
// Authored, not measured — and since `Q195` only the fallback: a building with
// an iB1000 podium line on `COLOR_0.a` uses that, and only that one draws a
// cornice.
uniform float podium_height_m : hint_range(0.0, 40.0) = 12.0;

group_uniforms street;
// ⚠️ **The podium is the only part of a facade a driver ever meets, and masking
// it is what made the first screenshot of this shader read as blank card.** The
// tower grid is invisible from a car at 1.5 m of eyeline; everything below
// `podium_height_m` is what fills the frame. So the podium gets its own
// elements rather than being a hole in the mask: a shopfront ribbon, a cornice
// where it ends, and — on an accent building — the colour, down here where it
// is seen rather than forty storeys up.
uniform float shopfront_base_m : hint_range(0.0, 4.0) = 0.7;
uniform float shopfront_top_m : hint_range(1.0, 12.0) = 4.6;
// ⚠️ **Not every building, which is what this used to be.** "At street level even
// a solid mass has shops in it" is true of Hennessy Road and false of a
// convention centre, an MTR entrance or a waterfront podium — and applied
// unconditionally at one height and one pitch it draws the same dark ribbon
// along an entire street, which is the most repetitive thing in the frame
// precisely because it is the part a driver is closest to.
//
// ⚠️ **This cannot be made *correct*, only varied.** The massing dataset is
// geometry: no land use, no building use, no ground-floor attribute. The shader
// knows height above base, a surface marker and a seed, so which buildings
// really have shopfronts is not knowable here or anywhere else in the pipeline.
// Fixing that means a land-use source and a schema bump; see `docs/PROGRESS.md`.
uniform float shopfront_share : hint_range(0.0, 1.0) = 0.55;
// Podium piers are structural and much heavier than a curtain-wall mullion, so
// a shopfront is discrete openings rather than a continuous band of glass.
uniform float shopfront_pier_ratio : hint_range(0.0, 0.9) = 0.46;
// The line where the podium stops and the tower starts. Thin, and in metres
// rather than as a ratio so it stays one architectural element at any height.
uniform float cornice_thickness_m : hint_range(0.0, 2.0) = 0.5;
uniform float cornice_darkness : hint_range(0.0, 1.0) = 0.28;

group_uniforms treatment;
// Share of buildings that carry no glazing at all — a plain white mass. The
// single most important number here: it is what makes the city read as composed
// solids rather than as one repeating surface.
uniform float solid_share : hint_range(0.0, 1.0) = 0.38;
// Share that take a saturated colour. Sparing on purpose; the reference art
// uses one bold colour against a lot of white, and raising this reads as a
// theme park rather than as a city.
uniform float accent_share : hint_range(0.0, 1.0) = 0.22;
// Share of a storey band the accent spandrel occupies, measured from the edge
// of the glazing. A *course* rather than all the remaining solid: colouring
// every non-glazed strip makes the building read as the accent with white
// stripes, which is the wrong way round.
uniform float accent_course_ratio : hint_range(0.0, 0.5) = 0.15;

group_uniforms archetypes;
// ⚠️ **One grammar for every building is what reads as "repeated", and the phase
// does not fix it** — offsetting the same grid still leaves the same grid. A
// street photograph of Hong Kong has three or four *different* architectural
// grammars in one frame: vertical-fin towers with continuous piers and no
// horizontal banding at all, full mirror curtain wall, punched windows in solid
// stone, and horizontal ribbon. So the seed picks a grammar, not just an offset.
//
// They are one grid with different ratios rather than four code paths: a fin is
// the horizontal cut switched off and the piers widened, curtain wall is both
// masks nearly open, punched is both nearly closed.
uniform float fin_share : hint_range(0.0, 1.0) = 0.24;
uniform float curtain_share : hint_range(0.0, 1.0) = 0.16;
uniform float punched_share : hint_range(0.0, 1.0) = 0.22;
uniform float fin_pier_ratio : hint_range(0.0, 0.9) = 0.36;
uniform float punched_pier_ratio : hint_range(0.0, 0.9) = 0.52;
// Bay width and glazing pitch vary per building too. Real towers differ in
// structural module; only `floor_height_m` is a constant of the city, and it
// stays the measured one.
uniform float bay_scale_min : hint_range(0.4, 1.0) = 0.72;
uniform float bay_scale_max : hint_range(1.0, 2.5) = 1.45;
uniform float two_storey_share : hint_range(0.0, 1.0) = 0.22;

group_uniforms glass;
uniform vec3 glass_colour : source_color = vec3(0.16, 0.21, 0.26);
// Two more, hashed per building. Hong Kong's curtain walls run from near-black
// bronze through blue-green to pale blue, and one glass colour across a district
// is as flat as one wall colour would be.
uniform vec3 glass_tint_b : source_color = vec3(0.13, 0.22, 0.21);
uniform vec3 glass_tint_c : source_color = vec3(0.44, 0.55, 0.63);
// Per-building modulation of that hashed pick (`Q45`): three tints plus one
// recess is four pane values across 2,214 buildings, and it reads as wallpaper.
// A seeded jitter in CIELAB — `L*` and the warm-cool `b*`, the two axes the
// glass survey measured as carrying the real variation — plus a pull of the
// pane's chromaticity (the full a*b* vector, not a hue rotation — see the
// vertex block) toward the building's own measured `COLOR_0`, so a pane
// relates to its building instead of to a city-wide lottery. It was the
// **fallback pick only** while a surveyed tint could answer for a building;
// since `Q102` there is no other pick. All three ship from the `.tres`; at 0.0
// the pick is the exact uniform value, no round trip.
// ⚠️ The bound is `Q35` in the opposite direction: panes should vary within a
// frame without turning the skyline into salt-and-pepper glass.
uniform float pane_l_jitter : hint_range(0.0, 20.0) = 0.0;
uniform float pane_b_jitter : hint_range(0.0, 16.0) = 0.0;
uniform float pane_hue_pull : hint_range(0.0, 1.0) = 0.0;
// What the glazing reflects. ⚠️ **A single `sky_reflection` colour is why the
// glass reads as a swatch rather than as a mirror** — real glass shows the sky
// *gradient*, so the reflected ray's own elevation has to pick between these.
// Below the horizon it reflects the city, which is darker than either.
uniform vec3 sky_zenith : source_color = vec3(0.24, 0.47, 0.78);
uniform vec3 sky_horizon : source_color = vec3(0.85, 0.91, 0.96);
uniform vec3 ground_reflection : source_color = vec3(0.32, 0.33, 0.35);
// Curtain-wall panes are never flat — each one bows slightly, which is exactly
// what makes the wavy light and dark bands running down a real glazed facade.
// Bowing the *reflected ray* per pane costs two hashes and is the single
// cheapest thing here that reads as "alive".
uniform float pane_bow : hint_range(0.0, 1.5) = 0.45;
uniform float pane_jitter : hint_range(0.0, 0.5) = 0.1;
// Reflectance head-on, as a share of the grazing value. Mirror glass is not
// nearly transparent when faced squarely, and treating it as though it were is
// what left every wall facing the camera a flat dark colour.
uniform float glass_face_on : hint_range(0.0, 1.0) = 0.34;
// What the fresnel term reflects. Matched to the environment's sky by hand
// rather than sampled, because sampling the radiance map is a reflection probe
// by another name and the anti-goals rule it out.
uniform vec3 sky_reflection : source_color = vec3(0.62, 0.78, 0.92);
uniform float glass_reflect : hint_range(0.0, 1.0) = 0.85;
uniform float fresnel_power : hint_range(1.0, 8.0) = 4.0;
uniform float glass_roughness : hint_range(0.0, 1.0) = 0.12;
// ⚠️ **An opening is not necessarily glass** — the sibling rule to "a mullion is
// wall, not a dark line", and the second half of `Q43`. Where glazing does not
// *dominate* — `punched` stock, which is most of the real Hennessy Road — the
// openings are dark reveals in solid wall, and these two are what they are made
// of.
//
// ⚠️ **Authored, not measured.** `Q40` measured the tint of *glazing*; nothing has
// measured a concrete reveal, and the `Q26` re-shoot is where these get judged.
uniform vec3 recess_colour : source_color = vec3(0.12, 0.12, 0.13);
// Share of `glass_reflect` a non-dominant opening keeps. Deliberately not zero: a
// Hong Kong tenement window is dark glass in a concrete hole and does catch the
// sky, and at zero the openings stop reading as openings and start reading as
// dark rectangles painted on the wall.
uniform float unglazed_reflect : hint_range(0.0, 1.0) = 0.18;
// How glassy an *unglazed* opening is (`Q44`): the floor `glassy` cannot fall
// below on punched stock. The user's call from `A″`'s frames is that a punched
// window is glass in a concrete hole — it catches the sky and mirrors at grazing
// angles — and the two uniforms above had left it a matte near-black hole on 67%
// of read faces. At 0.0 the shader is algebraically the `Q43` code (the mix
// collapses to `glazed`); at 1.0 the opening material is always glass and
// `recess_colour` / `unglazed_reflect` become the frame-and-reveal treatment
// only. Which point in between ships is a tuning verdict on the `A‴` re-shoot,
// not a code fork.
uniform float unglazed_glassy : hint_range(0.0, 1.0) = 0.0;

group_uniforms accent;
// Three, hashed per building. Flat and saturated, and applied to whole spandrel
// bands rather than to window-sized areas — the area is what makes the colour
// register at speed.
uniform vec3 accent_a : source_color = vec3(0.85, 0.19, 0.16);
uniform vec3 accent_b : source_color = vec3(0.11, 0.45, 0.72);
uniform vec3 accent_c : source_color = vec3(0.95, 0.62, 0.09);
uniform float accent_opacity : hint_range(0.0, 1.0) = 0.9;

group_uniforms walls;
// Sky bounce at grazing angles on solid wall. Low, and the reason a white city
// does not read as grey card.
uniform float wall_sky_tint : hint_range(0.0, 1.0) = 0.18;
// A floor line reads where a window does not, and keeps a blank podium looking
// like the same material as the tower above it.
uniform float floor_line_darkness : hint_range(0.0, 1.0) = 0.07;
// Grounding a wall where it meets the pavement does more for perceived quality
// than per-building colour accuracy, and costs nothing now that UV.y exists.
uniform float grounding_height_m : hint_range(0.0, 12.0) = 3.0;
uniform float grounding_darkness : hint_range(0.0, 1.0) = 0.16;
uniform float wall_roughness : hint_range(0.0, 1.0) = 0.82;
// How near vertical a face must be to carry the panel grid. Roofs and soffits
// are excluded by this rather than by their marker, because a roof belongs to a
// facade object and shares its marker.
uniform float wall_normal_max : hint_range(0.0, 1.0) = 0.5;
// ⚠️ **Excluded from the grid is not the same as excluded from the look**, and
// leaving roofs at the full wash is what blew out every downward view: a roof
// takes the 48° sun nearly head-on, so a white one clips where the wall beside
// it does not. Real roofs are darker than their walls anyway — tar, plant rooms
// and water tanks — so this is cheaper than it is a correction. It is the whole
// roof treatment: nothing up there is seen from a car, and `P3-6`'s landmarks
// are the answer if a rooftop ever needs to be looked at.
uniform float roof_darkness : hint_range(0.0, 1.0) = 0.2;

group_uniforms distance_fade;
// ⚠️ **The fade must finish before the LOD switch, and that is a hard constraint
// rather than a taste.** `tuning/streaming.tres` swaps to LOD1 at **250 m**,
// where buildings are vertex-clustered at 4 m cells — and `TEXCOORD_0.y` comes
// from a *cluster representative*, so out there "metres above the base" is wrong
// by up to a storey and a half and neighbouring triangles disagree about it. Draw
// a grid on that and it shatters into blocky patches and coloured streaks.
//
// `P3-7` faded 90-240 and was safe by accident of being conservative. This was
// briefly set to 260-420 on the reasoning that a 9 m bay survives to the far
// plane — true about *aliasing*, and it ignored the tier entirely.
uniform float fade_start_m : hint_range(0.0, 600.0) = 140.0;
uniform float fade_end_m : hint_range(0.0, 800.0) = 244.0;

// ⚠️ **The `survey` and `debug` uniform groups are gone** (`Q102`; the record
// lists what each did). The one worth naming here is `Q46`'s `quiet_*` tier,
// because it is the trap: it softened the facades the reader *refused*, and
// with no reader **every** building is a refusal — so keeping it would have
// muted the whole city rather than the small-or-occluded stock it was written
// for.

group_uniforms listed_glass;
// The towers on the hand-confirmed list (`Q371`, `facade_materials.yaml`).
// 🔴 **A material and nothing else** (the user's call): no mullions, bays,
// pane bow or panel joints, because the list says what a tower is made of and
// nothing says how it is divided — but for the floor band below. Drawn outside
// the hashed grid, reading no `draw()`, and not faded with distance.
//
// The mirror is the hashed panes' painted sky at its own strength: a wall that
// is all pane reads far darker at numbers tuned for window-sized openings.
uniform float tower_glass_reflect : hint_range(0.0, 1.0) = 0.8;
uniform float tower_glass_face_on : hint_range(0.0, 1.0) = 0.4;
// The glass itself, before the mirror: `tower_glass_colour` with its
// chromaticity pulled this far to the building's own surveyed colour — what
// makes a gold tower gold and a black one black with no tint in the list.
uniform vec3 tower_glass_colour : source_color = vec3(0.21, 0.27, 0.33);
uniform float tower_glass_tint_pull : hint_range(0.0, 1.0) = 0.6;
// A spandrel at every floor (the user's pick over the flat wall):
// `tower_band_ratio` of each `tower_floor_m` is the pane at `tower_band_tone`,
// mirroring nothing; 0 is flat. ⚠️ One storey height for every tower, the
// median of OSM's 3.3 to 5.5 m: the right scale, not the building's count.
// Faded with the grid, for `fade_end_m`'s reason.
uniform float tower_floor_m : hint_range(2.0, 8.0) = 3.8;
uniform float tower_band_ratio : hint_range(0.0, 0.9) = 0.0;
uniform float tower_band_tone : hint_range(0.0, 2.0) = 0.7;
// The sun in the glass: `pow(dot(bounced, sun_toward), sharpness)`, the taxi's
// glint (`P3-11c`). Scaled by `sky_light` and by `1 - night_lights`, so it
// sets with the sun and the moon gets none.
uniform vec3 sun_glint_colour : source_color = vec3(1.0, 0.95, 0.85);
uniform float sun_glint_strength : hint_range(0.0, 8.0) = 0.0;
uniform float sun_glint_sharpness : hint_range(1.0, 512.0) = 48.0;
// The street's light in the glass at night. ⚠️ Painted, not reflected: one
// colour, strongest at `neon_street_y` (world metres), gone `neon_reach_m`
// above it, scaled by `night_lights`.
uniform vec3 neon_colour : source_color = vec3(1.0, 0.45, 0.6);
uniform float neon_strength : hint_range(0.0, 8.0) = 0.0;
uniform float neon_reach_m : hint_range(2.0, 200.0) = 60.0;
uniform float neon_street_y : hint_range(-20.0, 100.0) = 4.0;

group_uniforms listed_metal;
// Metal cladding: the wall's own colour under a sun sheen stretched up the
// wall, the way brushed panels smear a highlight.
// ⚠️ **Painted, never `METALLIC`**: the only environment is sky, and metal
// rendered the tram rails sky blue (`ART_DESIGN.md`, `rail_metallic`).
uniform float metal_sheen_strength : hint_range(0.0, 8.0) = 0.0;
uniform float metal_sheen_sharpness : hint_range(1.0, 512.0) = 24.0;
// 0 is a round highlight, 1 a streak the full height of the wall.
uniform float metal_sheen_stretch : hint_range(0.0, 1.0) = 0.8;
uniform float metal_roughness : hint_range(0.0, 1.0) = 0.4;

group_uniforms night;
// Reserved and shipped at zero, as in the sibling. `ART_DESIGN.md` calls night a
// strong later variant and says to plan the emissive channel now. ⚠️ Still
// reserved after `Q160`: the user's call for night was the floodlights below,
// not lit windows, and the shipped look draws no opening to light.
uniform vec3 lit_window_colour : source_color = vec3(1.0, 0.85, 0.55);
uniform float lit_window_share : hint_range(0.0, 1.0) = 0.0;
uniform float emission_strength : hint_range(0.0, 4.0) = 0.0;
// The floodlights (`Q160`, the user's call: not a building that burns, "something
// that feels like a spotlight onto it"). At night `night_spot_share` of the
// buildings are lit from street level, top to bottom (the user's second call:
// "the whole building instead of just the bottom"): a lamp every
// `night_spot_spacing_m` along the wall throws a cone of `night_spot_colour` up
// it, the cones widening until they merge into one wash, which dims to
// `night_spot_top` of its strength by `night_spot_reach_m` and holds there to
// the roofline. What it lights is the wall's own colour, so every look keeps
// its palette. Scaled by the rig's `night_lights`:
// this is the look at FULL night and draws nothing at noon.
uniform vec3 night_spot_colour : source_color = vec3(1.0, 0.86, 0.66);
uniform float night_spot_strength : hint_range(0.0, 8.0) = 0.0;
uniform float night_spot_share : hint_range(0.0, 1.0) = 1.0;
uniform float night_spot_spacing_m : hint_range(2.0, 60.0) = 12.0;
uniform float night_spot_reach_m : hint_range(2.0, 400.0) = 30.0;
uniform float night_spot_top : hint_range(0.0, 1.0) = 0.0;
// The cone's half-width at the top of its reach, as a fraction of the spacing.
// Past about 1.5 the cones have merged well before the reach.
uniform float night_spot_spread : hint_range(0.05, 4.0) = 0.45;

varying float height_m;
// ⚠️ **`flat`, and it is load-bearing** (`Q28`). Both are *per-object* values —
// `marker` says what a surface is, `phase` is the building's seed — and a plain
// varying interpolates them. Where a triangle's corners disagree, which
// `collapse` produces whenever a cluster spans two buildings (measured: 2.7% of
// LOD0 triangles, worst spread 0.43), `phase` becomes a ramp; `seed` below
// quantises it to 1/256 and `draw()` hashes each step to an unrelated value, so
// a single flat wall fills with random bright and dark bands at `value_jitter`'s
// full amplitude.
varying flat float phase;
varying flat float marker;
// The hashed pane, hoisted out of the fragment stage: the `Q45` modulation is
// two CIELAB round trips, per-building constant, and the fragment would re-run
// them for an answer that never varies within the draw.
// `flat` for `phase`'s reason. Written only on facade-marker vertices — the
// only ones whose fragments read it; with every `Q45` knob at zero it is the
// raw hashed pick, bit-exact with what the fragment used to compute.
varying flat vec3 fallback_pane;
// The building's podium line in metres, negative where it has none (`Q195`).
// `flat` for `phase`'s reason: a triangle `collapse` stitched across two
// buildings would otherwise ramp one line into the other's.
varying flat float podium_line_m;
varying float upness;
varying float along_m;
// The reflection needs a world-space frame, and both are already computed in the
// vertex stage for `upness` and `along_m` — so carrying them costs interpolators
// rather than work.
varying vec3 world_pos;
varying vec3 world_n;
// A listed façade's material (`Q371`), unpacked in the vertex stage where the
// integer is exact: x class, y `whole`. Both zero off the list. With
// `listed_pane` that is eleven varyings of `Q332`'s thirteen, and `flat` for
// `phase`'s reason.
varying flat vec2 listed;
// A listed glass wall's pane colour, resolved per vertex for
// `fallback_pane`'s reason. Unwritten off the list, where nothing reads it.
varying flat vec3 listed_pane;

// CIELAB to *linear* sRGB — the inverse of `etl/pipeline/colour.py`'s
// `srgb_to_lab`: the same D65 white point and IEC 61966-2-1 primaries, minus
// the transfer curve because the shader works in linear. Mirrored by hand for
// `vertex_srgb_to_linear`'s reason — GLSL cannot import the Python one, and
// the two sides disagreeing is what `Q27` was. Clamped: a measured tint can
// sit outside the gamut, and clipping here matches `lab_to_srgb`'s behaviour.
vec3 lab_to_linear(vec3 lab) {
	float fy = (lab.x + 16.0) / 116.0;
	vec3 f = vec3(fy + lab.y / 500.0, fy, fy - lab.z / 200.0);
	vec3 cubed = f * f * f;
	vec3 xyz = mix((116.0 * f - 16.0) / LAB_KAPPA, cubed, step(vec3(LAB_EPSILON), cubed));
	xyz *= LAB_WHITE;
	mat3 from_xyz = mat3(
		vec3(3.2404542, -0.9692660, 0.0556434),
		vec3(-1.5371385, 1.8760108, -0.2040259),
		vec3(-0.4985314, 0.0415560, 1.0572252)
	);
	return clamp(from_xyz * xyz, vec3(0.0), vec3(1.0));
}

// The forward direction, for `Q45`'s pane modulation: *linear* sRGB to CIELAB,
// mirroring `srgb_to_lab` in `etl/pipeline/colour.py` minus the transfer curve
// — the shared `LAB_*` constants above, same IEC 61966-2-1 primaries. A jitter
// runs a colour through this and its inverse, so a disagreement between the
// pair would shift every pane it touches, however small the amplitude.
vec3 linear_to_lab(vec3 rgb) {
	mat3 to_xyz = mat3(
		vec3(0.4124564, 0.2126729, 0.0193339),
		vec3(0.3575761, 0.7151522, 0.1191920),
		vec3(0.1804375, 0.0721750, 0.9503041)
	);
	vec3 xyz = (to_xyz * rgb) / LAB_WHITE;
	// ⚠️ The `max` guards `pow`, whose GLSL definition is undefined at zero and
	// returns NaN on some mobile drivers — and the branchless `mix` select does
	// not shield it, because both branches are always evaluated and
	// `mix(a, NaN, 0.0)` is NaN. Only a pure-black input can get a channel
	// there (the matrix rows are all-positive), but an authored black tint is
	// one inspector edit away. 1e-7 sits far below the knee, so the guarded
	// value is never the branch that is selected.
	vec3 f = mix(
		(LAB_KAPPA * xyz + 16.0) / 116.0,
		pow(max(xyz, vec3(1e-7)), vec3(1.0 / 3.0)),
		step(vec3(LAB_EPSILON), xyz)
	);
	return vec3(116.0 * f.y - 16.0, 500.0 * (f.x - f.y), 200.0 * (f.y - f.z));
}

// One repeat of `u`, antialiased against how fast `u` changes on screen.
//
// ⚠️ **The derivative is taken before the wrap, and that is the whole reason
// this is a function.** `fwidth(fract(u))` spikes to ~1 at every repeat
// boundary, so each line would render as a wide grey smear — an artefact that
// looks like a lighting bug and is really a sampling one. `fwidth(u)` is smooth
// across the seam because `u` is.
float band(float u, float low, float high) {
	float w = fwidth(u) * 0.5 + 1e-5;
	float x = fract(u);
	float value = smoothstep(low - w, low + w, x) - smoothstep(high - w, high + w, x);

	// ⚠️ **Past about a quarter of a period per pixel the smoothstep pair stops
	// meaning anything**, and the grid turns into diagonal moire on any wall seen
	// at a shallow angle — which in a street of towers is most of them. The
	// correct value there is the band's own **duty cycle**: what an infinite
	// number of samples inside one pixel would average to. Converging on it is
	// analytic antialiasing rather than a fudge, and it is why this does not need
	// the distance fade to hide it.
	return mix(value, high - low, smoothstep(0.25, 0.5, w));
}

// A band on a value that does **not** wrap, antialiased the way `band` is.
// Separate from it rather than a mode of it because `fract` is simply wrong
// here: a shopfront happens once up the building, not once per storey.
float slab(float u, float low, float high) {
	float w = fwidth(u) * 0.5 + 1e-5;
	return smoothstep(low - w, low + w, u) - smoothstep(high - w, high + w, u);
}

// Everything above `at`, with the same antialiasing. A bare `step` here shows as
// a stair-stepped podium line on any wall seen at a shallow angle.
float over(float u, float at) {
	float w = fwidth(u) * 0.5 + 1e-5;
	return smoothstep(at - w, at + w, u);
}

// Decorrelated draws from one building's seed. `n` selects the draw; the seed is
// the integer the ETL quantised to, so two neighbouring buildings share nothing.
float draw(float seed, float n) {
	return fract(sin(seed * 12.9898 + n * 78.233) * 43758.5453);
}

void vertex() {
	along_m = UV.x;
	height_m = UV.y;
	// Every divisor is a power of two, so each step is exact in float.
	float packed = floor(UV2.x);
	marker = mod(packed, MATERIAL_BASE);
	float material = floor(packed / MATERIAL_BASE);
	listed = vec2(mod(material, 4.0), mod(floor(material / 4.0), 2.0));
	phase = fract(UV2.x);
	if (abs(listed.x - LISTED_GLASS) < 0.5) {
		// `pane_hue_pull`'s maths (`Q45`) with no hash in it: one authored
		// glass, its (a*, b*) pulled to the building's own on the exposed
		// colour.
		vec3 pane_lab = linear_to_lab(tower_glass_colour);
		vec3 building_lab = linear_to_lab(vertex_srgb_to_linear(COLOR.rgb) * exposure_anchor);
		pane_lab.yz = mix(pane_lab.yz, building_lab.yz, tower_glass_tint_pull);
		listed_pane = lab_to_linear(pane_lab);
	}
	float podium_code = floor(COLOR.a * 255.0 + 0.5);
	podium_line_m = podium_code >= 1.0 && podium_code <= 254.0
		? podium_code * PODIUM_STEP_M
		: -1.0;

	// The hashed pane (`Q45`), the same seed and draw slot the fragment
	// always used. Modulated per building in CIELAB: `L*`/`b*` jitter on the
	// pick, then its chromaticity pulled toward the building's own measured
	// colour — `COLOR` is the ETL's sRGB bytes, so it goes through
	// `vertex_srgb_to_linear` first (`Q27`, mandatory here as everywhere).
	// Guarded twice: on the facade marker, because a ground or structure vertex
	// can never show a pane and the two Lab round trips are this stage's
	// heaviest work; and on the
	// knobs, so that at zero amplitude the pick never round-trips through Lab —
	// bit-exact with the un-modulated select, which is what keeps the parked
	// look provable.
	if (marker < MARKER_FACADE + 0.5) {
		float pane_seed = floor(phase * PHASE_STEPS + 0.5);
		float pane_tint = draw(pane_seed, DRAW_PANE_TINT);
		fallback_pane = pane_tint < 0.34
			? glass_colour
			: (pane_tint < 0.67 ? glass_tint_b : glass_tint_c);
		vec3 knobs = vec3(pane_l_jitter, pane_b_jitter, pane_hue_pull);
		if (any(greaterThan(knobs, vec3(0.0)))) {
			vec3 pane_lab = linear_to_lab(fallback_pane);
			pane_lab.x += (draw(pane_seed, DRAW_PANE_L) - 0.5) * 2.0 * pane_l_jitter;
			pane_lab.z += (draw(pane_seed, DRAW_PANE_B) - 0.5) * 2.0 * pane_b_jitter;
			if (pane_hue_pull > 0.0) {
				// ⚠️ A *chromaticity* pull, not a hue rotation: the full (a*, b*)
				// vector mixes toward the building's, so against the 69% of
				// buildings that measure near-neutral it pulls the pane toward
				// grey, and it runs after the jitter, scaling the b* amplitude by
				// (1 − pull). Both effects are in the `A‴` frames the look was
				// accepted on — change the order or the maths and the accepted
				// look moves.
				vec3 building_lab = linear_to_lab(vertex_srgb_to_linear(COLOR.rgb) * exposure_anchor);
				pane_lab.yz = mix(pane_lab.yz, building_lab.yz, pane_hue_pull);
			}
			fallback_pane = lab_to_linear(pane_lab);
		}
	}

	vec3 world_normal = normalize(MODEL_NORMAL_MATRIX * NORMAL);
	upness = abs(world_normal.y);

	// `along_m` — distance along the wall, in metres, from a consistent origin —
	// was computed here until `P5-11` and now arrives on `UV.x`, by the same
	// rule, from `etl/pipeline/facade.py::along_m`:
	//
	// ⚠️ **Not the plan-perpendicular of the face normal, which is what this used
	// to be and what broke every curved podium.** Deriving the tangent from the
	// face normal gives each triangle of a *curved* facade its own grid origin,
	// so the bays shatter into per-triangle strips — chevrons and streaks
	// wherever Hong Kong puts a round corner on a mall. It survived in `P3-7`
	// only because a 2.4 m column pitch made the seams read as noise.
	//
	// Projecting onto a world axis *chosen* by the normal is continuous as the
	// normal turns: a wall facing X runs along Z, and vice versa. The blend band
	// stretches the bays slightly near 45°, which is far cheaper than a seam.
	// The ETL stamps it on the *shipped* vertex, after decimation, which is what
	// keeps the frame where it was.
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_n = world_normal;
}

void fragment() {
	// ⚠️ **The ground arrives smooth-shaded, and it is the only surface here that
	// does.** LandsD ships terrain flat — all three normals agree on every one of
	// its 83,637 source triangles — but `mesh.collapse` runs it with
	// `height_field=True`, which drops the facing term from the cluster key and
	// then averages the normals of whatever shares a cell. Measured at the shipped
	// 4 m cell: mean error **8.72°**, with **27.5%** of vertices off by more than
	// 10°. That is what makes an open expanse read as plaster dunes in a city
	// whose every other surface is faceted.
	//
	// The facing key cannot simply come back: it tore the sheet open where a slope
	// crossed a bucket boundary — 99.61% region coverage against 99.84% without —
	// which is the reason `collapse` drops it. So the normal is rebuilt here from
	// the derivatives of view-space position, which is exact for a flat triangle
	// and costs no geometry. Per-face normals from the ETL would have to unweld
	// the ground into ~219k more vertices, about 8 MB against a 32.3 MB PCK, to
	// buy the same lighting.
	//
	// ⚠️ **Computed unconditionally, not inside a branch.** Derivatives are
	// undefined in non-uniform control flow. A branch on the `flat` `marker` alone
	// would be safe — a pixel quad is shaded for one triangle, helper pixels
	// included, which is what `road_markings.gdshader` relies on — but out here no
	// later edit to the condition can make it unsafe.
	vec3 faceted = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)));
	// Oriented against the interpolated normal rather than fixed by hand. Which
	// way the cross product points follows the winding and the projection's
	// handedness, and a sign that is asserted is a sign that is wrong on one
	// backend. Not `sign()`: it returns zero on a perpendicular pair and would
	// hand the mix below a zero vector to light with.
	faceted = dot(faceted, NORMAL) < 0.0 ? -faceted : faceted;
	NORMAL = normalize(mix(NORMAL, faceted, 1.0 - step(0.5, abs(marker - MARKER_GROUND))));

	bool is_facade = marker < MARKER_FACADE + 0.5;
	float seed = floor(phase * PHASE_STEPS + 0.5);

	vec3 albedo = mix(
			vertex_srgb_to_linear(COLOR.rgb) * exposure_anchor,
			base_colour,
			is_facade ? base_wash : 0.0
		);
	if (is_facade) {
		// Put back the per-building variation the wash just flattened, and
		// ground the wall where it meets the pavement.
		albedo *= 1.0 + (draw(seed, DRAW_VALUE) - 0.5) * 2.0 * value_jitter;
		float warm = (draw(seed, DRAW_WARM_COOL) - 0.5) * 2.0 * warm_cool_jitter;
		albedo *= vec3(1.0 + warm, 1.0, 1.0 - warm);
		albedo *= mix(
				1.0 - grounding_darkness, 1.0, smoothstep(0.0, grounding_height_m, height_m)
			);
	}

	// Grazing-angle terms. One fresnel serves the glass reflection, the wall sky
	// bounce and the night mask, so it is computed once whatever the treatment —
	// and only on a facade, because that is its only consumer. The road deck and
	// the ground fill much of a street frame and were paying a `pow` plus two
	// `normalize` each for a term multiplied out at the end of the function.
	float fresnel = 0.0;

	float roughness = wall_roughness;
	// What a listed material adds to `EMISSION` (`Q371`), summed apart and
	// added last so it neither puts out nor is put out by the lit windows and
	// the floodlights.
	vec3 glow = vec3(0.0);

	if (is_facade) {
		fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), fresnel_power);

		if (upness >= wall_normal_max) {
			// Roofs and soffits: no grid, but not untouched. See `roof_darkness`.
			albedo *= 1.0 - roof_darkness * upness;
		} else {
			// The three per-building draws, taken once and hoisted because the
			// guard below reads them: whether this building has a curtain wall at
			// all, whether its podium has shopfronts, and whether it takes an
			// accent colour. Between them they are what stops a block reading as
			// one wallpapered surface.
			// ⚠️ **Two questions, and they are not the same question** (`Q43`).
			// `fenestrated` is geometry: whether this wall has openings at all.
			// `glazed` is materiality: whether those openings are glass. One float
			// doing both jobs is what zeroed the grid on 39.3% of the city's wall
			// vertices — every punched building, by construction rather than by
			// accident — with the punched treatment below written, shipped, and
			// never having drawn a pixel.
			//
			// ⚠️ **The two are IDENTICAL today and deliberately still two names.**
			// Only the survey override ever drove them apart, and `Q102` removed
			// it — but the split is `Q43`'s fix for a defect in the *hash* path,
			// not an artefact of the survey, so collapsing them to one float
			// re-opens it. A future materiality source assigns `glazed` here and
			// leaves `fenestrated` alone; that is the seam this keeps open.
			float glazed = step(solid_share, draw(seed, DRAW_GLAZED));
			float fenestrated = glazed;
			float has_shop = step(1.0 - shopfront_share, draw(seed, DRAW_SHOPFRONT));
			bool accented = draw(seed, DRAW_ACCENTED) < accent_share;

			// ⚠️ **Every element below is drawn *into* the albedo, so a tuning that
			// zeroes all of them leaves a no-op that still runs.** `city_facade.tres`
			// ships exactly that today, and without this guard every facade fragment
			// pays ten `sin`, seven `fwidth` and a `reflect()` to be multiplied by
			// zero. The predicate is uniform across the draw when the elements are
			// off, so the branch is coherent rather than divergent — and it still
			// pays when they are on, because `solid_share` of every block is mass
			// with no grid on it at all.
			//
			// ⚠️ **It is derived, so it has to be kept honest.** Anything added below
			// that can reach the albedo while all four of these are off must be added
			// here too. `mullion_darkness` and `emission_strength` are deliberately
			// absent: both reach it only through `fenestrated` or `has_shop`, which
			// are already tested. `glazed` earns no term of its own, and that is an
			// invariant rather than an oversight — since `Q43` it reaches the albedo
			// only through the pane material, which is multiplied by a mask that
			// requires `fenestrated`, so `glazed > 0.5` with `fenestrated < 0.5`
			// draws nothing. ⚠️ That state is unreachable while the two are equal
			// (`Q102`); it is the invariant a materiality source would rely on,
			// kept stated so `glazed` never acquires a term here by default.
			// `unglazed_glassy` (`Q44`) is absent on `glazed`'s exact rule: it
			// moves what an opening is made of, and an opening needs
			// `fenestrated` or `has_shop` before it exists.
			// The cornice is not a term here (`Q195`): it is drawn only where the
			// ETL shipped a podium line, and a building whose only element is its
			// cornice takes the cheap path after this branch rather than paying for
			// the whole grid to multiply it out — which the shipped look, cornice
			// on and every other element off, would otherwise do on every tower.
			bool has_line = podium_line_m >= 0.0;
			bool draws_detail = fenestrated > 0.5
				|| has_shop > 0.5
				|| accented
				|| floor_line_darkness > 0.0;

			if (draws_detail) {
				// Everything the grid draws fades together, so a hairline does not
				// survive out where the surface it belongs to has gone flat.
				float fade = 1.0 - smoothstep(fade_start_m, fade_end_m, length(VERTEX));

				float which = draw(seed, DRAW_ACCENT_PICK);
				vec3 accent = which < 0.34 ? accent_a : (which < 0.67 ? accent_b : accent_c);

				// The phase offsets the grids and the seed now *scales* them too: two
				// towers with the same rhythm at different offsets still read as one
				// wallpaper. `floor_height_m` stays the measured constant of the city —
				// what varies is the structural module and how many storeys a glazing
				// band spans, both of which really do differ building to building.
				float bay_scale = mix(bay_scale_min, bay_scale_max, draw(seed, DRAW_BAY_SCALE));
				float band_mult = draw(seed, DRAW_TWO_STOREY) < two_storey_share ? 2.0 : 1.0;

				// Where the podium stops: the building's own line where the ETL
				// shipped one (`Q195`), the authored uniform where it did not. The
				// tower grid counts its storeys from it either way, so a data line
				// never starts a second grid.
				float line_m = has_line ? podium_line_m : podium_height_m;
				float band_pitch_m = floor_height_m * band_storeys * band_mult;
				float storey = (height_m - line_m) / floor_height_m + phase;
				float ribbon = (height_m - line_m) / band_pitch_m + phase;
				float bay = along_m / (bay_width_m * bay_scale) + phase;
				float above = over(height_m, line_m);

				// Which grammar this building is built in. One grid, four sets of
				// ratios: 0 ribbon (the default), 1 fin, 2 curtain, 3 punched.
				// Hashed.
				float kind = draw(seed, DRAW_GRAMMAR);
				float treatment = 0.0;
				if (kind < fin_share) {
					treatment = 1.0;
				} else if (kind < fin_share + curtain_share) {
					treatment = 2.0;
				} else if (kind < fin_share + curtain_share + punched_share) {
					treatment = 3.0;
				}
				float h_ratio = glass_ratio;
				float pier = mullion_ratio;
				float horizontal = 1.0;
				// ⚠️ **The fin and curtain ratios presume the opening is glass, and
				// since `Q43` it need not be.** The fin's uncut band and the curtain's
				// 92% are areas of *glazing* between slender members; handed to a
				// recess they paint a dark slab rather than windows. So where
				// materiality contradicts the treatment, the opening falls back to
				// punched proportions and the *pier* keeps the building's identity.
				// ⚠️ **Reachable on the hash alone**, which is why `Q102` did not
				// retire it with the reader: `glazed` and `treatment` are two
				// independent draws, so the hash can pick a fin on an unglazed wall
				// by itself.
				if (treatment == 1.0) {
					// Vertical fin: continuous piers the full height, no horizontal
					// cut. Unglazed, the cut comes back: a fin tower with punched
					// windows between its piers is still a fin tower, and a
					// full-height slot is not an opening.
					horizontal = 1.0 - glazed;
					h_ratio = glass_ratio * 0.62;
					pier = fin_pier_ratio;
				} else if (treatment == 2.0) {
					// Full curtain wall: both masks nearly open, a hairline grid.
					h_ratio = mix(glass_ratio * 0.62, 0.92, glazed);
					pier = mix(punched_pier_ratio, 0.05, glazed);
				} else if (treatment == 3.0) {
					// Punched windows in solid wall — the older stock.
					h_ratio = glass_ratio * 0.62;
					pier = punched_pier_ratio;
				}

				// --- the podium, which is the only part a driver ever meets ---------

				// The shopfront's height varies as well as whether it is there at
				// all — a lobby is double height and a shop is not.
				float shop_top = shopfront_top_m * mix(0.8, 1.5, draw(seed, DRAW_SHOP_HEIGHT));
				float shop = slab(height_m, shopfront_base_m, shop_top) * fade * has_shop;
				// The plinth between the shopfront and the cornice. On an accent
				// building it takes the colour — down here, where it is seen.
				if (accented) {
					float plinth = slab(height_m, shopfront_top_m, line_m - cornice_thickness_m);
					albedo = mix(albedo, accent, plinth * accent_opacity * fade);
				}
				// A cornice where the podium stops and the tower starts. It is what
				// makes the two read as one building with a base rather than as a tower
				// standing in a box. ⚠️ **Only on a data line** (`Q195`): the uniform
				// line is 12 m on every building, and a cornice there drew an invented
				// podium on the 78% of Wan Chai iB1000 says nothing about.
				if (has_line) {
					albedo *= (
						1.0
						- cornice_darkness
							* slab(height_m, line_m - cornice_thickness_m, line_m)
							* fade
					);
				}

				// --- the tower ------------------------------------------------------

				// A slab edge at every storey, faint — it is the only thing left at the
				// old fine pitch, and it is what keeps the real floor count legible on a
				// building whose glazing spans two storeys at a time.
				albedo *= 1.0 - floor_line_darkness * band(storey, 0.0, 0.06) * fade * above;

				// Glazing centred in its band so neither mask straddles the wrap, where
				// `fract` would split one ribbon into two.
				float ribbon_mask = mix(
					1.0, band(ribbon, 0.5 - h_ratio * 0.5, 0.5 + h_ratio * 0.5), horizontal
				);

				// A spandrel course under each glazing ribbon carries the accent up the
				// tower. Bounded rather than "all the remaining solid": colouring every
				// non-glazed strip makes the building read as the accent with white
				// stripes, which is the wrong way round.
				// Keyed to `fenestrated`, not `glazed` (`Q43`): the course decorates
				// the tower grid, so it follows whether that grid is drawn at all
				// rather than what its openings are made of. ⚠️ It is placed off the
				// *uniform* `glass_ratio` and not off `h_ratio`, so on any grammar
				// that overrode the ratio it does not in fact sit against the edge of
				// the ribbon — pre-existing, and inert while `accent_share` is 0.0.
				if (accented && fenestrated > 0.5) {
					float course = band(
						ribbon,
						0.5 + glass_ratio * 0.5,
						0.5 + glass_ratio * 0.5 + accent_course_ratio
					);
					albedo = mix(albedo, accent, course * above * accent_opacity * fade);
				}

				// Mullions divide the openings into bays. Drawn into the albedo after
				// the glass is mixed in so a mullion is opaque frame, not tinted glass.
				//
				// `fenestrated`, not `glazed` (`Q43`) — this is where the openings get
				// their shape, and the punched grammar above has already narrowed them
				// to `glass_ratio * 0.62` in more wall. "Dominant solid" is expressed
				// as coverage here and as material below, which is how a tenement and
				// a curtain-wall tower come to differ in more than window spacing.
				float openings = ribbon_mask * fenestrated * above * fade;
				// ⚠️ **A mullion is wall, not a dark line.** The pier between two panes is
				// the same pale concrete as the facade, so this cuts the glass away and
				// lets the wall through — it must not also darken what it reveals, which
				// is what made the first pass read as a black slot with scratches in it.
				// `mullion_darkness` is now only the thin shadow line at the reveal.
				// Tower and podium get their own pier width — a curtain-wall mullion and
				// a podium column are not the same member.
				float mullion = band(bay, 0.0, pier);
				float shop_mullion = band(bay, 0.0, shopfront_pier_ratio);
				float tower_pane = openings * (1.0 - mullion);
				float shop_pane = shop * (1.0 - shop_mullion);
				// ⚠️ **`opening_mask`, not `glass` — since `Q43` this covers recesses
				// too**, and the name it used to carry is the one whose meaning
				// changed. Everything below scales by it: the pane colour, the
				// roughness, the mullion shadow and the night emission.
				float opening_mask = clamp(tower_pane + shop_pane, 0.0, 1.0);
				float reveal = max(mullion * openings, shop_mullion * shop);

				// ⚠️ **How glassy this fragment's opening is, weighted per mask rather
				// than per building.** A shopfront is glass whatever the tower is made
				// of — `has_shop` never passed through the glazed gate and must not
				// start now, or every tenement's ground floor turns to concrete. The
				// two masks are disjoint at any sane tuning (`above` zeroes the tower
				// below `line_m`, and `shop_top` peaks at `shopfront_top_m * 1.5`,
				// 6.9 m against 12.0 as shipped — ⚠️ though a `Q195` data line can sit
				// lower, and there they overlap), so this is a coverage weight
				// and not a blend of two materials; the `max` only guards the
				// fragments where both are zero. ⚠️ Push `shopfront_top_m * 1.5` past
				// `line_m` and the clamp above caps the denominator while the
				// numerator keeps climbing, so the overlap reads glassier than its
				// coverage. Those are both tuning, so this is a caveat, not an
				// invariant.
				// `unglazed_glassy` floors the per-building term (`Q44`): a punched
				// opening is dark glass in a concrete hole, not a matte recess, so
				// even where glazing does not dominate the opening keeps some pane.
				// At 0.0 the inner mix collapses to `glazed` exactly — the parked
				// look and the `Q43` algebra are untouched.
				float glassy = mix(
					mix(unglazed_glassy, 1.0, glazed), 1.0, shop_pane / max(opening_mask, 1e-4)
				);

				// The mirror. A reflected ray's own elevation picks up the sky gradient,
				// so a wall's glazing changes as it turns and as the camera moves — which
				// is the difference between glass and a dark swatch. Below the horizon it
				// reflects the city rather than the sky.
				vec3 to_surface = normalize(world_pos - INV_VIEW_MATRIX[3].xyz);
				vec3 bounced = reflect(to_surface, normalize(world_n));
				// Per-pane bow, the thing that makes a real glazed facade ripple.
				vec2 pane = vec2(floor(ribbon), floor(bay));
				vec2 within = vec2(fract(ribbon), fract(bay)) - 0.5;
				float bowed = bounced.y
					+ within.x * pane_bow
					+ (draw(seed + dot(pane, vec2(3.0, 17.0)), DRAW_PANE_BOW) - 0.5) * pane_jitter;
				vec3 mirrored = mix(
					ground_reflection,
					mix(sky_horizon, sky_zenith, clamp(bowed, 0.0, 1.0)),
					smoothstep(-0.08, 0.08, bowed)
				) * sky_light;

				// An unglazed opening is a dark reveal that keeps a little of the sky,
				// not a mirror and not a decal. ⚠️ Not `pane` — that is the mirror's
				// `vec2` cell index above, and the emission block below still reads it.
				//
				// The pane resolve is skipped where it cannot be seen: `glassy` is
				// zero unless this building is glazed, has a shopfront, or the `Q44`
				// floor is up, and at zero the mix below returns `recess_colour`
				// whatever the pane is. The hashed pick itself moved to `vertex()`
				// with the `Q45` modulation, so what the branch saves now is the
				// recess mix; the test is the *uniform*, not the per-fragment
				// `glassy`, so it stays as coherent as `draws_detail` itself.
				vec3 opening_colour = recess_colour;
				if (glazed > 0.5 || has_shop > 0.5 || unglazed_glassy > 0.0) {
					opening_colour = mix(recess_colour, fallback_pane, glassy);
				}
				// At `glassy = 1.0` both of these are algebraically the line they
				// replaced, which is what keeps a glazed building — and the parked
				// look — byte-identical (`Q43`).
				float reflected = glass_reflect * mix(unglazed_reflect, 1.0, glassy);
				vec3 glazing = mix(
					opening_colour, mirrored, reflected * mix(glass_face_on, 1.0, fresnel)
				);
				albedo = mix(albedo, glazing, opening_mask);
				// A recess is masonry, so it takes the wall's own roughness rather than
				// a third uniform — the mirror is what distinguishes it, not the sheen.
				// `mix(a, mix(a, b, g), m)` is `mix(a, b, g * m)`, one lerp fewer.
				roughness = mix(wall_roughness, glass_roughness, glassy * opening_mask);
				albedo *= 1.0 - mullion_darkness * reveal * (1.0 - opening_mask);

				if (emission_strength > 0.0 && lit_window_share > 0.0) {
					// Per pane, and stable: hashed from the pane's own course and bay
					// plus the building seed, so a lit pane stays lit as the camera
					// moves instead of sparkling per fragment. `pane` is the mirror's,
					// which is the same pane — it was redeclared here and shadowed it.
					//
					// ⚠️ Scaled by `opening_mask` and deliberately **not** by `glassy`,
					// which is the one place materiality is ignored: a tenement window
					// is lit at night whether or not glazing dominates the façade. So
					// since `Q43` this lights punched stock too, where it used to light
					// nothing at all.
					float hashed = fract(sin(dot(pane, vec2(12.9898, 78.233)) + seed * 0.37) * 43758.5453);
					EMISSION = lit_window_colour
						* (opening_mask * step(1.0 - lit_window_share, hashed) * emission_strength);
				}
			} else if (has_line && cornice_darkness > 0.0) {
				// The cornice alone, exactly as the branch above draws it: there every
				// other element is zero, so its glazing mix, floor lines and plinth
				// leave the albedo as they found it and this is the same pixel.
				float fade = 1.0 - smoothstep(fade_start_m, fade_end_m, length(VERTEX));
				albedo *= (
					1.0
					- cornice_darkness
						* slab(height_m, podium_line_m - cornice_thickness_m, podium_line_m)
						* fade
				);
			}
		}
	}

	if (is_facade && listed.x > 0.5 && upness < wall_normal_max) {
		// A listed wall (`Q371`), over whatever the branch above drew.
		vec3 to_surface = normalize(world_pos - INV_VIEW_MATRIX[3].xyz);
		vec3 bounced = reflect(to_surface, normalize(world_n));
		// No moon's glint: `sky_light` alone lit a whole metal wall blue at night.
		vec3 sunlit = sky_light * (1.0 - night_lights);
		// From the ground on a `whole` row or a stem with no podium line — the
		// tower of a tower-and-podium pair; else from the line up.
		float cover = listed.y > 0.5 || podium_line_m < 0.0
			? 1.0
			: over(height_m, podium_line_m);
		if (listed.x < LISTED_GLASS + 0.5) {
			vec3 mirrored = mix(
				ground_reflection,
				mix(sky_horizon, sky_zenith, clamp(bounced.y, 0.0, 1.0)),
				smoothstep(-0.08, 0.08, bounced.y)
			) * sky_light;
			vec3 glazing = mix(
				listed_pane, mirrored, tower_glass_reflect * mix(tower_glass_face_on, 1.0, fresnel)
			);
			if (tower_band_ratio > 0.0) {
				float band_fade = 1.0 - smoothstep(fade_start_m, fade_end_m, length(VERTEX));
				glazing = mix(
					glazing,
					listed_pane * tower_band_tone,
					band(height_m / tower_floor_m, 0.0, tower_band_ratio) * band_fade
				);
			}
			albedo = mix(albedo, glazing, cover);
			roughness = mix(roughness, glass_roughness, cover);
			glow += sun_glint_colour * sunlit
				* (
					pow(max(dot(bounced, sun_toward), 0.0), sun_glint_sharpness)
					* sun_glint_strength * cover
				);
			if (night_lights > 0.0 && neon_strength > 0.0) {
				float climb = max(world_pos.y - neon_street_y, 0.0) / neon_reach_m;
				glow += neon_colour
					* (
						(1.0 - smoothstep(0.0, 1.0, climb))
						* mix(tower_glass_face_on, 1.0, fresnel)
						* neon_strength * night_lights * cover
					);
			}
		} else {
			// Metal: the mirror direction with its vertical miss scaled down, so
			// the highlight stands up the wall as a streak.
			roughness = mix(roughness, metal_roughness, cover);
			bounced.y = mix(bounced.y, sun_toward.y, metal_sheen_stretch);
			glow += albedo * sunlit
				* (
					pow(max(dot(normalize(bounced), sun_toward), 0.0), metal_sheen_sharpness)
					* metal_sheen_strength * cover
				);
		}
	}

	// Sky bounce on everything the grid did not turn into glass. Applied last so
	// it lifts the accent bands and the podium too — a white city without it
	// reads as grey card wherever the sun is not directly on it. `fresnel` is
	// zero off a facade, so it needs no marker test of its own.
	albedo = mix(albedo, sky_reflection * sky_light, fresnel * wall_sky_tint);

	// The floodlights, last, so they light the colour the wall finished at.
	// Uniforms decide the outer branch, so by day it is coherent and free; walls
	// only — a lamp at the kerb does not reach a roof.
	if (is_facade && night_lights > 0.0 && night_spot_strength > 0.0 && upness < wall_normal_max) {
		if (draw(seed, DRAW_FLOODLIT) < night_spot_share) {
			float climb = clamp(height_m / night_spot_reach_m, 0.0, 1.0);
			float across = abs(fract(along_m / night_spot_spacing_m + phase) - 0.5);
			float half_width = night_spot_spread * (0.25 + 0.75 * climb);
			float cone = 1.0 - smoothstep(half_width * 0.35, half_width, across);
			float fall = mix(1.0, night_spot_top, climb);
			// Added, not assigned: the reserved lit windows above write
			// `EMISSION` too, and a floodlit wall must not put them out.
			EMISSION += albedo * night_spot_colour
				* (cone * fall * night_spot_strength * night_lights);
		}
	}

	EMISSION += glow;

	ALBEDO = albedo;
	METALLIC = 0.0;
	ROUGHNESS = roughness;
}
