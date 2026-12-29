<script setup lang="ts">
// Built from the repository's PRIVACY.md by modules/privacy.ts.
import policy from '#build/privacy'

const { t, locale } = useI18n()

const title = () => `${t('privacy.title')} · ${t('name')}`
useSeoMeta({
  title,
  description: () => t('privacy.description'),
  ogTitle: title,
  ogDescription: () => t('privacy.description'),
})
</script>

<template>
  <UContainer
    as="article"
    class="max-w-3xl py-14 sm:py-20"
  >
    <h1 class="font-brush text-4xl leading-tight text-asphalt-50 sm:text-5xl">
      {{ t('privacy.title') }}
    </h1>
    <!-- The repository's own file, turned to HTML at build: no reader's text. -->
    <!-- eslint-disable vue/no-v-html -->
    <div
      class="policy mt-8"
      v-html="policy[locale]"
    />
    <!-- eslint-enable vue/no-v-html -->
  </UContainer>
</template>
