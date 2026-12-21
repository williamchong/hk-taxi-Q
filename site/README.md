# The landing page

A static Nuxt site that introduces Hong Kong Taxi Ace, in English and Traditional Chinese, and
sends players to the App Store and Google Play. It is the only Node project in this repository;
`docs/decisions/Q334.md` holds the decisions behind it.

## Run it

Needs Node 24 and pnpm (the version is the `packageManager` pin; `corepack enable` provides it).

```bash
cd site
pnpm install
pnpm dev          # http://localhost:3000
pnpm lint && pnpm typecheck
pnpm generate     # the static site, in .output/public/
```

GitHub Pages serves the site under `/hk-taxi-Q/`. To build it as the workflow does, set
`NUXT_APP_BASE_URL=/hk-taxi-Q/` for `pnpm generate`.

## Publish it

`.github/workflows/pages.yml` builds and deploys on a push to `main` that touches `site/`. It
needs Pages set to "GitHub Actions" once, under the repository's Settings → Pages → Source.

## Change it

| To change | Edit |
|---|---|
| The words | `i18n/locales/en.json` and `zh-hant.json`, key for key |
| The store buttons | `stores` in `app/app.config.ts`: an empty address reads "coming soon" |
| The sections | `app/pages/index.vue`; the header and footer are `app/app.vue` |
| The colours and faces | `app/assets/css/main.css` |
| The clips and stills | `tools/site_media.sh` at the repository root records them from the game |

- A Chinese heading is set in the menu's brush, which carries only the game's own characters.
  After changing a `title` or the `name` in `zh-hant.json`, run `tools/site_font.py` (see its
  header): it cuts the font again, and refuses a character the brush does not have.
- The page sends players to the two stores and nowhere else: no browser build, no other host.
- It loads nothing from a third party. An icon must come from the two installed sets
  (`i-lucide-*`, `i-simple-icons-*`), and a font from `public/fonts/`.
- The footer's data credit is required text (hard rule 6 in the root `CLAUDE.md`).
