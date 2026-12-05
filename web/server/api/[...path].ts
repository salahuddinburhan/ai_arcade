// Forwards the browser's /api/... calls to the gateway. Only the paths below are allowed.
// Cookies stay HttpOnly: they pass through untouched, except that the refresh cookie's path
// is moved from the gateway's /auth to this app's /api/auth.
// A suspect's reply, streamed word by word as Server-Sent Events. Passed on as it arrives, not buffered.
const STREAMED = /^games\/mystery\/games\/[0-9a-f]{32}\/ask\/stream$/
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
    STREAMED,
  ],
}
const PASSED_BACK = ['content-type', 'retry-after', 'cache-control', 'x-request-id']
// report.py tags each measured game (`base-07`); the gateway checks the tag again before using it.
const RUN_TAG = /^[a-z]+-\d{2}$/

export default defineEventHandler(async (event) => {
  const path = getRouterParam(event, 'path') ?? ''
  const rules = ALLOWED[event.method]
  if (!rules?.some(rule => rule.test(path))) {
    throw createError({ statusCode: 404, statusMessage: 'Not found' })
  }
  const config = useRuntimeConfig(event)
  // One request ID per click. The gateway logs it, passes it to the game, and every log line and
  // model-call row of this click carries it. It goes back to the page as X-Request-Id.
  const requestId = 'req_' + crypto.randomUUID().replaceAll('-', '')
  const headers: Record<string, string> = {
    'X-Request-Id': requestId,
    // The browser's address: the socket's, or the one Caddy put in X-Forwarded-For when
    // Caddy is trusted. Never a header the browser itself sent.
    'X-Forwarded-For': getRequestIP(event, { xForwardedFor: config.trustProxy === true }) ?? '127.0.0.1',
  }
  const cookie = getRequestHeader(event, 'cookie')
  if (cookie) headers.Cookie = cookie
  const runTag = getRequestHeader(event, 'x-run-tag')
  if (runTag && RUN_TAG.test(runTag)) headers['X-Run-Tag'] = runTag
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
      // A real model can take a while; the gateway gives a game service 60 seconds.
      signal: AbortSignal.timeout(STREAMED.test(path) ? 90_000 : 65_000),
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
  if (STREAMED.test(path) && response.ok && response.body) {
    setResponseHeader(event, 'x-accel-buffering', 'no')
    return sendStream(event, response.body)
  }
  return await response.text()
})
