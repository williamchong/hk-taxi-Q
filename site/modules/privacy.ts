import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { marked } from 'marked'
import { addTemplate, defineNuxtModule } from 'nuxt/kit'

// The privacy page's text is the repository's PRIVACY.md, which the stores
// and the game's menu link to as well, so the policy has one copy. The file
// holds each language under a heading of its own with a rule between them, in
// this order. It is turned to HTML when the site is built: the page ships no
// Markdown and nothing to read it with.
const locales = ['en', 'zh-hant']

export default defineNuxtModule({
  meta: { name: 'privacy' },
  setup(_options, nuxt) {
    const source = resolve(nuxt.options.rootDir, '../PRIVACY.md')
    addTemplate({
      filename: 'privacy.ts',
      write: true,
      getContents: () => {
        const halves = readFileSync(source, 'utf8').split(/^---$/m)
        if (halves.length !== locales.length) {
          throw new Error(`${source}: ${halves.length} parts between rules, for ${locales.length} languages`)
        }
        // The page sets the heading itself, in the brush.
        const html = halves.map(half => marked.parse(half.replace(/^\s*# .*\n/, ''), { async: false }))
        const policy = Object.fromEntries(locales.map((locale, i) => [locale, html[i]]))
        // No wider type: the page's lookup by language then fails the
        // typecheck for a language the site has and this list lacks.
        return `export default ${JSON.stringify(policy, null, 2)}\n`
      },
    })
  },
})
