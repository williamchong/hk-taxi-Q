// The site's address. GitHub Pages serves a project site under the repository's
// name, so the workflow sets NUXT_APP_BASE_URL to /hk-taxi-Q/; a custom domain
// would change the origin here and drop that variable, and nothing else.
const origin = 'https://williamchong.github.io'
const base = (process.env.NUXT_APP_BASE_URL ?? '/').replace(/\/?$/, '/')
const siteUrl = origin + base.replace(/\/$/, '')

export default defineNuxtConfig({
  modules: ['@nuxt/eslint', '@nuxt/ui', '@nuxt/image', '@nuxtjs/i18n'],

  app: {
    head: {
      // The page is the game's night street: one dark theme, no switch.
      htmlAttrs: { class: 'dark' },
      link: [{ rel: 'icon', href: `${base}favicon.ico`, sizes: '48x48' }],
    },
  },

  css: ['~/assets/css/main.css'],

  ui: {
    colorMode: false,
    fonts: false,
    // Theme CSS for the components the page uses, not for all of them.
    experimental: { componentDetection: true },
  },

  runtimeConfig: {
    public: { siteUrl },
  },

  compatibilityDate: '2026-12-01',

  nitro: {
    preset: 'github_pages',
    prerender: { crawlLinks: true, routes: ['/', '/zh-hant'] },
  },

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

  // Nothing is fetched from a third party when the page is open: icons are
  // bundled from the two installed collections, the fonts are the game's own
  // files in public/fonts/, and there is no analytics script.
  icon: {
    provider: 'none',
    clientBundle: { scan: true },
    fallbackToApi: false,
  },

  image: {
    quality: 78,
    format: ['webp'],
  },
})
