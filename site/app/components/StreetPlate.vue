<script setup lang="ts">
// A section's label, set as a Hong Kong street name plate is: Chinese over
// English on a white plate, whichever language the page is in.
defineProps<{
  zh: string
  en: string
}>()
</script>

<template>
  <p class="inline-flex flex-col items-center rounded-sm border-2 border-asphalt-950 bg-asphalt-50 px-4 py-1.5 text-asphalt-950 shadow-[3px_3px_0_0_var(--color-asphalt-950)] ring-2 ring-asphalt-50">
    <span
      lang="zh-Hant-HK"
      class="text-base font-bold leading-tight tracking-[0.3em] [margin-right:-0.3em]"
    >{{ zh }}</span>
    <span
      lang="en"
      class="text-[0.7rem] font-bold uppercase leading-tight tracking-wider"
    >{{ en }}</span>
  </p>
</template>
