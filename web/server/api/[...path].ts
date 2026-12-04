// Forwards the browser's /api/... calls to the gateway. Only the paths below are allowed.
// Cookies stay HttpOnly: they pass through untouched, except that the refresh cookie's path
// is moved from the gateway's /auth to this app's /api/auth.
const ALLOWED: Record<string, RegExp[]> = {
  GET: [
    /^health$/,
    /^me$/,
    /^leaderboard\/(mystery|kitchen|quiz)$/,
    /^games\/(mystery|kitchen|quiz)\/games\/[0-9a-f]{32}$/,
  ],
  POST: [
    /^auth\/(register|login|logout|logout-all|refresh|forgot|reset)$/,
    /^account\/(password|username|delete)$/,
    /^games\/(mystery|kitchen|quiz)\/games$/,
    /^games\/(mystery|kitchen|quiz)\/games\/[0-9a-f]{32}\/action$/,
  ],
}
const PASSED_BACK = ['content-type', 'retry-after', 'cache-control']

export default defineEventHandler(async (event) => {
  const path = getRouterParam(event, 'path') ?? ''
  const rules = ALLOWED[event.method]
  if (!rules?.some(rule => rule.test(path))) {
    throw createError({ statusCode: 404, statusMessage: 'Not found' })
  }
  const config = useRuntimeConfig(event)
  const headers: Record<string, string> = {
    // The browser's address: the socket's, or the one Caddy put in X-Forwarded-For when
    // Caddy is trusted. Never a header the browser itself sent.
    'X-Forwarded-For': getRequestIP(event, { xForwardedFor: config.trustProxy === true }) ?? '127.0.0.1',
  }
  const cookie = getRequestHeader(event, 'cookie')
  if (cookie) headers.Cookie = cookie
  let body: string | undefined
  if (event.method === 'POST') {
    body = (await readRawBody(event)) || '{}'
    headers['Content-Type'] = 'application/json'
  }

  let response: Response
  try {
    response = await fetch(`${config.gatewayUrl}/${path}`, {
      method: event.method,
      headers,
      body,
      redirect: 'manual',
      signal: AbortSignal.timeout(20_000),
    })
  } catch {
    throw createError({ statusCode: 503, statusMessage: 'The arcade server is unavailable.', data: { detail: 'The arcade server is unavailable. Try again in a moment.' } })
  }

  setResponseStatus(event, response.status)
  for (const name of PASSED_BACK) {
    const value = response.headers.get(name)
    if (value) setResponseHeader(event, name, value)
  }
  for (const value of response.headers.getSetCookie()) {
    appendResponseHeader(event, 'set-cookie', value.replace(/;\s*Path=\/auth\b/i, '; Path=/api/auth'))
  }
  return await response.text()
})
