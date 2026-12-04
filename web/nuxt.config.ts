// One Nuxt 4 app for the whole arcade. The browser talks only to this app: every call goes
// to /api/..., and server/api/[...path].ts forwards the allowed ones to the gateway.
export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  ssr: false,
  devtools: { enabled: false },
  css: [
    '@fontsource/bungee/400.css',
    '@fontsource-variable/nunito/index.css',
    '~/assets/arcade.css',
  ],
  app: {
    head: {
      htmlAttrs: { lang: 'en' },
      title: 'AI Arcade',
      meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }],
    },
  },
  runtimeConfig: {
    // Override with NUXT_GATEWAY_URL.
    gatewayUrl: 'http://127.0.0.1:8300',
    // Set NUXT_TRUST_PROXY=true only when a reverse proxy (Caddy) is the only way in.
    trustProxy: false,
  },
  routeRules: {
    '/**': {
      headers: {
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'same-origin',
        'X-Frame-Options': 'DENY',
      },
    },
  },
})
