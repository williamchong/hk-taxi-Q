<script setup lang="ts">
import type { Placement } from '~/composables/useTrack'

// The two stores, and nothing else: the game is played in the apps. A store
// with no address in app.config.ts yet reads "coming soon" and is not a link,
// and is drawn as a notice: a thin dashed outline and quieter text, so nobody
// taps it. On a phone's width each takes the full row.
const props = defineProps<{ placement: Placement }>()

const { t } = useI18n()
const storeLink = useStoreLink()
const track = useTrack()

const buttons = computed(() => [
  { key: 'appStore', icon: 'i-simple-icons-apple', to: storeLink('appStore', props.placement) },
  { key: 'googlePlay', icon: 'i-simple-icons-googleplay', to: storeLink('googlePlay', props.placement) },
] as const)
</script>

<template>
  <ul class="flex flex-wrap gap-3 max-sm:w-full max-sm:flex-col">
    <li
      v-for="button in buttons"
      :key="button.key"
    >
      <component
        :is="button.to ? 'a' : 'div'"
        :href="button.to || undefined"
        class="flex min-w-48 items-center gap-3 rounded-sm px-4 py-2.5 text-left"
        :class="button.to
          ? 'border-2 border-asphalt-50 bg-asphalt-50 text-asphalt-950 transition hover:bg-white focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-paint'
          : 'cursor-default border border-dashed border-asphalt-400 bg-asphalt-950/60 text-asphalt-300'"
        @click="button.to && track('store_click', { store: button.key, placement })"
      >
        <UIcon
          :name="button.icon"
          class="size-7 shrink-0"
        />
        <span class="flex flex-col leading-tight">
          <span class="text-[0.8125rem]">{{ button.to ? t('get.on') : t('get.soon') }}</span>
          <span class="text-lg font-bold">{{ t(`get.${button.key}`) }}</span>
        </span>
      </component>
    </li>
  </ul>
</template>
