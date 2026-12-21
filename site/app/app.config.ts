export default defineAppConfig({
  // The public store pages. Empty until the game is out on that store: the
  // button then reads "coming soon" and links nowhere. These two are the only
  // places the site sends anyone to play.
  stores: {
    appStore: 'https://apps.apple.com/app/hong-kong-taxi-ace/id6834082337',
    googlePlay: '',
  },
  repo: 'https://github.com/williamchong/hk-taxi-Q',
  ui: {
    colors: {
      primary: 'taxi',
      neutral: 'asphalt',
    },
  },
})
