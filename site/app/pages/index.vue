<script setup lang="ts">
const { t } = useI18n()
const { repo } = useAppConfig()
const track = useTrack()

// How far down the page a visit got: each section is counted once, when it
// crosses the middle of the screen.
const page = ref<HTMLElement | null>(null)
onMounted(() => {
  const seen = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue
      seen.unobserve(entry.target)
      track('section_view', { section: entry.target.id }, true)
    }
  }, { rootMargin: '-50% 0px' })
  for (const section of page.value!.querySelectorAll('section[id]')) seen.observe(section)
  onBeforeUnmount(() => seen.disconnect())
})

// The meter's four numbers, from the store listing: two districts, about
// 1.5 km2, a fourteen-minute shift that runs the clock from 07:00 to 21:00.
const stats = [
  { value: '2', key: 'districts' },
  { value: '1.5', key: 'area' },
  { value: '14', key: 'shift' },
  { value: '07–21', key: 'hours' },
]
const points = (section: string, icons: Record<string, string>) =>
  Object.entries(icons).map(([key, icon]) => ({
    icon,
    title: t(`${section}.points.${key}.title`),
    description: t(`${section}.points.${key}.body`),
  }))
const cityPoints = computed(() => points('city', {
  names: 'i-lucide-signpost',
  traffic: 'i-lucide-tram-front',
  harbour: 'i-lucide-building-2',
}))
const shiftPoints = computed(() => points('shift', {
  meter: 'i-lucide-receipt',
  tip: 'i-lucide-timer',
  patience: 'i-lucide-door-open',
}))
const skills = ['drift', 'miss', 'fast', 'jump']
const also = [
  { key: 'touch', icon: 'i-lucide-gamepad-2' },
  { key: 'tilt', icon: 'i-lucide-smartphone' },
  { key: 'lang', icon: 'i-lucide-languages' },
  { key: 'music', icon: 'i-lucide-music' },
  { key: 'offline', icon: 'i-lucide-wifi-off' },
  { key: 'open', icon: 'i-lucide-code' },
]
const steps = ['data', 'pipeline', 'game']
const next = ['stores', 'districts', 'harbour', 'elevated', 'progress']
</script>

<template>
  <div ref="page">
    <!-- Hero: the game driving itself down Hennessy Road. -->
    <section
      aria-labelledby="hero-title"
      class="relative isolate flex min-h-[min(calc(100svh-var(--ui-header-height)-var(--section-row)),60rem)] items-end overflow-hidden"
    >
      <div class="absolute inset-0 -z-10">
        <LoopClip
          name="hero"
          backdrop
        />
        <div class="absolute inset-0 bg-linear-to-t from-asphalt-950 via-asphalt-950/55 to-asphalt-950/10" />
      </div>
      <UContainer class="pb-14 pt-20 sm:pb-20 sm:pt-32">
        <p class="inline-block bg-paint px-3 py-1 text-sm font-bold uppercase tracking-widest text-asphalt-950">
          {{ t('hero.edition') }}
        </p>
        <h1
          id="hero-title"
          class="relative mt-5 w-fit px-6 py-3 font-brush text-5xl leading-none text-asphalt-50 sm:px-10 sm:py-5 sm:text-7xl lg:text-8xl"
        >
          <span class="brush-stroke absolute inset-0 -z-10" />
          {{ t('name') }}
        </h1>
        <p class="mt-6 text-2xl font-bold text-asphalt-50 sm:text-3xl">
          {{ t('hero.tagline') }}
        </p>
        <p class="mt-3 max-w-2xl text-lg leading-relaxed text-asphalt-100">
          {{ t('hero.lede') }}
        </p>
        <div class="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4">
          <StoreButtons placement="hero" />
          <UButton
            to="#city"
            :label="t('hero.more')"
            trailing-icon="i-lucide-arrow-down"
            color="neutral"
            variant="link"
            size="xl"
            class="min-h-11 text-asphalt-50"
          />
        </div>
      </UContainer>
    </section>
    <div class="double-yellow bg-asphalt-950" />

    <!-- The meter: four numbers. -->
    <section
      :aria-label="t('stats.label')"
      class="bg-asphalt-950 py-10"
    >
      <UContainer>
        <dl class="grid grid-cols-2 gap-px overflow-hidden rounded-sm bg-asphalt-700 ring-1 ring-asphalt-700 lg:grid-cols-4">
          <div
            v-for="stat in stats"
            :key="stat.key"
            class="flex flex-col-reverse gap-1 bg-black px-5 py-6"
          >
            <dt class="text-sm text-asphalt-300">
              {{ t(`stats.${stat.key}`) }}
            </dt>
            <dd class="meter text-4xl font-bold sm:text-5xl">
              {{ stat.value }}
            </dd>
          </div>
        </dl>
      </UContainer>
    </section>

    <FeatureSection
      id="city"
      plate-zh="真實的城市"
      plate-en="A real city"
      :title="t('city.title')"
      :body="t('city.body')"
      :points="cityPoints"
    >
      <MediaFrame>
        <LoopClip
          name="city"
          :label="t('city.alt')"
        />
      </MediaFrame>
    </FeatureSection>
    <div class="lane-line" />

    <FeatureSection
      id="shift"
      plate-zh="特更"
      plate-en="The Shift"
      :title="t('shift.title')"
      :body="t('shift.body')"
      :points="shiftPoints"
      reverse
    >
      <MediaFrame>
        <LoopClip
          name="shift"
          :label="t('shift.alt')"
        />
      </MediaFrame>
    </FeatureSection>
    <div class="lane-line" />

    <FeatureSection
      id="ace"
      plate-zh="車神駕駛"
      plate-en="Drive like an ace"
      :title="t('ace.title')"
      :body="t('ace.body')"
    >
      <template #extra>
        <ul class="mt-8 flex flex-wrap gap-2">
          <li
            v-for="skill in skills"
            :key="skill"
          >
            <UBadge
              :label="`+ ${t(`ace.skills.${skill}`)}`"
              color="primary"
              variant="solid"
              size="xl"
              class="font-bold"
            />
          </li>
        </ul>
      </template>
      <MediaFrame>
        <LoopClip
          name="drift"
          :label="t('ace.alt')"
        />
      </MediaFrame>
    </FeatureSection>
    <div class="lane-line" />

    <!-- Day to night: one street, two frames. -->
    <section
      id="night"
      aria-labelledby="night-title"
      class="py-16 sm:py-24"
    >
      <UContainer>
        <SectionHeading
          id="night"
          plate-zh="由日開到夜"
          plate-en="Day to night"
          :title="t('night.title')"
          :body="t('night.body')"
          class="mx-auto max-w-3xl text-center"
        />
        <DayNight
          class="mt-10"
          :day-label="t('night.day')"
          :night-label="t('night.night')"
          :slider-label="t('night.slider')"
          :alt="t('night.alt')"
        />
      </UContainer>
    </section>
    <div class="lane-line" />

    <FeatureSection
      id="free"
      plate-zh="兜風"
      plate-en="Free mode"
      :title="t('free.title')"
      :body="t('free.body')"
      reverse
    >
      <MediaFrame>
        <LoopClip
          name="night"
          :label="t('free.alt')"
        />
      </MediaFrame>
    </FeatureSection>

    <!-- The rest of what is in the build. -->
    <section
      aria-labelledby="also-title"
      class="bg-asphalt-950 py-16 sm:py-24"
    >
      <UContainer>
        <StreetPlate
          zh="車上還有"
          en="On board"
        />
        <h2
          id="also-title"
          class="mt-6 font-brush text-3xl text-asphalt-50 sm:text-4xl"
        >
          {{ t('also.title') }}
        </h2>
        <UPageGrid class="mt-8">
          <UPageCard
            v-for="item in also"
            :key="item.key"
            :icon="item.icon"
            :title="t(`also.${item.key}.title`)"
            :description="t(`also.${item.key}.body`)"
            variant="subtle"
          />
        </UPageGrid>
      </UContainer>
    </section>

    <!-- How the city is made. -->
    <section
      id="made"
      aria-labelledby="made-title"
      class="py-16 sm:py-24"
    >
      <UContainer>
        <SectionHeading
          id="made"
          plate-zh="製作過程"
          plate-en="How it's made"
          :title="t('made.title')"
          :body="t('made.body')"
          class="max-w-3xl"
        />
        <ol class="mt-10 grid gap-6 md:grid-cols-3">
          <li
            v-for="(step, index) in steps"
            :key="step"
            class="border-t-4 border-paint pt-5"
          >
            <p class="meter text-3xl font-bold">
              0{{ index + 1 }}
            </p>
            <h3 class="mt-2 text-xl font-bold text-asphalt-50">
              {{ t(`made.steps.${step}.title`) }}
            </h3>
            <p class="mt-2 leading-relaxed text-asphalt-200">
              {{ t(`made.steps.${step}.body`) }}
            </p>
          </li>
        </ol>
        <UButton
          :to="repo"
          :label="t('made.link')"
          icon="i-simple-icons-github"
          color="neutral"
          variant="outline"
          size="lg"
          class="mt-8 max-md:min-h-11"
          @click="track('source_click', { placement: 'made' })"
        />
      </UContainer>
    </section>
    <div class="lane-line" />

    <!-- What the plan holds. -->
    <section
      id="next"
      aria-labelledby="next-title"
      class="py-16 sm:py-24"
    >
      <UContainer class="grid gap-10 lg:grid-cols-12 lg:gap-14">
        <SectionHeading
          id="next"
          plate-zh="未來計劃"
          plate-en="What's next"
          :title="t('next.title')"
          :body="t('next.body')"
          class="lg:col-span-5"
        />
        <ol class="lg:col-span-7">
          <li
            v-for="(item, index) in next"
            :key="item"
            class="relative flex gap-5 pb-8 last:pb-0"
          >
            <span
              v-if="index < next.length - 1"
              class="absolute left-[1.05rem] top-9 h-full w-1 bg-asphalt-700"
            />
            <span class="relative flex size-9 shrink-0 items-center justify-center rounded-full border-4 border-taxi-600 bg-asphalt-50 text-sm font-bold text-asphalt-950">
              {{ index + 1 }}
            </span>
            <div>
              <h3 class="text-xl font-bold text-asphalt-50">
                {{ t(`next.items.${item}.title`) }}
              </h3>
              <p class="mt-1 leading-relaxed text-asphalt-200">
                {{ t(`next.items.${item}.body`) }}
              </p>
            </div>
          </li>
        </ol>
      </UContainer>
    </section>

    <!-- The stores. -->
    <div class="double-yellow bg-asphalt-950" />
    <section
      id="get"
      aria-labelledby="get-title"
      class="bg-taxi-700 py-16 sm:py-20"
    >
      <UContainer class="flex flex-col items-start gap-8 lg:flex-row lg:items-center lg:justify-between">
        <div class="flex items-center gap-5">
          <NuxtImg
            src="/media/icon.webp"
            format="webp"
            alt=""
            width="96"
            height="96"
            loading="lazy"
            class="size-24 rounded-2xl shadow-xl"
          />
          <div>
            <h2
              id="get-title"
              class="font-brush text-4xl text-asphalt-50 sm:text-5xl"
            >
              {{ t('get.title') }}
            </h2>
            <p class="mt-2 text-lg text-asphalt-50">
              {{ t('get.body') }}
            </p>
          </div>
        </div>
        <StoreButtons placement="get" />
      </UContainer>
    </section>
  </div>
</template>
