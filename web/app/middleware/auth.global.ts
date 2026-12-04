// For the player's comfort only: the gateway refuses every game call without a session.
const PUBLIC = new Set(['/login', '/forgot', '/reset'])

export default defineNuxtRouteMiddleware(async (to) => {
  const player = await loadPlayer()
  if (!player && !PUBLIC.has(to.path)) {
    return navigateTo({ path: '/login', query: to.path === '/' ? {} : { next: to.fullPath } })
  }
  if (player && to.path === '/login') {
    return navigateTo('/')
  }
})
