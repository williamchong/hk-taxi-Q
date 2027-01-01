// The site's address: a custom domain on GitHub Pages, set in the repository's
// Pages settings, so the site is served from the root. NUXT_APP_BASE_URL is
// only for a build that is to be served under a path.
const origin = 'https://hktaxiq.williamchong.cloud'
const base = (process.env.NUXT_APP_BASE_URL ?? '/').replace(/\/?$/, '/')

// The Google Analytics stream that counts the page's visits and taps. Empty
// turns the counting off, and the page then loads nothing from a third party.
const measurementId = 'G-0SLPPDD41W'

export default defineNuxtConfig({
  modules: ['@nuxt/eslint', '@nuxt/ui', '@nuxt/image', '@nuxtjs/i18n', '@nuxtjs/seo', '@nuxt/scripts'],

  // Google Analytics is in the built site only: `nuxt dev` has no stream, so a
  // local run counts nothing. Loaded once the page is interactive, and from
  // Google itself: Nuxt Scripts' own copy of the script and its first-party
  // proxy both need a server to answer, and GitHub Pages serves files.
  $production: measurementId
    ? {
        scripts: {
          registry: {
            googleAnalytics: { id: measurementId, trigger: 'onNuxtReady', bundle: false, proxy: false },
          },
        },
      }
    : {},

  app: {
    head: {
      // The page is the game's night street: one dark theme, no switch.
      htmlAttrs: { class: 'dark' },
      // The title already opens with the game's name, so Nuxt SEO's
      // "| site name" after it is off.
      titleTemplate: '%s',
      // The tab's icon, a sharper one for a dense screen or an Android home
      // screen, and the one an iPhone or iPad takes for its own.
      link: [
        { rel: 'icon', href: `${base}favicon.ico`, sizes: '48x48' },
        { rel: 'icon', type: 'image/png', href: `${base}icon-192.png`, sizes: '192x192' },
        { rel: 'apple-touch-icon', href: `${base}apple-touch-icon.png` },
      ],
    },
  },

  css: ['~/assets/css/main.css'],

  // Nuxt SEO's modules read the address from here. The name is the default
  // the module asks for: each language's own name and description are under
  // nuxtSiteConfig in its locale file.
  site: {
    url: origin,
    name: 'Hong Kong Taxi Ace',
  },

  ui: {
    colorMode: false,
    fonts: false,
    // Theme CSS for the components the page uses, not for all of them.
    experimental: { componentDetection: true },
  },

  compatibilityDate: '2026-12-01',

  nitro: {
    preset: 'github_pages',
    prerender: { crawlLinks: true, routes: ['/', '/zh-hant'] },
  },

  // Nuxt SEO's generated llms.txt would add little to one page: the one served
  // is public/llms.txt, written by hand (Q370). The other two modules
  // that are off, ogImage and skewProtection, are at the end of the file: the
  // nuxt/nuxt-config-keys-order lint rule fixes the order of the keys.
  aiReady: false,

  eslint: {
    config: { stylistic: true },
  },

  i18n: {
    // The origin alone: the module adds the app's base path itself.
    baseUrl: origin,
    defaultLocale: 'en',
    strategy: 'prefix_except_default',
    // A static page cannot read a request's language, and a script that moved
    // a reader off the address they opened would break a shared link.
    detectBrowserLanguage: false,
    locales: [
      { code: 'en', language: 'en', name: 'English', file: 'en.json' },
      { code: 'zh-hant', language: 'zh-Hant-HK', name: '繁體中文', file: 'zh-hant.json' },
    ],
  },

  // Google Analytics (measurementId at the top of this file) is the one thing
  // fetched from a third party when the page is open: icons are bundled from
  // the two installed collections, and the fonts are the game's own files in
  // public/fonts/.
  icon: {
    provider: 'none',
    clientBundle: { scan: true },
    fallbackToApi: false,
  },

  image: {
    quality: 78,
    format: ['webp'],
  },

  // The share cards are frames from the game (public/media/og-*.jpg), not
  // generated.
  ogImage: false,

  // The page always sets its title, so the fallback title's code is not needed.
  seo: { fallbackTitle: false },

  // Skew protection needs a server that keeps old builds; Pages has none.
  skewProtection: false,
})
