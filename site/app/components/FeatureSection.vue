<script setup lang="ts">
// One thing the game does: its heading, a short list of points and whatever
// shows it, side by side from the `lg` width up.
defineProps<{
  id: string
  plateZh: string
  plateEn: string
  title: string
  body: string
  points?: { icon: string, title: string, description: string }[]
  reverse?: boolean
}>()
</script>

<template>
  <section
    :id="id"
    :aria-labelledby="`${id}-title`"
    class="py-16 sm:py-24"
  >
    <UContainer class="grid items-center gap-10 lg:grid-cols-12 lg:gap-14">
      <div
        class="lg:col-span-5"
        :class="reverse ? 'lg:order-2' : ''"
      >
        <SectionHeading
          :id="id"
          :plate-zh="plateZh"
          :plate-en="plateEn"
          :title="title"
          :body="body"
        />
        <ul
          v-if="points"
          class="mt-8 space-y-5"
        >
          <li
            v-for="point in points"
            :key="point.title"
          >
            <UPageFeature v-bind="point" />
          </li>
        </ul>
        <slot name="extra" />
      </div>
      <div class="lg:col-span-7">
        <slot />
      </div>
    </UContainer>
  </section>
</template>
