<script setup lang="ts">
import { breakpointsTailwind, useBreakpoints, useIntersectionObserver, usePreferredReducedMotion } from '@vueuse/core'

// A muted, looping clip of the game over its first frame. The frame is an
// image under the video and not the video's poster: an image can load lazily
// and in the width its slot has, and a poster can do neither. The clip itself
// is fetched only when it first plays, which is while it is on screen, and
// not at all for a reader who asked for less motion: they get the frame and
// the browser's own controls. A backdrop sits behind text: it is hidden from
// a screen reader, never shows controls, its frame is the page's largest
// paint, so the page asks for that first, and on a phone's width it stays a
// frame, where the clip would be megabytes for a crop of its middle. The
// frames are 1280 wide, so the backdrop asks for no 2x; a phone's slot is
// about 360 wide and the wide layout's about 640.
const props = defineProps<{
  name: string
  label?: string
  backdrop?: boolean
}>()

const src = `${useRuntimeConfig().app.baseURL}media/${props.name}.mp4`

const video = ref<HTMLVideoElement | null>(null)
const motion = usePreferredReducedMotion()
const narrow = useBreakpoints(breakpointsTailwind).smaller('sm')
const still = computed(() => motion.value === 'reduce' || (props.backdrop && narrow.value))

const frame = props.backdrop
  ? { densities: '1x', loading: 'eager', fetchpriority: 'high', preload: { fetchPriority: 'high' } } as const
  : { sizes: '360px sm:100vw lg:640px', loading: 'lazy' } as const

const visible = ref(false)
useIntersectionObserver(video, ([entry]) => {
  visible.value = entry?.isIntersecting ?? false
}, { threshold: 0.25 })

const track = useTrack()

watch([visible, still], ([show, stop]) => {
  const el = video.value
  if (!el) return
  if (show && !stop) el.play().catch(() => {})
  else el.pause()
})
</script>

<template>
  <div class="relative size-full">
    <NuxtImg
      :src="`/media/${name}.webp`"
      alt=""
      width="1280"
      height="720"
      format="webp"
      v-bind="frame"
      class="absolute inset-0 size-full object-cover"
    />
    <video
      ref="video"
      :src="src"
      :aria-label="label"
      :aria-hidden="backdrop || undefined"
      :tabindex="backdrop ? -1 : undefined"
      preload="none"
      :controls="still && !backdrop"
      muted
      loop
      playsinline
      disablepictureinpicture
      class="absolute inset-0 size-full object-cover"
      @playing.once="backdrop || track('clip_play', { clip: name }, true)"
    />
  </div>
</template>
