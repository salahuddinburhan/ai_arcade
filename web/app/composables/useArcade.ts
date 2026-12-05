// Every call the pages make goes through api(). The access cookie lasts 15 minutes; when a
// call is refused with 401, the refresh cookie is swapped for a new pair once, then the
// call is tried again.

export class ArcadeError extends Error {
  constructor(message: string, public status: number) {
    super(message)
  }
}

export interface Player {
  username: string
  game_id: string
}

let refreshing: Promise<unknown> | undefined

export function refreshSession() {
  refreshing ??= $fetch('/api/auth/refresh', { method: 'POST' }).catch(() => {}).finally(() => {
    refreshing = undefined
  })
  return refreshing
}

export async function api<T>(path: string, body?: object, retried = false): Promise<T> {
  try {
    return await $fetch<T>(`/api/${path}`, body === undefined ? {} : { method: 'POST', body })
  } catch (error: any) {
    const status: number = error?.response?.status ?? 0
    if (status === 401 && !retried && !path.startsWith('auth/')) {
      await refreshSession()
      return api<T>(path, body, true)
    }
    let message: string = error?.data?.detail ?? error?.data?.data?.detail
      ?? (status ? 'Something went wrong. Try again.' : 'The arcade server cannot be reached.')
    const retry = error?.response?.headers?.get('retry-after')
    if (retry) message += ` Try again in ${retry} seconds.`
    if (status === 401 && !path.startsWith('auth/') && path !== 'me') {
      usePlayer().value = null
      navigateTo('/login')
    }
    throw new ArcadeError(message, status)
  }
}

export const usePlayer = () => useState<Player | null | undefined>('player', () => undefined)

export async function loadPlayer() {
  const player = usePlayer()
  if (player.value === undefined) {
    try {
      player.value = await api<Player>('me')
    } catch {
      player.value = null
    }
  }
  return player.value
}

export async function signOut(everywhere = false) {
  await api(everywhere ? 'auth/logout-all' : 'auth/logout', {}).catch(() => {})
  usePlayer().value = null
  await navigateTo('/login')
}

/** Runs one user action at a time and keeps its error message for the page to show. */
export function useAction() {
  const busy = ref(false)
  const error = ref('')
  async function run(task: () => Promise<unknown>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      await task()
    } catch (problem: any) {
      error.value = problem?.message ?? 'Something went wrong. Try again.'
    } finally {
      busy.value = false
    }
  }
  return { busy, error, run }
}

/** False in the Player build when the player gave no email account on first run. */
export function useResetEnabled() {
  const enabled = useState<boolean>('reset-enabled', () => true)
  onMounted(async () => {
    try {
      enabled.value = (await api<{ password_reset?: boolean }>('health')).password_reset !== false
    } catch {
      // keep the link; the forgot page shows the gateway's answer
    }
  })
  return enabled
}
