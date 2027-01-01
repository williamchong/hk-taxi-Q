# Licensing

Three kinds of thing live in this repository, under three different licences, because they have three
different owners — and since `Q79` there is a **fourth** that belongs to none of them: a typeface
this project neither wrote nor derived from government data. The three-way split is still the shape
of the policy; the fourth row is the exception, and it is listed because an exception nobody wrote
down is a licence breach waiting to be discovered by someone else.

| What | Where | Licence |
|---|---|---|
| **Code** — pipeline, engine scripts, tools, config, tuning | `etl/`, `game/scripts/`, `game/scenes/`, `game/tools/`, `game/tuning/`, `tools/` | **GPL-3.0-or-later** — [`LICENSE`](LICENSE) |
| **Hand-authored assets** — authored hero buildings, vehicles, street furniture, the DCC test fixture, UI, shaders | `game/assets/authored/` (except `fonts/`), `game/assets/shaders/` | **CC BY-SA 4.0** |
| **Generated city data** — tiles, road surface, road graph, fare nodes, repainted hero meshes | `game/assets/generated/`, `etl/out/` — *gitignored* | **Not licensed by this project.** Governed by the DATA.GOV.HK and CSDI Portal Terms of Use |
| **Bundled third-party code** — the PostHog Godot SDK 0.1.4 | `game/addons/posthog/` | **MIT**, © 2025 PostHog Inc. — [`LICENSE`](game/addons/posthog/LICENSE), carried whole on ENGINE NOTICES (`Q256`) |
| **Bundled third-party assets** — the typefaces: the street plate's Kai, the interface's 黑體 and the menu's two brushes | `game/assets/authored/fonts/` | **CC BY 4.0** (the Kai) and **SIL OFL 1.1** (the rest, `Q218`) — not ours, not the government's. [`fonts/LICENSE`](game/assets/authored/fonts/LICENSE) |

> **Not legal advice.** This file records the project's position. `docs/DATA_SOURCES.md`'s legal note
> requires a Hong Kong IP lawyer to review before launch; the open questions at the end belong in
> that brief.

---

## Code — GPL-3.0-or-later

Full text in [`LICENSE`](LICENSE), the unmodified gnu.org text.

Godot is MIT and the Python dependencies are BSD/MIT-family, so no dependency constrains this choice.

### Store builds need a separate grant

GPLv3 §6 forbids imposing further restrictions. App Store terms impose them — per-device limits, no
redistribution — so **a GPLv3 build cannot be distributed through the App Store.**

The resolution is dual licensing: a copyright holder is not bound by their own licence, so this
repository can be GPL-3.0-or-later while store builds ship under a separate proprietary grant.

⚠️ **This works only while one party owns the entire copyright.** A patch accepted from an outside
contributor is GPL-only, and the whole can no longer be relicensed for the store. **A CLA or
copyright assignment is therefore required before the first outside contribution**, and there is no
way to obtain the right retroactively if a contributor declines.

### Corresponding source

For a distributed build, the source corresponding to the generated city assets is the ETL, the
region config (`etl/config/hong_kong/`), and the public government sources — all either in this
repository or freely downloadable. The build is reproducible from them by two documented commands
(the pipeline, then `tools/sync_generated.sh`).

---

## Hand-authored assets — CC BY-SA 4.0

`game/assets/authored/` holds original creative work: authored hero building models, the vehicle
roster, street furniture, UI and shaders. These are **not** derived from government data — the ETL excludes the source
geometry each hero building replaces, via `replaces_source_ids` — so they are ours to license.

⚠️ **Street furniture joined this list at `P3-29`**, and it is here for a different reason from
the rest. Every other layer of furniture the game draws — railings, signs, lamps, arrows — is
*read from what the government publishes* and therefore ships generated and gitignored. Nothing
is published about where a road should be **closed**: the estate draws the carriageway, not the
works. So the closure barrier (`tools/make_barrier.py` → `barriers/barrier.glb`) is the
project's own invention, which is exactly what makes it ours to license — and exactly why it
may never be derived from a published extent later without moving to the generated tree.

⚠️ **Not every hero is ours.** A mesh-sourced hero (HKCEC since the `P3-6` amendment) is the
government's own building mesh, extracted and repainted by `etl/pipeline/landmarks.py`. That model
is generated city data in every sense of the section below — it ships from
`game/assets/generated/landmarks/`, is gitignored, and is never committed or relicensed. The
boundary is mechanical: `assets/authored/` holds only what this project could put under CC BY-SA,
and a repainted government mesh is not that.

CC BY-SA 4.0 is one-way compatible with GPL-3.0-or-later, which is what allows these assets to
combine into the GPLv3 game. Store builds carry the separate grant described above.

⚠️ A licence is not a depiction right. These models depict real, identifiable Hong Kong landmarks;
CC BY-SA governs only our copyright in the model.

---

## Bundled third-party assets — someone else's terms, carried

`game/assets/authored/fonts/` holds **Free HK Kai 4700** (自由香港楷書) v1.02, © 2016 Free Hong Kong
Fonts / Open Source Hong Kong, under **CC BY 4.0**. Full notice in
[`fonts/LICENSE`](game/assets/authored/fonts/LICENSE); the reasoning is `DECISIONS.md` `Q79`.

🔴 **This is the one thing in `game/assets/authored/` that this project did not author.** That
directory's rule was mechanical and checkable by path — *"only what this project could put under
CC BY-SA"* — and a third-party font is not that. The rule is now **stated rather than checkable**,
which is a real weakening, and it is recorded here rather than left for someone to infer from a
file extension.

It is committed rather than fetched at build time because the alternative makes the game's ability
to draw its own UI depend on a network call during the build, which is hard rule 2's spirit if not
its letter.

### What CC BY 4.0 requires of us

- **Attribution travels with the build.** Not with the repository — with every distributed copy. So
  the in-game credits screen must carry the font, alongside the government attribution hard rule 6
  already requires. Same screen, same obligation, different owner. ✅ The start menu's credits page
  carries it since `P6-1` (`game/tuning/menu_text.json`, held by `game/tools/verify_menu.gd`); the
  wording still owes the sight-check in item 2 below.
- **Indicate changes if we make any.** Nothing modifies the font today.
- **No further restrictions**, which is the clause that matters against the store grant below.

### Why it does not collide with the store build

`game/assets/authored/` is CC BY-SA 4.0 and the code is GPL-3.0-or-later, both of which the store
build resolves through the separate proprietary grant above. CC BY 4.0 is **permissive about the
surrounding work**: it licenses the font, imposes no copyleft on what the font is bundled with, and
carries no field-of-use restriction. A proprietary store build may therefore ship it, provided the
attribution ships too.

⚠️ **The candidate that failed was rejected here and not on typography.** AR PL UKai is the other
free Kai face of the right script, and the **Arphic Public License restricts commercial use** — so
it cannot be in a build distributed under the store grant. The disqualifying fact sits two documents
away from the decision that would have used it, which is exactly why it is written down here.

⚠️ **CC BY 4.0 has no reserved font name.** OFL would have required a rename for any subset; this
does not. That is not exercised today and is the reason a subset stays cheap (`Q79`).

### The OFL faces (`Q218`)

The same directory holds subsets of **Noto Sans HK** (© 2014–2021 Adobe) and of **Bakudai**
(莫大毛筆, © 2020 Chun yu Yao, made from Aoyagi Kouzan's Kouzan Brush Font), and **Knewave**
(© 2010 Tyler Finck) as published, all under the
**SIL Open Font License 1.1** — a fifth licence in this repository. Notices in
[`fonts/LICENSE`](game/assets/authored/fonts/LICENSE), the licence text in `fonts/OFL-1.1.txt`.

- **The notice and the licence travel with every copy.** Each file carries them in its `name`
  table; the credits screen names all three (`menu_text.json`, held by `verify_menu.gd`).
- 🔴 **A subset is a Modified Version, and Bakudai reserves its name.** The brush files are
  therefore named "Taxi Ace Brush"; `etl/tests/test_fonts.py` fails a file that still calls
  itself Bakudai. Noto Sans HK reserves only 'Source', so its subset keeps its name. This is the
  rename the CC BY note below says OFL would require.
- **Bundling is permitted with software under any terms**, the store build included; the fonts
  themselves stay OFL and are never sold alone.
- **The road lettering's glyphs are Noto Sans HK's outlines, not the font** (`P3-21`, `Q262`).
  The ETL reads the full face as a fetched source, never committed, and bakes the outlines into
  the generated `roadtext.glb`. OFL 1.1 puts no condition on what a font is used to make; the
  face is already credited as the interface's.

---

### OpenStreetMap — which towers are glass or metal (`Q371`)

`etl/config/hong_kong/facade_materials.yaml` lists a few dozen towers by the Lands Department's
building ID with `glass` or `metal` beside each. The rows marked `source: osm` were proposed by
OpenStreetMap's `building:material` tag, © OpenStreetMap contributors, under the **Open Database
License 1.0**; the rows marked `source: hand` are this project's own. The file is committed, so
unlike the government data this repository does carry it, and the shipped tiles carry each listed
building's class. The notices page credits OpenStreetMap contributors and names the licence
(`verify_menu.gd` holds the wording). Nothing else of OpenStreetMap is read, committed or shipped:
the pull under `etl/sources/osm_buildings/` is gitignored.

## Generated city data — government terms, not ours

`game/assets/generated/` and `etl/out/` are derived from the Lands Department's 3D Visualisation Map
and iB1000 topographic map, the Transport Department's Road Network v2 and Traffic Aids Drawings,
the Highways Department's Pavement Polygon, Tree and Roadside Planter Wall (CSDI-only), and the Leisure and Cultural
Services Department's Trees (LCSD Venues other than Major Parks) and Trees (Major Parks), the Buildings
Department's Legal/Validated Signboards Database, and the Food and Environmental Hygiene Department's
Restaurant Licences, obtained via DATA.GOV.HK and the CSDI
Portal. That
includes the repainted hero meshes under `landmarks/` — a re-coloured government mesh is still the
government's mesh, whatever it now wears.

**Both directories are gitignored. This repository redistributes no government data.** A clone
contains none of it until the pipeline is run, at which point the data is fetched from the government
endpoints and the fetcher accepts those terms directly.

### The governing terms

Both portals grant the same six acts. Quoted from
`data.gov.hk/en/terms-and-conditions` and `portal.csdi.gov.hk/csdi-webpage/doc/TNC`, read
2026-08-02:

> *You are allowed to **browse, download, distribute, reproduce, hyperlink to, and print** the Data
> for both commercial and non-commercial purposes on a free-of-charge basis on condition that:-*
>
> - *you shall identify clearly the source of the Data and acknowledge the Government and the
>   Relevant Organisations' ownership of the intellectual property rights in the Data and in all
>   copies thereof…*
> - *you shall indemnify the Government and the Relevant Organisations against any allegations or
>   claims of infringement of the rights of any person and all costs, losses, damages and
>   liabilities…*

- Commercial use is explicit.
- **No usage limit, quota, volume cap or rate limit** appears in either document.
- The indemnity is broad and runs against **any** allegation of infringement of **any** person's
  rights.
- **Sub-licensing is not addressed.** Silence is not permission.
- CSDI requires acknowledging **the CSDI Portal** as source; DATA.GOV.HK requires acknowledging
  **DATA.GOV.HK**. A build using both must credit both.

### Why the generated data is not relicensed

1. **The indemnity runs one way.** We indemnify the Government against any infringement claim, and
   nobody indemnifies us. Restamping the data under a permissive licence would tell downstream
   recipients they may freely redistribute and adapt it, and any resulting exposure returns to us.
2. **Permission to distribute is not authority to relicense**, and sub-licensing is unaddressed.
3. **The attribution obligation would not survive.** CC requires attributing *us*; the government
   terms require identifying the source and acknowledging the Government's ownership of the IP
   rights. A recipient following a CC notice alone would satisfy CC and breach the terms.

**So the data is regenerated rather than redistributed.** Anyone who wants it runs the pipeline,
which takes about 19 seconds and accepts the terms at the source.

### What a shipped game contains

An exported build **does** ship the derived data — tiles, road surface, road graph and fare nodes are
all in the bundle. That is permitted, and it is what makes the credits screen mandatory rather than
optional. A bundle is therefore a multi-licence artefact:

| Part | Terms |
|---|---|
| Engine | MIT (Godot) |
| Game code | GPL-3.0-or-later, or the store grant |
| Authored assets | CC BY-SA 4.0, or the store grant |
| Generated city data | DATA.GOV.HK / CSDI Portal Terms of Use, with attribution |

The landing page in `site/` is the same three: its code is GPL-3.0-or-later, the game's icon on it
is an authored asset, and its clips and stills are renders of the generated city, published as the
store screenshots are, with the government attribution in the page's footer (hard rule 6). The
generated data itself is not in them and stays uncommitted.

**Player count does not consume any government allowance.** The game's one runtime network call is
anonymous usage events to PostHog (`Q256`), never to a government service (hard rule 2); the ETL
runs once per developer at build time. Distribution is governed by the re-use grant above, which
sets no volume limit.

---

## Crediting this project

For a person or an AI agent that reuses this repository in a game, a tool or a paper. This is the
one copy of the wording; `README.md`, `AGENTS.md`, `CLAUDE.md`, `CITATION.cff` and the site's
`llms.txt` point here (`Q370`).

> Uses code / methods from **Hong Kong Taxi Ace** (hk-taxi-Q) by William Chong —
> <https://hktaxiq.williamchong.cloud> · <https://github.com/williamchong/hk-taxi-Q>

Use "code", "methods" or both, as fits. Put it where a reader will find it: a game's credits
screen and README, a tool's README, a paper's references (`CITATION.cff` gives the entry) or
acknowledgements. Keep both addresses as links where the medium has links.

| What you took | Credit is |
|---|---|
| **Code**, copied or adapted | **The notices are required, the line is asked for.** GPL-3.0-or-later keeps the copyright and licence notices with every copy, and the work that contains it is GPL too (§4, §5). It does not ask for a credits line or a link, and this project adds no §7 term that would |
| **Hand-authored assets** | **Required.** CC BY-SA 4.0 §3(a) asks for the creator's name, the licence and a link to the source, in any reasonable manner, and adaptations share alike. The line does that; the site's address in it is asked for |
| **A method, a measurement or a finding** — the pipeline's approach, a `docs/decisions/` record, the notes in `docs/DATA_SOURCES.md` | **Asked for, not owed.** An idea is nobody's to license. Cite it as you would any source you learned from |

An agent acting for someone else: add the line to what you write for them, and tell them you did
and why. Nothing here asks an agent to do more than that, or to do it unseen.

⚠️ **Crediting this project never covers the city data.** Whoever builds on Hong Kong's open
geodata owes the Government's own acknowledgement, in the words quoted above, whatever they owe
here.

---

## Open questions for legal review

0. **Whether a few dozen `building:material` values are a substantial extract of OpenStreetMap**
   (`Q371`), which decides whether ODbL's share-alike reaches the list or only its attribution
   does. The credit is given either way, and the rows are marked so they can be cut.
1. **Landmark depiction.** Trade dress and trademark in the hero buildings, independent of copyright.
   The one question here with a plausible adverse answer.
2. **The credits text**, against the attribution wording quoted above — it must acknowledge
   *ownership of the intellectual property rights*, not merely name the source, and must name both
   portals.
3. **The CLA**, before any outside contribution, if store distribution is still intended.
4. **Confirm in passing that "reproduce" covers deriving new geometry.** The grant enumerates
   browsing, downloading, distributing, reproducing, hyperlinking and printing, and neither portal
   mentions adaptation or derived works — while the pipeline clips, decimates, re-colours, merges and
   derives a road graph that exists in no source file.

   **This is expected to be a non-issue and is listed for completeness.** "Adaptation" is a term of
   art: under the Copyright Ordinance, as under the UK Act it follows, the adaptation right attaches
   to literary, dramatic and musical works — translation, dramatisation, musical arrangement. **There
   is no adaptation right for artistic works;** the restricted act is *copying*, which expressly
   includes making a copy in three dimensions of a two-dimensional work and vice versa. For 3D
   models, maps and data compilations, transformation is therefore copying — i.e. *reproduce*, which
   is granted. The word's absence reflects the category of work, not a reservation of rights.

   Corroborating: the Government publishes 3D models for visualisation, CSDI's definition of Spatial
   Data reaches compilations, metadata and APIs, and a grant excluding derived works would prohibit
   most applications built on the portal.

5. ✅ **The credits screen itself** — built as `P6-1` (2026-09-26): the start menu's CREDITS &
   LICENCES page shows the government acknowledgement, the font's CC BY attribution, the engine's
   MIT notice and the code and assets' licences, in English and Chinese, and `check.sh` fails if
   the required phrases leave `game/tuning/menu_text.json`. The engine's full third-party notices
   ship on the ENGINE NOTICES page under it (same day): composed at runtime by
   `game/scripts/ui/engine_notices.gd` from `Engine.get_copyright_info()` and
   `Engine.get_license_info()` — the two tables the editor's own "Third-party Licenses" tab is
   drawn from, compiled into every export template — so the words are the shipped binary's and
   survive a point upgrade unedited. ⚠️ `Engine.get_license_text()` is Godot's MIT notice alone,
   not the notices. `verify_menu.gd` holds that every component in the engine's table is named
   and every licence's text is carried whole; mutation-checked by dropping the texts.

6. **Signboard colours read off applicants' photos** (`P3-103`, `Q260`). The Buildings
   Department's signboards database links a photo for each board, and some were taken by the
   department while others were "extracted from minor works specified document records submitted
   to the Buildings Department" — the applicant's photograph. `tools/signboard_colour.py` derives
   **one colour per board** from it at build time; no pixel, crop or lettering ships, and the
   photos stay under `etl/sources/` with the rest of the government data. A colour is a
   measurement, not a reproduction, and low risk. ⚠️ **A brand's colour does come through** — a
   chain's red board is drawn red, with no name or logo — so it belongs beside item 1's trade-dress
   question.

The government terms are revisable by the publisher. Re-read them before launch and before adding a
region (`Q100` retired the second city; the regions are the growth axis now).
