import type { Placement, Store } from './useTrack'

// A store's address with the campaign each store reads, so an install can be
// followed back to the button that was tapped. Neither store takes the other's
// form: the App Store reads `pt` (the provider) and `ct` (a campaign of up to
// 40 characters), Google Play one `referrer` value holding the utm_* set.
// The campaign is `site-<language>`, or the utm_campaign the visitor arrived
// with, so a post or an ad is followed through to the install; the button's
// place goes after it for the App Store and in utm_medium for Google Play.
// A store with no address yet has none here either.
const campaignMax = 40

// The utm_campaign of the address the visitor opened. A generated page has no
// query to read, so it is read in the browser, and once the whole page has
// hydrated, not on mount: the home page is still hydrating then, and a link
// that differs from the generated one while it does keeps the generated
// address. Anything but a letter, a digit, `_` or `-` becomes `-`.
const arrivedCampaign = ref('')

export function readArrivedCampaign() {
  onNuxtReady(() => {
    const campaign = new URLSearchParams(location.search).get('utm_campaign')
    if (campaign) arrivedCampaign.value = campaign.replace(/[^\w-]+/g, '-')
  })
}

export function useStoreLink() {
  const { stores, providerId } = useAppConfig()
  const { locale } = useI18n()

  return (store: Store, placement: Placement | 'banner') => {
    if (!stores[store]) return ''
    const url = new URL(stores[store])
    const campaign = arrivedCampaign.value || `site-${locale.value}`
    if (store === 'appStore') {
      const room = campaignMax - placement.length - 1
      url.searchParams.set('pt', providerId)
      url.searchParams.set('ct', `${campaign.slice(0, room)}-${placement}`)
      url.searchParams.set('mt', '8')
    }
    else {
      url.searchParams.set('referrer', new URLSearchParams({
        utm_source: 'site',
        utm_medium: placement,
        utm_campaign: campaign,
      }).toString())
    }
    return url.href
  }
}
