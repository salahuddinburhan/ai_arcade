export interface MysteryCase {
  id: string
  status: 'playing' | 'won' | 'lost'
  title: string
  questions_left: number
  questions_used: number
  clues: { id: string; text: string }[]
  searched: string[]
  history: { speaker: string; text: string }[]
  pending_accusation: { suspect: string; weapon: string } | null
  suspects: { id: string; name: string; role: string }[]
  rooms: { id: string; name: string }[]
  weapons: { id: string; name: string }[]
}

const BASE = 'games/mystery/games'

export function useMystery() {
  const game = ref<MysteryCase>()
  const action = useAction()
  const savedKey = () => `mystery-case:${usePlayer().value?.game_id}`

  function show(next: MysteryCase) {
    game.value = next
    localStorage.setItem(savedKey(), next.id)
  }

  async function resume() {
    const id = localStorage.getItem(savedKey())
    if (!id) return
    try {
      show(await api<MysteryCase>(`${BASE}/${id}`))
    } catch (error: any) {
      if (error.status === 404) localStorage.removeItem(savedKey())
    }
  }

  /**
   * Ask a suspect and receive the reply word by word (Server-Sent Events through Nuxt and the gateway).
   * onWords gets each piece as it arrives; the saved case comes in the final `done` event.
   */
  async function streamAsk(suspect: string, question: string, onWords: (words: string) => void, retried = false): Promise<void> {
    const response = await fetch(`/api/${BASE}/${game.value!.id}/ask/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ suspect, question }),
    }).catch(() => {
      throw new ArcadeError('The arcade server cannot be reached.', 0)
    })
    if (response.status === 401 && !retried) {
      await refreshSession()
      return streamAsk(suspect, question, onWords, true)
    }
    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}))
      let message: string = data?.detail ?? data?.data?.detail ?? 'Something went wrong. Try again.'
      const retry = response.headers.get('retry-after')
      if (retry) message += ` Try again in ${retry} seconds.`
      if (response.status === 401) {
        usePlayer().value = null
        navigateTo('/login')
      }
      throw new ArcadeError(message, response.status)
    }

    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value.replace(/\r\n/g, '\n')
      let end: number
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, end)
        buffer = buffer.slice(end + 2)
        let name = 'message'
        const data: string[] = []
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) name = line.slice(6).trim()
          // The SSE format drops one space after "data:"; any other space is part of the reply.
          else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
        }
        const text = data.join('\n')
        if (name === 'token') onWords(text)
        else if (name === 'done') return show(JSON.parse(text))
        else if (name === 'error') {
          const problem = JSON.parse(text)
          throw new ArcadeError(problem.detail ?? 'Something went wrong. Try again.', problem.status ?? 500)
        }
      }
    }
    throw new ArcadeError('The reply was cut off. Try again.', 0)
  }

  const start = () => action.run(async () => show(await api<MysteryCase>(BASE, {})))
  const ask = (suspect: string, question: string, onWords: (words: string) => void) =>
    action.run(() => streamAsk(suspect, question, onWords))
  const move = (body: object) => action.run(async () => show(await api<MysteryCase>(`${BASE}/${game.value!.id}/action`, body)))

  return { game, ...action, resume, start, move, ask }
}
