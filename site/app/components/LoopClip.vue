<script setup lang="ts">
import { useIntersectionObserver, usePreferredReducedMotion } from '@vueuse/core'

// A muted, looping clip of the game. It plays only while it is on screen, and
// not at all for a reader who asked for less motion: they get the poster frame
// and the browser's own controls. A backdrop sits behind text: it is hidden
// from a screen reader, never shows controls, and its poster is the page's
// largest paint, so the page asks for that first.
const props = defineProps<{
  name: string
  label?: string
  backdrop?: boolean
}>()

const base = useRuntimeConfig().app.baseURL
const src = `${base}media/${props.name}.mp4`
const poster = `${base}media/${props.name}.webp`

if (props.backdrop) {
  useHead({ link: [{ rel: 'preload', as: 'image', href: poster, fetchpriority: 'high' }] })
}

const video = ref<HTMLVideoElement | null>(null)
const motion = usePreferredReducedMotion()
const still = computed(() => motion.value === 'reduce')

useIntersectionObserver(video, ([entry]) => {
  const el = video.value
  if (!el || still.value) return
  if (entry?.isIntersecting) el.play().catch(() => {})
  else el.pause()
}, { threshold: 0.25 })

watch(still, (reduce) => {
  if (reduce) video.value?.pause()
})
</script>

<template>
  <video
    ref="video"
    :src="src"
    :poster="poster"
    :aria-label="label"
    :aria-hidden="backdrop || undefined"
    :tabindex="backdrop ? -1 : undefined"
    :preload="backdrop ? 'metadata' : 'none'"
    :controls="still && !backdrop"
    muted
    loop
    playsinline
    disablepictureinpicture
    class="size-full object-cover"
  />
</template>
