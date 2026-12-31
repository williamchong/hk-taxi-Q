<script setup lang="ts">
import { isIOS } from '@vueuse/core'
import type { Store } from '~/composables/useTrack'

const { t, locale, locales } = useI18n()
const switchLocalePath = useSwitchLocalePath()
const localePath = useLocalePath()
const { repo, stores } = useAppConfig()
const storeLink = useStoreLink()
const track = useTrack()

// Safari on an iPhone or iPad offers the app in a bar of its own from this.
const appId = stores.appStore.match(/id(\d+)/)?.[1]
const head = useLocaleHead()
useHead({
  link: () => head.value.link ?? [],
  meta: () => [
    ...(head.value.meta ?? []),
    ...(appId ? [{ name: 'apple-itunes-app', content: `app-id=${appId}, affiliate-data=${new URL(storeLink('appStore', 'banner')).search.slice(1)}` }] : []),
  ],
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
  { label: t('footer.privacy'), to: localePath('/privacy') },
  { label: t('footer.support'), to: `${repo}/blob/main/SUPPORT.md` },
  { label: t('footer.licence'), to: `${repo}/blob/main/LICENSING.md` },
  { label: 'GitHub', to: repo, source: true },
])
// The sections are the home page's, and the header is on the privacy page too.
const section = (id: string) => `${localePath('/')}#${id}`
const links = computed(() => [
  { label: t('nav.city'), to: section('city') },
  { label: t('nav.shift'), to: section('shift') },
  { label: t('nav.next'), to: section('next') },
])

// The header's button goes to the stores' section, but on a device whose own
// store has the game it goes straight there. A static page learns the device
// only in the browser, so the link is the section's until then.
const ownStore = ref<Store | ''>('')
const ownStoreLink = computed(() => ownStore.value && storeLink(ownStore.value, 'header'))
readArrivedCampaign()
onMounted(() => {
  if (isIOS) ownStore.value = 'appStore'
  else if (/Android/.test(navigator.userAgent)) ownStore.value = 'googlePlay'
})
</script>

<template>
  <UApp>
    <UHeader
      :to="localePath('/')"
      :toggle="false"
      :ui="{
        root: 'h-auto bg-asphalt-950/85 border-asphalt-800',
        container: 'h-(--ui-header-height)',
        title: 'min-h-11 min-w-11 items-center font-brush text-xl text-asphalt-50',
      }"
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
        <!-- Nuxt UI puts the page's own language on a path that names none,
             which is what the default language's is: so not on this one. -->
        <UButton
          :to="switchLocalePath(other.code)"
          :locale="false"
          :label="other.name"
          :lang="other.language"
          :aria-label="`${t('nav.language')}: ${other.name}`"
          icon="i-lucide-languages"
          color="neutral"
          variant="ghost"
          class="max-md:min-h-11"
          @click="track('locale_switch', { to: other.code })"
        />
        <UButton
          :to="repo"
          :aria-label="t('nav.source')"
          icon="i-simple-icons-github"
          color="neutral"
          variant="ghost"
          class="max-md:min-h-11 max-md:min-w-11 max-md:justify-center"
          @click="track('source_click', { placement: 'header' })"
        />
        <UButton
          :to="ownStoreLink || section('get')"
          :label="t('nav.get')"
          color="primary"
          class="font-bold max-md:min-h-11"
          @click="ownStore && ownStoreLink && track('store_click', { store: ownStore, placement: 'header' })"
        />
      </template>

      <!-- Too narrow for the links in the bar: they get a row of their own. -->
      <template #bottom>
        <nav
          class="flex h-(--section-row) items-stretch gap-1 overflow-x-auto border-t border-asphalt-800 px-2 md:hidden"
          :aria-label="t('nav.sections')"
        >
          <UButton
            v-for="link in links"
            :key="link.to"
            :to="link.to"
            :label="link.label"
            color="neutral"
            variant="ghost"
            class="shrink-0"
          />
        </nav>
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
        <ul class="flex flex-wrap gap-x-6 font-bold text-asphalt-100">
          <li
            v-for="link in footerLinks"
            :key="link.to"
          >
            <ULink
              :to="link.to"
              class="inline-flex min-h-11 min-w-11 items-center"
              @click="link.source && track('source_click', { placement: 'footer' })"
            >
              {{ link.label }}
            </ULink>
          </li>
        </ul>
      </UContainer>
    </footer>
  </UApp>
</template>
