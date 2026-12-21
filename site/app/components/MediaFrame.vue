<template>
  <!-- The game's own frame: a 16:9 window with the HUD's corner brackets. -->
  <div class="relative aspect-video overflow-hidden rounded-sm bg-asphalt-950 shadow-2xl ring-1 ring-asphalt-700">
    <slot />
    <span class="pointer-events-none absolute left-2 top-2 size-5 border-l-2 border-t-2 border-asphalt-50/70" />
    <span class="pointer-events-none absolute right-2 top-2 size-5 border-r-2 border-t-2 border-asphalt-50/70" />
    <span class="pointer-events-none absolute bottom-2 left-2 size-5 border-b-2 border-l-2 border-asphalt-50/70" />
    <span class="pointer-events-none absolute bottom-2 right-2 size-5 border-b-2 border-r-2 border-asphalt-50/70" />
  </div>
</template>
