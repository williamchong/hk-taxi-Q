<script setup lang="ts">
// The two stores, and nothing else: the game is played in the apps. A store
// with no address in app.config.ts yet reads "coming soon" and is not a link.
const { t } = useI18n()
const { stores } = useAppConfig()

const buttons = [
  { key: 'appStore', icon: 'i-simple-icons-apple', to: stores.appStore },
  { key: 'googlePlay', icon: 'i-simple-icons-googleplay', to: stores.googlePlay },
]
</script>

<template>
  <ul class="flex flex-wrap gap-3">
    <li
      v-for="button in buttons"
      :key="button.key"
    >
      <component
        :is="button.to ? 'a' : 'div'"
        :href="button.to || undefined"
        class="flex min-w-48 items-center gap-3 rounded-sm border-2 px-4 py-2.5 text-left"
        :class="button.to
          ? 'border-asphalt-50 bg-asphalt-50 text-asphalt-950 transition hover:bg-white focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-paint'
          : 'border-dashed border-asphalt-400 bg-asphalt-950/70 text-asphalt-100'"
      >
        <UIcon
          :name="button.icon"
          class="size-7 shrink-0"
        />
        <span class="flex flex-col leading-tight">
          <span class="text-xs">{{ button.to ? t('get.on') : t('get.soon') }}</span>
          <span class="text-lg font-bold">{{ t(`get.${button.key}`) }}</span>
        </span>
      </component>
    </li>
  </ul>
</template>
