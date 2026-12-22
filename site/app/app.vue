<script setup lang="ts">
const { t, locale, locales } = useI18n()
const switchLocalePath = useSwitchLocalePath()
const localePath = useLocalePath()
const { repo } = useAppConfig()

const head = useLocaleHead()
useHead({
  link: () => head.value.link ?? [],
  meta: () => head.value.meta ?? [],
})

// Nuxt SEO makes the card's path a full address, and sets the canonical link,
// og:url, og:site_name and og:type itself.
const image = computed(() => `/media/og-${locale.value}.jpg`)
useSeoMeta({
  title: () => t('meta.title'),
  description: () => t('meta.description'),
  ogTitle: () => t('meta.title'),
  ogDescription: () => t('meta.description'),
  ogImage: image,
  ogImageWidth: 1024,
  ogImageHeight: 500,
  twitterCard: 'summary_large_image',
  themeColor: '#101115',
})

// Nuxt SEO writes the JSON-LD into the generated page and ships none of it to
// the browser, so this runs at generation only.
if (import.meta.server) {
  // The page's own address, without the home page's trailing slash.
  const pageUrl = createSitePathResolver({ absolute: true, withBase: true })(computed(() => localePath('/')))
  useSchemaOrg([{
    '@type': 'VideoGame',
    'name': () => t('name'),
    'description': () => t('meta.description'),
    'image': image,
    'url': () => pageUrl.value.replace(/\/$/, ''),
    'genre': ['Arcade', 'Driving'],
    'gamePlatform': ['iOS', 'Android'],
    'inLanguage': ['en', 'zh-Hant-HK'],
    'applicationCategory': 'Game',
  }])
}

const other = computed(() => locales.value.find(l => l.code !== locale.value)!)
const footerLinks = computed(() => [
  { label: t('footer.privacy'), to: `${repo}/blob/main/PRIVACY.md` },
  { label: t('footer.support'), to: `${repo}/blob/main/SUPPORT.md` },
  { label: t('footer.licence'), to: `${repo}/blob/main/LICENSING.md` },
  { label: 'GitHub', to: repo },
])
const links = computed(() => [
  { label: t('nav.city'), to: '#city' },
  { label: t('nav.shift'), to: '#shift' },
  { label: t('nav.next'), to: '#next' },
])
</script>

<template>
  <UApp>
    <UHeader
      :to="localePath('/')"
      :toggle="false"
      :ui="{ root: 'bg-asphalt-950/85 border-asphalt-800', title: 'font-brush text-xl text-asphalt-50' }"
    >
      <template #title>
        <NuxtImg
          src="/media/icon.webp"
          format="webp"
          alt=""
          width="32"
          height="32"
          class="size-8 rounded-md"
        />
        <span class="max-sm:sr-only">{{ t('name') }}</span>
      </template>

      <nav
        class="hidden items-center gap-1 md:flex"
        :aria-label="t('nav.sections')"
      >
        <UButton
          v-for="link in links"
          :key="link.to"
          :to="link.to"
          :label="link.label"
          color="neutral"
          variant="ghost"
        />
      </nav>

      <template #right>
        <UButton
          :to="switchLocalePath(other.code)"
          :label="other.name"
          :lang="other.language"
          :aria-label="`${t('nav.language')}: ${other.name}`"
          icon="i-lucide-languages"
          color="neutral"
          variant="ghost"
        />
        <UButton
          :to="repo"
          :aria-label="t('nav.source')"
          icon="i-simple-icons-github"
          color="neutral"
          variant="ghost"
        />
        <UButton
          to="#get"
          :label="t('nav.get')"
          color="primary"
          class="font-bold"
        />
      </template>
    </UHeader>

    <UMain>
      <NuxtPage />
    </UMain>

    <footer
      id="credits"
      class="border-t border-asphalt-800 bg-asphalt-950 py-12 text-sm text-asphalt-300"
    >
      <UContainer class="space-y-5">
        <p
          lang="en"
          class="max-w-4xl leading-relaxed"
        >
          {{ t('footer.data') }}
        </p>
        <p class="max-w-4xl leading-relaxed">
          {{ t('footer.fonts') }}
        </p>
        <p class="max-w-4xl leading-relaxed">
          {{ t('footer.site') }}
        </p>
        <ul class="flex flex-wrap gap-x-6 gap-y-2 pt-2 font-bold text-asphalt-100">
          <li
            v-for="link in footerLinks"
            :key="link.to"
          >
            <ULink :to="link.to">{{ link.label }}</ULink>
          </li>
        </ul>
      </UContainer>
    </footer>
  </UApp>
</template>
