// The page's own Google Analytics events, each with the parameters it carries:
// a name or a parameter not listed here fails the typecheck. Page views, the
// 90 % scroll and other outbound links are the stream's enhanced measurement
// and not sent from here.
export type Placement = 'header' | 'hero' | 'get'
export type Store = 'appStore' | 'googlePlay'

interface Events {
  // A tap on a store's button: the one to mark a key event in the stream.
  store_click: { store: Store, placement: Placement }
  // A section of the home page reached the middle of the screen, once a load.
  section_view: { section: string }
  locale_switch: { to: string }
  // A clip below the hero started to play, once a load.
  clip_play: { clip: string }
  // The first move of the day and night handle.
  daynight_drag: Record<string, never>
  source_click: { placement: 'header' | 'made' | 'footer' }
}

// Nuxt Scripts registers the stream in the built site only, so under
// `nuxt dev`, or with no measurementId, there is none and this sends nothing.
// (`$scripts` itself is absent then). Until gtag has loaded the proxy queues
// the call. `once` sends an event with these parameters one time a load: the
// home page is mounted again by a change of language or a return from the
// privacy page, and its sections and clips are not seen a second time.
const sent = new Set<string>()

export function useTrack() {
  const ga = useNuxtApp().$scripts?.googleAnalytics
  return <E extends keyof Events>(name: E, params: Events[E], once = false) => {
    const key = name + JSON.stringify(params)
    if (once && sent.has(key)) return
    sent.add(key)
    ga?.proxy.gtag('event', name, params)
  }
}
