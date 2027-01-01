# breakaway.md

Rationale for `game/tuning/breakaway.tres` (`Q119`).

How the lamp columns and sign poles break when the taxi hits them (`Q288`, the user's ask; the
breakaway `Q191` left for `B3`), and the pedestrian railing's panels (`Q373`, the user's ask). `BreakawayPosts` reads it for the layers `region.tscn` marks
`breakaway`; the skidpad's `break` rows read it for their own post.

- `break_kph` 25 (the user's call): under it a post is the wall it was, so a parking-speed tap
  breaks nothing. The hit still latches `impact_mps` either way, so a broken post costs the fare's
  BUMP or CRASH as any wall does (the user's call).
- `masses_kg` is what the taxi carries off the post's foot, a plastic hit:
  `kept = closing · m_post / (m_taxi + m_post)` taken off the closing speed.
  - `lamps` 140: a 10 m stepped galvanised steel column. Thorn's root-mounted 10 m stepped column
    reads 141.56 kg and Thorlux's `FC10/89` 142 kg; the lantern is left out.
  - `signs` 25: a 76 mm × 3 mm galvanised steel post reads 5.4 kg/m off its section and 6.8 kg/m
    off a supplier's 1 m length (Street Solutions UK), so 3–3.5 m of it with a plate is about
    25 kg.
- `panels_kg` is the same for a layer that collides as boxes, by the library mesh's name: a kind
  of fence breaks by having a row, and one with none is a wall. `barriers` (vehicle restraint)
  and `bollards` have none on purpose (`Q373`).
  - `railings` 50: the drawn 2.0 m panel in steel at 7,850 kg/m³, from the sections `railings.md`
    cites off H2130I. Seventeen 16 mm round bars 0.9 m long (1.58 kg/m) are 24 kg, two 40 x 15 mm
    flat rails (4.71 kg/m) 19 kg and the panel's two end flats 8.5 kg: 51 kg. The post is left
    out; it is what the panel is bolted to. Worked from the sections, not a maker's sheet.
- `fall_s` 0.7: a 3 m rod falling from upright takes about that under gravity. The tween eases in
  to read as falling, not as turning on a hinge.
- `lie_s` 6, `sink_s` 1, `sink_m` 0.6: a fallen post lies long enough to look back at, then sinks
  under the road and is freed. It never collides with anything. A panel falls about its own run, to the side the hit
  sends it, and lies flat in the hole it left. `sink_m` is over a column's
  thickness, so nothing of it is left above the asphalt.
- `max_fallen` 6: more fallen posts than a run of lamps along a pavement, and few enough that a
  rampage holds only six extra meshes.
