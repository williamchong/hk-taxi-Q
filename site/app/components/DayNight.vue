<script setup lang="ts">
// One street twice, by day and by night, with a handle between them. The range
// input is the control, so it works by keyboard and by touch with no script of
// its own; the night frame is clipped to the right of the handle.
defineProps<{
  dayLabel: string
  nightLabel: string
  sliderLabel: string
  alt: string
}>()

const split = ref(50)
const track = useTrack()
</script>

<template>
  <div class="relative aspect-video overflow-hidden rounded-sm ring-1 ring-asphalt-700 select-none">
    <NuxtImg
      src="/media/street_day.jpg"
      :alt="alt"
      width="1280"
      height="720"
      sizes="sm:100vw lg:1200px"
      format="webp"
      loading="lazy"
      class="absolute inset-0 size-full object-cover"
    />
    <NuxtImg
      src="/media/street_night.jpg"
      alt=""
      width="1280"
      height="720"
      sizes="sm:100vw lg:1200px"
      format="webp"
      loading="lazy"
      class="absolute inset-0 size-full object-cover"
      :style="{ clipPath: `inset(0 0 0 ${split}%)` }"
    />
    <span class="absolute left-3 top-3 rounded-sm bg-asphalt-50 px-2 py-0.5 text-[0.8125rem] font-bold uppercase tracking-wider text-asphalt-950">{{ dayLabel }}</span>
    <span class="absolute right-3 top-3 rounded-sm bg-asphalt-950 px-2 py-0.5 text-[0.8125rem] font-bold uppercase tracking-wider text-asphalt-50">{{ nightLabel }}</span>
    <div
      class="pointer-events-none absolute inset-y-0 w-1 -translate-x-1/2 bg-paint"
      :style="{ left: `${split}%` }"
    >
      <span class="absolute left-1/2 top-1/2 flex size-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-paint text-asphalt-950 shadow-lg">
        <UIcon
          name="i-lucide-chevrons-left-right"
          class="size-6"
        />
      </span>
    </div>
    <input
      v-model.number="split"
      type="range"
      min="0"
      max="100"
      :aria-label="sliderLabel"
      class="peer absolute inset-0 size-full cursor-ew-resize opacity-0"
      @input.once="track('daynight_drag', {}, true)"
    >
    <div class="pointer-events-none absolute inset-0 rounded-sm peer-focus-visible:ring-4 peer-focus-visible:ring-inset peer-focus-visible:ring-paint" />
  </div>
</template>
