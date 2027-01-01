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

GitHub Pages serves the site from the root of <https://hktaxiq.williamchong.cloud>, the custom
domain in the repository's Pages settings and the `origin` in `nuxt.config.ts`. A build to be
served under a path takes `NUXT_APP_BASE_URL=/path/` for `pnpm generate`.

## Publish it

`.github/workflows/pages.yml` builds and deploys on a push to `main` that touches `site/`. Pages
is set to "GitHub Actions" with the custom domain, under the repository's Settings → Pages; a
deploy from Actions reads the domain from there, so there is no `CNAME` file.

## Change it

| To change | Edit |
|---|---|
| The words | `i18n/locales/en.json` and `zh-hant.json`, key for key |
| The store buttons | `stores` in `app/app.config.ts`: an empty address reads "coming soon" |
| The privacy page | `PRIVACY.md` at the repository's root, one language each side of its `---` rule, English first: `modules/privacy.ts` turns it to HTML at build. Its heading and description are `privacy` in the locale files |
| What the page counts | The `Events` list in `app/composables/useTrack.ts`: an event not listed there fails the typecheck |
| The campaign on a store link | `app/composables/useStoreLink.ts`; the App Store's provider is `providerId` in `app/app.config.ts` |
| The visit counter | `measurementId` at the top of `nuxt.config.ts`, a Google Analytics stream loaded by Nuxt Scripts: empty turns it off |
| The sections | `app/pages/index.vue`; the header and footer are `app/app.vue` |
| The colours and faces | `app/assets/css/main.css` |
| What a search engine reads | The `site` block and the three modules off in `nuxt.config.ts`; the head in `app/app.vue` (`docs/decisions/Q337.md`) |
| What an AI agent reads | `public/llms.txt`, by hand: the source's address and the credit asked of a reuser (`docs/decisions/Q370.md`) |
| The clips and stills | `tools/site_media.sh` at the repository root records them from the game |

- A Chinese heading is set in the menu's brush, which carries only the game's own characters.
  After changing a `title` (the privacy page's too) or the `name` in `zh-hant.json`, run `tools/site_font.py` (see its
  header): it cuts the font again, and refuses a character the brush does not have.
- The page sends players to the two stores and nowhere else: no browser build, no other host.
- It loads one thing from a third party: Google Analytics, in the built site only (`nuxt dev`
  counts nothing). The footer's `site` line and `PRIVACY.md` say so, and change with it. An icon
  must still come from the two installed sets (`i-lucide-*`, `i-simple-icons-*`), and a font from
  `public/fonts/`.
- The footer's data credit is required text (hard rule 6 in the root `CLAUDE.md`).
