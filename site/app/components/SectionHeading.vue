<script setup lang="ts">
// What opens a section: a street plate, a brush headline and a paragraph.
defineProps<{
  id: string
  plateZh: string
  plateEn: string
  title: string
  body: string
}>()
</script>

<template>
  <div>
    <StreetPlate
      :zh="plateZh"
      :en="plateEn"
    />
    <h2
      :id="`${id}-title`"
      class="mt-6 font-brush text-4xl leading-tight text-asphalt-50 sm:text-5xl"
    >
      {{ title }}
    </h2>
    <p class="mt-5 text-lg leading-relaxed text-asphalt-200">
      {{ body }}
    </p>
  </div>
</template>
